"""Enable the upstream iOS link cleanup on a macOS host too. Never edit the pinned input."""
from pathlib import Path
import argparse,json,hashlib,shlex,shutil,subprocess
BINDINGS=['_xtool_'+x for x in ['swift_frontend_run','clang_frontend_run','lld_macho_run','compiler_engine_version']]
RULE='if(CMAKE_SYSTEM_NAME STREQUAL "iOS" AND CMAKE_HOST_SYSTEM_NAME STREQUAL "Linux")'

def require(ok,msg):
    if not ok: raise RuntimeError(msg)

def copy_source(root):
    vendor=Path(__file__).resolve().parent
    lock=json.loads((vendor/'xtool-source.json').read_bytes())['sha256']
    for name,h in lock.items():
        require(hashlib.sha256((vendor/'xtool'/name).read_bytes()).hexdigest()==h,'changed input '+name)
    stage=root/'apple-engine'
    shutil.copytree(vendor/'xtool/CompilerEngine',stage,dirs_exist_ok=True)
    cmake=stage/'CMakeLists.txt'
    data=cmake.read_text()
    require(data.count(RULE)==2 and data.index(RULE)<data.index('string(REPLACE "-Wl,-z,defs"'),'upstream cleanup changed')
    # Keep the Linux-only ld64.lld selection isolated. Never enable it on Darwin.
    data=data.replace(RULE,'if(CMAKE_SYSTEM_NAME STREQUAL "iOS")',1)
    data+='''
# The only API exposed to the mobile editor is the four-function C interface.
set_target_properties(XToolCompilerEngine PROPERTIES
  MACOSX_RPATH ON
  BUILD_WITH_INSTALL_NAME_DIR ON
  INSTALL_NAME_DIR "@rpath")
target_link_options(XToolCompilerEngine PRIVATE
  "-Wl,-undefined,error" "-Wl,-dead_strip"
  "-Wl,-exported_symbols_list,$DOLLAR{CMAKE_CURRENT_SOURCE_DIR}/mobile-exports.txt")
'''.replace('$DOLLAR','$')
    cmake.write_text(data)
    (stage/'mobile-exports.txt').write_text('\n'.join(BINDINGS)+'\n')
    print('DARWIN_ENGINE_CMAKE',hashlib.sha256(cmake.read_bytes()).hexdigest())

def check_command(line):
    args=shlex.split(line)
    require('-dynamiclib' in args and any(x.endswith('/libXToolCompilerEngine.dylib') for x in args),'unrelated link command')
    for item in args:
        require(item not in ('-lrt','-z','-fuse-ld=lld') and '-Wl,-z,' not in item,'unexpected non-Apple linker switch '+item)
        require('dynamic_lookup' not in item and 'undefined,suppress' not in item,'missing strict references')
    require('-Wl,-undefined,error' in args and '-Wl,-dead_strip' in args,'missing Mach-O flags')
    require(any(x.startswith('-Wl,-exported_symbols_list,') and x.endswith('/mobile-exports.txt') for x in args),'missing ABI export list')
    require('@rpath/libXToolCompilerEngine.dylib' in args,'unexpected install name')
    return {'archives':sum(x.endswith('.a') for x in args),'linkOptions':[x.split('/')[-1] for x in args if x.startswith(('-Wl,','-l','@rpath/'))]}

def review(root):
    commands=subprocess.check_output(['ninja','-C',str(root/'build-ios'),'-t','commands','XToolCompilerEngine'],text=True)
    info=check_command(commands.strip().splitlines()[-1])
    require(info['archives']>60,'unexpected static dependency count')
    print('DARWIN_MACHO_PLAN',info)
    Path('out/link-plan.json').write_text(json.dumps(info,indent=2)+'\n')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('task',choices=['copy','check'])
    p.add_argument('root',type=Path)
    a=p.parse_args()
    (copy_source if a.task=='copy' else review)(a.root)
