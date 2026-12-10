export type Auth = {token:string;role:'pharmacy'|'officer';username:string;pharmacy_id:number|null};
export async function api<T=any>(path:string, options:RequestInit={},auth?:Auth|null):Promise<T>{
  const response=await fetch(path,{...options,headers:{'Content-Type':'application/json',...(auth?{Authorization:`Bearer ${auth.token}`} :{}),...options.headers}});
  if(!response.ok){let detail='Request failed. Please retry.';try {const body=await response.json();detail=Array.isArray(body.detail)?body.detail.map((e:any)=>typeof e==='string'?e:e.msg).join('; '):body.detail||detail;}catch{} throw new Error(detail);}
  return response.json();
}
export async function download(path:string,name:string,auth?:Auth|null){
 const res=await fetch(path,{headers:auth?{Authorization:`Bearer ${auth.token}`}:{}});
 if(!res.ok)throw new Error('Export failed. Sign in again and retry.');
 const url=URL.createObjectURL(await res.blob());const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
export const date=(s:string)=>new Intl.DateTimeFormat('en-IN',{dateStyle:'medium',timeStyle:'short',timeZone:'Asia/Kolkata'}).format(new Date(s));
export const money=(n:number)=>new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR',maximumFractionDigits:0}).format(n);
