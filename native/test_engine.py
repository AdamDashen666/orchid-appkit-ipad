"""Local controls for the compiler ABI reader. No execution of the input library."""
import sys,struct,tempfile,zipfile,hashlib
from pathlib import Path
from engine import engine,from_source,NAME,DIGEST
from engine_inspect import inspect,ABI
from retag import commands

def reject(reason,func):
    try:func()
    except ValueError as error:
        assert reason in str(error),error
        print("REJECTED",reason)
        return
    raise AssertionError(reason)

def test(p):
    b=engine(p)
    expected=inspect(b)
    def altered(offset,size,new,reason):
        old=b[offset:offset+size]
        try:
            b[offset:offset+size]=new
            reject(reason,lambda:inspect(b))
        finally:b[offset:offset+size]=old
    for c,x,n in commands(b):
        if c==2:
            pos,count,strings,size=struct.unpack_from('<4I',b,x+8)
            for i in range(count):
                offset=pos+16*i
                k=struct.unpack_from('<I',b,offset)[0]
                if b[strings+k:strings+k+len(ABI[0])]==ABI[0]:
                    altered(offset+4,1,b'\x01','defined external')
                    altered(offset+8,8,struct.pack('<Q',expected["abi"][ABI[0].decode()]+4),'export and nlist disagree')
                    break
            else:raise AssertionError('missing ABI')
        if c==0x80000033:
            altered(x+12,4,struct.pack("<I",1),'terminal outside trie')
        if c==0x32:altered(x+8,4,struct.pack('<I',7),'wrong compiler platform')
        if c==12:altered(x+24,1,b'X','unexpected compiler dependencies')
    assert hashlib.sha256(b).hexdigest()==DIGEST
    reject('known prebuilt',lambda:from_source(p,DIGEST))
    reject('source engine checksum',lambda:from_source(p,'0'*64))
    with tempfile.TemporaryDirectory() as name:
        zf=Path(name)/'bad.zip'
        with zipfile.ZipFile(zf,'w') as arc:
            arc.writestr(NAME,b'x')
            arc.writestr('extra','')
        reject('unexpected source archive',lambda:from_source(zf,'0'*64))
    print('ENGINE_CONTROLS_PASS')
if __name__=='__main__':test(Path(sys.argv[1]))
