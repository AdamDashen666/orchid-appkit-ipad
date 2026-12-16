import {File,OpenFile,wasi as flags} from '@bjorn3/browser_wasi_shim';
import {installStorage,metrics} from './storage.js';
import assert from 'node:assert/strict';
installStorage();
const f=new File(new Uint8Array(0));
const fd=new OpenFile(f);
for (let i=0;i<2000;i++) {
  const data=new Uint8Array(4096);data.fill(i%251);
  assert.equal(fd.fd_write(data).nwritten,4096);
}
assert.equal(f.size,8192000n);
assert.ok(metrics.copies<4*Number(f.size));
for(let i=0;i<2000;i++) assert.equal(fd.fd_pread(1,BigInt(i*4096)).data[0],i%251);
assert.equal(fd.fd_pwrite(new Uint8Array([1,2]),1n).ret,0);
assert.equal(fd.fd_filestat_set_size(3n),0);
assert.equal(fd.fd_seek(4n,flags.WHENCE_SET).ret,0);
fd.fd_write(new Uint8Array([5]));
assert.deepEqual(Array.from(f.data),[0,1,2,0,5]);
assert.equal(fd.fd_pwrite(new Uint8Array([0]),300000000n).ret,flags.ERRNO_FBIG);
console.log('ORCHID_STORAGE_PASS',metrics);
