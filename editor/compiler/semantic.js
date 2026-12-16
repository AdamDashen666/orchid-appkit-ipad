// In-memory sourcekit-lsp-lite queries over an immutable snapshot.
import {createReactor,bytesIn,pluginFlags,clangFlags} from './swift.js';
const encoder=new TextEncoder(),decoder=new TextDecoder();
function position(text,offset) {
  if (!Number.isInteger(offset) || offset<0 || offset>text.length) throw Error('光标超出文件范围');
  const before=text.slice(0,offset).split('\n');
  return {line:before.length-1,character:before.at(-1).length};
}
function offset(text,pos) {
  if (!pos || !Number.isInteger(pos.line) || !Number.isInteger(pos.character)) return -1;
  const lines=text.split('\n');
  if (pos.line<0 || pos.line>=lines.length || pos.character<0 || pos.character>lines[pos.line].length) return -1;
  return lines.slice(0,pos.line).reduce((n,s)=>n+s.length+1,0)+pos.character;
}
function span(text,range) {
  const a=offset(text,range?.start),b=offset(text,range?.end);
  if(a<0 || b<a) return null;
  return {start:a,length:b-a,line:range.start.line+1,column:range.start.character+1};
}
const methods={complete:'completion',hover:'hover',definition:'definition',symbols:'documentSymbol',references:'references',signature:'signatureHelp'};
export function isQuery(mode) {return Object.hasOwn(methods,mode);}
export async function query(frontend,root,plugins,files,sources,mode,cursor,capture) {
  const err=capture();
  const api=await createReactor(frontend,root,plugins,()=>{},err.write);
  let id=0;
  function request(method,params,notify=false) {
    const rpc={jsonrpc:'2.0',method,params,id:notify?undefined:++id};
    const bytes=encoder.encode(JSON.stringify(rpc));
    const p=bytesIn(api,bytes);
    const n=api.lsp_handle(p,bytes.length);
    api.lsp_free(p);
    const data=decoder.decode(new Uint8Array(api.memory.buffer,api.lsp_output(),n));
    if (notify) return;
    const reply=data.split('\n').filter(Boolean).map(x=>JSON.parse(x)).find(x=>x.id===id);
    if (!reply || reply.error) throw Error(reply?.error?.message || err.finish() || 'SourceKit 未返回响应');
    return reply.result;
  }
  const compilerArgs=['-target','wasm32-unknown-wasip1','-sdk','/sysroot/wasi-sysroot','-resource-dir',
    '/sysroot/swift/lib/swift_static','-module-cache-path','/tmp/mcache',...clangFlags,...(plugins?pluginFlags:[])];
  const init=request('initialize',{processId:null,rootUri:'file:///build',capabilities:{textDocument:{completion:{completionItem:{snippetSupport:false}}}},
    initializationOptions:{compilerArgs,maxCompletions:24}});
  if (init.serverInfo?.name!=='sourcekit-lsp-lite') throw Error('语言服务初始化失败');
  request('initialized',{},true);
  const uris=sources.map(path=>'file://'+path);
  for (const [i,file] of files.entries()) {
    request('textDocument/didOpen',{textDocument:{uri:uris[i],languageId:'swift',version:1,text:file.content}},true);
  }
  const active=files.findIndex(f=>f.filename==='main.swift');
  const text=files[active].content;
  const value=request('textDocument/'+methods[mode],{textDocument:{uri:uris[active]},
    position:position(text,cursor),...(mode==='references'?{context:{includeDeclaration:true}}:{})});
  request('shutdown',null);
  request('exit',null,true);
  const choices=[];
  let output='';
  const location=(uri,range,label='')=>{
    const i=uris.indexOf(uri);
    if (i<0) return;
    const s=span(files[i].content,range);
    if(!s) return;
    const name=files[i].filename;
    const title=(label?label+'   ':'')+name+':'+s.line+':'+s.column;
    choices.push({title,file:name,...s});
  };
  if (mode==='complete') {
    for(const item of (value?.items || value || []).slice(0,24)) {
      const edit=item.textEdit,s=span(text,edit?.range);
      if(!s || typeof edit.newText!=='string' || edit.newText.length>1024)continue;
      let insert=edit.newText;
      if (item.insertTextFormat===2) {
        insert=insert.replace(/\$\{\d+:([^}]*)\}/g,'$1').replace(/\$\d+/g,'');
        if(/\$\{/.test(insert))continue;
      }
      choices.push({title:item.label, insert, detail:item.detail||'', ...s});
    }
    output=choices.map(c=>c.title+'   '+c.detail).join('\n');
  } else if (mode==='hover') {
    const contents=value?.contents;
    const items=Array.isArray(contents)?contents:[contents];
    output=items.map(s=>typeof s==='string'?s:s?.value||'').join('\n').replace(/^\x60\x60\x60(?:swift)?\s*$/gm,'').trim();
  } else if (mode==='signature') {
    output=(value?.signatures||[]).map(x=>x.label).join('\n');
  } else if (mode==='symbols') {
    const walk=(items,level=0)=>{
      for(const item of items||[]) {
        if(choices.length>=100 || level>15)break;
        location(uris[active],item.selectionRange||item.range,'  '.repeat(level)+item.name);
        walk(item.children,level+1);
      }
    };
    walk(value);
  } else {
    for(const item of (Array.isArray(value)?value:value?[value]:[]).slice(0,100)) {
      location(item.uri||item.targetUri,item.range||item.targetSelectionRange);
    }
  }
  if(!output) output=choices.map(x=>x.title).join('\n');
  return {phase:mode,ok:true,output:output.slice(0,32768),choices,engine:init.serverInfo.name};
}
