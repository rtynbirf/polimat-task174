#!/usr/bin/env python3
"""Independent verifier: does not import the agent's classes or test helpers."""
import hashlib, re, subprocess, sys
from pathlib import Path

TARGET = Path(__file__).with_name('ARCHIVARIUS_POLYMATH_v3.5.0.py')

def sha256(p):
    h=hashlib.sha256(); h.update(p.read_bytes()); return h.hexdigest()

before=sha256(TARGET)
proc=subprocess.run([sys.executable, str(TARGET), '--selftest'], text=True,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
after=sha256(TARGET)
out=proc.stdout
m=re.search(r'Итого:\s*(\d+)/(\d+)\s+зелёных', out)
if before != after:
    raise SystemExit('FAIL: target changed during verification')
if proc.returncode != 0:
    raise SystemExit(f'FAIL: target selftest exit={proc.returncode}')
if not m:
    raise SystemExit('FAIL: selftest total not found')
passed,total=map(int,m.groups())
if passed != total:
    raise SystemExit(f'FAIL: {passed}/{total}')
print('INDEPENDENT VERIFY: PASS')
print(f'TARGET SHA256: {after}')
print(f'SELFTEST: {passed}/{total}')
print('PROCESS ISOLATION: PASS')
print('TARGET IMMUTABILITY DURING TEST: PASS')
