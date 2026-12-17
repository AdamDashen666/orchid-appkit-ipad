# Run from a clean checkout with Python 3.10+, Rust (MSVC), 7-Zip and download access.
param([string]$Bin="work/bin",[string]$Dest="out/windows",[string]$Modules="work/oss-swift",
      [string]$Lld="",[switch]$Fetch,[switch]$MatchEditor)
$ErrorActionPreference = 'Stop'
if ($Fetch) {
  python -X utf8 native/windows_tools.py --fetch --dest $Bin --modules $Modules
  if ($LASTEXITCODE) { throw 'tool extraction failed' }
} else {
  python -X utf8 native/windows_tools.py --dest $Bin --modules $Modules
  if ($LASTEXITCODE) { throw 'tool verification failed' }
}
if ($MatchEditor) {
  if (-not $Lld) {$Lld="work/llvm-21/ld64.lld.exe"}
  $obtain=@()
  if ($Fetch) {$obtain+=@('--fetch')}
  python -B -X utf8 native/windows_linker.py --dest $Lld @obtain
  if ($LASTEXITCODE) {throw 'Exact editor linker missing or changed'}
} elseif (-not $Lld) {
  $toolroot = rustc --print sysroot
  if ($LASTEXITCODE) {throw 'Rust toolchain not found'}
  $Lld=(Get-ChildItem -LiteralPath $toolroot -Recurse -Filter rust-lld.exe -File | Select-Object -First 1).FullName
}
if (-not $MatchEditor) {
  & $Lld -flavor darwin -arch arm64 --version
  if ($LASTEXITCODE) {throw 'Mach-O linker not found'}
}
foreach ($target in 'device','sim') {
  $flags = @('--rcodesign',"$Bin/rcodesign.exe")
  if ($target -eq 'sim') {$flags=@('--simulator')}
  if ($MatchEditor) {$flags+=@('--match-editor')}
  python -X utf8 native/windows_build.py --clang "$Bin/clang.exe" --lld $Lld --swift "$Bin/swift-frontend.exe" --edited native/Updated.swift --modules $Modules --dest "$Dest/$target" @flags
  if ($LASTEXITCODE) {throw "Build failed for $target"}
}
python -X utf8 native/windows_pair.py $Dest
if ($LASTEXITCODE) {throw 'Pair verification failed'}
