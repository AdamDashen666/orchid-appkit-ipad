"""Read the supported subset of DER code entitlements. No profile generation or trust decisions.
Context: Apple TN3125, TN3126. Format cross-checked with apple-platform-rs plist_der.
Unsupported formats produce an error, never an empty permission set.
"""
import plistlib
def expect(ok,message):
    if not ok:raise ValueError('entitlements: '+message)
def parse_der(data):
    expect(isinstance(data,bytes) and 2<=len(data)<=1048576,'unexpected DER size')
    budget=16384
    def read(at,end,depth):
        nonlocal budget
        budget-=1
        expect(budget>=0 and depth<30 and at+2<=end,'DER bounds')
        tag,length=data[at:at+2]
        at+=2
        if length>=128:
            n=length&127
            expect(1<=n<=4 and at+n<=end and data[at]!=0,'invalid DER length')
            length=int.from_bytes(data[at:at+n],'big')
            at+=n
            expect(length>=128,'nonminimal DER length')
        stop=at+length
        expect(stop<=end,'short DER value')
        if tag in (0x70,0xb0,0x30,0x31):
            values=[]
            while at<stop:
                t,v,at=read(at,stop,depth+1)
                values.append((t,v))
            if tag==0x70:
                expect(not depth and len(values)==2 and values[0]==(2,1) and values[1][0]==0xb0,'unsupported container')
                value=values[1][1]
            elif tag==0x30:
                value=[v for t,v in values]
            else:
                value={}
                for t,pair in values:
                    expect(t==0x30 and len(pair)==2 and isinstance(pair[0],str) and pair[0] and pair[0] not in value,'malformed or duplicate key')
                    value[pair[0]]=pair[1]
        elif tag==1:
            expect(length==1 and data[at] in (0,255),'bad boolean')
            value=bool(data[at])
        elif tag==2:
            expect(1<=length<=8,'integer length')
            if length>1:expect(not (data[at]==0 and data[at+1]<128 or data[at]==255 and data[at+1]>=128),'nonminimal integer')
            value=int.from_bytes(data[at:stop],'big',signed=True)
        elif tag==12:
            value=data[at:stop].decode('utf-8')
        else:raise ValueError('entitlements: unsupported DER tag')
        return tag,value,stop
    tag,result,end=read(0,len(data),0)
    expect(end==len(data) and tag in (0x70,0x31) and type(result) is dict,'unexpected DER root')
    return result
def read_slots(slots):
    xml=der=None
    if 5 in slots:
        expect(slots[5][:4]==bytes.fromhex('fade7171'),'unexpected XML header')
        xml=plistlib.loads(slots[5][8:])
        expect(type(xml) is dict,'expected a dictionary')
    if 7 in slots:
        expect(slots[7][:4]==bytes.fromhex('fade7172'),'unexpected DER header')
        der=parse_der(slots[7][8:])
    if der is not None and xml is not None:
        expect(plistlib.dumps(der)==plistlib.dumps(xml),'XML/DER mismatch')
    return der if der is not None else (xml or {})
