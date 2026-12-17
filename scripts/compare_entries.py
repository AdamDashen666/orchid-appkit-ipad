"""Check the two Orchid releases' ARM64 call stubs, pointer slots and independent Mac builds.

This checks the specific layout and release files bundled with this project. It never
executes the inputs or rewrites any file. It is not a general-purpose Mach-O verifier.
"""
from pathlib import Path
import struct,sys,zipfile
from retag import commands

def check(value,message):
    if not value:raise ValueError(message)
def word(buf,p):return struct.unpack_from('<I',buf,p)[0]
def quad(buf,p):return struct.unpack_from('<Q',buf,p)[0]
def cstr(buf,p):return buf[p:buf.index(0,p)].decode('utf8')
def command(buf,kind):
    p,=[p for cmd,p,n in commands(buf) if cmd==kind]
    return p
def section(buf,name):
    hits=[]
    for kind,p,n in commands(buf):
        if kind!=0x19:continue
        check(n==72+80*word(buf,p+64),'invalid section count')
        for off in range(p+72,p+n,80):
            if cstr(buf,off)==name:hits.append(off)
    s,=hits
    return quad(buf,s+32),word(buf,s+48),quad(buf,s+40),word(buf,s+68),word(buf,s+72)

def entry(buf,ordinal):
    # A call to objc_msgSend can be represented by more than one pointer slot.
    sym=command(buf,2)
    indirect=command(buf,11)
    check(ordinal<word(buf,indirect+60),'indirect table out of range')
    i=word(buf,word(buf,indirect+56)+4*ordinal)
    check(i<word(buf,sym+12),'not an external symbol')
    loc=word(buf,sym+8)+16*i
    string=cstr(buf,word(buf,sym+16)+word(buf,loc))
    return i,string,buf[loc+7]

def lookup(buf,index):
    vm,off,length,first,_=section(buf,'__got')
    check(0<=index<length//8,'pointer slot out of range')
    indirect=entry(buf,first+index)
    value=quad(buf,off+index*8)
    base=word(buf,command(buf,0x80000034)+8)
    version,starts,imports,strings,count,fmt,compressed=struct.unpack_from('<7I',buf,base)
    check((version,fmt,compressed)==(0,1,0),'different chained import layout')
    table=base+starts
    segments=[p for c,p,n in commands(buf) if c==0x19]
    check(word(buf,table)==len(segments),'incorrect segment count')
    # Walk the actual page chain to the slot. Require a zero-addend 64-bit binding.
    segment,=[i for i,p in enumerate(segments) if quad(buf,p+24)<=vm<quad(buf,p+24)+quad(buf,p+32)]
    record=table+word(buf,table+4+segment*4)
    size,page,kind,offset,_,pages=struct.unpack_from('<IHHQIH',buf,record)
    check(kind==6 and size>=22+2*pages and page==16384 and offset==off,'unexpected fixup segment')
    pos=off+index*8
    page_index=(pos-offset)//page
    check(page_index<pages,'missing page')
    begin=struct.unpack_from('<H',buf,record+22+page_index*2)[0]
    check(begin<page,'unexpected page starts')
    at=offset+page_index*page+begin
    while at<pos:
        step=(quad(buf,at)>>51)&4095
        check(step>0,'unreachable slot')
        at+=4*step
    row=value&0xffffff
    check(at==pos and value>>63==1 and not ((value>>24)&0x7ffffff) and row<count,'wrong binding')
    imp=word(buf,base+imports+row*4)
    number=imp&255
    names=[cstr(buf,p+word(buf,p+8))for c,p,n in commands(buf) if c in (12,0x80000018)]
    check(0<number<=len(names) and not (imp&256),'bad provider')
    name=cstr(buf,base+strings+(imp>>9))
    check((name,number)==indirect[1:],'indirect and chained symbol tables disagree')
    return indirect[0],name,names[number-1],row

def pointer(buf,site,pc):
    # Decode precisely the ADRP X16, LDR X16,[X16,...], BR X16 triplet.
    a,l,b=struct.unpack_from('<3I',buf,site-4)
    check((a&0x9f00001f)==0x90000010 and (l&0xffc003ff)==0xf9400210 and b==0xd61f0200,
          'not the expected ARM64 stub')
    delta=((a>>5)&0x7ffff)*4+((a>>29)&3)
    if delta>=1<<20:delta-=1<<21
    addr=(pc&~4095)+delta*4096+8*((l>>10)&4095)
    vm,off,n,_,_=section(buf,'__got')
    check(vm<=addr<vm+n and (addr-vm)%8==0,'not a GOT slot')
    return (addr-vm)//8

def boundary(buf):
    c=command(buf,0x1d)
    start=word(buf,c+8)
    check(start+word(buf,c+12)==len(buf),'unexpected signature range')
    return start

def differences(first,second):
    bound=boundary(first)
    check(bound==boundary(second),'different data lengths')
    uid=command(first,0x1b)
    check(command(second,0x1b)==uid and first[uid+8:uid+24]!=second[uid+8:uid+24],'unexpected UUID')
    allowed=[(uid+8,uid+24)]
    counts={}
    for name,increment,index,slots in [('__stubs',12,4,(469,470)),('__objc_stubs',32,12,(470,469))]:
        a=section(first,name)
        check(a==section(second,name),'different section geometry')
        vm,off,n,base,stride=a
        check(n%increment==0 and stride in (0,increment),'different stub width')
        total=0
        for k in range(0,n,increment):
            pos=off+k+index
            if first[pos:pos+4]==second[pos:pos+4]:continue
            check(tuple(pointer(f,pos,vm+k+index-4) for f in (first,second))==slots,'different references')
            if name=='__stubs':
                check(entry(first,base+k//stride)==entry(second,base+k//stride)==(94718,'_objc_msgSend',6),
                      'wrong stub symbol')
            allowed.append((pos,pos+4))
            total+=1
        counts[name]=total
    check(counts=={'__stubs':1,'__objc_stubs':461},'different call stub results')
    start=0
    for lo,hi in sorted(allowed):
        check(start<=lo<hi<=bound and first[start:lo]==second[start:lo],'other pre-signature bytes differ')
        start=hi
    check(first[start:bound]==second[start:bound],'unexpected data difference')
    return counts

def compare_mac(mac,other):
    # Compare the packaged Mac client against the independent Mac build, before signing data.
    end=boundary(mac)
    check(end==boundary(other),'different signature offsets')
    link,=[p for c,p,n in commands(mac) if c==25 and cstr(mac,p+8)=='__LINKEDIT']
    code=command(mac,0x1d)
    ranges=[(link+32,link+40),(link+48,link+56),(code+12,code+16)]
    at=0
    for lo,hi in ranges:
        check(mac[at:lo]==other[at:lo],'other Mac header bytes differ')
        at=hi
    return mac[at:end]==other[at:end]

def read(p,member):
    with zipfile.ZipFile(p) as z:return z.read(member)
def run(root):
    apps=[]
    controls=[]
    macs=[]
    for base,rel in [('','IPA/Orchid-resign.ipa'),('Update','Update/Orchid-0.15.3-resign.ipa')]:
        folder=root/'Evidence'/base
        phone=read(root/rel,'Payload/Orchid.app/Orchid')
        mac=read(folder/'Editor/Orchid-mac.zip','Orchid.app/Contents/MacOS/Orchid')
        canonical=(folder/'Rebuild/Orchid-canonical').read_bytes()
        virtual=(folder/'Rebuild/Orchid-virtual').read_bytes()
        check(canonical==virtual,'remapping did not reproduce the Mac file')
        end=boundary(phone)
        check(end==boundary(mac) and phone[16384:end]==mac[16384:end],'contents outside header differ')
        for client in [phone,mac,canonical]:
            for i in [469,470]:
                check(lookup(client,i)==(94718,'_objc_msgSend','/usr/lib/libobjc.A.dylib',58),
                      'different pointer destinations')
        macs.append(mac)
        controls.append(canonical)
        apps.append(phone)
    counts=differences(*apps)
    check(differences(*macs)==counts and controls[0]==controls[1] and compare_mac(macs[1],controls[1]),
          'unexpected independent comparison')
    print('ORCHID_STUBS_PASS',counts,'same import _objc_msgSend, slots 469 and 470, entry 58')
    print('ORCHID_MAC_INPUT_PASS build 27, bytes after first 16 KiB until signature',end-16384)
if __name__=='__main__':run(Path(sys.argv[1]))
