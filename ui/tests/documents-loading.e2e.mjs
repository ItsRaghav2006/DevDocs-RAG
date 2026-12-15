// Run from ui/ with Node 24, Edge and the local Vite server. All API requests are mocked.

import { spawn } from 'node:child_process';
import { mkdtemp, readFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
const dir = await mkdtemp(join(tmpdir(), 'devdocs-edge-audit-'));
const edge = spawn(process.env.EDGE_PATH ?? join(process.env['ProgramFiles(x86)'], 'Microsoft', 'Edge', 'Application', 'msedge.exe'), ['--headless=new','--disable-gpu','--no-first-run','--remote-debugging-port=0','--user-data-dir='+dir,'about:blank'], {stdio:'ignore', windowsHide:true});
const sleep = ms => new Promise(resolve => setTimeout(resolve,ms));
let ws;
try {
let port;
for (let i=0; i<100 && !port; i++) {
  try { port = (await readFile(join(dir,'DevToolsActivePort'),'utf8')).split('\n')[0].trim(); } catch { await sleep(200); }
}
if (!port) throw Error('Edge DevToolsActivePort did not appear');
const pages = await (await fetch('http://127.0.0.1:'+port+'/json/list')).json();
ws = new WebSocket(pages.find(p=>p.type==='page').webSocketDebuggerUrl);
await new Promise((ok,fail)=>{ws.onopen=ok; ws.onerror=fail;});
const pending = new Map();
let serial=0;
const rpc=(method,params={})=>new Promise((ok,fail)=>{
  const id=++serial; pending.set(id,{ok,fail}); ws.send(JSON.stringify({id,method,params}));
});
ws.onmessage = ({data}) => {
  const m=JSON.parse(data);
  if (m.id) {const cb=pending.get(m.id); pending.delete(m.id); if(m.error)cb.fail(Error(m.error.message));else cb.ok(m.result);return;}

};
await rpc('Page.enable'); await rpc('Runtime.enable'); await rpc('Network.enable');
const js = async expression => {
  const r=await rpc('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true,userGesture:true});
  if(r.exceptionDetails) throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);
  return r.result.value;
};
const wait = async (expression, ms=15000) => {
  const end=Date.now()+ms;
  do {
    const value = await js(expression);
    if (value) return value;
    await sleep(250);
  } while (Date.now()<end);
  throw Error('Timed out waiting for '+expression+' Current heading: '+await js('document.querySelector("main h1")?.innerText'));
};

const queue=[];
const oldHandler=ws.onmessage;
ws.onmessage=event=>{
  const parsed=JSON.parse(event.data);
  if(parsed.method!=='Fetch.requestPaused') {
    oldHandler(event);
    return;
  }
  const path = new URL(parsed.params.request.url).pathname;
  if (parsed.params.request.method === 'OPTIONS' || path === '/knowledge-bases') {
    void fulfill(parsed.params, path === '/knowledge-bases'
      ? ['a','b'].map(id=>({id,name:id,built_in:false}))
      : {}, 200, true);
  } else queue.push(parsed.params);
};
const origin=process.env.DEVDOCS_BROWSER_ORIGIN ?? 'http://localhost:5173';
const path=id=>'/knowledge-bases/'+id;
const take=async (url,method='GET')=>{
  for(let i=0;i<240;i++){
    const index=queue.findIndex(e=>new URL(e.request.url).pathname===url&&e.request.method===method);
    if(index>=0)return queue.splice(index,1)[0];
    await sleep(50);
  }
  throw Error('Missing request '+method+' '+url);
};
async function fulfill(req,body,status=200,cancelable=false){
  try{
    await rpc('Fetch.fulfillRequest',{
      requestId:req.requestId,responseCode:status,
      responseHeaders:[
        {name:'Content-Type',value:'application/json'},
        {name:'Access-Control-Allow-Origin',value:origin},
        {name:'Access-Control-Allow-Methods',value:'GET,POST,OPTIONS'},
        {name:'Access-Control-Allow-Headers',value:'Content-Type'},
      ],
      body:Buffer.from(JSON.stringify(body)).toString('base64'),
    });
  }catch(error){
    if(!cancelable||!error.message.includes('Invalid InterceptionId'))throw error;
  }
}
const select=id=>js('(()=>{const el=document.querySelector("#documents-knowledge-base");el.value='+JSON.stringify(id)+';el.dispatchEvent(new Event("change",{bubbles:true}));})()');
const pair=id=>Promise.all([take(path(id)+'/documents'),take(path(id)+'/jobs')]);
const reply=([docs,jobs],rows,records,cancelable=false)=>Promise.all([
  fulfill(docs,rows,200,cancelable),fulfill(jobs,records,200,cancelable),
]);
const doc=(name,status='ready')=>({id:name,original_filename:name,extension:'.txt',size_bytes:4,uploaded_at:'2026-01-01',status,chunk_count:+(status==='ready')});
const job=status=>({id:'job',knowledge_base_id:'b',document_ids:['uploaded.txt'],status,created_at:'2026-01-01',updated_at:'2026-01-01'});
const refresh='[...document.querySelectorAll("main button")].find(b=>b.textContent.trim()==="Refresh")';
const text=label=>'document.body.innerText.includes('+JSON.stringify(label)+')';
const rowsContain=label=>'document.querySelector("tbody")?.innerText.includes('+JSON.stringify(label)+')';
const assert=(ok,label)=>{if(!ok)throw Error(label);};
await rpc('Fetch.enable',{patterns:[{urlPattern:'http://localhost:8000/*'}]});
await rpc('Page.navigate',{url:origin+'/documents'});
const oldA=await pair('a');
await select('b');
const initialB=await pair('b');
await js('(()=>{const input=document.querySelector("input[type=file]");const files=new DataTransfer();files.items.add(new File(["test"],"uploaded.txt",{type:"text/plain"}));input.files=files.files;input.dispatchEvent(new Event("change",{bubbles:true}));})()');
await wait(text('Upload queued files'));
await js('[...document.querySelectorAll("button")].find(b=>b.textContent.trim()==="Upload queued files").click()');
await fulfill(await take(path('b')+'/documents','POST'),{job:job('processing')},201);
await reply(await pair('b'),[doc('uploaded.txt','processing')],[job('processing')]);
await wait(text('Processing'));
await wait('!('+refresh+').disabled && !'+text('Loading documents'),8000);
await reply(initialB,[doc('stale-b.txt')],[],true);
await reply(oldA,[doc('stale-a.txt')],[],true);
console.log('PASS upload superseded initial load; late selections did not take ownership');

const poll=await pair('b');
await js('('+refresh+').click()');
await reply(await pair('b'),[doc('uploaded.txt')],[job('ready')]);
await reply(poll,[doc('stale-poll.txt')],[job('processing')],true);
await wait('!('+refresh+').disabled && '+rowsContain('Ready'));
assert(!(await js(rowsContain('stale-'))),'Stale polling results were committed');
console.log('PASS polling and Refresh overlap; Ready row visible');

await select('a');
const delayedA=await pair('a');
await select('b');
await reply(await pair('b'),[doc('uploaded.txt')],[job('ready')]);
await reply(delayedA,[doc('stale-a.txt')],[],true);
await wait(rowsContain('uploaded.txt'));
assert(!(await js(rowsContain('stale-'))),'The previous KB response overwrote the current KB');
console.log('PASS rapid KB switching with pending requests');

await js('('+refresh+').click()');
const [failedDocs,failedJobs]=await pair('b');
await fulfill(failedDocs,{detail:'Controlled list failure'},503);
await fulfill(failedJobs,[],200,true);
await wait(text('Controlled list failure')+' && !('+refresh+').disabled');
await js('('+refresh+').click()');
await reply(await pair('b'),[doc('uploaded.txt')],[job('ready')]);
await wait('!'+text('Controlled list failure')+' && !('+refresh+').disabled');
console.log('PASS failed request clears loading and Refresh recovers');
} finally { if(ws) ws.close(); edge.kill(); }
