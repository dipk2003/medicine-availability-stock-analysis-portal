"""Run the same important HTTP boundaries against either serving backend."""
import argparse,json
from pathlib import Path
import httpx
parser=argparse.ArgumentParser();parser.add_argument('--url',default='http://127.0.0.1:8787');parser.add_argument('--output',default='artifacts/api-verification-hosted.json');args=parser.parse_args()
checks=[]
with httpx.Client(base_url=args.url,timeout=40) as c:
    def login(role,password):
        r=c.post('/api/auth/login',json={'username':role+'.demo','password':password});r.raise_for_status();return {'Authorization':'Bearer '+r.json()['token']}
    off=login('officer','Officer@123');ph=login('pharmacy','Pharmacy@123')
    reset={'confirmation':'RESET SYNTHETIC DEMO'};assert c.post('/api/officer/reset',headers=off,json=reset).status_code==200
    for path in ['/api/officer/overview','/api/officer/reconciliation/2','/api/officer/audit','/api/officer/reports/pdf']:
        assert c.get(path).status_code==401
        assert c.get(path,headers=ph).status_code==403
    assert c.get('/api/pharmacy/inventory',headers=off).status_code==403
    assert c.get('/api/officer/overview',headers={'Authorization':'Bearer officer','X-Role':'officer'}).status_code==401
    assert c.post('/api/auth/login',json={'username':'pharmacy.demo','password':'Pharmacy@123','role':'officer'}).status_code==422
    assert c.get('/api/pharmacy/ledger/23',headers=ph).status_code==404
    checks.append('Unauthenticated, cross-role, spoofed-role and cross-pharmacy access rejected')
    result=c.get('/api/public/availability',params={'q':'पैरासिटामोल','strength':'500 mg','form':'Tablet','page_size':50}).json()
    assert result['total']==24
    assert all(m['strength']=='500 mg' and m['form']=='Tablet' for s in result['items'] for m in s['matches'])
    forbidden={'quantity','ledger','declared','physical','inspections','batch_id','source_movement_id','issues','expiry'}
    def walk(v):
        if isinstance(v,dict):
            assert not set(v).intersection(forbidden)
            for x in v.values():walk(x)
        elif isinstance(v,list):
            for x in v:walk(x)
    walk(result);walk(c.get('/api/public/pharmacies/2').json())
    assert c.get('/api/public/availability?page_size=51').status_code==422
    all_par=c.get('/api/public/availability?q=Paracetamol&page_size=50').json()['items']
    assert all(m['availability']!='Reported available' for s in all_par if s['id']==4 for m in s['matches'])
    first=next(s for s in all_par if s['id']==1)
    assert {'Expired stock excluded','Out of stock'}<={m['availability'] for m in first['matches']}
    checks.append('Public field allowlist, Hindi strength/form matching, pagination, stale and expired records verified')
    before=c.get('/api/pharmacy/ledger/1',headers=ph).json()
    bad='batch_id,kind,quantity,note\n1,receipt,5,Valid first movement\n1,sale,-3,Invalid signed sale'
    assert c.post('/api/pharmacy/import/preview',headers=ph,json={'content':bad}).json()['valid'] is False
    assert c.post('/api/pharmacy/import/commit',headers=ph,json={'content':bad}).status_code==422
    assert c.get('/api/pharmacy/ledger/1',headers=ph).json()==before
    good='batch_id,kind,quantity,note\n1,receipt,12,Synthetic receipt\n1,sale,3,Aggregate sale'
    assert c.post('/api/pharmacy/import/preview',headers=ph,json={'content':good}).json()['valid']
    assert c.get('/api/pharmacy/ledger/1',headers=ph).json()==before
    assert c.post('/api/pharmacy/import/commit',headers=ph,json={'content':good}).json()['imported']==2
    assert c.get('/api/pharmacy/ledger/1',headers=ph).json()['balance']==before['balance']+9
    checks.append('CSV preview is read-only, invalid import is atomic, valid import ledger arithmetic verified')
    r=c.get('/api/officer/reconciliation/2',headers=off).json();assert r['inspections'][0]['counts'][0]['difference']==-13
    original=r['inspections'][0];qty=r['inventory'][0]['ledger']
    assert c.post('/api/officer/inspections',headers=off,json={'pharmacy_id':2,'notes':'Synthetic HTTP contract count','counts':[{'batch_id':23,'physical':qty-5}]}).status_code==200
    assert c.post('/api/officer/adjustments',headers=off,json={'batch_id':23,'kind':'adjustment','quantity':-5,'note':'Correction after synthetic count'}).status_code==200
    after=c.get('/api/officer/reconciliation/2',headers=off).json();assert after['inventory'][0]['ledger']==qty-5
    assert next(i for i in after['inspections'] if i['id']==original['id'])==original
    assert after['inspections'][0]['counts'][0]['ledger']==qty
    source=c.get('/api/officer/batches/23/sources',headers=off).json();assert source['forecast']['available']
    checks.append('Inspection captures historical balances; subsequent correction preserves history and source trend')
    assert c.get('/api/officer/reports/pdf',headers=off).content.startswith(b'%PDF')
    assert 'Physical' in c.get('/api/officer/reports/csv',headers=off).text
    assert c.get('/api/officer/audit',headers=off).json()['total']>=4
    assert c.post('/api/auth/logout',headers=ph).status_code==200
    assert c.get('/api/pharmacy/inventory',headers=ph).status_code==401
    assert c.post('/api/officer/reset',headers=off,json=reset).status_code==200
    checks.append('PDF/CSV exports, audit records, session revocation and final reset verified')
Path(args.output).write_text(json.dumps({'base':args.url,'passed':checks},indent=2),encoding='utf-8')
print(json.dumps({'passed':checks},indent=2))
