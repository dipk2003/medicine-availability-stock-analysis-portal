/** Sites compatibility backend. The reference implementation is Python/FastAPI.
 * D1 stores each fictional pharmacy aggregate under an atomic version check.
 * No model requests, external data requests, or real integrations are made.
 */
import seed from './seed.json';
import schema from './openapi.json';
import ASSET_MAP from './generated-assets.json';
import {PDFDocument,StandardFonts,rgb} from 'pdf-lib';
const REFERENCE=Date.parse(seed.reference_time),FRESHNESS=48;
const DISCLAIMER='Independent concept prototype. Synthetic demo data. Not an official government service.';
const SIGNS={opening:1,receipt:1,customer_return:1,sale:-1,supplier_return:-1,adjustment:1};
const MEDS=new Map(seed.catalogue.map(m=>[m.id,m]));
const stamp=()=>new Date().toISOString(),uid=()=>crypto.randomUUID();
const fail=(status,detail)=>{throw Object.assign(Error(detail),{status})};
const json=(x,status=200)=>new Response(JSON.stringify(x),{status,headers:{'Content-Type':'application/json','Cache-Control':'no-store'}});
const stale=at=>REFERENCE-Date.parse(at)>FRESHNESS*3600000;
const balance=b=>b.movements.reduce((sum,r)=>sum+SIGNS[r.kind]*r.quantity,0);
const latest=b=>b.snapshots.at(-1);
const publicPharmacy=p=>({id:p.id,name:p.name,locality:p.locality,address:p.address,licence:p.licence,licence_status:p.licence_status,updated_at:p.updated_at,latitude:p.latitude,longitude:p.longitude,synthetic_location:true,synthetic_licence:true,stock_verified:false,freshness:stale(p.updated_at)?'stale':'recent',phone:null,call_message:'Call store to confirm availability'});
function inventory(s){return s.batches.map(b=>{const m=MEDS.get(b.medicine_id),snap=latest(b);return {id:b.id,code:b.code,expiry:b.expiry,medicine_id:b.medicine_id,name:m.name,strength:m.strength,form:m.form,ledger:balance(b),declared:snap.quantity,updated_at:snap.at,stale:stale(snap.at),expired:b.expiry<seed.reference_time.slice(0,10)}})}
function audit(s,user,action,detail){s.audit.push({id:uid(),at:stamp(),actor:user.username,action,detail})}
async function initialize(db){
 const count=await db.prepare('SELECT count(*) AS n FROM demo_stores').first();
 if(count.n<seed.stores.length)await db.batch(seed.stores.map(s=>db.prepare('INSERT OR IGNORE INTO demo_stores (id,version,data) VALUES (?,1,?)').bind(s.pharmacy.id,JSON.stringify(s))));
}
async function load(db,id){const row=await db.prepare('SELECT * FROM demo_stores WHERE id=?').bind(id).first();if(!row)fail(404,'Pharmacy not found.');return {state:JSON.parse(row.data),version:row.version}}
async function all(db){return (await db.prepare('SELECT data FROM demo_stores ORDER BY id').all()).results.map(r=>JSON.parse(r.data))}
async function save(db,s,version){const r=await db.prepare('UPDATE demo_stores SET data=?,version=version+1 WHERE id=? AND version=?').bind(JSON.stringify(s),s.pharmacy.id,version).run();if(r.meta.changes!==1)fail(409,'This store changed while you were editing. Refresh and retry.');}
async function hash(value){return [...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value)))].map(v=>v.toString(16).padStart(2,'0')).join('')}
function equal(a,b){if(a.length!==b.length)return false;let n=0;for(let i=0;i<a.length;i++)n|=a.charCodeAt(i)^b.charCodeAt(i);return n===0}
const ACCOUNTS={'pharmacy.demo':{role:'pharmacy',pharmacy_id:1,password:'Pharmacy@123'},'officer.demo':{role:'officer',pharmacy_id:null,password:'Officer@123'}};
async function auth(request,db,role){const token=(request.headers.get('Authorization')||'').replace(/^Bearer /,'');if(!token)fail(401,'Sign in with a demo account.');const user=await db.prepare('SELECT * FROM demo_sessions WHERE token_hash=?').bind(await hash(token)).first();if(!user||Date.parse(user.expires)<Date.now())fail(401,'Sign in with a demo account.');if(role&&user.role!==role)fail(403,role==='officer'?'Officer access required.':'Pharmacy access required.');return user}
async function body(request,allowed){let d;try{const text=await request.text();if(text.length>140000)fail(413,'Request too large.');d=JSON.parse(text)}catch(e){if(e.status)throw e;fail(422,'Invalid JSON body.')}if(!d||typeof d!=='object'||Array.isArray(d)||Object.keys(d).some(k=>!allowed.includes(k)))fail(422,'Unexpected request fields.');return d}
function text(v,min,max,name){if(typeof v!=='string'||v.length<min||v.length>max)fail(422,`Invalid ${name}.`);return v}
function integer(v,min,max,name){if(typeof v!=='number'||!Number.isInteger(v)||v<min||v>max)fail(422,`Invalid ${name}.`);return v}
function pageParam(url,key,fallback,max){const raw=url.searchParams.get(key);if(raw===null)return fallback;const v=Number(raw);if(!Number.isInteger(v)||v<1||v>max)fail(422,`Invalid ${key}.`);return v}
function movement(s,user,d){
 const b=s.batches.find(b=>b.id===d.batch_id);if(!b)fail(404,'Batch not found in authorized pharmacy.');
 if(!['receipt','sale','customer_return','supplier_return','adjustment'].includes(d.kind))fail(422,'Invalid movement type.');
 integer(d.quantity,-100000,100000,'quantity');text(d.note,5,500,'note');if(!d.quantity||(d.kind!=='adjustment'&&d.quantity<0))fail(422,'Only adjustments may be signed; zero is not allowed.');
 const next=balance(b)+SIGNS[d.kind]*d.quantity;if(next<0)fail(422,'Movement would make the ledger negative.');
 const at=stamp(),id=uid();b.movements.push({id,batch_id:b.id,kind:d.kind,quantity:d.quantity,at,note:d.note,actor:user.username});b.snapshots.push({id:uid(),batch_id:b.id,quantity:next,at});s.pharmacy.updated_at=at;
 if(d.kind==='adjustment'&&Math.abs(d.quantity)>50)s.issues.push({id:uid(),pharmacy_id:s.pharmacy.id,batch_id:b.id,source_movement_id:id,label:'Unusual adjustment requires review',explanation:`Signed adjustment of ${d.quantity} units exceeds the illustrative 50-unit review threshold. Check source documents; not a proven violation.`,at});
 audit(s,user,'stock_movement',`Batch ${b.id}; source transaction ${id}; ${d.kind} ${d.quantity}; balance ${next}; note: ${d.note}`);return {movement_id:id,balance:next,at};
}
function parseCSV(input){
 const rows=[];let row=[],cell='',quote=false;
 for(let i=0;i<input.length;i++){const c=input[i];if(c==='"'){if(quote&&input[i+1]==='"'){cell+='"';i++}else quote=!quote;}else if(c===','&&!quote){row.push(cell);cell=''}else if((c==='\n'||c==='\r')&&!quote){if(c==='\r'&&input[i+1]==='\n')i++;row.push(cell);if(row.some(x=>x!==''))rows.push(row);row=[];cell=''}else cell+=c;}
 if(quote)fail(422,'Unclosed quote in CSV.');if(cell||row.length){row.push(cell);rows.push(row)}return rows;
}
function validateCSV(content,s,user){
 text(content,0,128000,'CSV content');let records;try{records=parseCSV(content)}catch(e){return {valid:false,errors:[e.message],rows:[]}}
 if(records.shift()?.join(',')!=='batch_id,kind,quantity,note')return {valid:false,errors:['Header must be exactly: batch_id,kind,quantity,note'],rows:[]};
 const clone=structuredClone(s),rows=[],errors=[];
 if(records.length>200)return {valid:false,errors:['Maximum 200 rows per import.'],rows:[]};
 for(let i=0;i<records.length;i++){const r=records[i];try{if(r.length!==4)fail(422,'Wrong field count');const d={batch_id:Number(r[0]),kind:r[1],quantity:Number(r[2]),note:r[3]};movement(clone,user,d);rows.push(d)}catch(e){errors.push(`Row ${i+2}: invalid movement, quantity, note, ownership or resulting balance.`)}}
 if(!rows.length&&!errors.length)errors.push('CSV contains no movements.');return {valid:!errors.length,errors,rows};
}
function forecast(b){const groups=new Map();for(const r of b.movements)if(r.kind==='sale')groups.set(r.at.slice(0,10),(groups.get(r.at.slice(0,10))||0)+r.quantity);const days=[...groups].sort(([a],[b])=>a.localeCompare(b));if(days.length<14)return {available:false,message:'Insufficient data: at least 14 distinct days with sales are required.'};const vals=days.slice(-14).map(r=>r[1]),mean=vals.reduce((a,b)=>a+b,0)/vals.length,sd=Math.sqrt(vals.reduce((s,v)=>s+(v-mean)**2,0)/(vals.length-1));return {available:true,daily_mean:Math.round(mean*10)/10,next_7_days:Math.round(mean*7),lower:Math.max(0,Math.round((mean-sd)*7)),upper:Math.round((mean+sd)*7),days:days.length,message:'Deterministic trailing 14-day mean. Range is a descriptive variability band, not a calibrated prediction interval. Synthetic history; no medical advice.'}}
function recon(s){return {pharmacy:publicPharmacy(s.pharmacy),inventory:inventory(s),inspections:[...s.inspections].reverse().slice(0,50).map(i=>({...i,counts:i.counts.map(c=>({...c,difference:c.physical-c.ledger,declared_difference:c.physical-c.declared,status:c.physical!==c.ledger||c.physical!==c.declared?'Requires review':'Reconciled'}))})),formula:'Opening + receipts + customer returns − sales − supplier returns + signed adjustments'}}
async function reports(stores,fmt){
 const rows=stores.flatMap(s=>s.inspections.flatMap(i=>i.counts.map(c=>[i.id,i.pharmacy_id,c.batch_id,i.at,c.declared,c.ledger,c.physical,c.physical-c.ledger,c.physical!==c.ledger||c.physical!==c.declared?'Requires review':'Reconciled'])));
 if(fmt==='csv'){const csv=[['Inspection','Pharmacy','Batch','Time UTC','Declared','Ledger','Physical','Difference','Status'],...rows].map(r=>r.map(v=>'"'+String(v).replaceAll('"','""')+'"').join(',')).join('\r\n');return new Response(csv,{headers:{'Content-Type':'text/csv','Content-Disposition':'attachment; filename="officer-inspections.csv"'}})}
 if(fmt!=='pdf')fail(422,'Report format must be csv or pdf.');
 const doc=await PDFDocument.create(),font=await doc.embedFont(StandardFonts.Helvetica),bold=await doc.embedFont(StandardFonts.HelveticaBold);let page,y;
 const line=(value,size=10,weight=false)=>{page.drawText(String(value).slice(0,115),{x:38,y,size,font:weight?bold:font,color:rgb(.08,.22,.2)});y-=size+8};
 const heading=()=>{page=doc.addPage([595,842]);y=800;line('Medicine stock inspection report',17,true);line(DISCLAIMER,8);line('Restricted officer demo export | Generated '+stamp(),8);line('Applicant: Dipanshu Kumar Pandey | https://dipanshudev.com',9);y-=15};heading();
 for(const r of rows){if(y<100)heading();line(`Inspection ${String(r[0]).slice(0,8)} / Pharmacy ${r[1]} / Batch ${r[2]} / ${r[8]}`,10,true);line(`Declared ${r[4]} | Ledger ${r[5]} | Physical ${r[6]} | Difference ${r[7]}`);line('Recorded '+r[3],8);y-=16}
 line('Flags require review and do not establish a violation. Synthetic records only.',8);
 return new Response(await doc.save(),{headers:{'Content-Type':'application/pdf','Content-Disposition':'attachment; filename="officer-inspections.pdf"'}});
}
async function route(request,env){
 const url=new URL(request.url),p=url.pathname,method=request.method,db=env.DB;
 if(p==='/favicon.ico')return new Response(null,{status:204});
 if(p==='/openapi.json')return json(schema);
 if(p==='/docs')return new Response(`<!doctype html><html><head><title>Portal REST API</title><link rel="stylesheet" href="/downloads/swagger-ui.css"></head><body><div id="swagger-ui"></div><script src="/downloads/swagger-ui-bundle.js"></script><script>SwaggerUIBundle({url:'/openapi.json',dom_id:'#swagger-ui',presets:[SwaggerUIBundle.presets.apis,SwaggerUIBundle.SwaggerUIStandalonePreset]})</script></body></html>`,{headers:{'Content-Type':'text/html; charset=utf-8'}});
 if(!p.startsWith('/api/')){const asset=ASSET_MAP[p==='/'?'/index.html':p];if(!asset)return new Response('Not found',{status:404});return new Response(Uint8Array.from(atob(asset.data),c=>c.charCodeAt(0)),{headers:{'Content-Type':asset.type,'Cache-Control':p.startsWith('/assets/')?'public, max-age=31536000, immutable':'no-cache'}})}
 await initialize(db);
 if(p==='/api/health')return json({status:'ok',database:'connected',synthetic:true,runtime:'Sites Worker / D1 compatibility adapter'});
 if(p==='/api/meta')return json({disclaimer:DISCLAIMER,reference_time:seed.reference_time,freshness_hours:FRESHNESS,stores:24,medicines:32,adapter:'Deterministic offline catalogue matcher; not an AI model.',runtime:'Hosted compatibility backend: Worker + D1. Local reference: Python FastAPI + PostgreSQL.',clock:'Fixed seed reference clock for reproducibility. New actions use actual UTC time.'});
 if(p==='/api/catalogue')return json(seed.catalogue);
 if(p==='/api/auth/login'&&method==='POST'){
   const d=await body(request,['username','password']);text(d.username,1,80,'username');text(d.password,1,100,'password');const a=ACCOUNTS[d.username];if(!a||!equal(await hash(a.password),await hash(d.password)))fail(401,'Invalid demo username or password.');
   const token=uid()+uid();await db.batch([db.prepare('DELETE FROM demo_sessions WHERE expires<?').bind(stamp()),db.prepare('INSERT INTO demo_sessions (token_hash,username,role,pharmacy_id,expires) VALUES (?,?,?,?,?)').bind(await hash(token),d.username,a.role,a.pharmacy_id,new Date(Date.now()+4*3600000).toISOString()),db.prepare('INSERT INTO demo_audit (id,at,actor,action,detail) VALUES (?,?,?,?,?)').bind(uid(),stamp(),d.username,'demo_login','Fixed demo account authenticated; privileges resolved server-side.')]);return json({token,role:a.role,username:d.username,pharmacy_id:a.pharmacy_id});
 }
 if(p==='/api/auth/logout'&&method==='POST'){await auth(request,db);await db.prepare('DELETE FROM demo_sessions WHERE token_hash=?').bind(await hash((request.headers.get('Authorization')||'').replace(/^Bearer /,''))).run();return json({message:'Signed out'})}
 if(p==='/api/public/availability'){
   const q=(url.searchParams.get('q')||'').trim().toLowerCase(),strength=url.searchParams.get('strength')||'',form=url.searchParams.get('form')||'',locality=url.searchParams.get('locality')||'',mid=url.searchParams.get('medicine_id');if(q.length>100||strength.length>60||form.length>40||locality.length>80)fail(422,'Filter too long.');
   const page=pageParam(url,'page',1,1000000),size=pageParam(url,'page_size',12,50),meds=seed.catalogue.filter(m=>(!q||m.name.toLowerCase().includes(q)||m.hindi.includes(q))&&(!strength||m.strength===strength)&&(!form||m.form===form)&&(!mid||m.id===Number(mid))),ids=new Set(meds.map(m=>m.id)),results=[];
   for(const s of await all(db)){if(locality&&s.pharmacy.locality.toLowerCase()!==locality.toLowerCase())continue;const matches=s.batches.filter(b=>ids.has(b.medicine_id)).map(b=>{const m=MEDS.get(b.medicine_id),snap=latest(b);return {medicine:m.name,hindi:m.hindi,strength:m.strength,form:m.form,availability:b.expiry<seed.reference_time.slice(0,10)?'Expired stock excluded':stale(snap.at)?'Update required':snap.quantity>0?'Reported available':'Out of stock',updated_at:snap.at}});if(matches.length)results.push({...publicPharmacy(s.pharmacy),matches})}
   return json({items:results.slice((page-1)*size,page*size),total:results.length,page,page_size:size,reference_time:seed.reference_time,notice:'Reported stock is not physically verified. Call store to confirm availability. No exact quantities or batch data are public.'});
 }
 if(/^\/api\/public\/pharmacies\/\d+$/.test(p))return json(publicPharmacy((await load(db,Number(p.split('/').at(-1)))).state.pharmacy));
 if(p.startsWith('/api/pharmacy/')){
   const user=await auth(request,db,'pharmacy'),{state:s,version}=await load(db,user.pharmacy_id);
   if(p==='/api/pharmacy/inventory')return json({pharmacy:publicPharmacy(s.pharmacy),items:inventory(s)});
   if(p.startsWith('/api/pharmacy/ledger/')){const b=s.batches.find(b=>b.id===Number(p.split('/').at(-1)));if(!b)fail(404,'Batch not found in your pharmacy.');return json({balance:balance(b),items:b.movements})}
   if(p==='/api/pharmacy/movements'&&method==='POST'){const d=await body(request,['batch_id','kind','quantity','note']),r=movement(s,user,d);await save(db,s,version);return json(r)}
   if(p.startsWith('/api/pharmacy/import/')&&method==='POST'){const d=await body(request,['content']),result=validateCSV(d.content,s,user);if(p.endsWith('/preview'))return json(result);if(!p.endsWith('/commit'))fail(404,'Endpoint not found.');if(!result.valid)fail(422,result.errors.join('; '));for(const r of result.rows)movement(s,user,r);audit(s,user,'csv_import',`${result.rows.length} validated movements committed atomically.`);await save(db,s,version);return json({imported:result.rows.length})}
 }
 if(p.startsWith('/api/officer/')){
   const user=await auth(request,db,'officer');
   if(p==='/api/officer/overview'){const stores=await all(db),pharmacies=stores.map(s=>publicPharmacy(s.pharmacy)),issues=stores.flatMap(s=>s.issues).sort((a,b)=>b.at.localeCompare(a.at));return json({pharmacies,stats:{stores:24,recent:pharmacies.filter(p=>p.freshness==='recent').length,stale:pharmacies.filter(p=>p.freshness==='stale').length,pending:pharmacies.filter(p=>p.licence_status==='pending').length,issues:issues.length},issues:issues.slice(0,100)})}
   if(/^\/api\/officer\/reconciliation\/\d+$/.test(p))return json(recon((await load(db,Number(p.split('/').at(-1)))).state));
   if(/^\/api\/officer\/batches\/\d+\/sources$/.test(p)){const id=Number(p.split('/').at(-2)),s=(await all(db)).find(s=>s.batches.some(b=>b.id===id));if(!s)fail(404,'Batch not found.');const b=s.batches.find(b=>b.id===id);return json({balance:balance(b),totals:Object.fromEntries(Object.keys(SIGNS).map(k=>[k,b.movements.filter(r=>r.kind===k).reduce((t,r)=>t+r.quantity,0)])),items:b.movements,forecast:forecast(b)})}
   if(/^\/api\/officer\/pharmacies\/\d+\/review$/.test(p)&&method==='POST'){const d=await body(request,['status','note']);if(!['verified','pending','rejected'].includes(d.status))fail(422,'Invalid review status.');text(d.note,5,500,'review note');const {state:s,version}=await load(db,Number(p.split('/').at(-2)));s.pharmacy.licence_status=d.status;audit(s,user,'licence_review',`Pharmacy ${s.pharmacy.id}: ${d.status}. Synthetic licence only. ${d.note}`);await save(db,s,version);return json({status:d.status})}
   if(p==='/api/officer/inspections'&&method==='POST'){
     const d=await body(request,['pharmacy_id','notes','counts']);text(d.notes,5,1500,'notes');integer(d.pharmacy_id,1,24,'pharmacy id');if(!Array.isArray(d.counts)||!d.counts.length||d.counts.length>100||new Set(d.counts.map(c=>c.batch_id)).size!==d.counts.length)fail(422,'Provide 1–100 distinct batch counts.');
     const {state:s,version}=await load(db,d.pharmacy_id),id=uid(),at=stamp(),counts=[];
     for(const c of d.counts){if(Object.keys(c).some(k=>!['batch_id','physical'].includes(k)))fail(422,'Unexpected count fields.');integer(c.physical,0,1000000,'physical count');const b=s.batches.find(b=>b.id===c.batch_id);if(!b)fail(422,'Count batch does not belong to selected pharmacy.');const ledger=balance(b),declared=latest(b).quantity;counts.push({batch_id:b.id,physical:c.physical,declared,ledger});if(c.physical!==ledger||c.physical!==declared)s.issues.push({id:uid(),pharmacy_id:d.pharmacy_id,batch_id:b.id,source_movement_id:null,label:'Physical count requires review',explanation:`Inspection ${id}: physical ${c.physical}, declared ${declared}, ledger ${ledger}. Requires review, not a proven violation.`,at})}
     s.inspections.push({id,pharmacy_id:d.pharmacy_id,at,officer:user.username,notes:d.notes,counts});audit(s,user,'inspection_recorded',`Inspection ${id}; pharmacy ${d.pharmacy_id}; historical balances captured; no stock overwritten.`);await save(db,s,version);return json({inspection_id:id,at});
   }
   if(p==='/api/officer/adjustments'&&method==='POST'){const d=await body(request,['batch_id','kind','quantity','note']);if(d.kind!=='adjustment')fail(422,'Officer correction must be a signed adjustment.');const found=(await all(db)).find(s=>s.batches.some(b=>b.id===d.batch_id));if(!found)fail(404,'Batch not found.');const {state:s,version}=await load(db,found.pharmacy.id),result=movement(s,user,d);await save(db,s,version);return json(result)}
   if(p==='/api/officer/audit'){const page=pageParam(url,'page',1,1000000),size=pageParam(url,'page_size',30,100),stores=await all(db),global=(await db.prepare('SELECT * FROM demo_audit').all()).results,items=[...seed.seed_audit,...global,...stores.flatMap(s=>s.audit)].sort((a,b)=>b.at.localeCompare(a.at));return json({total:items.length,items:items.slice((page-1)*size,page*size)})}
   if(p.startsWith('/api/officer/reports/'))return reports(await all(db),p.split('/').at(-1));
   if(p==='/api/officer/reset'&&method==='POST'){const d=await body(request,['confirmation']);if(d.confirmation!=='RESET SYNTHETIC DEMO')fail(422,'Confirmation required.');await db.batch([...seed.stores.map(s=>db.prepare('UPDATE demo_stores SET data=?,version=version+1 WHERE id=?').bind(JSON.stringify(s),s.pharmacy.id)),db.prepare('DELETE FROM demo_audit'),db.prepare('INSERT INTO demo_audit (id,at,actor,action,detail) VALUES (?,?,?,?,?)').bind(uid(),stamp(),user.username,'demo_reset','Synthetic dataset restored to fixed seed timestamps.')]);return json({message:'Synthetic demo restored. Existing demo sessions retained.'})}
 }
 fail(404,'Endpoint not found.');
}
export default {async fetch(request,env){let response;try{response=await route(request,env)}catch(e){if(!e.status)console.error('Demo request failed',e.message);response=json({detail:e.status?e.message:'Service temporarily unavailable. Please retry.'},e.status||503)}const headers=new Headers(response.headers);headers.set('X-Content-Type-Options','nosniff');headers.set('Referrer-Policy','same-origin');headers.set('X-Frame-Options','DENY');if(new URL(request.url).pathname.startsWith('/api'))headers.set('Cache-Control','no-store');return new Response(response.body,{status:response.status,headers})}};
