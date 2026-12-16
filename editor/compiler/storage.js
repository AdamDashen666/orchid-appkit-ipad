// File capacity is separate from its logical length. Avoid copying the entire
// object/PCM after every 4 KiB write. Only applied inside the private worker.
import {OpenFile,wasi as errno} from '@bjorn3/browser_wasi_shim';
const backing=new WeakMap();
const MAX=192*1024*1024;
export const metrics={writes:0,copies:0,bytes:0};
export function installStorage() {
  function write(bytes,offset) {
    if (this.file.readonly) return {ret:errno.ERRNO_BADF,nwritten:0};
    if (offset<0n || offset>BigInt(MAX-bytes.byteLength))return {ret:errno.ERRNO_FBIG,nwritten:0};
    const file=this.file, start=Number(offset), end=start+bytes.byteLength;
    let buf=backing.get(file);
    if (!buf || buf.buffer!==file.data.buffer) {
      if (end<=file.data.byteLength) {
        file.data.set(bytes,start);
        return {ret:0,nwritten:bytes.byteLength};
      }
      buf=null;
    }
    if (!buf || buf.length<end) {
      const last=file.data;
      const capacity=Math.min(MAX,Math.max(end,4096,last.length+Math.ceil(last.length/2)));
      buf=new Uint8Array(capacity);
      buf.set(last); backing.set(file,buf);
      metrics.copies+=last.length;
    }
    buf.set(bytes,start);
    file.data=buf.subarray(0,Math.max(end,file.data.length));
    metrics.writes++;metrics.bytes+=bytes.byteLength;
    return {ret:0,nwritten:bytes.byteLength};
  }
  OpenFile.prototype.fd_pwrite=write;
  OpenFile.prototype.fd_write=function(bytes) {
    const result=write.call(this,bytes,this.file_pos);
    this.file_pos+=BigInt(result.nwritten);
    return result;
  };
  OpenFile.prototype.fd_pread=function(size,offset) {
    const pos=Number(offset);
    return {ret:0,data:this.file.data.subarray(pos,pos+size)};
  };
  OpenFile.prototype.fd_read=function(size) {
    const result=this.fd_pread(size,this.file_pos);
    this.file_pos+=BigInt(result.data.length);return result;
  };
}
