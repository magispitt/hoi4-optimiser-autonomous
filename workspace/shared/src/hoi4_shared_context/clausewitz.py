"""Small loss-aware Clausewitz parser copied from the shared compiler v1.0.3 API.

This module intentionally mirrors the already-authoritative parser semantics used by
Land Designer.  It is vendored here only so the shared-context package is runnable
standalone; it is not a second game-data arithmetic compiler.
"""
from __future__ import annotations
from dataclasses import dataclass
import re
from typing import Any, Iterator

@dataclass(frozen=True)
class Scalar:
    value: Any
    raw: str
    quoted: bool = False
@dataclass(frozen=True)
class Assignment:
    key: str
    operator: str
    value: "Value"
    line: int | None = None
@dataclass(frozen=True)
class Bare:
    value: "Value"
    line: int | None = None
@dataclass(frozen=True)
class Block:
    items: tuple[Assignment | Bare, ...]
    def assignments(self, key: str | None = None):
        out=[x for x in self.items if isinstance(x,Assignment)]
        return out if key is None else [x for x in out if x.key == key]
    def getall(self,key:str): return [x.value for x in self.assignments(key)]
    def getone(self,key:str,default=None):
        xs=self.getall(key); return xs[-1] if xs else default
    def bare_values(self): return [x.value for x in self.items if isinstance(x,Bare)]
Value = Scalar | Block

class ParseError(ValueError): pass
@dataclass(frozen=True)
class Token:
    kind:str; text:str; line:int; quoted:bool=False
_OPS=("<=",">=","!=","==","?=","+=","-=","*=","/=","=","<",">")
class Tokenizer:
    def __init__(self,text:str): self.text=text
    def tokens(self)->Iterator[Token]:
        s=self.text; n=len(s); i=0; line=1
        while i<n:
            c=s[i]
            if c in " \t\r": i+=1; continue
            if c=="\n": line+=1; i+=1; continue
            if c=="#":
                while i<n and s[i]!="\n": i+=1
                continue
            if c=='"':
                sl=line; i+=1; ch=[]
                while i<n:
                    if s[i]=="\n": line+=1
                    if s[i]=="\\" and i+1<n:
                        e=s[i+1]; ch.append({"n":"\n","r":"\r","t":"\t"}.get(e,e)); i+=2; continue
                    if s[i]=='"': i+=1; break
                    ch.append(s[i]); i+=1
                else: raise ParseError(f"Unterminated string line {sl}")
                yield Token("SCALAR","".join(ch),sl,True); continue
            if c=="{": yield Token("LBRACE",c,line); i+=1; continue
            if c=="}": yield Token("RBRACE",c,line); i+=1; continue
            if c==",": i+=1; continue
            op=next((x for x in _OPS if s.startswith(x,i)),None)
            if op: yield Token("OP",op,line); i+=len(op); continue
            st=i; sl=line
            while i<n:
                if s[i] in " \t\r\n{},#=<>!": break
                if any(s.startswith(x,i) for x in _OPS): break
                i+=1
            if i==st: i+=1
            yield Token("SCALAR",s[st:i],sl,False)
        yield Token("EOF","",line)
def _coerce(t:Token)->Scalar:
    r=t.text
    if t.quoted: return Scalar(r,r,True)
    l=r.lower()
    if l in {"yes","true"}: return Scalar(True,r)
    if l in {"no","false"}: return Scalar(False,r)
    if l in {"null","none"}: return Scalar(None,r)
    if re.fullmatch(r"[+-]?\d+",r):
        try:return Scalar(int(r),r)
        except: pass
    if re.fullmatch(r"[+-]?(?:\d+\.\d*|\d*\.\d+)(?:[eE][+-]?\d+)?",r) or re.fullmatch(r"[+-]?\d+[eE][+-]?\d+",r):
        try:return Scalar(float(r),r)
        except: pass
    return Scalar(r,r)
class ClausewitzParser:
    def parse(self,text:str)->Block:
        self.t=list(Tokenizer(text).tokens()); self.i=0
        b=self._block(True)
        if self._p().kind!="EOF": raise ParseError("Trailing token")
        return b
    def _p(self,o=0): return self.t[min(self.i+o,len(self.t)-1)]
    def _take(self): x=self._p(); self.i+=1; return x
    def _value(self):
        t=self._p()
        if t.kind=="LBRACE": self._take(); return self._block(False)
        if t.kind=="SCALAR": return _coerce(self._take())
        raise ParseError(f"Expected value line {t.line}")
    def _block(self,top:bool)->Block:
        a=[]
        while True:
            t=self._p()
            if t.kind=="EOF":
                if not top: raise ParseError("Unclosed block")
                break
            if t.kind=="RBRACE":
                if top: raise ParseError("Unexpected }")
                self._take(); break
            if t.kind=="LBRACE":
                line=t.line; self._take(); a.append(Bare(self._block(False),line)); continue
            if t.kind!="SCALAR": raise ParseError(f"Unexpected {t.text!r}")
            if self._p(1).kind=="OP":
                k=self._take(); op=self._take(); a.append(Assignment(str(k.text),op.text,self._value(),k.line))
            else:
                x=self._take(); a.append(Bare(_coerce(x),x.line))
        return Block(tuple(a))

def scalar(v,default=None): return v.value if isinstance(v,Scalar) else default
def to_python(v):
    if isinstance(v,Scalar): return v.value
    assigns=[x for x in v.items if isinstance(x,Assignment)]; bares=[x for x in v.items if isinstance(x,Bare)]
    if not assigns: return [to_python(x.value) for x in bares]
    out={}; rep=set()
    for x in assigns:
        z=to_python(x.value)
        if x.key not in out: out[x.key]=z
        else:
            if x.key not in rep: out[x.key]=[out[x.key],z]; rep.add(x.key)
            else: out[x.key].append(z)
    if bares: out["_values"]=[to_python(x.value) for x in bares]
    return out
