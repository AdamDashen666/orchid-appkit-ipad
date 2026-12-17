#!/bin/bash
# One command for the release build and the isolated SwiftSyntax location comparison.
set -euo pipefail
test "$#" -eq 2
macsdk=$(xcrun --sdk macosx --show-sdk-path)
xcrun swiftc -target arm64-apple-macos14.0 -sdk "$macsdk" -parse-as-library editor/Metrics.swift work/Editor.o work/Workspace.o work/Runner.o work/Project.o work/Collection.o work/Sidebar.o work/FileIndex.o work/Import.o work/Selection.o -framework WebKit -framework AppKit -framework Foundation -Xlinker -headerpad_max_install_names -Xlinker -force_load -Xlinker "$1" -o "$2"
