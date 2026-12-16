"""Bounded parsing tests with small synthetic code slots. No signing material."""
import plistlib,struct
from entitlements import parse_der,read_slots
from check_ipa import signature_slots
from test_signing import denied

def tlv(tag,data):
    n=len(data)
    assert n<256
    return bytes([tag])+(bytes([n]) if n<128 else bytes([129,n]))+data

def pair(key,data):
    return tlv(48,tlv(12,key.encode())+data)

def wrap(data):
    return tlv(0x70,bytes.fromhex('020101')+tlv(0xb0,data))

def blob(magic,data):
    return struct.pack('>II',magic,8+len(data))+data

def codeslots():
    key='get-task-allow'
    truth=bytes.fromhex('0101ff')
    element=pair(key,truth)
    text='swift编译'+'a'*98
    part=pair('sample',tlv(48,tlv(12,text.encode())+bytes.fromhex('0201fd')))
    encoded=wrap(element+part)
    expected={key:True,'sample':[text,-3]}
    xml=blob(0xfade7171,plistlib.dumps(expected))
    der=blob(0xfade7172,encoded)
    assert parse_der(encoded)==expected
    assert parse_der(tlv(49,element))=={key:True}
    assert parse_der(wrap(pair('dict',tlv(176,element))))=={'dict':{key:True}}
    for slots in ({5:xml,7:der},{7:der},{5:xml}):
        assert read_slots(slots)==expected
    assert read_slots({})=={}
    for data,reason in [
        (encoded+b'X','unexpected DER root'),(encoded[:-1],'short DER'),(b'\x70\x80','invalid DER length'),
        (b'\x31\x81\x00','invalid DER length'),(b'\x31\x81\x01X','nonminimal DER length'),
        (b'\x05\x00','unsupported DER tag'),(wrap(element+element),'duplicate key'),
        (wrap(pair('a',bytes.fromhex('010101'))),'bad boolean'),
        (wrap(pair('x',bytes.fromhex('02020001'))),'nonminimal integer'),
        (wrap(tlv(48,truth)),'malformed'),(b'\x31\x00'+b'\0'*1048576,'unexpected DER size'),
        (tlv(112,bytes.fromhex('020102b000')),'unsupported container')]:
        denied(lambda:parse_der(data),reason)
    depth=truth
    for _ in range(35):depth=tlv(48,depth)
    denied(lambda:parse_der(wrap(pair('level',depth))),'DER bounds')
    for altered in ({key:1,'sample':[text,-3]},{key:False,'sample':[text,-3]},{}):
        denied(lambda:read_slots({5:blob(0xfade7171,plistlib.dumps(altered)),7:der}),'XML/DER mismatch')
    denied(lambda:read_slots({5:der}),'unexpected XML header')
    denied(lambda:read_slots({7:xml}),'unexpected DER header')
    cd=blob(0xfade0c02,bytes(40))
    def table(tag,rel):
        return struct.pack('>7I',0xfade0cc0,28+len(cd)+len(xml),2,0,28,tag,rel)+cd+xml
    good=table(5,28+len(cd))
    assert signature_slots(good,0,len(good))=={0:cd,5:xml}
    for buf,reason in [(table(0,28+len(cd)),'duplicate'),(table(7,28),'overlapping'),
                       (table(5,len(good)+32),'offset'),(good[:12],'invalid signature')]:
        denied(lambda:signature_slots(buf,0,len(buf)),reason)
    print('CODE_ENTITLEMENTS_PASS XML, DER, type consistency, table bounds and negative controls')

if __name__=='__main__':codeslots()
