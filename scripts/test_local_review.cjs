// All positive device inputs here are synthetic fixtures, never a hardware result.
'use strict';
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const check=require('./local_review.js');
const page=fs.readFileSync(process.argv[2],'utf-8');
const pattern=/const expectedReport=(\{[^\n]+\});/;
const expected=JSON.parse(page.match(pattern)[1]);
const update=JSON.parse(page.match(/const updatedReport=(\{[^\n]+\}|null);/)[1]);
assert.equal(expected.target,'device');
assert.equal(Object.keys(expected.components).length,4);
assert.equal(expected.specs.count,132);
assert.ok(page.includes(fs.readFileSync(path.join(__dirname,'local_review.js'),'utf-8').replaceAll('\r\n','\n')));
let passed=0,rejected=0;
function test(sample,want) {
  const raw=typeof sample==='string'?sample:JSON.stringify(sample);
  const result=check(raw,expected,Buffer.byteLength(raw),update);
  assert.strictEqual(result.ok,want,result.hint);
  if(want)passed++;else rejected++;
  assert.ok(!result.hint.includes('private-field'));
}
function bad(sample,fn) {
  const malformed=structuredClone(sample);
  fn(malformed);test(malformed,false);
}
test(expected,true);
if(update){
  assert.equal(update.build,'27');
  assert.equal(update.target,'device');
  assert.notDeepEqual(update.components.AppKitShim,expected.components.AppKitShim);
  assert.deepEqual(update.specs,expected.specs);
  test(update,true);
  bad(update,d=>d.target='simulator');
  bad(update,d=>d.build=27);
  bad(update,d=>d.build=expected.build);
  bad(update,d=>d.components.AppKitShim=expected.components.AppKitShim);
  bad(expected,d=>d.build=update.build);
  bad(update,d=>d.specs.count=131);
  for(const part of Object.keys(update.components)){
    bad(update,d=>d.components[part].ready=false);
    bad(update,d=>d.components[part].text='1'.repeat(64));
  }
}
for(const p of Object.keys(expected.components)){
  bad(expected,d=>{delete d.components[p]});
  bad(expected,d=>d.components[p].ready=false);
  bad(expected,d=>d.components[p].ready=1);
  bad(expected,d=>d.components[p].text='0'.repeat(64));
  bad(expected,d=>d.components[p].extra='private-field');
}
bad(expected,d=>d.target='simulator');
bad(expected,d=>d.build='1');
bad(expected,d=>d.specs.count=131);
bad(expected,d=>d.specs.digest='0'.repeat(64));
const touch={schema:1,platform:2,simulator:false,pad:true,system:'18.5.0',taps:3,
  classes:{UIApplication:true,NSApplication:false,NSAlert:false,IDEApplication:false,NSOpenPanel:false,UIViewController:true},
  preflight:{UIKit:true,Foundation:true,AppKit:false,AppKitC:false,ServiceManagement:false,absent:false},
  nested:{OrchidOne:'pass',OrchidTwo:'pass'}};
test(touch,true);
bad(touch,d=>d.taps=2);
bad(touch,d=>d.platform=7);
bad(touch,d=>d.simulator=true);
bad(touch,d=>d.pad=false);
bad(touch,d=>d.classes.UIApplication=false);
bad(touch,d=>d.preflight.absent=true);
bad(touch,d=>d.nested.OrchidTwo='absent');
bad(touch,d=>d.nested.OrchidOne='wrong-symbol');
bad(touch,d=>d.system='16.1.1');
const service={schema:1,environment:'device',platform:2,system:'26.2',passed:true,attempt:2,recorded:[
 'SWB_PIF_READY device 12 1 4','SWB_LIVE device 0','SWB_SESSION_OPEN device 1',
 'SWB_TOOLCHAIN device org.localtest.orchid.aggregate metadata-only','SWB_PIF_ACCEPTED device',
 'SWB_WORKSPACE device T1=Model,T2=Views,T3=Orchard,T4=Unused','SWB_CLOSURE device T3,T1,T2',
 'SWB_SETTING device TARGET_NAME=Orchard','SWB_REGISTRY device orchid orchid1.0',
 'SWB_DESCRIPTION device description 1234567890abcdef1234567890abcdef','SWB_COMPLETED description ok',
 'SWB_OP device description succeeded events=22 tasks=4',
 'SWB_DESCRIPTION device aggregate 1234567890abcdef1234567890abcdef','SWB_COMPLETED aggregate ok',
 'SWB_OP device aggregate succeeded events=33 tasks=10','SWB_SESSION_CLOSED device 0','SWB_PLAN_PASS device in-process']};
test(service,true);
bad(service,d=>d.platform=7);
bad(service,d=>d.attempt=0);
bad(service,d=>d.passed=false);
bad(service,d=>d.environment='sim');
bad(service,d=>d.recorded[6]='SWB_CLOSURE device T1,T1,T3');
bad(service,d=>d.recorded.reverse());
service.recorded.forEach((s,i)=>bad(service,d=>d.recorded[i]=s+'x'));
for(const sample of [touch,service,expected]){
  const s=JSON.stringify(sample);
  bad(sample,d=>d.schema=true);
  bad(sample,d=>d.extra='private-field');
  test(s.replace('"schema":1','"schema":1.0'),false);
  test(s.replace('"schema":1','"schema":1e0'),false);
  test(s.replace('"schema":1','"schema":0,"schema":1'),false);
  test(s.replace('"schema":1','"sche\\u006da":0,"schema":1'),false);
  test(s+' '.repeat(65537),false);
}
for(const text of ['','{','{"private-field":true}','null','[]','1','{"schema":1, "components":null}'])test(text,false);
if(process.argv[3]){
  const root=process.argv[3];
  if(update)test(fs.readFileSync(path.join(root,'Update/Editor/components.json'),'utf-8'),false);
  for(const f of ['Editor/components.json','SWBuild-app-macos-26/Orchid-build.json',
      ...['macos-15','macos-26','xcode-27'].map(item=>'Diagnostic/Check-'+item+'/loaded.json')]){
    test(fs.readFileSync(path.join(root,f),'utf-8'),false);
  }
}
console.log('BROWSER_REVIEW_FIXTURES_PASS',passed,'synthetic matches',rejected,'rejections. No personal or hardware results.');

async function compareSamples(root){
  const records=JSON.parse(page.match(/const exampleOutputs=(\[[^\n]+\]);/)[1]);
  const api=require('node:crypto').webcrypto;
  assert.equal(records.length,4);
  let same=0,different=0;
  async function expect(file,want,engine=api){
    const result=await check.sample(file,records,engine);
    assert.strictEqual(result.ok,want,result.hint);
    assert(!result.hint.includes('private-filename'));
    if(want)same++;else different++;
  }
  const fixture=(extension,data)=>({name:'private-filename'+extension,size:data.length,
    arrayBuffer:async()=>data.buffer.slice(data.byteOffset,data.byteOffset+data.byteLength)});
  for(const name of ['Orchard-01.ipa','Orchard-02.ipa','Orchard-03.ipa','Orchard-04.ipa','Pulse-01.ipa','TrailStats-01.wasm']){
    const buf=fs.readFileSync(path.join(root,'Editor',name));
    await expect(fixture(path.extname(name).toUpperCase(),buf),true);
    await expect(fixture(name.endsWith('.ipa')?'.wasm':'.ipa',buf),false);
    buf[buf.length-1]^=1;
    await expect(fixture(path.extname(name),buf),false);
  }
  for(const item of ['Import-macos-15','Import-macos-26','Import-xcode-27']){
    const folder=path.join(root,'Imports',item);
    await expect(fixture('.ipa',fs.readFileSync(path.join(folder,'Orchard-01.ipa'))),true);
    await expect(fixture('.ipa',fs.readFileSync(path.join(folder,'Imported-resign.ipa'))),false);
  }
  await expect(fixture('.ipa',fs.readFileSync(path.join(root,'Editor','Orchard-01.sim.zip'))),false);
  await expect({name:'too-big.ipa',size:8388609},false);
  await expect({name:'empty.wasm',size:0},false);
  await expect({name:'ignore.json',size:4},false);
  await expect({name:'a.ipa',size:100,arrayBuffer:async()=>new ArrayBuffer(1)},false);
  await expect({name:'a.ipa',size:100},false,null);
  console.log('SAMPLE_REVIEW_PASS',same,'originals matched,',different,'other inputs rejected.');
}
async function testInk(root){
  const references=JSON.parse(page.match(/const inkOriginals=(\{[^\n]+\});/)[1]);
  const api=require('node:crypto').webcrypto;
  const names=['Ink-42.json','Ink-49.json','Ink-42.rgba','Ink-49.rgba','Ink-steps.json'];
  const mobile=path.join(root,'Ink/Ink-xcode-27/mobile');
  const trial=path.join(root,'Ink/Trials/50147454635/mobile');
  const file=(name,buf)=>({name,size:buf.length,
      arrayBuffer:async()=>buf.buffer.slice(buf.byteOffset,buf.byteOffset+buf.length)});
  const raw=names.map(n=>fs.readFileSync(path.join(mobile,n)));
  const files=raw.map((b,i)=>file(names[i],b));
  let accept=0,reject=0;
  async function expect(items,yes=false,crypto=api){
    const r=await check.ink(items,references,crypto);
    assert.equal(r.ok,yes,r.hint);
    assert(!r.hint.includes('private-filename'));
    if(yes)accept++;else reject++;
  }
  await expect(files,true);
  await expect([...files].reverse(),true);
  await expect(files,false,null);
  await expect(null);
  await expect([]);
  await expect([...files,files[1]]);
  await expect([files[1],...files.slice(1)]);
  await expect(names.map(n=>file(n,fs.readFileSync(path.join(trial,n)))));
  for(const [i,input] of files.entries()){
    const change=item=>files.map((f,k)=>i===k?item:f);
    await expect(files.filter((_,k)=>k!==i));
    await expect(change({...input,name:'private-filename.json'}));
    await expect(change({...input,size:9999999,arrayBuffer:()=>{throw Error('unexpected read');}}));
    await expect(change({...input,arrayBuffer:async()=>new ArrayBuffer(2)}));
    const other=Buffer.from(raw[i]);
    other[other.length-1]^=1;
    await expect(change(file(names[i],other)));
  }
  assert.equal(accept,2);
  assert.equal(reject,31);
  console.log('INK_REVIEW_PASS',accept,'matching sets,',reject,'rejected.');
}
if(process.argv[3])Promise.all([compareSamples(process.argv[3]),testInk(process.argv[3])])
  .catch(e=>{console.error(e);process.exitCode=1;});
