"""Build the hosted compatibility adapter from the same reproducible Python seed."""
import os,tempfile,json
from pathlib import Path
os.environ['DATABASE_URL']='sqlite:///'+str(Path(tempfile.mkdtemp(prefix='portal-export-'))/'seed.db')
from backend.models import *
from backend.seed import seed,REFERENCE
from sqlalchemy import select
def obj(r): return {c.name:getattr(r,c.name) for c in r.__table__.columns}
Base.metadata.create_all(engine)
with SessionLocal() as db:
    seed(db)
    stores=[]
    for p in db.scalars(select(Pharmacy)):
        batches=[]
        for b in db.scalars(select(Batch).where(Batch.pharmacy_id==p.id)):
            batches.append({**obj(b),'movements':[obj(r) for r in db.scalars(select(Movement).where(Movement.batch_id==b.id).order_by(Movement.at,Movement.id))],'snapshots':[obj(r) for r in db.scalars(select(Snapshot).where(Snapshot.batch_id==b.id))]})
        inspections=[]
        for i in db.scalars(select(Inspection).where(Inspection.pharmacy_id==p.id)):
            inspections.append({**obj(i),'counts':[obj(c) for c in db.scalars(select(PhysicalCount).where(PhysicalCount.inspection_id==i.id))]})
        stores.append({'pharmacy':obj(p),'batches':batches,'inspections':inspections,'issues':[obj(i) for i in db.scalars(select(Issue).where(Issue.pharmacy_id==p.id))],'audit':[]})
    payload={'reference_time':REFERENCE.isoformat(),'catalogue':[obj(m) for m in db.scalars(select(Medicine))],'stores':stores,'seed_audit':[obj(a) for a in db.scalars(select(Audit))],'openapi':None}
    Path('hosted/seed.json').write_text(json.dumps(payload,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    print(f'Exported {len(stores)} stores; largest stored record {max(len(json.dumps(s)) for s in stores):,} bytes')
