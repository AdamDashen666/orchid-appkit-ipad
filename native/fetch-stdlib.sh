#!/bin/bash
set -euo pipefail
# Only Swift.org's open-source compiler distribution, never Xcode or a downloaded SDK.
mkdir -p work out
if [[ ! -f work/oss-swift/manifest.json ]]; then
    url=$(python3 -c 'import sys;sys.path.insert(0,"native");import stdlib;print(stdlib.URL)')
    curl --proto '=https' --tlsv1.2 -L --fail --silent --show-error --retry 3 --connect-timeout 25 --max-time 600 "$url" -o work/SwiftOrg.pkg
    pkgutil --check-signature work/SwiftOrg.pkg | tee out/SwiftOrg-signature.txt
    python3 native/stdlib.py work/SwiftOrg.pkg work/oss-swift > out/SwiftOrg-modules.log
fi
python3 native/stdlib.py --check work/oss-swift
