"""Smoke test the signed native Mac bundle on a hosted, interactive macOS runner."""
from pathlib import Path
import subprocess
log=Path("out/desktop-run.log")
with log.open("wb") as stream:
    try:
        run=subprocess.run(["work/Orchid.app/Contents/MacOS/Orchid","--orchid-smoke-test"],
                           stdout=stream,stderr=subprocess.STDOUT,timeout=140)
    finally:
        stream.flush()
        print(log.read_text(encoding="utf-8",errors="replace")[-3600:])
run.check_returncode()
if b"DESKTOP_APPKIT_PASS" not in log.read_bytes():
    raise SystemExit("native macOS AppKit window or Swift verification failed")
