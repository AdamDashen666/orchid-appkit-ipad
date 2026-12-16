// Run the shipped file-origin HTML in Playwright WebKit with a local implementation
// of its native message handler. No network server or iOS runtime is involved.
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
import { resolve,join } from 'node:path';
import { pathToFileURL } from 'node:url';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
const require=createRequire(import.meta.url);
const {webkit}=require('playwright-core');
const compiler=resolve(process.argv[2]||'work/Compiler');
const manifest=JSON.parse(readFileSync(join(compiler,'toolchain.lock.json')));
const assets=new Map(manifest.assets.map(e=>{
  assert(/^[0-9A-Za-z.\-]+\.gz$/.test(e.gz));
  const bytes=readFileSync(join(compiler,e.gz));
  assert.equal(createHash('sha256').update(bytes).digest('hex'),e.gzSha256);
  return [e.gz,bytes];
}));
const browser=await webkit.launch({headless:true});
console.log('Playwright WebKit',browser.version(),'OS',process.platform);
const ctx=await browser.newContext({serviceWorkers:'block'});
const page=await ctx.newPage();
const requests=[];
// Playwright's WebKit offline emulation on Windows also rejects file: and blob:.
// Block HTTP(S) at routing time, while keeping both local schemes available.
await ctx.route(/^https?:/i,route=>route.abort());
page.on('request',req=>{if(/^https?:/.test(req.url()))requests.push(req.url());});
page.on('pageerror',err=>console.error('PAGE ERROR',err.message));
page.on('console',m=>{if(m.type()==='error')console.error('BROWSER',m.text().slice(0,180));});
let ready;
const live=new Promise(resolve=>{ready=resolve;});
let pending,id=0,exported=[],cycles=0;
const timeout=(promise,ms=120000)=>{
    let timer;
    return Promise.race([promise,new Promise((_,reject)=>timer=setTimeout(()=>reject(Error('Timeout job '+id)),ms))])
        .finally(()=>clearTimeout(timer));
};
try{
  await page.exposeFunction('orchidLocal',async data=>{
    if(data.type==='ready'){ready();return true;}
    if(data.type==='failure'){pending?.reject(Error(data.msg));console.error(data.msg);return true;}
    assert.equal(data.id,id);
    if(data.type==='asset'){
      const bytes=assets.get(data.name);
      assert(bytes && data.offset>=0 && data.offset<bytes.length);
      return bytes.subarray(data.offset,data.offset+786432).toString('base64');
    }
    if(data.type==='chunk'){
      assert.equal(data.offset,exported.reduce((a,b)=>a+b.length,0));
      exported.push(Buffer.from(data.payload,'base64'));
    }
    if(data.type==='progress' && data.phase==='recycle'){cycles++;console.log('RECYCLE',data.detail);}
    if(data.type==='result'){pending.resolve(data.res);}
    return true;
  });
  await page.addInitScript(()=>{
    Object.defineProperty(window,'webkit',{value:{messageHandlers:{orchid:{postMessage:msg=>window.orchidLocal(msg)}}},configurable:true});
  });
  await page.goto(pathToFileURL(join(compiler,'boot.html')).href);
  await timeout(live,12000);
  console.log('READY file-origin compiler');
  async function go(mode,content,cursor=0){
    const task={mode,cursor,files:[{filename:'main.swift',content}]};
    id++;
    const done=new Promise((resolve,reject)=>{pending={resolve,reject};});
    await page.evaluate(({task,id})=>window.dispatchBuild(task,id),{task,id});
    const result=await timeout(done);
    console.log('RESULT',id,mode,result.phase,result.ok,result.totalMs,JSON.stringify(result.output||'').slice(0,110));
    assert(result.ok,result.error||JSON.stringify(result).slice(0,600));
    return result;
  }
  const partial='let word = "swift"\nprint(word.uppe';
  const fixed=partial+'rcased())';
  const loops=Number(process.argv[3]||1);
  assert(loops>=1 && loops<=10);
  for(let i=0;i<loops;i++){
    assert.equal((await go('run','print(42)')).output.trim(),'42');
    assert((await go('complete',partial,partial.length)).choices.some(c=>c.insert==='uppercased()'));
    assert.equal((await go('run',fixed)).output.trim(),'SWIFT');
    assert((await go('symbols',fixed)).choices.length);
    const json='import Foundation\nlet data = Data("[3,5,8]".utf8)\nlet values = try JSONDecoder().decode([Int].self, from: data)\nprint(values.reduce(0, +))\n';
    assert.equal((await go('run',json)).output.trim(),'16');
    const test=await go('test','import Testing\n@Test func total() { #expect([3, 5, 8].reduce(0, +) == 16) }\n');
    assert.match(test.error,/Test total\(\) passed/);
  }
  const built=await go('build','print(42)\n');
  const bytes=Buffer.concat(exported);
  assert.equal(bytes.length,built.bytes); assert(WebAssembly.validate(bytes));
  assert.deepEqual(requests,[]);
  console.log('WEBKIT_OFFLINE_PASS',id,'tasks',cycles,'recycles',bytes.length,'WASM bytes',requests.length,'network requests');
}finally{await browser.close();}
