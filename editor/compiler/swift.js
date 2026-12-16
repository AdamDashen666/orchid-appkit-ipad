// Open-source swift-frontend + sourcekit-lsp-lite WASI reactor.
// A frontend is single-shot. Never reuse compiler globals between builds.
import {wasi as flags,WASI, ConsoleStdout, PreopenDirectory, WASIProcExit} from '@bjorn3/browser_wasi_shim';
import {SwiftPluginHost} from './vendor/swift-plugin-host.mjs';
import {StdinFd, readFile} from './vendor/vfs.js';
const enc=new TextEncoder(),dec=new TextDecoder();
export const pluginsPath='/plugins/SwiftMacroPlugins.wasm';
export const pluginFlags=['-load-resolved-plugin',pluginsPath+'##StringifyMacros,ObservationMacros,TestingMacros'];
export const clangFlags=['-Xcc','-D_WASI_EMULATED_SIGNAL','-Xcc','-D_WASI_EMULATED_MMAN'];

export async function createReactor(module, root, plugins, out, err) {
  const host=new SwiftPluginHost({
    loadPlugin(name){
      if (name!==pluginsPath || !plugins) throw Error('仅支持随包宏');
      return plugins;
    },
    onStderr:(name,text)=>err(enc.encode(text))
  });
  const wasi=new WASI(['swift-frontend'], ['PWD=/','HOME=/','TMPDIR=/tmp'],
    [new StdinFd(),new ConsoleStdout(out),new ConsoleStdout(err),new PreopenDirectory('/',root.contents)],{debug:false});
  // This virtual filesystem only has regular files and directories. readlink
  // on any existing entry must report EINVAL. The upstream default is ENOTSUP,
  // which prevents the Swift driver from resolving the plugin's real path.
  wasi.fds[3].path_readlink=function(path) {
    const {ret}=this.path_filestat_get(0,path);
    return {ret:ret || flags.ERRNO_INVAL, data:null};
  };
  const instance=await WebAssembly.instantiate(module,{wasi_snapshot_preview1:wasi.wasiImport,...host.imports});
  host.attach(instance.exports.memory);
  wasi.initialize(instance);
  return instance.exports;
}
export function bytesIn(api,bytes) {
  const p=api.lsp_alloc(bytes.length);
  if (!p) throw Error('编译器内存不足');
  new Uint8Array(api.memory.buffer,p,bytes.length).set(bytes);
  return p;
}
export async function compile(module,args,root,plugins,capture) {
  const out=capture(), err=capture();
  const api=await createReactor(module,root,plugins,out.write,err.write);
  args.push(...clangFlags);
  if (plugins) args.push(...pluginFlags);
  const pointers=args.map(s=>bytesIn(api,enc.encode(s+'\0')));
  const argv=api.lsp_alloc(4*(pointers.length+1));
  new Uint32Array(api.memory.buffer,argv,pointers.length+1).set([...pointers,0]);
  let code;
  try { code=api.swift_frontend_main(pointers.length,argv); }
  catch(e) {
    if (e instanceof WASIProcExit) code=e.code;
    else return {code:-1,output:out.finish(),error:err.finish()+'\n'+String(e)};
  }
  return {code,output:out.finish(),error:err.finish()};
}

// Parse Swift's autolink custom section, without compiling an unlinked object.
// Only allow library names supplied by the packaged SDK.
function imports(bytes) {
  const names=new Set();
  const end=bytes.length;
  let p=8;
  const leb=()=>{
    let v=0,shift=0;
    while (p<end && shift<=28) {
      const c=bytes[p++]; v+=(c&127)*2**shift;
      if (!(c&128)) return v;
      shift+=7;
    }
    throw Error('不完整的 WebAssembly 节');
  };
  while (p<end) {
    const type=bytes[p++], size=leb(), next=p+size;
    if (next>end) throw Error('WebAssembly 节长度不正确');
    if (!type) {
      const n=leb();
      const section=dec.decode(bytes.subarray(p,p+n));p+=n;
      if (section==='.swift1_autolink_entries') {
        for(const flag of dec.decode(bytes.subarray(p,next)).split('\0')) {
          if (/^-l[a-zA-Z0-9_+-]+$/.test(flag)) names.add(flag.slice(2));
        }
      }
    }
    p=next;
  }
  return names;
}
export function linkerExtras(root,objects) {
  const libs=new Set();
  for(const path of objects) for(const lib of imports(readFile(root,path))) libs.add(lib);
  const sdk=['swiftWASILibc','swiftSynchronization','swiftDistributed','swiftRegexBuilder','swiftObservation',
    'swift_Differentiation','swift_Volatile','swift_Builtin_float','CoreFoundation','Foundation',
    'FoundationEssentials','FoundationInternationalization','FoundationXML','_FoundationCShims',
    '_FoundationCollections','_FoundationICU','Testing','_TestDiscovery','_TestingInternals',
    '_TestingInterop','_Testing_Foundation','wasi-emulated-getpid','_CFXMLInterface','xml2','z'];
  if (libs.has('Testing') || libs.has('_Testing_Foundation')) {
    for (const name of ['Testing','_TestDiscovery','_TestingInternals','_TestingInterop','Foundation']) libs.add(name);
  }
  if (libs.has('FoundationXML')) {libs.add('Foundation');libs.add('_CFXMLInterface');libs.add('xml2');}
  if (libs.has('CoreFoundation') || libs.has('Foundation') || libs.has('FoundationInternationalization')) {
    for (const name of ['CoreFoundation','FoundationEssentials','FoundationInternationalization','_FoundationCShims','_FoundationICU','wasi-emulated-getpid']) libs.add(name);
  }
  if (libs.has('FoundationEssentials')) libs.add('_FoundationCollections');
  if (libs.has('_FoundationCollections') || libs.has('swift_Differentiation')) {libs.add('swiftSynchronization');libs.add('swiftWASILibc');}
  return sdk.filter(x=>libs.has(x)).map(x=>'-l'+x);
}
