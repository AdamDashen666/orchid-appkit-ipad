"""Static metadata comparison for the four unstripped AppKitShim builds in this release.
Only the known arm64 layout of these self-built binaries is accepted. No code is loaded.
"""
import argparse,csv,hashlib,json,re,struct,zipfile
from pathlib import Path
from retag import commands

BASE='Frameworks/AppKitShim.framework/AppKitShim'
ALERT={'-[NSAlert alertStyle]':('q16@0:8','Q16@0:8'),
       '-[NSAlert setAlertStyle:]':('v24@0:8q16','v24@0:8Q16')}
def require(value,reason):
    if not value:raise ValueError(reason)
def sha(raw):return hashlib.sha256(raw).hexdigest()

def inspect(buf,target):
    methods,other=method_tables(buf,target,200000,500000)
    require(len(methods)==498 and len(other)==209,'incomplete methods')
    return methods,other

def method_tables(buf,target,minimum,maximum):
    require(minimum<len(buf)<maximum and target in (2,7),'unsupported AppKitShim input')
    def get(fmt,i):
        require(0<=i<=len(buf)-struct.calcsize('<'+fmt),'truncated field')
        return struct.unpack_from('<'+fmt,buf,i)
    def string(k,end):
        require(0<k<end<=len(buf),'string bounds')
        pos=buf.find(b'\0',k,end)
        require(pos>=k,'unterminated string')
        return buf[k:pos].decode('utf8')
    sections={}
    wanted={'__objc_methlist','__objc_selrefs','__objc_methname','__objc_methtype','__text'}
    tables=[]
    platforms=[]
    for c,p,n in commands(buf):
        if c==0x32:platforms.append(get('I',p+8)[0])
        if c==2:tables.append(get('IIII',p+8))
        if c!=0x19:continue
        count=get('I',p+64)[0]
        require(n==72+count*80,'wrong section table size')
        for i in range(count):
            sub,seg,addr,size,off=get('16s16sQQI',p+72+80*i)
            name=sub.rstrip(b'\0').decode('ascii')
            if name not in wanted:continue
            require(name not in sections and 0<addr==off<len(buf) and 0<size<=len(buf)-off,'different file layout')
            sections[name]=(off,off+size)
    require(platforms==[target] and set(sections)==wanted and len(tables)==1,'wrong platform, sections or symbols')
    intervals=sorted(sections.values())
    require(all(a[1]<=b[0] for a,b in zip(intervals,intervals[1:])),'overlapping sections')
    def bound(key,p,size=1):
        start,end=sections[key]
        require(start<=p<=end-size,'out of range '+key)
        return p
    symoff,number,strings,length=tables[0]
    require(symoff+number*16<=strings and 0<length<=len(buf)-strings and 1<=number<=15000,'bad symbol limits')
    symbols={}
    for n in range(number):
        entry,kind,_,_,address=get('IBBHQ',symoff+n*16)
        name=string(strings+entry,strings+length)
        if not name.startswith(('-[','+[')):continue
        require(kind&0x0e==0x0e and name.endswith(']') and address not in symbols,'ambiguous symbol')
        symbols[bound('__text',address,4)]=name
    p,end=sections['__objc_methlist']
    by_name={}
    descriptions=[]
    while p<end:
        flags=get('I',p)[0]
        if not flags:
            p+=4
            continue
        total=get('I',p+4)[0]
        require(flags==0x8000000c and 0<total<1000 and p+8+12*total<=end,'unknown method list')
        p+=8
        for _ in range(total):
            selector,field,impl=get('iii',p)
            slot=bound('__objc_selrefs',p+selector,8)
            require(slot%8==0,'misaligned selector reference')
            # These two builds only use local unbound pointers to selector strings.
            value=get('Q',slot)[0]
            require(value>>63==0,'external selector')
            text=bound('__objc_methname',value&0xfffffffff)
            sel=string(text,sections['__objc_methname'][1])
            meta=bound('__objc_methtype',p+4+field)
            types=string(meta,sections['__objc_methtype'][1])
            require(sel and types and len(sel)<512 and len(types)<1024,'bad metadata')
            if impl:
                address=bound('__text',p+8+impl,4)
                symbol=symbols.get(address,'')
                require(symbol.endswith(' '+sel+']') and symbol not in by_name,'method name/implementation mismatch')
                by_name[symbol]=types
            else:descriptions.append((sel,types))
            p+=12
    require(p==end and len(symbols)==len(by_name)>0,'incomplete methods')
    return by_name,sorted(descriptions)

def compatible(first,second):
    older,extras=first
    newer,updated=second
    require(first!=second and older.keys()==newer.keys() and extras==updated,'method inventory changed')
    deltas={k:(older[k],newer[k]) for k in older if older[k]!=newer[k]}
    require(deltas==ALERT,'unreviewed method type changes')
    return deltas

def test_inputs(raw,platform):
    def reject(run):
        try:run()
        except (KeyError,ValueError,struct.error):return
        raise AssertionError('changed method input accepted')
    reject(lambda:inspect(raw,7 if platform==2 else 2))
    reject(lambda:inspect(raw[:200000],platform))
    pos=next(p for c,p,n in commands(raw) if c==2)
    sections={raw[q:q+16].rstrip(b'\0').decode():q for c,p,n in commands(raw) if c==0x19
              for q in range(p+72,p+n,80)}
    slot=sections['__objc_methlist']
    start=struct.unpack_from('<I',raw,slot+48)[0]
    offsets=[0,4,pos+12,pos+16,slot+32,slot+40,slot+48,start,start+4,start+8,start+12,start+16]
    for i in offsets:
        edited=bytearray(raw)
        struct.pack_into('<I',edited,i,0x7fffffff)
        reject(lambda:inspect(bytes(edited),platform))
    return len(offsets)+2

def runtime_links(methods,file):
    with file.open(encoding='utf8',newline='') as f:rows=list(csv.DictReader(f))
    require(len(rows)==304,'different runtime selector sample')
    count=0
    names=set()
    for row in rows:
        selector=row['method']
        name=selector[0]+'['+row['simOwner']+' '+selector[1:]+']'
        if name not in methods:continue
        # These reviewed signatures have numerical byte offsets and no array counts.
        actual=methods[name]
        require(not any(s in actual for s in ['[',']','b0']) and
                re.sub('[0-9]+','',actual)==row['sim'].replace(' ',''),'different runtime types for '+name)
        count+=1
        names.add(name)
    require(count==161 and '-[NSAlert setAlertStyle:]' in names,'different runtime matches')
    return count,len(names)

def check(root,destination):
    ev=root/'Evidence'
    update=ev/'Update'
    mapping={}
    output={}
    negatives=0
    for key,ipa,events,csvfile in [
        ('26',root/'IPA/Orchid-resign.ipa',ev/'Editor',ev/'Messages/Messages-xcode-27/messages.csv'),
        ('27',root/'Update/Orchid-0.15.3-resign.ipa',update/'Editor',update/'Messages-xcode-27/messages.csv')]:
        sim=(update/'Simulator'/('AppKitShim-'+key+'.bin')).read_bytes()
        with zipfile.ZipFile(ipa) as z:
            entry=z.getinfo('Payload/Orchid.app/'+BASE)
            require(entry.file_size<500000,'unrecognized shim')
            device=z.read(entry)
        expected=sha(sim)+'  work/iphonesimulator/Payload/Orchid.app/'+BASE
        require((events/'simulator-sha256.txt').read_text().splitlines().count(expected)==1,'wrong simulator framework')
        mapping[key]=inspect(device,2)
        require(mapping[key]==inspect(sim,7),'device and simulator method lists disagree')
        negatives+=test_inputs(device,2)+test_inputs(sim,7)
        methods,descriptions=mapping[key]
        count,names=runtime_links(methods,csvfile)
        print('PACKAGED_METHODS',key,len(methods),'implementations',len(descriptions),'without code',
              count,'runtime pairs',names,'unique implementations')
        output[key]=dict(deviceSHA=sha(device),simSHA=sha(sim),methods=methods,
                         descriptions=descriptions,runtimePairs=count,matchedImplementations=names)
    output['changes']=compatible(mapping['26'],mapping['27'])
    destination.write_text(json.dumps(output,indent=2,sort_keys=True)+'\n',encoding='utf8',newline='\n')
    print('PACKAGED_ALERT_PASS',output['changes'])
    print('PACKAGED_METHOD_NEGATIVES_PASS',negatives)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('json',type=Path)
    a=p.parse_args()
    check(a.root,a.json)
