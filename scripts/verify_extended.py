"""Offline replay of optional original-entry, loader, compiler and diagnostic evidence."""
from pathlib import Path
import json, csv, sys, hashlib, tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'host'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'native'))
from check_ipa import require
from compare_signing import snapshot
import verify_entry,verify_preflight,verify_own,verify_check,test_check,test_runtime,test_diagnostic,verify_rebuild

def equivalent(a,b):
    require(a.is_file() and b.is_file() and a.stat().st_size==b.stat().st_size and
        hashlib.sha256(a.read_bytes()).digest()==hashlib.sha256(b.read_bytes()).digest(),'files differ '+a.name)

def verify(root,emulate=False):
    base=root/'Evidence'
    manifest=json.loads((base/'Additional-runs.json').read_bytes())
    with tempfile.TemporaryDirectory() as folder:
        scratch=Path(folder)
        for group,observations in manifest.items():
            require((base/group).is_dir() and observations,'empty evidence group')
            require({p.name for p in (base/group).iterdir() if p.is_dir()}==set(observations),'input inventory changed')
            for name,item in observations.items():
                job=item['run']
                require(job.isdecimal() and item['digest'].startswith('sha256:') and len(item['digest'])==71,'unidentified run')
                run=json.loads((base/'Runs'/('run-'+job+'.json')).read_bytes())
                require(run['headSha']==item['sha'] and item['workflowConclusion']==run['conclusion'] and
                    run['url'].endswith('/actions/runs/'+job),'source or status mismatch')
                results=[v['conclusion'] for v in run['jobs'] if v['name']==item['job']]
                require(results==['success'] and item['jobResult']=='success','unverified job')
                print('EVIDENCE_JOB',name,job,'job',results[0],'workflow',run['conclusion'] or 'not final when downloaded')
        for group in ['Entry','Window']:
            if group not in manifest:continue
            target=scratch/(group+'.csv')
            verify_entry.export(base/group,base/'Install-Controls',target,full=group=='Entry')
            equivalent(target,base/group/'summary.csv')
        if 'Preflight' in manifest:
            graph=base/'Closure' if 'Closure' in manifest else None
            verify_preflight.run(base/'Preflight',base/'Install-Controls',scratch/'observations.csv',True,graph,base/'Loader')
            for file in scratch.glob('observations*.csv'):equivalent(file,base/'Preflight'/file.name)
            test_runtime.test(base)
        if 'Own' in manifest:
            verify_own.export(base/'Own',scratch/'results.csv')
            equivalent(scratch/'results.csv',base/'Own/results.csv')
        if 'Archive' in manifest:
            from verify_sheets import inspect
            systems=set()
            for name in manifest['Archive']:
                case=base/'Archive'/name
                inspect(case,base/'Images')
                systems.add(json.loads((case/'selected.json').read_bytes())['runtime'])
            require(systems=={'26.2','26.5','27.2'},'missing compiled-menu runtime')
            equivalent(base/'Archive/Archive-macos-15/StudioArchive-resign.ipa',root/'Compatibility/StudioArchive-resign.ipa')
        if 'Diagnostic' in manifest:
            test_check.test()
            for name in manifest['Diagnostic']:
                case=base/'Diagnostic'/name
                verify_check.pair(case)
                snapshot(case/'OrchidCheck-resign.ipa')
            app=root/'IPA/OrchidCheck-resign.ipa'
            equivalent(base/'Diagnostic/Check-macos-26/OrchidCheck-resign.ipa',app)
            test_diagnostic.test(app)
            text=(base/'Signing/check-resign.log').read_text(encoding='utf8')
            require('LOCAL_RESIGN_FIXTURE_PASS OrchidCheck signed images 3' in text,'missing synthetic signing control')
            require(hashlib.sha256(app.read_bytes()).hexdigest() in (root/'先试签.md').read_text(encoding='utf8'),'wrong diagnostic hash')
        if 'NativeProof' in manifest:
            case=base/'NativeProof/Native-evidence'
            verify_rebuild.verify(case,'6deaefc900086c17b16f359518ca579a9a19f6a02a9516b863606e5e01c9ef39',math=emulate)
            equivalent(case/'OrchidNative-resign.ipa',root/'Compatibility/OrchidNative-resign.ipa')
            log=(base/'NativeProof/rebuild-resign.log').read_text(encoding='utf-8')
            require(log.count('LOCAL_RESIGN_FIXTURE_PASS')==4,'missing compiler signing controls')
        if 'SwiftBuild' in manifest:
            from verify_swbuild import inspect as inspect_build
            from test_swbuild import test as verify_mutations
            for case in manifest['SwiftBuild']:
                folder=base/'SwiftBuild'/case
                inspect_build(folder)
                if (folder/'Orchid-build.json').exists():verify_mutations(folder/'Orchid-build.json')
                if (folder/'OrchidBuild-resign.ipa').exists():
                    equivalent(folder/'OrchidBuild-resign.ipa',root/'IPA/OrchidBuild-resign.ipa')
        import verify_launchers,verify_packages,verify_order
        for group,inspector in [('Launchers',verify_launchers.check),('Packages',verify_packages.check),('Order',verify_order.check)]:
            for name in manifest.get(group,{}):inspector(base/group/name)
        if 'Import' in manifest:
            from verify_handoff import inspect as check_transfer
            editor=base/'Simulator/26.2'
            for name in manifest['Import']:
                check_transfer(base/'Import'/name,editor if (editor/'simulator-sha256.txt').is_file() else None,emulate)
        if 'Picker' in manifest:
            from verify_files import inspect
            cases=sorted(manifest['Picker'])
            for case in cases:inspect(base/'Picker'/case)
            equivalent(base/'Picker'/cases[0]/'StudioFiles-resign.ipa',root/'Compatibility/StudioFiles-resign.ipa')
        print('ADDITIONAL_RUNS_PASS',len(manifest),'groups',sum(map(len,manifest.values())),'jobs')
if __name__=='__main__':verify(Path(sys.argv[1]).resolve())
