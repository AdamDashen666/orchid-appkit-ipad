"""Validate the optional nested resource seals added by a signing tool.
Only Swift Build's eight data-only resource bundles are covered. No executable
file, plist or build specification is removed from resource comparison.
"""
from pathlib import PurePosixPath
import hashlib,plistlib
from check_ipa import require

NAMES=('AndroidPlatform','ApplePlatform','Core','GenericUnixPlatform','QNXPlatform',
       'UniversalPlatform','WebAssemblyPlatform','WindowsPlatform')
PREFIXES=tuple('SwiftBuild_SWB'+n+'.bundle/' for n in NAMES)
SIGNATURE='_CodeSignature/CodeResources'

def validate_envelope(raw,members):
    require(0<len(raw)<=524288,'invalid resource envelope size')
    doc=plistlib.loads(raw)
    require(isinstance(doc,dict) and set(doc)=={'files','files2','rules','rules2'} and
            all(isinstance(a,dict) and a for a in doc.values()),'unexpected nested resource envelope')
    for key in ('rules','rules2'):
        rules=doc[key]
        require(len(rules)<=48 and all(isinstance(k,str) and 1<=len(k)<240 and
                (type(rule) is bool or (isinstance(rule,dict) and set(rule)<={'omit','optional','weight','nested','top'} and
                all(type(v) in (int,float,bool) for v in rule.values()))) for k,rule in rules.items()),
                'unexpected resource rules')
    require(set(doc['files'])==set(members) and set(doc['files2'])==set(members)-{'Info.plist'},
            'nested resource inventory mismatch')
    for name,data in members.items():
        old=doc['files'][name]
        optional=isinstance(old,dict)
        if optional:
            require(set(old)=={'hash','optional'} and old['optional'] is True,'bad optional resource record')
            old=old['hash']
        require(old==hashlib.sha1(data).digest(),'legacy resource digest differs')
        if name!='Info.plist':
            entry=doc['files2'][name]
            expected={'hash2':hashlib.sha256(data).digest()}
            if optional:expected['optional']=True
            require(isinstance(entry,dict) and entry==expected and ('optional' not in entry or entry['optional'] is True),
                    'nested resource SHA-256 differs')

def verified_resources(hashes,read):
    """Called only after the outer CodeDirectory and every SHA-256 have been checked."""
    candidates={n for n in hashes if n.startswith('SwiftBuild_') and '/_CodeSignature/' in n}
    if not candidates:return hashes
    require(candidates=={prefix+SIGNATURE for prefix in PREFIXES},'unexpected resource seal set')
    count=0
    for prefix in PREFIXES:
        name=prefix+SIGNATURE
        members={}
        for key in hashes:
            if key==name or not key.startswith(prefix):continue
            rel=key[len(prefix):]
            require(rel=='Info.plist' or PurePosixPath(rel).suffix in ('.strings','.xcspec','.xcbuildrules'),
                    'unknown file in resource bundle')
            data=read(key)
            require(hashes[key]==hashlib.sha256(data).hexdigest(),'changed data before seal verification')
            members[rel]=data
            if rel.endswith('.xcspec'):count+=1
        require('Info.plist' in members,'missing resource metadata')
        info=plistlib.loads(members['Info.plist'])
        require('CFBundleExecutable' not in info and info.get('CFBundlePackageType')=='BNDL' and
                info.get('CFBundleName')==prefix[:-8] and info.get('CFBundleSupportedPlatforms')==['iPhoneOS'] and
                info.get('CFBundleIdentifier')=='swift-build.'+prefix[len('SwiftBuild_'):-8]+'.resources',
                'unrecognized data-only Swift Build bundle')
        raw=read(name)
        require(hashlib.sha256(raw).hexdigest()==hashes[name],'resource seal changed')
        validate_envelope(raw,members)
    require(count==132,'missing Swift Build rule')
    return {k:v for k,v in hashes.items() if k not in candidates}
