

from __future__ import annotations
from typing import Any, Mapping
from .model import CampaignModelError

def get_path(root:Any,path:str)->Any:
    cur=root
    for token in path.split('.'):
        if isinstance(cur,Mapping):
            if token not in cur: raise CampaignModelError(f'metric path {path!r}: missing {token!r}')
            cur=cur[token]
        elif isinstance(cur,(list,tuple)) and token.isdigit(): cur=cur[int(token)]
        else: raise CampaignModelError(f'metric path {path!r}: cannot traverse {token!r}')
    return cur

def compare(value:Any,operator:str,target:Any)->bool:
    if operator=='true': return bool(value) is True
    if operator=='false': return bool(value) is False
    if operator=='==': return value==target
    if operator=='!=': return value!=target
    if operator=='>=': return value>=target
    if operator=='<=': return value<=target
    if operator=='>': return value>target
    if operator=='<': return value<target
    raise CampaignModelError(f'unsupported operator {operator}')

