"""Recover every full terminal owner from streamed outcomes, without prefix replay."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json

from .checkpoint_frontier_artifacts import canonical,digest
from .existing_mil_reassignments import apply_existing_mil_reassignment
from .streaming_mil_allocations import ExistingMilAllocationSpace
from .playalong_owner_checkpoint import PlayalongOwnerState
from .packed_acceptance import read_packed


def iter_terminal_owners(acceptance, packed_rows):
    data=read_packed(packed_rows)
    if sha256(data).hexdigest()!=acceptance['rows_sha256']:raise ValueError('terminal rows differ from acceptance')
    template=PlayalongOwnerState.from_mapping(acceptance['context']['terminal_template'])
    current=-1;total=0;chain=None;count=0
    def finish():
        if current>=0:
            receipt=acceptance['receipts'][current]
            if count!=receipt['assignment_count'] or chain!=receipt['ordered_results_sha256']:
                raise ValueError('terminal allocation coverage/integrity mismatch')
    for line in data.splitlines():
        row=json.loads(line);index=row.pop('opening_index')
        if index!=current:
            finish()
            if index!=current+1:raise ValueError('terminal opening sequence gap')
            current=index
            root=PlayalongOwnerState.from_mapping(acceptance['context']['opening_owners'][index])
            space=ExistingMilAllocationSpace(root);actions=iter(space.options());chain=digest(space.to_dict());count=0
        action=next(actions)
        if row['index']!=count or row['action_id']!=action.option_id or row['line_factories']!=action.payload['line_factories']:
            raise ValueError('terminal row allocation identity mismatch')
        chain=digest([chain,row]);count+=1
        production=apply_existing_mil_reassignment(root.production,root.macro_continuation,root.checkpoint_date,action)
        for outcome in row['result']['outcomes']:
            owner=replace(template,production=deepcopy(production),macro_continuation=deepcopy(row['result']['macro_continuation']),
                force_continuation=deepcopy(outcome['force_continuation']))
            encoded=owner.to_dict()
            if owner.fingerprint!=outcome['terminal_owner_fingerprint'] or digest(encoded)!=outcome['terminal_owner_sha256']:
                raise ValueError('recovered terminal owner identity mismatch')
            if canonical(PlayalongOwnerState.from_mapping(encoded).to_dict())!=canonical(encoded):
                raise ValueError('recovered terminal owner roundtrip mismatch')
            total+=1
            yield owner,outcome
    finish()
    if current+1!=len(acceptance['receipts']) or total!=acceptance['terminal_force_outcomes']:
        raise ValueError('incomplete terminal owner artifact')
