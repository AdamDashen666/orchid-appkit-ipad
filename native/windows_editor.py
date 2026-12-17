"""Match the editor's native/Build.m frontend arguments and native/Archive.m format.
Uses only locally compiled objects and generated metadata, never a reference binary.
"""
from pathlib import Path
import struct,zlib,re

def cc1(triple,source,output):
    return ['-cc1','-triple',triple,'-emit-obj','-x','objective-c' if source.suffix=='.m' else 'c',
            '-fobjc-runtime=ios-17.0.0','-ffreestanding','-nostdsysteminc','-nobuiltininc','-O1',
            '-o',output,source]

def pack(info,binary,name):
    if not re.fullmatch('[A-Za-z][A-Za-z0-9]{0,39}',name) or not 0<len(info)<=65536 or not 0<len(binary)<=32*1024**2:
        raise ValueError('unexpected input')
    payload=bytearray()
    central=bytearray()
    for part,data,permissions in [('Info.plist',info,0o100644),(name,binary,0o100755)]:
        path=('Payload/'+name+'.app/'+part).encode()
        shared=struct.pack('<5H3I2H',20,0x800,0,0,0x21,zlib.crc32(data),len(data),len(data),len(path),0)
        central.extend(struct.pack('<IH',0x02014b50,0x0314)+shared+struct.pack('<HHHII',0,0,0,permissions<<16,len(payload))+path)
        payload.extend(struct.pack('<I',0x04034b50)+shared+path+data)
    return bytes(payload+central+struct.pack('<I4HIIH',0x06054b50,0,0,2,2,len(central),len(payload),0))

def package(bundle,dest):
    bundle=Path(bundle)
    data=pack((bundle/'Info.plist').read_bytes(),(bundle/bundle.stem).read_bytes(),bundle.stem)
    with dest.open('xb') as f:f.write(data)
