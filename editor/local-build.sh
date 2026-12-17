#!/bin/bash
# Use inside a clean, separate tree prepared by scripts/restore_build.py.
# This command fetches pinned open-source inputs. No device is accessed.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
test "$(uname -s)" = Darwin && test "$(uname -m)" = arm64 || { echo "Apple Silicon Mac required"; exit 1; }
test -s work/from-source/source-engine.zip && test -s work/studio-input/studio.tar.gz || { echo "Prepare inputs with scripts/restore_build.py"; exit 1; }
test ! -e work/studio && test ! -e work/Orchid.app && test ! -e out/Orchid-resign.ipa || { echo "Use a new build tree"; exit 1; }
read -r ENGINE_RUN ORCHID_SOURCE_SHA256 < out/engine-source.txt
read -r PLANNER PLAN_DIGEST < work/service-source.txt
[[ "$ENGINE_RUN" =~ ^[0-9]+$ && "$ORCHID_SOURCE_SHA256" =~ ^[a-f0-9]{64}$ ]]
[[ "$PLANNER" =~ ^[0-9]+$ && "$PLAN_DIGEST" =~ ^[a-f0-9]{64}$ ]]
export ORCHID_SOURCE_SHA256
export ORCHID_SOURCE_ENGINE="$PWD/work/from-source/source-engine.zip"
export ORCHID_STUDIO=1
xcodebuild -version
ruby -rxcodeproj -e 'puts Xcodeproj::VERSION'
node --version
python3 native/engine_inspect.py "$ORCHID_SOURCE_ENGINE" --report out/source-compiler.json
python3 editor/studio.py "$PLANNER" "$PLAN_DIGEST"
for sdk in iphonesimulator iphoneos macosx; do bash editor/parser.sh "$sdk" 2>&1 | tee -a out/parser.log; done
npm ci --prefix editor/compiler --ignore-scripts --no-audit --no-fund
python3 editor/compiler/assets.py work/toolchain
node editor/compiler/prepare.mjs work/Compiler | tee out/compiler-assets.log
node editor/compiler/storage-test.mjs | tee out/storage-tests.log
node editor/compiler/page-test.mjs | tee out/page-tests.log
node editor/compiler/test.mjs out | tee out/compiler-tests.log
node editor/compiler/lsp-test.mjs | tee out/sourcekit-tests.log
bash editor/example.sh 2>&1 | tee out/example.log
bash native/reference.sh
bash native/pulse-reference.sh
bash editor/collection.sh 2>&1 | tee out/collection.log
bash native/fetch-stdlib.sh
bash editor/build.sh 2>&1 | tee out/build.log
python3 native/engine_inspect.py out/Orchid-resign.ipa --report out/packaged-compiler.json
python3 scripts/compare_signing.py out/Orchid-resign.ipa
shasum -a 256 out/Orchid-resign.ipa
echo "Built a local ad-hoc IPA. No personal signing or launch was performed."
