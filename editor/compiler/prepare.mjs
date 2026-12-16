import {build} from 'esbuild';
import {readFileSync,writeFileSync,copyFileSync,readdirSync,mkdirSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {gunzipSync} from 'node:zlib';
import {fileURLToPath} from 'node:url';
import {resolve,join} from 'node:path';
import assert from 'node:assert/strict';
const out=resolve(process.argv[2]||'work/Compiler');
const here=fileURLToPath(new URL('.',import.meta.url));
process.chdir(here);
const source=resolve(here,'../../work/toolchain');
const lock=JSON.parse(readFileSync(join(source,'manifest.json')));
const hash=b=>createHash('sha256').update(b).digest('hex');
mkdirSync(out,{recursive:true});
const sizes={};
for(const asset of lock.assets) {
  const buf=readFileSync(join(source,asset.gz));
  const raw=gunzipSync(buf);
  assert.equal(hash(buf),asset.gzSha256);
  assert.equal(hash(raw),asset.sha256);
  assert.equal(raw.length,asset.bytes);
  assert.equal(buf.length,asset.gzBytes);
  sizes[asset.gz]=buf.length;
  writeFileSync(join(out,asset.gz),buf);
  console.log('VERIFIED',asset.gz,buf.length,asset.gzSha256);
}
for (const name of readdirSync('vendor')) {
  if(!name.endsWith('.js') && !name.endsWith('.mjs') && name!=='toolchain.lock.json')copyFileSync('vendor/'+name,join(out,name==='LICENSE' ? 'BROWSER-SWIFT-LICENSE.txt' : name));
}
copyFileSync(join(source,'manifest.json'),join(out,'toolchain.lock.json'));
const bundled=await build({absWorkingDir:here,entryPoints:['worker.js'],platform:'browser',format:'iife',bundle:true,write:false,target:'safari17',minify:false});
const code='const SIZES='+JSON.stringify(sizes)+';const WORKER_SOURCE='+JSON.stringify(bundled.outputFiles[0].text)+';\n'+readFileSync('page.js','utf8');
assert(!/<\/script/i.test(code));
const csp="default-src 'none'; script-src 'unsafe-inline' 'wasm-unsafe-eval'; connect-src 'none'; worker-src blob:; base-uri 'none'; form-action 'none'";
const html='<!DOCTYPE html><meta charset="UTF-8"><meta http-equiv="Content-Security-Policy" content="'+csp+'"><body><script>'+code+'</script>';
writeFileSync(join(out,'boot.html'),html);
console.log('Local WebKit page',hash(html),Buffer.byteLength(html));
