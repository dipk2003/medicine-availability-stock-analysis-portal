from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from io import BytesIO, StringIO
from pathlib import Path
import csv, hashlib, hmac, os, secrets
from typing import Literal
from fastapi import FastAPI, Depends, HTTPException, Header, Query, Request
from fastapi.responses import Response, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.openapi.docs import get_swagger_ui_html
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import select, func
from sqlalchemy.exc import SQLAlchemyError
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from .models import *
from .seed import seed, REFERENCE, password_hash
from .analysis import ledger_balance, forecast, DeterministicDemoAdapter, SIGNS

ROOT=Path(__file__).resolve().parents[1]
FRESHNESS=int(os.getenv('FRESHNESS_HOURS','48'))
DISCLAIMER='Independent concept prototype. Synthetic demo data. Not an official government service.'
@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    with SessionLocal() as db: seed(db)
    yield
app=FastAPI(title='Medicine Availability and Stock Analysis Portal',version='1.0.0',description=DISCLAIMER+' Demo auth uses fixed accounts and expiring bearer sessions. No government integration.',docs_url=None,lifespan=lifespan)

@app.middleware('http')
async def headers(request,call_next):
    response=await call_next(request)
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Referrer-Policy']='same-origin'
    response.headers['X-Frame-Options']='DENY'
    if request.url.path.startswith('/api'): response.headers['Cache-Control']='no-store'
    return response
@app.exception_handler(SQLAlchemyError)
async def database_error(request,exc): return JSONResponse(status_code=503,content={'detail':'Database temporarily unavailable. Please retry.'})
def db_session():
    with SessionLocal() as db: yield db
def authenticated(authorization:str|None=Header(default=None),db=Depends(db_session)):
    token=(authorization or '').removeprefix('Bearer ')
    session=db.get(Session,hashlib.sha256(token.encode()).hexdigest())
    if not session or datetime.fromisoformat(session.expires)<datetime.now(timezone.utc): raise HTTPException(401,'Sign in with a demo account.')
    return db.get(User,session.user_id)
def officer(user=Depends(authenticated)):
    if user.role!='officer': raise HTTPException(403,'Officer access required.')
    return user
def pharmacist(user=Depends(authenticated)):
    if user.role!='pharmacy': raise HTTPException(403,'Pharmacy access required.')
    return user
def audit(db,user,action,detail): db.add(Audit(at=utcnow(),actor=user.username,action=action,detail=detail))
def stale(at): return (REFERENCE-datetime.fromisoformat(at)).total_seconds()>FRESHNESS*3600
def movements(db,bid): return list(db.scalars(select(Movement).where(Movement.batch_id==bid).order_by(Movement.at,Movement.id)))
def latest(db,bid): return db.scalar(select(Snapshot).where(Snapshot.batch_id==bid).order_by(Snapshot.id.desc()).limit(1))
def rowdict(row,fields): return {field:getattr(row,field) for field in fields}
def pharmacy_public(p): return {**rowdict(p,['id','name','locality','address','licence','licence_status','updated_at','latitude','longitude']),'synthetic_location':True,'synthetic_licence':True,'stock_verified':False,'freshness':'stale' if stale(p.updated_at) else 'recent','call_message':'Call store to confirm availability','phone':None}
def inventory(db,pid):
    items=[]
    for b,m in db.execute(select(Batch,Medicine).join(Medicine).where(Batch.pharmacy_id==pid).order_by(Batch.id)):
        rows=movements(db,b.id);s=latest(db,b.id)
        items.append({**rowdict(b,['id','code','expiry','medicine_id']), 'name':m.name,'strength':m.strength,'form':m.form,'ledger':ledger_balance(rows),'declared':s.quantity,'updated_at':s.at,'stale':stale(s.at),'expired':b.expiry<REFERENCE.date().isoformat()})
    return items

class StrictBody(BaseModel): model_config=ConfigDict(extra='forbid')
class Login(StrictBody):
    username:str=Field(max_length=80)
    password:str=Field(max_length=100)
@app.post('/api/auth/login',tags=['Authentication'])
def login(body:Login,db=Depends(db_session)):
    user=db.scalar(select(User).where(User.username==body.username))
    if not user or not hmac.compare_digest(user.password_hash,password_hash(body.password)): raise HTTPException(401,'Invalid demo username or password.')
    token=secrets.token_urlsafe(36)
    db.add(Session(token_hash=hashlib.sha256(token.encode()).hexdigest(),user_id=user.id,expires=(datetime.now(timezone.utc)+timedelta(hours=4)).isoformat()))
    audit(db,user,'demo_login','Fixed demo account authenticated; privileges resolved server-side.');db.commit()
    return {'token':token,'role':user.role,'username':user.username,'pharmacy_id':user.pharmacy_id}
@app.post('/api/auth/logout',tags=['Authentication'])
def logout(authorization:str=Header(),user=Depends(authenticated),db=Depends(db_session)):
    session=db.get(Session,hashlib.sha256(authorization.removeprefix('Bearer ').encode()).hexdigest())
    if session: db.delete(session)
    db.commit();return {'message':'Signed out'}
@app.get('/api/meta',tags=['Public'])
def meta(db=Depends(db_session)):
    return {'disclaimer':DISCLAIMER,'reference_time':REFERENCE.isoformat(),'freshness_hours':FRESHNESS,'stores':db.scalar(select(func.count(Pharmacy.id))),'medicines':db.scalar(select(func.count(Medicine.id))),'adapter':'Deterministic offline catalogue matcher; not an AI model.','clock':'Fixed seed reference clock for reproducible freshness and expiry examples. New actions use actual UTC time.'}
@app.get('/api/catalogue',tags=['Public'])
def catalogue(db=Depends(db_session)):
    return [rowdict(m,['id','name','hindi','strength','form']) for m in db.scalars(select(Medicine).order_by(Medicine.id))]
@app.get('/api/public/availability',tags=['Public'])
def availability(q:str=Query('',max_length=100),medicine_id:int|None=None,strength:str=Query('',max_length=60),form:str=Query('',max_length=40),locality:str=Query('',max_length=80),page:int=Query(1,ge=1),page_size:int=Query(12,ge=1,le=50),db=Depends(db_session)):
    meds=DeterministicDemoAdapter().match(q,list(db.scalars(select(Medicine))))
    meds=[m for m in meds if (not medicine_id or m.id==medicine_id) and (not strength or m.strength==strength) and (not form or m.form==form)]
    ids={m.id for m in meds};results=[]
    for p in db.scalars(select(Pharmacy).order_by(Pharmacy.id)):
        if locality and p.locality.casefold()!=locality.casefold(): continue
        matched=[]
        for b in db.scalars(select(Batch).where(Batch.pharmacy_id==p.id,Batch.medicine_id.in_(ids))):
            s=latest(db,b.id);m=next(m for m in meds if m.id==b.medicine_id)
            status='Expired stock excluded' if b.expiry<REFERENCE.date().isoformat() else ('Update required' if stale(s.at) else ('Reported available' if s.quantity>0 else 'Out of stock'))
            matched.append({'medicine':m.name,'hindi':m.hindi,'strength':m.strength,'form':m.form,'availability':status,'updated_at':s.at})
        if matched: results.append({**pharmacy_public(p),'matches':matched})
    start=(page-1)*page_size
    return {'items':results[start:start+page_size],'total':len(results),'page':page,'page_size':page_size,'reference_time':REFERENCE.isoformat(),'notice':'Reported stock is not physically verified. Call store to confirm availability. No exact quantities or batch data are public.'}
@app.get('/api/public/pharmacies/{pid}',tags=['Public'])
def public_detail(pid:int,db=Depends(db_session)):
    p=db.get(Pharmacy,pid)
    if not p: raise HTTPException(404,'Pharmacy not found.')
    return pharmacy_public(p)
@app.get('/api/pharmacy/inventory',tags=['Pharmacy'])
def stock(user=Depends(pharmacist),db=Depends(db_session)): return {'pharmacy':pharmacy_public(db.get(Pharmacy,user.pharmacy_id)),'items':inventory(db,user.pharmacy_id)}
@app.get('/api/pharmacy/ledger/{bid}',tags=['Pharmacy'])
def ledger(bid:int,user=Depends(pharmacist),db=Depends(db_session)):
    b=db.get(Batch,bid)
    if not b or b.pharmacy_id!=user.pharmacy_id: raise HTTPException(404,'Batch not found in your pharmacy.')
    rows=movements(db,bid)
    return {'balance':ledger_balance(rows),'items':[rowdict(r,['id','kind','quantity','at','note','actor']) for r in rows]}
class MovementInput(StrictBody):
    batch_id:int
    kind:Literal['receipt','sale','customer_return','supplier_return','adjustment']
    quantity:int=Field(ge=-100000,le=100000)
    note:str=Field(min_length=5,max_length=500)
def add_movement(db,user,data,authorized_pid=None):
    b=db.scalar(select(Batch).where(Batch.id==data.batch_id).with_for_update())
    pid=authorized_pid if authorized_pid is not None else user.pharmacy_id
    if not b or b.pharmacy_id!=pid: raise HTTPException(404,'Batch not found in authorized pharmacy.')
    if data.quantity==0 or (data.kind!='adjustment' and data.quantity<0): raise HTTPException(422,'Use positive quantities; only adjustments may be signed.')
    balance=ledger_balance(movements(db,b.id))+SIGNS[data.kind]*data.quantity
    if balance<0: raise HTTPException(422,'Movement would make the ledger negative.')
    at=utcnow();mov=Movement(batch_id=b.id,kind=data.kind,quantity=data.quantity,at=at,note=data.note,actor=user.username);db.add(mov);db.flush()
    db.add(Snapshot(batch_id=b.id,quantity=balance,at=at))
    p=db.get(Pharmacy,b.pharmacy_id);p.updated_at=at
    if data.kind=='adjustment' and abs(data.quantity)>50: db.add(Issue(pharmacy_id=p.id,batch_id=b.id,source_movement_id=mov.id,label='Unusual adjustment requires review',explanation=f'Signed adjustment of {data.quantity} units exceeds the illustrative 50-unit review threshold. Review supporting documents. Not a proven violation.',at=at))
    audit(db,user,'stock_movement',f'Batch {b.id}; source transaction {mov.id}; {data.kind} {data.quantity:+d}; balance {balance}; note: {data.note}')
    return {'movement_id':mov.id,'balance':balance,'at':at}
@app.post('/api/pharmacy/movements',tags=['Pharmacy'])
def update(body:MovementInput,user=Depends(pharmacist),db=Depends(db_session)):
    result=add_movement(db,user,body);db.commit();return result
class CSVInput(StrictBody): content:str=Field(max_length=128000)
def validate_csv(content,db,user):
    reader=csv.DictReader(StringIO(content));required=['batch_id','kind','quantity','note']
    if reader.fieldnames!=required: return {'valid':False,'errors':['Header must be exactly: batch_id,kind,quantity,note'],'rows':[]}
    rows=[];errors=[];balances={r['id']:r['ledger'] for r in inventory(db,user.pharmacy_id)}
    try:
        for i,r in enumerate(reader,2):
            if i>201: errors.append('Maximum 200 rows per import.');break
            try:
                data=MovementInput(**r)
                if data.batch_id not in balances: raise ValueError('Batch is not owned by this pharmacy')
                if data.quantity==0 or (data.kind!='adjustment' and data.quantity<0): raise ValueError('Only adjustments may have negative quantities; zero is not allowed')
                balances[data.batch_id]+=SIGNS[data.kind]*data.quantity
                if balances[data.batch_id]<0: raise ValueError('Resulting ledger would be negative')
                rows.append(data.model_dump())
            except Exception: errors.append(f'Row {i}: invalid movement, quantity, note, ownership or resulting balance.')
    except csv.Error: errors.append('Malformed CSV.')
    if not rows and not errors: errors.append('CSV contains no movements.')
    return {'valid':not errors,'errors':errors,'rows':rows}
@app.post('/api/pharmacy/import/preview',tags=['Pharmacy'])
def preview(body:CSVInput,user=Depends(pharmacist),db=Depends(db_session)): return validate_csv(body.content,db,user)
@app.post('/api/pharmacy/import/commit',tags=['Pharmacy'])
def commit_import(body:CSVInput,user=Depends(pharmacist),db=Depends(db_session)):
    # Lock all owned batches before validating the cumulative effect.
    list(db.scalars(select(Batch).where(Batch.pharmacy_id==user.pharmacy_id).order_by(Batch.id).with_for_update()))
    result=validate_csv(body.content,db,user)
    if not result['valid']: raise HTTPException(422,result['errors'])
    for row in result['rows']: add_movement(db,user,MovementInput(**row))
    audit(db,user,'csv_import',f"{len(result['rows'])} validated movements committed atomically.");db.commit()
    return {'imported':len(result['rows'])}

@app.get('/api/officer/overview',tags=['Officer'])
def overview(user=Depends(officer),db=Depends(db_session)):
    stores=list(db.scalars(select(Pharmacy).order_by(Pharmacy.id)))
    return {'pharmacies':[pharmacy_public(p) for p in stores],'stats':{'stores':len(stores),'recent':sum(not stale(p.updated_at) for p in stores),'stale':sum(stale(p.updated_at) for p in stores),'pending':sum(p.licence_status=='pending' for p in stores),'issues':db.scalar(select(func.count(Issue.id)))},'issues':[rowdict(i,['id','pharmacy_id','batch_id','source_movement_id','label','explanation','at']) for i in db.scalars(select(Issue).order_by(Issue.id.desc()).limit(100))]}
class ReviewInput(StrictBody):
    status:Literal['verified','pending','rejected']
    note:str=Field(min_length=5,max_length=500)
@app.post('/api/officer/pharmacies/{pid}/review',tags=['Officer'])
def review(pid:int,body:ReviewInput,user=Depends(officer),db=Depends(db_session)):
    p=db.get(Pharmacy,pid)
    if not p: raise HTTPException(404,'Pharmacy not found.')
    p.licence_status=body.status;audit(db,user,'licence_review',f'Pharmacy {pid}: {body.status}. Synthetic licence only. {body.note}');db.commit();return {'status':p.licence_status}
@app.get('/api/officer/reconciliation/{pid}',tags=['Officer'])
def reconciliation(pid:int,user=Depends(officer),db=Depends(db_session)):
    p=db.get(Pharmacy,pid)
    if not p: raise HTTPException(404,'Pharmacy not found.')
    inspections=[]
    for i in db.scalars(select(Inspection).where(Inspection.pharmacy_id==pid).order_by(Inspection.id.desc()).limit(50)):
        counts=[]
        for c in db.scalars(select(PhysicalCount).where(PhysicalCount.inspection_id==i.id)):
            counts.append({**rowdict(c,['batch_id','physical','declared','ledger']),'difference':c.physical-c.ledger,'declared_difference':c.physical-c.declared,'status':'Requires review' if c.physical!=c.ledger or c.physical!=c.declared else 'Reconciled'})
        inspections.append({**rowdict(i,['id','at','officer','notes']),'counts':counts})
    return {'pharmacy':pharmacy_public(p),'inventory':inventory(db,pid),'inspections':inspections,'formula':'Opening + receipts + customer returns − sales − supplier returns + signed adjustments'}
@app.get('/api/officer/batches/{bid}/sources',tags=['Officer'])
def sources(bid:int,user=Depends(officer),db=Depends(db_session)):
    if not db.get(Batch,bid): raise HTTPException(404,'Batch not found.')
    rows=movements(db,bid)
    return {'balance':ledger_balance(rows),'totals':{k:sum(r.quantity for r in rows if r.kind==k) for k in SIGNS},'items':[rowdict(r,['id','kind','quantity','at','note','actor']) for r in rows],'forecast':forecast(rows)}
class CountInput(StrictBody):
    batch_id:int
    physical:int=Field(ge=0,le=1000000)
class InspectionInput(StrictBody):
    pharmacy_id:int
    notes:str=Field(min_length=5,max_length=1500)
    counts:list[CountInput]=Field(min_length=1,max_length=100)
@app.post('/api/officer/inspections',tags=['Officer'])
def inspect(body:InspectionInput,user=Depends(officer),db=Depends(db_session)):
    if len({c.batch_id for c in body.counts})!=len(body.counts): raise HTTPException(422,'Each batch may be counted only once per inspection.')
    ins=Inspection(pharmacy_id=body.pharmacy_id,at=utcnow(),officer=user.username,notes=body.notes);db.add(ins);db.flush()
    for c in body.counts:
        b=db.scalar(select(Batch).where(Batch.id==c.batch_id).with_for_update())
        if not b or b.pharmacy_id!=body.pharmacy_id: raise HTTPException(422,'Count batch does not belong to selected pharmacy.')
        s=latest(db,b.id);balance=ledger_balance(movements(db,b.id));db.add(PhysicalCount(inspection_id=ins.id,batch_id=b.id,physical=c.physical,declared=s.quantity,ledger=balance))
        if c.physical!=balance or c.physical!=s.quantity: db.add(Issue(pharmacy_id=body.pharmacy_id,batch_id=b.id,source_movement_id=None,label='Physical count requires review',explanation=f'Inspection {ins.id}: physical {c.physical}, declared {s.quantity}, ledger {balance}. Requires review, not a proven violation.',at=ins.at))
    audit(db,user,'inspection_recorded',f'Inspection {ins.id}; pharmacy {body.pharmacy_id}; historical balances captured; no stock overwritten.');db.commit();return {'inspection_id':ins.id,'at':ins.at}
@app.post('/api/officer/adjustments',tags=['Officer'])
def officer_adjust(body:MovementInput,user=Depends(officer),db=Depends(db_session)):
    if body.kind!='adjustment': raise HTTPException(422,'Officer correction must be a signed adjustment.')
    b=db.get(Batch,body.batch_id)
    if not b: raise HTTPException(404,'Batch not found.')
    result=add_movement(db,user,body,authorized_pid=b.pharmacy_id);db.commit();return result
@app.get('/api/officer/audit',tags=['Officer'])
def audits(page:int=Query(1,ge=1),page_size:int=Query(30,ge=1,le=100),user=Depends(officer),db=Depends(db_session)):
    return {'total':db.scalar(select(func.count(Audit.id))),'items':[rowdict(a,['id','at','actor','action','detail']) for a in db.scalars(select(Audit).order_by(Audit.id.desc()).offset((page-1)*page_size).limit(page_size))]}
@app.get('/api/officer/reports/{fmt}',tags=['Officer'])
def reports(fmt:Literal['csv','pdf'],user=Depends(officer),db=Depends(db_session)):
    records=[]
    for ins,c in db.execute(select(Inspection,PhysicalCount).join(PhysicalCount).order_by(Inspection.id)):
        records.append([ins.id,ins.pharmacy_id,c.batch_id,ins.at,c.declared,c.ledger,c.physical,c.physical-c.ledger,'Requires review' if c.physical!=c.ledger or c.physical!=c.declared else 'Reconciled'])
    fields=['Inspection','Pharmacy','Batch','Time UTC','Declared','Ledger','Physical','Difference','Status']
    if fmt=='csv':
        out=StringIO();writer=csv.writer(out);writer.writerow(fields);writer.writerows(records)
        return Response(out.getvalue(),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="officer-inspections.csv"'})
    out=BytesIO();pdf=canvas.Canvas(out,pagesize=A4);w,h=A4
    def heading():
        pdf.setFont('Helvetica-Bold',16);pdf.drawString(38,h-45,'Medicine stock inspection report')
        pdf.setFont('Helvetica',8);pdf.drawString(38,h-65,DISCLAIMER);pdf.drawString(38,h-80,'Restricted officer demo export | Generated '+utcnow());pdf.drawString(38,h-94,'Applicant: Dipanshu Kumar Pandey | https://dipanshudev.com')
    heading();y=h-125
    for r in records:
        if y<85: pdf.showPage();heading();y=h-125
        pdf.setFont('Helvetica-Bold',10);pdf.drawString(38,y,f'Inspection {r[0]} / Pharmacy {r[1]} / Batch {r[2]} / {r[8]}');y-=17
        pdf.setFont('Helvetica',9);pdf.drawString(38,y,f'Declared {r[4]} | Ledger {r[5]} | Physical {r[6]} | Difference {r[7]:+d}');y-=16
        pdf.drawString(38,y,f'Recorded {r[3]}');y-=27
    pdf.setFont('Helvetica',9);pdf.drawString(38,45,'Flags require review and do not establish a violation. Synthetic records only.');pdf.save()
    return Response(out.getvalue(),media_type='application/pdf',headers={'Content-Disposition':'attachment; filename="officer-inspections.pdf"'})
class ResetInput(StrictBody): confirmation:Literal['RESET SYNTHETIC DEMO']
@app.post('/api/officer/reset',tags=['Officer'])
def reset(body:ResetInput,user=Depends(officer),db=Depends(db_session)):
    if os.getenv('DEMO_MODE','true').lower()!='true': raise HTTPException(403,'Demo reset is disabled.')
    seed(db,reset=True);audit(db,user,'demo_reset','Synthetic dataset restored to fixed seed timestamps.');db.commit();return {'message':'Synthetic demo restored. Existing demo sessions retained.'}
@app.get('/docs',include_in_schema=False)
def docs(): return get_swagger_ui_html(openapi_url='/openapi.json',title='Portal REST API',swagger_js_url='/downloads/swagger-ui-bundle.js',swagger_css_url='/downloads/swagger-ui.css',swagger_favicon_url='/downloads/favicon.svg')
@app.get('/api/health',tags=['Public'])
def health(db=Depends(db_session)):
    db.execute(select(1));return {'status':'ok','database':'connected','synthetic':True}
if (ROOT/'artifacts').exists(): app.mount('/downloads',StaticFiles(directory=ROOT/'artifacts'),name='downloads')
if (ROOT/'dist').exists():
    app.mount('/assets',StaticFiles(directory=ROOT/'dist'/'assets'),name='assets')
    @app.get('/{path:path}',include_in_schema=False)
    def spa(path:str):
        if path.startswith('api/'): raise HTTPException(404,'Endpoint not found.')
        return FileResponse(ROOT/'dist'/'index.html')
