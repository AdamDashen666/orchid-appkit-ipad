import re,sys
from pathlib import Path
prefix="out/"+sys.argv[1]
imports=Path(prefix+"-imports.txt").read_text()
symbols=set(re.findall(r"(\S+) \(from AppKitShim\)",imports))
exports=set(Path(prefix+"-exports.txt").read_text().split())
print("AppKit direct imports",len(symbols),"missing",sorted(symbols-exports))
assert symbols and not symbols-exports
assert "/Versions/" not in Path(prefix+"-load.txt").read_text()
