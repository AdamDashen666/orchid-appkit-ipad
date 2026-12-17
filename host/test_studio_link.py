"""Offline tests of the allow-list, using generated non-executable archive entries."""
import io,os,plistlib,tarfile,tempfile,zipfile
from pathlib import Path
from studio_link import extract, ROOT, PARTS
from link_study import manifest
from install import digest, require

def test():
    original=Path.cwd()
    with tempfile.TemporaryDirectory(prefix='link-test-') as directory:
        try:
            os.chdir(directory)
            for sdk in ['iphoneos','iphonesimulator']:
                device=sdk=='iphoneos'
                for i in range(7):
                    tags=dict(CFBundleExecutable='AppKitShim',CFBundleIdentifier='org.localtest.orchideditor.appkitshim',
                              CFBundleVersion='24',MinimumOSVersion='18.0',CFBundleSupportedPlatforms=['iPhoneOS' if device else 'iPhoneSimulator'])
                    if i==1:tags['CFBundleVersion']='23'
                    if i==2:tags['CFBundleIdentifier']='org.invalid'
                    if i==3:tags['CFBundleSupportedPlatforms']=['MacOSX']
                    if i==4:tags['MinimumOSVersion']='17.0'
                    inputs={ROOT+'Info.plist':plistlib.dumps(tags),ROOT+PARTS[0]:b'fixture',ROOT+PARTS[-1]:b'fixture'}
                    if i==5:inputs[ROOT+'../other']=b'test'
                    p=Path(sdk+str(i))
                    if device:
                        with zipfile.ZipFile(p,'w') as z:
                            for k,b in inputs.items():z.writestr(k,b)
                    else:
                        with tarfile.open(p,'w') as a:
                            for k,b in inputs.items():
                                t=tarfile.TarInfo('work/iphonesimulator/'+k)
                                t.size=len(b)
                                a.addfile(t,io.BytesIO(b))
                    try:binary,origin=extract(sdk,p,digest(p) if i!=6 else 'a'*64)
                    except RuntimeError:require(i!=0,'rejected valid layout')
                    else:require(i==0 and binary.read_bytes()==b'fixture','accepted invalid input')
            for bad in [['_bad"'],['_a','_a'],['_a\n'],['~/path']]:
                try:manifest(bad)
                except RuntimeError:continue
                raise ValueError('accepted invalid symbol table')
        finally:os.chdir(original)
    print('BRIDGE_READER_PASS two archive types, 16 negative controls')
if __name__=='__main__':test()
