"""Check resource-only SwiftPM simulator seals separately from signed framework code."""
from pathlib import Path,PurePosixPath
import sys
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/k) for k in ('scripts','native/swbuild')]
from studio import resource_file,SEALS

def test():
    root='iphonesimulator/SwiftBuild_SWBCore.bundle'
    folder=root+'/_CodeSignature/'
    valid=[(folder+k,max(0,min(12,v))) for k,v in SEALS.items()]+[(root+'/Localizable.strings',67),
          (root+'/zh-Hans.lproj/Errors.strings',113),(root.replace('iphonesimulator','iphoneos')+'/A.xcspec',124)]
    bad=[(folder+k,v+1) for k,v in SEALS.items()]+[
          (folder+'CodeResources',0),(folder+'fake.plist',21),(folder+'CodeDirectory.dylib',10),
          (folder+'metadata/CodeDirectory',8),(folder+'CodeSignature',3),
          (folder.replace('iphonesimulator','iphoneos')+'CodeDirectory',216),
          (folder.replace('SwiftBuild_','Other_')+'CodeDirectory',216),(root+'/Executable',100),
          (root+'/Module.dylib',80),(root+'/Embedded.ipa',80),
          (root+'/nested/_CodeSignature/CodeRequirements',12)]
    for name,size in valid:
        if not resource_file(PurePosixPath(name),size):raise ValueError('false rejection '+name)
    for name,size in bad:
        if resource_file(PurePosixPath(name),size):raise ValueError('unexpected file '+name)
    print('STUDIO_RESOURCE_TESTS',len(valid),len(bad))
if __name__=='__main__':test()
