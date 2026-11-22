

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping
from .model import BoundaryRecord, SpecialistEvaluation, CampaignModelError

Handler=Callable[[str,Mapping[str,Any],Mapping[str,Any]],Mapping[str,Any] | SpecialistEvaluation]

class SpecialistOracleRegistry:
    def __init__(self): self._handlers:dict[tuple[str,str],Handler]={}
    def register(self,domain:str,operation:str,handler:Handler)->None:
        key=(str(domain),str(operation))
        if key in self._handlers: raise CampaignModelError(f'duplicate specialist handler {key}')
        self._handlers[key]=handler
    def has(self,domain:str,operation:str)->bool:return (domain,operation) in self._handlers
    def evaluate(self,action_id:str,domain:str,operation:str,payload:Mapping[str,Any],snapshot:Mapping[str,Any])->SpecialistEvaluation:
        key=(domain,operation)
        if key not in self._handlers: raise CampaignModelError(f'no specialist handler registered for {domain}.{operation}')
        out=self._handlers[key](action_id,payload,snapshot)
        if isinstance(out,SpecialistEvaluation): return out
        if not isinstance(out,Mapping): raise CampaignModelError(f'{domain}.{operation} returned non-mapping')
        return SpecialistEvaluation(action_id,domain,operation,str(out.get('status','MODEL_RESULT')),dict(out.get('result',out)),dict(out.get('provenance',{})),tuple(BoundaryRecord(**x) if isinstance(x,dict) else x for x in out.get('boundaries',())))

