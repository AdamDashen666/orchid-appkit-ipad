"""Confirm installation of our own flat iOS fixtures on a newly created simulator."""
from pathlib import Path
import plistlib
from install import run, query_container, digest, require

def install_own(device, app):
    source=Path(app).resolve()
    meta=plistlib.loads((source/'Info.plist').read_bytes())
    bid=meta['CFBundleIdentifier']
    entry=meta['CFBundleExecutable']
    require(bid.startswith('org.localtest.') and Path(entry).name==entry,'not a lab fixture')
    binaries=[Path(entry)]
    for fw in sorted((source/'Frameworks').glob('*.framework')):
        binaries.append(Path('Frameworks')/fw.name/fw.stem)
    before={key:digest(source/key) for key in binaries}
    for attempt,limit in enumerate((210,270),1):
        command=run('xcrun','simctl','install',device,source,timeout=limit)
        print('INSTALL_OWN',bid,attempt,command.returncode,flush=True)
        require(command.returncode in (0,124),'simulator rejected fixture: '+command.stderr[:350])
        raw,state=query_container(device,bid,'app')
        require(state['status']!=124,'install status unknown')
        if state['status']==0:
            observed=Path(raw.stdout.strip()).resolve()
            require(device.casefold() in str(observed).casefold() and observed.is_dir(),'wrong simulator container')
            require(plistlib.loads((observed/'Info.plist').read_bytes())['CFBundleIdentifier']==bid,'installed ID mismatch')
            for key,expected in before.items():
                require(observed in (observed/key).resolve().parents and digest(observed/key)==expected,'installed executable differs')
            print('INSTALL_OWN_CONFIRMED',bid,len(binaries),before[Path(entry)],flush=True)
            return
        require(command.returncode==124 and attempt==1,'installed fixture absent')
        print('INSTALL_OWN_TIMEOUT_AND_ABSENT',bid,flush=True)
    raise RuntimeError('could not confirm simulator fixture')
