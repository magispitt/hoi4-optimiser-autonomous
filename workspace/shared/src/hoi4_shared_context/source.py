from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import hashlib, zipfile

@dataclass(frozen=True)
class SourceFile:
    path:str; data:bytes
    @property
    def sha256(self): return hashlib.sha256(self.data).hexdigest()
    def text(self):
        for e in ("utf-8-sig","utf-8","cp1252"):
            try:return self.data.decode(e)
            except UnicodeDecodeError: pass
        return self.data.decode("utf-8",errors="replace")
class SourceProvider:
    def iter_files(self,prefix="",suffixes=(".txt",".lua")): raise NotImplementedError
class ZipSource(SourceProvider):
    def __init__(self,p): self.path=Path(p)
    def iter_files(self,prefix="",suffixes=(".txt",".lua")):
        with zipfile.ZipFile(self.path) as z:
            for n in sorted(z.namelist()):
                if n.endswith("/") or not n.startswith(prefix) or not n.lower().endswith(suffixes): continue
                yield SourceFile(n,z.read(n))
class DirectorySource(SourceProvider):
    def __init__(self,p): self.root=Path(p)
    def iter_files(self,prefix="",suffixes=(".txt",".lua")):
        b=self.root/prefix
        ps=[b] if b.is_file() else (sorted(x for x in b.rglob("*") if x.is_file()) if b.exists() else [])
        for p in ps:
            r=p.relative_to(self.root).as_posix()
            if r.lower().endswith(suffixes): yield SourceFile(r,p.read_bytes())
def open_source(p):
    p=Path(p)
    if p.is_dir(): return DirectorySource(p)
    if zipfile.is_zipfile(p): return ZipSource(p)
    raise ValueError(f"HOI4 source must be directory or zip: {p}")
