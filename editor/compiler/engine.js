// Orchid's offline Swift frontend. The WASI SDK is private to the compiler.
// Programs receive only stdin, stdout and stderr, never the toolchain or user files.
import { ConsoleStdout, PreopenDirectory, WASI } from '@bjorn3/browser_wasi_shim';
import { frontendArgs, linkerArgs, parseDiagnostics, objectPath, sourcePath, PROGRAM_PATH, MODULE_CACHE_DIR, OBJECTS_DIR } from './vendor/driver.js';
import { addFile, createRoot, ensureDirectory, mountTar, readFile, resetDirectory, StdinFd } from './vendor/vfs.js';

import {installStorage} from './storage.js';
installStorage();
import {compile,linkerExtras,pluginsPath} from './swift.js';
import {isQuery,query} from './semantic.js';
import {diagnosticChoices} from './locations.js';
const FRONTEND = 'swift-frontend-lsp.wasm.gz';
const FOUND = 'foundation.tar.gz';
const MACROS = 'SwiftMacroPlugins.wasm.gz';
const LINKER = 'wasm-ld.wasm.gz';
const SDK = 'swift-sysroot-core.tar.gz';
const encoder = new TextEncoder();
const elapsed = start => Math.round(performance.now() - start);
function capture() {
  const decoder = new TextDecoder();
  let text = '', count = 0;
  return {
    write(bytes) {
      count += bytes.byteLength;
      if (count > 65536) throw new Error('输出超过 64 KiB，任务已停止');
      text += decoder.decode(bytes, {stream:true});
    },
    finish() { return text + decoder.decode(); }
  };
}

async function invoke(module, args, root, input='') {
  const out = capture(), err = capture();
  const files = [new StdinFd(input), new ConsoleStdout(out.write), new ConsoleStdout(err.write)];
  if (root) files.push(new PreopenDirectory('/', root.contents));
  const wasi = new WASI(args, root ? ['PWD=/','HOME=/','TMPDIR=/tmp'] : [], files, {debug:false});
  const instance = await WebAssembly.instantiate(module,{
    wasi_snapshot_preview1:wasi.wasiImport, wasi_unstable:wasi.wasiImport
  });
  const code = wasi.start(instance);
  return { code, output:out.finish(), error:err.finish() };
}

function checkInputs(files, input) {
  if (!Array.isArray(files) || files.length < 1 || files.length > 12) throw Error('工程需要 1 至 12 个源文件');
  if (typeof input !== 'string' || encoder.encode(input).length > 16384) throw Error('输入超过 16 KiB');
  const paths = new Set();
  let bytes=0;
  for (const file of files) {
    const { filename, content }=file;
    if (typeof content !== 'string' || typeof filename !== 'string' || !filename.endsWith('.swift') ||
        filename.split('/').some(p => !p || p.startsWith('.')) || /[\\\0\r\n]/.test(filename) ||
        paths.has(filename)) throw Error('Swift 文件名无效或重复');
    paths.add(filename);
    bytes += encoder.encode(content).length;
  }
  if (bytes > 131072) throw Error('源代码总量超过 128 KiB');
  if (!paths.has('main.swift')) throw Error('工程缺少 main.swift');
}

// The version of browser_wasi_shim in this bundle measures argv in code units.
// Keep tool arguments ASCII, then map diagnostics back to original Unicode names.
export function createEngine({load, progress=()=>{}, onBinary=()=>{}}) {
  const root = createRoot(), tools = new Map();
  let mounted = false, foundation=false;
  async function get(name) {
    if (!tools.has(name)) tools.set(name, await load(name));
    return tools.get(name);
  }
  async function build({files, input='', mode='run', cursor=0}) {
    checkInputs(files, input);
    if (!isQuery(mode) && !['test','check','run','build'].includes(mode)) throw Error('未知编译模式');
    if (mode==='test') {
      if (!files.some(f=>/\bimport\s+Testing\b/.test(f.content))) throw Error('请在源文件中加入 import Testing 和 @Test');
      files=files.map(f=>f.filename!=='main.swift'?f:{...f,content:f.content+'\nimport Testing\n@_extern(c, "exit") func __orchidExit(_ code: CInt)\nlet __orchidTestStatus: CInt = await Testing.__swiftPMEntryPoint(passing: nil)\n__orchidExit(__orchidTestStatus)\n'});
    }
    const t=performance.now();
    const stage = (phase, detail='') => progress({phase, detail, ms:elapsed(t)});
    stage('frontend');
    const frontend = await get(FRONTEND);
    if (!mounted) {
      stage('sdk');
      const archive = await load(SDK);
      ensureDirectory(root, '/sysroot');
      mountTar(root, archive, '/sysroot');
      mounted=true;
    }
    const needPlugins=files.some(f=>/\b(?:Testing|Observation)\b|#externalMacro\b/.test(f.content));
    const needFoundation=needPlugins || files.some(f=>/\b(?:CoreFoundation|Foundation[A-Za-z]*)\b/.test(f.content));
    if (!foundation && needFoundation) {
      stage('foundation');
      mountTar(root,await load(FOUND),'/sysroot');
      foundation=true;
    }
    let plugins=null;
    if (needPlugins) {stage('macros');plugins=await get(MACROS); addFile(root,pluginsPath,new Uint8Array());}
    resetDirectory(root,'/build');
    resetDirectory(root,'/tmp');
    ensureDirectory(root,MODULE_CACHE_DIR);
    ensureDirectory(root,OBJECTS_DIR);
    const aliases = {};
    const sources = files.map(({filename,content},i)=>{
      const path = sourcePath(filename === 'main.swift' ? 'main.swift' : 'part'+i+'.swift');
      aliases[path] = filename;
      addFile(root,path,encoder.encode(content));
      return path;
    });
    if (isQuery(mode)) {
      stage('sourcekit',mode);
      ensureDirectory(root,'/tmp/mcache');
      const result=await query(frontend,root,plugins,files,sources,mode,cursor,capture);
      return {...result,files:files.length,totalMs:elapsed(t)};
    }
    const res = {ok:false, phase:'compile', output:'', error:'', diagnostics:[], compileMs:0, linkMs:0, runMs:0, bytes:0, files:files.length};
    function collect(command) {
      res.code=command.code;
      res.output+=command.output;
      const diagnosticText = command.error.replace(/\/build\/(?:part\d+|main)\.swift/g, p => aliases[p] || p);
      res.error+=diagnosticText;
      res.diagnostics.push(...parseDiagnostics(diagnosticText));
      if (res.diagnostics.length) res.choices=diagnosticChoices(files,res.diagnostics);
      res.totalMs = elapsed(t);
      return command.code===0;
    }
    const objects=[];
    const initial=performance.now();
    for (let i=0;i<sources.length;i++) {
      stage(mode==='check' ? 'check' : 'compile', (i+1)+'/'+sources.length);
      let args=frontendArgs({primary:sources[i], others:sources.filter((_,idx)=>idx!==i), object:objectPath(i)});
      if (mode==='check') {
        args.splice(2,2,'-typecheck');
        args.splice(-2);
      }
      if (mode==='test') args.push('-enable-experimental-feature','Extern');
      const step=await compile(frontend,args,root,plugins,capture);
      res.compileMs=elapsed(initial);
      if (!collect(step)) return res;
      if (mode==='check') return {...res,ok:true,phase:'checked'};
      objects.push(objectPath(i));
    }
    stage('linker');
    const linker=await get(LINKER);
    stage('link');
    res.phase='link';
    const linking=performance.now();
    const args=linkerArgs({objects});
    args[args.indexOf('stack-size=131072')]='stack-size=1048576';
    args.push('--max-memory=134217728',...linkerExtras(root,objects));
    const linked=await invoke(linker,args,root);
    res.linkMs=elapsed(linking);
    if (!collect(linked)) return res;
    const wasm=readFile(root,PROGRAM_PATH);
    res.bytes=wasm.byteLength;
    stage('prepare',String(res.bytes));
    const program=await WebAssembly.compile(wasm);
    onBinary(wasm);
    if (mode==='build') return {...res,ok:true,phase:'built',totalMs:elapsed(t)};
    stage('run',String(res.bytes));
    const start=performance.now();
    res.phase='run';
    try {
      const ran=await invoke(program,['program.wasm'],null,input);
      res.ok=collect(ran);
    } catch (e) {
      res.code=-1;
      res.error += String(e.message || e);
    }
    if (mode==='test') res.phase='test';
    res.runMs=elapsed(start);
    res.totalMs=elapsed(t);
    return res;
  }
  return {build};
}

export async function unpack(name, bytes) {
  // Do not read a Blob in a file-origin worker. Some iPad WebKit runtimes
  // reject that read with NotReadableError even when the blob was made here.
  let raw;
  try {
    let offset=0;
    const stream=new ReadableStream({pull(controller) {
      if (offset>=bytes.length) return controller.close();
      const part=bytes.subarray(offset,offset+65536);
      controller.enqueue(part);offset+=part.byteLength;
    }});
    const body=stream.pipeThrough(new DecompressionStream('gzip'));
    raw=new Uint8Array(await new Response(body).arrayBuffer());
    if (!raw.byteLength) throw Error('empty data');
  } catch (err) { throw Error('inflate '+name+': '+err); }
  if (name===SDK || name===FOUND) return raw;
  try { return await WebAssembly.compile(raw); }
  catch (err) { throw Error('WebAssembly.compile '+name+' ('+raw.length+'): '+err); }
}
