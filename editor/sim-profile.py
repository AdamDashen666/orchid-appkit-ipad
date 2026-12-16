"""Select a specific installed M4 and runtime for a replay on a fresh CI runner."""
from pathlib import Path
import json,os
def choose(group,key,condition):
    file=Path('work/'+group+'.json')
    data=json.loads(file.read_bytes())
    data[key]=[item for item in data[key] if condition(item)]
    if not data[key]:raise RuntimeError("No installed simulator matches "+key)
    file.write_text(json.dumps(data))
size=os.environ.get('ORCHID_M4_INCHES')
runtime=os.environ.get('ORCHID_RUNTIME')
if size:
    assert size in ('13','11')
    choose('types','devicetypes',lambda item:'iPad Pro '+size+'-inch (M4)' in item['name'])
if runtime:
    choose('runtimes','runtimes',lambda item:item['version']==runtime and item['isAvailable'])
