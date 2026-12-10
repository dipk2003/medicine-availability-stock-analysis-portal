"""Contract and integrity checks against an isolated seeded SQLite database."""
import os, tempfile
from pathlib import Path
os.environ['DATABASE_URL']='sqlite:///'+str(Path(tempfile.mkdtemp(prefix='medicine-portal-tests-'))/'test.db')
from fastapi.testclient import TestClient
from sqlalchemy import select,func
import pytest
from backend.main import app
from backend.models import SessionLocal, Movement, Batch, Snapshot
from backend.analysis import ledger_balance, forecast

@pytest.fixture(scope='module')
def client():
    with TestClient(app) as client: yield client
@pytest.fixture(scope='module')
def auth(client):
    return {role:{'Authorization':'Bearer '+client.post('/api/auth/login',json={'username':role+'.demo','password':password}).json()['token']} for role,password in [('pharmacy','Pharmacy@123'),('officer','Officer@123')]}

def test_seed_and_health(client):
    assert client.get('/api/health').json()['status']=='ok'
    meta=client.get('/api/meta').json()
    assert meta['stores']>=20 and meta['medicines']>=30
    with SessionLocal() as db: assert db.scalar(select(func.count(Movement.id)))>15000
def test_role_access_and_no_role_spoofing(client,auth):
    for path in ['/api/officer/overview','/api/officer/audit','/api/officer/reconciliation/2','/api/officer/reports/pdf']:
        assert client.get(path).status_code==401
        assert client.get(path,headers=auth['pharmacy']).status_code==403
    assert client.get('/api/pharmacy/inventory',headers=auth['officer']).status_code==403
    assert client.get('/api/officer/overview',headers={'Authorization':'Bearer officer','X-Role':'officer'}).status_code==401
    assert client.post('/api/auth/login',json={'username':'pharmacy.demo','password':'Pharmacy@123','role':'officer'}).status_code==422
    assert client.post('/api/auth/login',json={'username':'officer.demo','password':'wrong'}).status_code==401
def test_pharmacy_ownership(client,auth):
    with SessionLocal() as db: bid=db.scalar(select(Batch.id).where(Batch.pharmacy_id==2))
    assert client.get(f'/api/pharmacy/ledger/{bid}',headers=auth['pharmacy']).status_code==404
    assert client.post('/api/pharmacy/movements',headers=auth['pharmacy'],json={'batch_id':bid,'kind':'receipt','quantity':5,'note':'Cross store test'}).status_code==404
def test_public_strength_form_hindi_and_privacy(client):
    r=client.get('/api/public/availability',params={'q':'Paracetamol','strength':'500 mg','form':'Tablet','page_size':50}).json()
    assert r['total']==24
    for store in r['items']:
        assert store['stock_verified'] is False
        assert all(m['strength']=='500 mg' and m['form']=='Tablet' for m in store['matches'])
    forbidden={'quantity','batch_id','ledger','declared','physical','inspections','issues','source_movement_id','expiry','code'}
    def walk(value):
        if isinstance(value,dict):
            assert not forbidden.intersection(value)
            for v in value.values(): walk(v)
        elif isinstance(value,list):
            for v in value: walk(v)
    walk(r);walk(client.get('/api/public/pharmacies/2').json())
    assert client.get('/api/public/availability',params={'q':'पैरासिटामोल','strength':'500 mg','form':'Tablet'}).json()['total']==24
    assert client.get('/api/public/availability',params={'q':'Paracetamol','strength':'500 mg','form':'Capsule'}).json()['total']==0
def test_pagination_validation_and_empty(client):
    assert client.get('/api/public/availability?page_size=51').status_code==422
    assert client.get('/api/public/availability?page=0').status_code==422
    assert client.get('/api/public/availability?q=unlistedmedicine').json()['items']==[]
    assert client.get('/api/public/availability?page=2&page_size=6').json()['items'][0]['id']==7
    assert client.get('/api/public/pharmacies/9999').status_code==404
def test_stale_and_expiry_never_report_available(client):
    r=client.get('/api/public/availability?q=Paracetamol&page_size=50').json()
    stale=next(p for p in r['items'] if p['id']==4)
    assert stale['freshness']=='stale'
    assert all(m['availability']!='Reported available' for m in stale['matches'])
    first=next(p for p in r['items'] if p['id']==1)
    assert next(m for m in first['matches'] if m['strength']=='120 mg/5 mL')['availability']=='Expired stock excluded'
    assert next(m for m in first['matches'] if m['strength']=='650 mg')['availability']=='Out of stock'
def test_all_seed_ledger_arithmetic_and_forecast(client,auth):
    with SessionLocal() as db:
        for batch in db.scalars(select(Batch)):
            rows=list(db.scalars(select(Movement).where(Movement.batch_id==batch.id)))
            snap=db.scalar(select(Snapshot).where(Snapshot.batch_id==batch.id).order_by(Snapshot.id.desc()))
            assert ledger_balance(rows)==snap.quantity>=0
    sources=client.get('/api/officer/batches/1/sources',headers=auth['officer']).json()
    assert sources['forecast']['available'] and sources['forecast']['lower']<=sources['forecast']['next_7_days']<=sources['forecast']['upper']
    assert forecast([])['available'] is False
def test_csv_preview_validation_and_atomic_commit(client,auth):
    headers=auth['pharmacy'];before=client.get('/api/pharmacy/ledger/1',headers=headers).json()
    for content in ['bad,header\n1,2','batch_id,kind,quantity,note\n1,sale,-2,Invalid negative','batch_id,kind,quantity,note\n1,sale,999999,Too many units','batch_id,kind,quantity,note\n99999,receipt,2,Wrong owner','batch_id,kind,quantity,note\n']:
        assert client.post('/api/pharmacy/import/preview',headers=headers,json={'content':content}).json()['valid'] is False
        assert client.post('/api/pharmacy/import/commit',headers=headers,json={'content':content}).status_code==422
    assert client.get('/api/pharmacy/ledger/1',headers=headers).json()==before
    content='batch_id,kind,quantity,note\n1,receipt,12,Test supplier receipt\n1,sale,3,Test aggregate sale'
    assert client.post('/api/pharmacy/import/preview',headers=headers,json={'content':content}).json()['valid']
    assert client.get('/api/pharmacy/ledger/1',headers=headers).json()==before
    assert client.post('/api/pharmacy/import/commit',headers=headers,json={'content':content}).json()['imported']==2
    after=client.get('/api/pharmacy/ledger/1',headers=headers).json()
    assert after['balance']==before['balance']+9 and len(after['items'])==len(before['items'])+2
def test_inspection_cases_and_adjustment_preserves_history(client,auth):
    h=auth['officer']
    ordinary=client.get('/api/officer/reconciliation/1',headers=h).json()
    discrep=client.get('/api/officer/reconciliation/2',headers=h).json()
    assert ordinary['inspections'][0]['counts'][0]['status']=='Reconciled'
    assert discrep['inspections'][0]['counts'][0]['difference']==-13
    item=discrep['inventory'][0];before=item['ledger']
    payload={'pharmacy_id':2,'notes':'Physical recount in synthetic test','counts':[{'batch_id':item['id'],'physical':before-7}]}
    assert client.post('/api/officer/inspections',headers=h,json=payload).status_code==200
    record=client.get('/api/officer/reconciliation/2',headers=h).json()['inspections'][0]
    assert record['counts'][0]['ledger']==before and record['counts'][0]['difference']==-7
    assert client.post('/api/officer/adjustments',headers=h,json={'batch_id':item['id'],'kind':'adjustment','quantity':-7,'note':'Correction after synthetic recount'}).status_code==200
    after=client.get('/api/officer/reconciliation/2',headers=h).json()
    assert after['inventory'][0]['ledger']==before-7
    assert after['inspections'][0]==record
    payload['counts']*=2
    assert client.post('/api/officer/inspections',headers=h,json=payload).status_code==422
def test_licence_review_audit_exports_and_docs(client,auth):
    h=auth['officer']
    assert client.post('/api/officer/pharmacies/5/review',headers=h,json={'status':'verified','note':'Synthetic documents reviewed'}).status_code==200
    actions={r['action'] for r in client.get('/api/officer/audit',headers=h).json()['items']}
    assert {'licence_review','inspection_recorded','stock_movement','csv_import'}<=actions
    assert client.get('/api/officer/reports/pdf',headers=h).content.startswith(b'%PDF')
    assert 'Physical' in client.get('/api/officer/reports/csv',headers=h).text
    assert client.get('/openapi.json').status_code==200
    assert '/downloads/swagger-ui-bundle.js' in client.get('/docs').text
def test_reset_is_officer_only_and_reproducible(client,auth):
    payload={'confirmation':'RESET SYNTHETIC DEMO'}
    assert client.post('/api/officer/reset',headers=auth['pharmacy'],json=payload).status_code==403
    assert client.post('/api/officer/reset',headers=auth['officer'],json={'confirmation':'yes'}).status_code==422
    assert client.post('/api/officer/reset',headers=auth['officer'],json=payload).status_code==200
    overview=client.get('/api/officer/overview',headers=auth['officer']).json()
    assert overview['stats']['stale']==6 and overview['stats']['pending']==4
    assert client.get('/api/officer/reconciliation/2',headers=auth['officer']).json()['inspections'][0]['counts'][0]['difference']==-13
