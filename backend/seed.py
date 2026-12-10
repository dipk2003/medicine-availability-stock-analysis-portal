from datetime import datetime, timedelta
import hashlib, os
from sqlalchemy import select, delete
from .models import *

REFERENCE = datetime.fromisoformat(os.getenv('DEMO_REFERENCE_TIME','2026-12-10T06:30:00+00:00'))
def password_hash(value): return hashlib.pbkdf2_hmac('sha256',value.encode(),b'medicine-concept-demo-v1',180000).hex()
CATALOGUE = [
('Paracetamol','पैरासिटामोल','500 mg','Tablet'),('Paracetamol','पैरासिटामोल','650 mg','Tablet'),('Paracetamol','पैरासिटामोल','120 mg/5 mL','Suspension'),
('Amoxicillin','एमोक्सिसिलिन','500 mg','Capsule'),('Amoxicillin','एमोक्सिसिलिन','250 mg/5 mL','Suspension'),('Cetirizine','सेटिरिज़िन','10 mg','Tablet'),
('Metformin','मेटफॉर्मिन','500 mg','Tablet'),('Metformin','मेटफॉर्मिन','850 mg','Tablet'),('Amlodipine','एम्लोडिपिन','5 mg','Tablet'),('Losartan','लोसार्टन','50 mg','Tablet'),
('ORS','ओआरएस','20.5 g','Sachet'),('Zinc sulfate','जिंक सल्फेट','20 mg','Tablet'),('Iron folic acid','आयरन फोलिक एसिड','100 mg/500 mcg','Tablet'),
('Calcium carbonate','कैल्शियम कार्बोनेट','500 mg','Tablet'),('Vitamin D3','विटामिन डी3','60000 IU','Capsule'),('Salbutamol','साल्बुटामोल','100 mcg','Inhaler'),
('Budesonide','बुडेसोनाइड','200 mcg','Inhaler'),('Pantoprazole','पैंटोप्राजोल','40 mg','Tablet'),('Omeprazole','ओमेप्राजोल','20 mg','Capsule'),
('Ibuprofen','आइबुप्रोफेन','200 mg','Tablet'),('Diclofenac','डाइक्लोफेनाक','1%','Gel'),('Povidone iodine','पोविडोन आयोडीन','5%','Solution'),
('Clotrimazole','क्लोट्रिमाज़ोल','1%','Cream'),('Azithromycin','एज़िथ्रोमाइसिन','500 mg','Tablet'),('Doxycycline','डॉक्सीसाइक्लिन','100 mg','Capsule'),
('Levothyroxine','लेवोथायरॉक्सिन','50 mcg','Tablet'),('Atorvastatin','एटोरवास्टेटिन','10 mg','Tablet'),('Aspirin','एस्पिरिन','75 mg','Tablet'),
('Furosemide','फ्यूरोसेमाइड','40 mg','Tablet'),('Lactulose','लैक्टुलोज','10 g/15 mL','Solution'),('Sodium chloride','सोडियम क्लोराइड','0.65%','Nasal drops'),('Folic acid','फोलिक एसिड','5 mg','Tablet')]
LOCALITIES=['Gomti Nagar','Hazratganj','Aliganj','Indira Nagar','Chowk','Aminabad']
NAMES=['Aarogya','Savera','Prerna','Nirmal','Uday','Asha','Sanjeev','Sukoon','Jeevan','Prakash','Nayi Disha','Sarthak','Sehat','Sahyog','Kiran','Navjeevan','Vikas','Saral','Umang','Suman','Nayab','Ankur','Chetna','Saathi']

def seed(db, reset=False):
    if db.scalar(select(Pharmacy.id).limit(1)) and not reset: return
    if reset:
        for model in [PhysicalCount,Inspection,Issue,Audit,Snapshot,Movement,Batch,Medicine,Pharmacy]: db.execute(delete(model))
        db.flush()
    if not db.scalar(select(User.id).limit(1)):
        db.add_all([User(id=1,username='pharmacy.demo',password_hash=password_hash('Pharmacy@123'),role='pharmacy',pharmacy_id=1),User(id=2,username='officer.demo',password_hash=password_hash('Officer@123'),role='officer',pharmacy_id=None)])
    for i,(name,hindi,strength,form) in enumerate(CATALOGUE,1): db.add(Medicine(id=i,name=name,hindi=hindi,strength=strength,form=form))
    for i,name in enumerate(NAMES,1):
        db.add(Pharmacy(id=i,name=f'{name} Demo Pharmacy',locality=LOCALITIES[(i-1)%6],address=f'Synthetic lane {i}, fictional store, Lucknow',licence=f'SYN-UP-DEMO-{i:04}',licence_status='pending' if i%5==0 else 'verified',updated_at=(REFERENCE-timedelta(hours=80 if i%4==0 else 2+i)).isoformat(),latitude=str(26.81+(i%6)*.018),longitude=str(80.90+(i//6)*.026)))
    db.flush()
    bid=0
    for p in range(1,25):
        for m in range(1,33):
            if (p+m)%3==0 and m>3: continue
            bid+=1
            b=Batch(id=bid,pharmacy_id=p,medicine_id=m,code=f'SYN-{p:02}-{m:02}',expiry='2026-11-30' if m==3 and p%3==1 else '2027-09-30')
            db.add(b);db.flush()
            total=180+(p+m)%40
            db.add(Movement(batch_id=bid,kind='opening',quantity=total,at=(REFERENCE-timedelta(days=35)).isoformat(),note='Synthetic opening balance',actor='seed'))
            for day in range(28,0,-1):
                if day%7==0:
                    q=28+(m%5);total+=q
                    db.add(Movement(batch_id=bid,kind='receipt',quantity=q,at=(REFERENCE-timedelta(days=day,hours=1)).isoformat(),note='Synthetic supplier receipt',actor='seed'))
                q=3+(p+m+day)%5;total-=q
                db.add(Movement(batch_id=bid,kind='sale',quantity=q,at=(REFERENCE-timedelta(days=day)).isoformat(),note='Synthetic aggregate sale; no patient data',actor='seed'))
            for kind,q,days in [('customer_return',2,4),('supplier_return',3,3),('adjustment',-1,2)]:
                total+=q if kind!='supplier_return' else -q
                db.add(Movement(batch_id=bid,kind=kind,quantity=q,at=(REFERENCE-timedelta(days=days,minutes=30)).isoformat(),note='Synthetic signed correction' if kind=='adjustment' else 'Synthetic return',actor='seed'))
            if p==1 and m==2:
                db.add(Movement(batch_id=bid,kind='supplier_return',quantity=total,at=(REFERENCE-timedelta(hours=3)).isoformat(),note='Synthetic out-of-stock example',actor='seed'));total=0
            if p==2 and m==1:
                mov=Movement(batch_id=bid,kind='adjustment',quantity=90,at=(REFERENCE-timedelta(hours=4)).isoformat(),note='Unusually large synthetic adjustment requiring document review',actor='seed');db.add(mov);db.flush();total+=90
                db.add(Issue(pharmacy_id=p,batch_id=bid,source_movement_id=mov.id,label='Unusual positive adjustment',explanation='90 units is greater than the demo review threshold of 50 units. Check source documents; this is not a proven violation.',at=mov.at))
            pharmacy=db.get(Pharmacy,p)
            db.add(Snapshot(batch_id=bid,quantity=total,at=pharmacy.updated_at))
    db.flush()
    for pid,delta,note in [(1,0,'Ordinary demo case. Physical count agrees with the declaration and ledger.'),(2,-13,'Discrepancy demo case. Recount and review source documents before any conclusion.')]:
        batch=db.scalar(select(Batch).where(Batch.pharmacy_id==pid,Batch.medicine_id==1))
        snap=db.scalar(select(Snapshot).where(Snapshot.batch_id==batch.id))
        ins=Inspection(pharmacy_id=pid,at=REFERENCE.isoformat(),officer='officer.demo',notes=note);db.add(ins);db.flush()
        db.add(PhysicalCount(inspection_id=ins.id,batch_id=batch.id,physical=snap.quantity+delta,declared=snap.quantity,ledger=snap.quantity))
    db.add(Audit(at=REFERENCE.isoformat(),actor='system',action='demo_seed',detail='24 fictional stores, 32 controlled catalogue entries and 4 weeks of synthetic movements. Reference clock fixed for reproducibility.'))
    db.commit()
