"""Execute the lab apps' pure leaf-function instructions without UIKit, an iPad or dyld.
Python 3.10+. Optional dependencies: unicorn 2.1.4. No JIT is needed on an iPad.
Only self-built Orchard and Pulse arithmetic is supported.
"""
from pathlib import Path
import ctypes,hashlib,json,struct,sys,zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from retag import commands
from check_ipa import require
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_PROT_READ,UC_PROT_EXEC
from unicorn.arm64_const import UC_ARM64_REG_PC,UC_ARM64_REG_LR,UC_ARM64_REG_W0,UC_ARM64_REG_W1

def body(blob,name):
    sections=[]
    table=None
    platform=None
    for cmd,off,n in commands(blob):
        if cmd==2: table=struct.unpack_from('<4I',blob,off+8)
        if cmd==0x32:platform=struct.unpack_from('<I',blob,off+8)[0]
        if cmd!=0x19:continue
        count=struct.unpack_from('<I',blob,off+64)[0]
        require(72+80*count<=n,'invalid section count')
        for i in range(count):
            s=off+72+80*i
            tag=blob[s:s+16].rstrip(b'\0')
            addr,size,pos=struct.unpack_from('<QQI',blob,s+32)
            if tag==b'__text':
                require(pos+size<=len(blob),'truncated text')
                sections.append((addr,blob[pos:pos+size]))
    require(len(sections)==1 and table and platform in (2,7),'unsupported app')
    address,code=sections[0]
    off,count,strings,length=table
    require(off+count*16<=len(blob) and strings+length<=len(blob),'bad symbol table')
    candidates=[]
    found=[]
    for i in range(count):
        start,kind,sect,flags,value=struct.unpack_from('<IBBHQ',blob,off+i*16)
        if (kind&14)!=14 or not address<=value<address+len(code):continue
        require(start<length,'invalid string offset')
        key=blob[strings+start:blob.index(b'\0',strings+start,strings+length)]
        if key==name.encode():found.append(value)
        candidates.append(value)
    require(len(found)==1,'missing lab function '+name)
    start=found[0]
    limit=min([x for x in candidates if x>start]+[address+len(code),start+256])
    raw=code[start-address:limit-address]
    # These arithmetic routines are leaf functions and use only registers.
    # A separate zero-denominator branch in pulse_percent has its own RET.
    end=max((i+4 for i in range(0,len(raw),4) if raw[i:i+4]==b'\xc0\x03\x5f\xd6'),default=0)
    require(0<end<=256,'no bounded AArch64 RET')
    return raw[:end],platform

def check(archive,product,changed=False):
    name='_orchid_score' if product=='Orchard' else '_pulse_percent'
    with zipfile.ZipFile(archive) as z:
        file=z.getinfo(f'Payload/{product}.app/{product}')
        require(file.file_size<32*2**20,'unexpected application')
        text,platform=body(z.read(file),name)
    machine=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
    machine.mem_map(0x10000,4096,UC_PROT_EXEC|UC_PROT_READ)
    machine.mem_write(0x10000,text)
    examples=[(6,7),(7,7),(5,7),(0,7),(-7,6),(77,-21),(2**30,4),(-2**31,1),(2**31-1,2)]
    if product=='Pulse':examples=[(3,8),(4,8),(0,8),(1,8),(10,8),(3,0),(1,-1),(-2,3),(20000000,100)]
    results=[]
    for a,b in examples:
        expected=ctypes.c_int32(a*b+3).value if changed else max(0,ctypes.c_int32(a*b).value)
        if product=='Pulse':expected=int(a*100/b) if b>0 else 0
        machine.reg_write(UC_ARM64_REG_W0,a & 0xffffffff)
        machine.reg_write(UC_ARM64_REG_W1,b & 0xffffffff)
        machine.reg_write(UC_ARM64_REG_LR,0x10800)
        machine.emu_start(0x10000,0x10800,timeout=200000,count=64)
        require(machine.reg_read(UC_ARM64_REG_PC)==0x10800,'did not return')
        result=ctypes.c_int32(machine.reg_read(UC_ARM64_REG_W0)).value
        require(result==expected,'arithmetic result mismatch')
        results.append([a,b,result])
    print('ARM64_LEAF_PASS',archive.name,name,platform,len(text),'bytes',len(examples),'cases',results[:4])
    return dict(package=archive.name,platform=platform,symbol=name,sha256=hashlib.sha256(text).hexdigest(),bytes=len(text),cases=results)

def verify(folder):
    checks=[('Orchard-01.ipa','Orchard',False),('Orchard-02.ipa','Orchard',False),
            ('Orchard-03.ipa','Orchard',True),('Pulse-01.ipa','Pulse',False),
            ('Orchard-resign.ipa','Orchard',False),('Updated-resign.ipa','Orchard',True),
            ('Pulse-resign.ipa','Pulse',False),('Orchard.sim.zip','Orchard',False),
            ('Orchard-03.sim.zip','Orchard',True),('Pulse-01.sim.zip','Pulse',False)]
    data=[]
    for filename,product,changed in checks:
        row=check(folder/filename,product,changed)
        require(row['platform']==(7 if filename.endswith('.zip') else 2),'wrong target')
        data.append(row)
    require(data[0]['sha256']==data[1]['sha256']==data[4]['sha256']!=data[2]['sha256'],'wrong rebuild')
    require(data[2]['sha256']==data[5]['sha256'] and data[3]['sha256']==data[6]['sha256'],'resign changed arithmetic')
    print('ARM64_MATH_PASS',sum(len(k['cases']) for k in data),'cases. CPU emulation of pure functions only.')
    return data
if __name__=='__main__':
    results=verify(Path(sys.argv[1]))
    if len(sys.argv)>2:Path(sys.argv[2]).write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8')
