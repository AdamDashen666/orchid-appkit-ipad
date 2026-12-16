// Exercise page boundary conditions without allocating a second, fake compiler.
// Real toolchain integration is covered by test.mjs and the WKWebView UI run.
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import assert from 'node:assert/strict';
const received=[], workers=[];
class Worker {
  constructor(){this.tasks=[];workers.push(this);}
  terminate(){this.dead=true;}
  postMessage(message){assert(!this.dead);this.tasks.push(message);}
  emit(data){return this.onmessage({data});}
}
const page={addEventListener(){},webkit:{messageHandlers:{orchid:{
  postMessage(m){received.push(m);return Promise.resolve(true);}
}}}};
runInNewContext(readFileSync(new URL('page.js',import.meta.url),'utf8'),
   {window:page,URL,Blob,Worker,WORKER_SOURCE:'',SIZES:{},btoa,atob});
const last=()=>workers.at(-1);
const ready=()=>last().emit({type:'ready'});
let id=0;
const send=(mode,content='print(42)')=>page.dispatchBuild({mode,files:[{filename:'main.swift',content}]},++id);
const complete=async (phase='run',ok=true,error='')=>last().emit({type:'result',res:{ok,phase,error}});
await ready();
for(const mode of ['run','complete','run','symbols']) {send(mode);await complete();}
assert(last().dead && last().tasks.length===4);
send('run','import Foundation');
await ready();
assert.equal(last().tasks.length,1);
await complete();
assert(last().dead);
send('run');
await ready();
const old=last();
const stale=old.onmessage;
const oom='LLVM ERROR: out of memory';
await complete('compile',false,oom);
assert(old.dead && old!==last());
const n=received.length;
await stale({data:{type:'result',res:{ok:true}}});
assert.equal(received.length,n);
await ready();
assert.equal(last().tasks[0].task,old.tasks[0].task);
await complete('compile',false,oom);
assert.equal(received.at(-1).res.error,oom);
assert.equal(received.filter(m=>m.detail==='memory-retry').length,1);
send('test','import Testing');
await ready();
await complete('test',false,oom);
assert.equal(received.at(-1).res.phase,'test');
assert(last().dead);
send('run');await ready();await complete('run',false,oom);
assert.equal(received.at(-1).res.phase,'run');
assert.equal(received.filter(m=>m.detail==='memory-retry').length,1);
send('build','import Foundation');
assert(!last().dead && workers.at(-2).dead);
await ready();
const bytes=new Uint8Array(410000);
await last().emit({type:'export',bytes,res:{ok:true,bytes:bytes.length}});
assert.equal(received.filter(m=>m.type==='chunk').length,2);
assert.equal(received.at(-1).res.bytes,410000);
assert.equal(received.filter(m=>m.type==='ready').length,1);
assert.deepEqual(received.filter(m=>m.type==='result').map(m=>m.id),[1,2,3,4,5,6,7,8,9]);
console.log('PAGE_WORKER_PASS 9 jobs, one compile retry, zero program retries, stale response rejected, 2 export chunks');
