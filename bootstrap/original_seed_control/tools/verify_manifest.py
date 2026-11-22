#!/usr/bin/env python3
from pathlib import Path
import hashlib, sys
root=Path(__file__).resolve().parents[1]
manifest=root/'MANIFEST.sha256'
failed=0; checked=0
for raw in manifest.read_text().splitlines():
    if not raw.strip(): continue
    digest, rel = raw.split('  ',1)
    p=root/rel
    if not p.is_file(): print('MISSING',rel); failed+=1; continue
    h=hashlib.sha256(p.read_bytes()).hexdigest(); checked+=1
    if h!=digest: print('MISMATCH',rel,digest,h); failed+=1
print(f'checked={checked} failed={failed}')
sys.exit(1 if failed else 0)
