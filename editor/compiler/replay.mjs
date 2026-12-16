// Run only a trusted copy of our compiled TrailStats sample. No preopened paths.
import {readFileSync,openSync,closeSync,mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {WASI} from 'node:wasi';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const [dir, pinned] = process.argv.slice(2);
if (!dir) throw Error('Usage: node replay.mjs folder [trusted-sha256]');
const wasm=readFileSync(join(dir,'TrailStats-01.wasm'));
const expected=readFileSync(join(dir,'native-output.txt'),'utf8');
const sha=createHash('sha256').update(wasm).digest('hex');
assert.equal(expected,'Total: 42 km\n');
if (pinned) assert.equal(sha,pinned,'unrecognized sample');
assert.ok(WebAssembly.validate(wasm));
const module=await WebAssembly.compile(wasm);
const imports=WebAssembly.Module.imports(module);
assert.ok(imports.length && imports.every(i=>i.module==='wasi_snapshot_preview1' && i.kind==='function'));
const temp=mkdtempSync(join(tmpdir(),'orchid-test-'));
try {
  const stdout=openSync(join(temp,'stdout'),'wx'), stderr=openSync(join(temp,'stderr'),'wx');
  try {
    const wasi=new WASI({version:'preview1',args:['TrailStats.wasm'],env:{},preopens:{},stdout,stderr,returnOnExit:true});
    const instance=await WebAssembly.instantiate(module,wasi.getImportObject());
    assert.equal(wasi.start(instance),0);
  } finally {closeSync(stdout);closeSync(stderr);}
  const result=readFileSync(join(temp,'stdout'),'utf8');
  assert.equal(result,expected);
  assert.equal(readFileSync(join(temp,'stderr'),'utf8'),'');
  console.log('EXPORTED_WASI_PASS',process.platform,process.arch,wasm.length,sha,result.trim());
} finally {rmSync(temp,{recursive:true,force:true});}
