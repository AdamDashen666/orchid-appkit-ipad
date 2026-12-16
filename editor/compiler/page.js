// A file-origin WKWebView, one cancellable local Worker at a time. The native
// app is the only source of assets. No network fetches or source evaluation.
'use strict';
const post=m=>window.webkit.messageHandlers.orchid.postMessage(m);
let job=0, thread=null, active=null, ready=false, attempts=0, uses=0;
function drop() {
  if(thread) {
    thread.onmessage=null; thread.onerror=null;
    if(thread.activeURL) URL.revokeObjectURL(thread.activeURL);
    thread.terminate(); thread=null;
  }
  uses=0;
}
function fail(e) {
  active=null; drop();
  post({type:'failure',id:job,msg:String(e?.message || e).slice(0,2000)});
}
window.addEventListener('error',e=>fail(e.message));
window.addEventListener('unhandledrejection',e=>fail(e.reason));
function expensive(task) {
  return task.mode==='test' || task.files.some(f=>/\b(?:Foundation[A-Za-z]*|CoreFoundation|Testing|Observation)\b|#externalMacro\b/.test(f.content));
}
function submit() {
  uses++;
  thread.postMessage({type:'task',task:active});
}
function spawn() {
  const url=URL.createObjectURL(new Blob([WORKER_SOURCE],{type:'text/javascript'}));
  const w=new Worker(url);
  w.activeURL=url;
  thread=w;
  w.onerror=e=>{ if(w===thread) fail(e.message || 'Web Worker failed'); };
  w.onmessage=async ev=>{
    if(w!==thread) return;
    const m=ev.data;
    const token=job;
    try {
      if(m.type==='ready') {
        URL.revokeObjectURL(url); w.activeURL=null;
        if(!ready) {ready=true;await post({type:'ready',id:0});}
        else if(active) submit();
        return;
      }
      if(m.type==='request') {
        if(!Object.hasOwn(SIZES,m.name)) throw Error('未知资源');
        const data=new Uint8Array(SIZES[m.name]);
        for(let offset=0;offset<data.length;) {
          const payload=await post({type:'asset',name:m.name,offset,id:token});
          if(w!==thread || token!==job) return;
          const block=atob(payload);
          if(!block.length || block.length>data.length-offset) throw Error('资源块无效');
          for(let j=0;j<block.length;j++) data[offset+j]=block.charCodeAt(j);
          offset+=block.length;
        }
        w.postMessage({type:'asset',name:m.name,bytes:data},[data.buffer]);
        return;
      }
      // A compile-stage allocation error can be retried once without repeating a
      // program, app export or test. Errors from a running program are final.
      if(m.type==='result' && !m.res.ok && m.res.phase==='compile' &&
          /LLVM ERROR: out of memory/i.test(m.res.error) && attempts===0) {
        attempts++;
        drop();
        await post({type:'progress',id:token,phase:'recycle',detail:'memory-retry',ms:0});
        if(active && token===job) spawn();
        return;
      }
      if(m.type==='export') {
        for(let i=0;i<m.bytes.length;i+=393216) {
          const end=Math.min(i+393216,m.bytes.length);
          let block='';
          for(let j=i;j<end;j+=16384) block+=String.fromCharCode(...m.bytes.subarray(j,Math.min(j+16384,end)));
          await post({type:'chunk',offset:i,id:token,payload:btoa(block)});
          if(w!==thread || token!==job) return;
        }
      }
      if(m.type==='result' || m.type==='export') {
        const retire=expensive(active) || uses>=4 || attempts>0;
        active=null;
        if(retire) drop();
        await post({type:'result',id:token,res:m.res});
        return;
      }
      await post({...m,id:token});
    } catch(e) { if(token===job) fail(e); }
  };
}
window.dispatchBuild=(task,id)=>{
  if(active) throw Error('已有任务');
  job=id;
  active=task;
  attempts=0;
  if(uses && expensive(task)) drop();
  if(!thread) {
    post({type:'progress',id,phase:'recycle',detail:task.mode,ms:0});
    spawn();
  } else submit();
};
spawn();
