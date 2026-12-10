import {build} from 'esbuild';
import {mkdir,copyFile,cp,readFile,writeFile,readdir} from 'node:fs/promises';
import {execFileSync} from 'node:child_process';
await mkdir('dist/server',{recursive:true});await mkdir('dist/client',{recursive:true});
await copyFile('dist/index.html','dist/client/index.html');await cp('dist/assets','dist/client/assets',{recursive:true});
await cp('artifacts','dist/client/downloads',{recursive:true,filter:p=>!p.endsWith('.log')&&!p.includes('test-failure')});
const assets={};
async function embed(directory,prefix){for(const f of await readdir(directory,{withFileTypes:true})){const filename=directory+'/'+f.name,key=prefix+'/'+f.name;if(f.isDirectory()){if(f.name!=='screenshots')await embed(filename,key)}else if(/\.(html|js|css|pdf|csv|svg)$/.test(f.name)){const ext=f.name.split('.').at(-1),type={html:'text/html; charset=utf-8',js:'application/javascript',css:'text/css',pdf:'application/pdf',csv:'text/csv',svg:'image/svg+xml'}[ext];assets[key]={type,data:(await readFile(filename)).toString('base64')}}}}
await embed('dist/client','');await writeFile('hosted/generated-assets.json',JSON.stringify(assets));
await build({entryPoints:['hosted/worker.mjs'],outfile:'dist/server/index.js',bundle:true,format:'esm',platform:'browser',target:'es2022',minify:true});
await cp('drizzle','dist/server/drizzle',{recursive:true});
const manifest=JSON.parse(await readFile('.openai/hosting.json','utf8'));await writeFile('dist/server/.openai-hosting.json',JSON.stringify(manifest));
await mkdir('dist/.openai',{recursive:true});await copyFile('.openai/hosting.json','dist/.openai/hosting.json');
console.log('Worker + static assets + D1 migrations packaged.');
