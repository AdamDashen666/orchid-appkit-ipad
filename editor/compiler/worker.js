import {createEngine, unpack} from './engine.js';
const waiting=new Map();
const send=data=>self.postMessage(data);
let stage='startup';
let generated=null;
const engine=createEngine({
  onBinary:bytes=>{generated=bytes;},
  progress:s=>{stage=s.phase;send({type:'progress',...s});},
  load:async name=>{
    const bytes=await new Promise((resolve,reject)=>{
      waiting.set(name,{resolve,reject});
      send({type:'request',name});
    });
    return unpack(name,bytes);
  }
});
let busy=false;
self.onmessage=async event=>{
  const {type,name,bytes,task}=event.data;
  if (type==='asset') {
    waiting.get(name)?.resolve(bytes);
    waiting.delete(name);
  } else if (type==='task' && !busy) {
    busy=true;
    try {
      generated=null;
      const res=await engine.build(task);
      if (task.mode==='build' && res.ok && generated) {
        if (generated.byteLength>96*1024*1024) throw Error('生成的程序超过 96 MiB');
        const data=generated.slice();
        self.postMessage({type:'export',res,bytes:data},[data.buffer]);
      } else send({type:'result',res});
    } catch(e) {
      send({type:'failure',msg:stage+': '+String(e.message||e)});
    } finally { busy=false;generated=null; }
  }
};
send({type:'ready'});
