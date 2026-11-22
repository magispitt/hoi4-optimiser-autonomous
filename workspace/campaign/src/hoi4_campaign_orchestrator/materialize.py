

from __future__ import annotations
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
import re, zipfile

class MaterializationError(ValueError): pass

_BEGIN_RE = re.compile(r'^={20,}\nBEGIN FILE: (.+?)\n(?:SHA256: .*?\n)?={20,}\n', re.M)

def extract_text_bundle(bundle: str|Path, output: str|Path) -> Path:
    bundle=Path(bundle); output=Path(output); output.mkdir(parents=True,exist_ok=True)
    text=bundle.read_text(encoding='utf-8',errors='replace')
    starts=list(_BEGIN_RE.finditer(text))
    if not starts: raise MaterializationError(f'{bundle}: no BEGIN FILE records found')
    for i,m in enumerate(starts):
        rel=m.group(1).strip()
        if '__pycache__' in rel or rel.endswith('.pyc') or '/.pytest_cache/' in '/'+rel:
            continue
        end_marker=re.compile(rf'^={{20,}}\nEND FILE: {re.escape(rel)}\n={{20,}}$',re.M)
        em=end_marker.search(text,m.end())
        if em is None: continue
        body=text[m.end():em.start()]
        p=output/rel; p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(body,encoding='utf-8')
    return output

class ProjectMaterializer:
    def __init__(self): self._stack=ExitStack(); self._roots={}
    def close(self): self._stack.close()
    def temp_dir(self,key:str)->Path:
        if key in self._roots:return self._roots[key]
        td=Path(self._stack.enter_context(TemporaryDirectory(prefix=f'hoi4-{key}-')))
        self._roots[key]=td
        return td
    def __enter__(self): return self
    def __exit__(self,*args): self.close()
    def materialize(self,path:str|Path,key:str)->Path:
        if key in self._roots:return self._roots[key]
        p=Path(path)
        if p.is_dir(): root=p
        else:
            td=Path(self._stack.enter_context(TemporaryDirectory(prefix=f'hoi4-{key}-')))
            if zipfile.is_zipfile(p):
                with zipfile.ZipFile(p) as z:z.extractall(td)
            else: extract_text_bundle(p,td)
            root=td
        self._roots[key]=root
        return root
    @staticmethod
    def find_src(root:Path,package:str)->Path:
        hits=list(root.rglob(f'src/{package}/__init__.py'))
        if len(hits)!=1: raise MaterializationError(f'expected one src/{package}, found {len(hits)} under {root}')
        return hits[0].parents[1]
    @staticmethod
    def find_file(root:Path,name:str)->Path:
        hits=[p for p in root.rglob(name) if p.is_file()]
        if len(hits)!=1: raise MaterializationError(f'expected one {name}, found {len(hits)} under {root}')
        return hits[0]

