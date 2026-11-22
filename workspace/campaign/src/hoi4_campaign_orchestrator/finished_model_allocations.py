"""Opt-in complete pending-MIL choices over immutable finished models.

Different availability cohorts are retained. Each selected model opens a NEW
line; no existing line changes identity and no retention rule is assumed.
"""
from copy import deepcopy
from math import comb
from types import SimpleNamespace

from .checkpoint_frontier_artifacts import digest, canonical
from .country_policy import CountryPolicyAxisOption
from .pending_mil_allocations import validate_pending_mil_evidence
from .production_aware_country_search import _production_lines
from .streaming_mil_allocations import iter_factory_count_vectors
from .finished_models import FinishedProductionModel, require, validate_finished_line_bindings


class FinishedModelAllocationSpace:
    def __init__(self, state, models):
        self.state = SimpleNamespace(production=deepcopy(dict(state.production)),
            macro_continuation=deepcopy(dict(state.macro_continuation)), checkpoint_date=state.checkpoint_date)
        self.models = tuple(sorted((FinishedProductionModel.from_mapping(x.to_dict()) for x in models), key=lambda x:x.model_id))
        require(self.models and len({x.model_id for x in self.models}) == len(self.models), 'finished model universe must be nonempty and unique')
        self.cohorts = validate_pending_mil_evidence(self.state.production, self.state.macro_continuation, self.state.checkpoint_date)
        self.count = 1
        for _, ids in self.cohorts:
            self.count *= comb(len(ids) + len(self.models) - 1, len(self.models) - 1)
        self.fingerprint = 'finishedmodelspace-' + digest(self.to_dict())

    def to_dict(self):
        return dict(schema=1, contract='finished_model_new_line_allocation_v1',
            checkpoint=self.state.checkpoint_date, production_sha256=digest(self.state.production),
            macro_sha256=digest(self.state.macro_continuation), models=[x.to_dict() for x in self.models],
            cohorts=[dict(available_from=d, factory_ids=list(ids)) for d,ids in self.cohorts], count=self.count,
            boundary='EXACT cohort enumeration over BOUNDED finished models; NEW_LINES_ONLY; NO_MODEL_SWITCH')

    def _action(self, vectors):
        payload = dict(finished_model_allocation_schema=1, space_fingerprint=self.fingerprint,
                       universe=self.to_dict(), cohort_vectors=[list(v) for v in vectors])
        return CountryPolicyAxisOption('production', 'production:finished:' + digest(payload), payload,
            'specialist finished models + exact unused MIL evidence', self.to_dict()['boundary'])

    def options(self):
        def walk(i, vectors):
            if i == len(self.cohorts):
                yield self._action(vectors)
            else:
                for v in iter_factory_count_vectors(len(self.cohorts[i][1]), len(self.models)):
                    yield from walk(i + 1, (*vectors, v))
        yield from walk(0, ())


def allocate_finished_models(production, macro, checkpoint, action):
    raw = action.payload
    require(raw.get('finished_model_allocation_schema') == 1, 'unknown finished model allocation schema')
    models = [FinishedProductionModel.from_mapping(x) for x in raw['universe']['models']]
    space = FinishedModelAllocationSpace(SimpleNamespace(production=production, macro_continuation=macro, checkpoint_date=checkpoint), models)
    require(space.fingerprint == raw['space_fingerprint'] and canonical(space.to_dict()) == canonical(raw['universe']), 'stale finished model allocation')
    vectors = raw['cohort_vectors']
    require(len(vectors) == len(space.cohorts), 'missing pending cohort')
    for vector, (_, ids) in zip(vectors, space.cohorts):
        require(len(vector) == len(models) and all(type(n) is int and n >= 0 for n in vector) and sum(vector) == len(ids), 'incomplete cohort allocation')
    expected = space._action(vectors)
    require(action.option_id == expected.option_id and canonical(raw) == canonical(expected.payload), 'noncanonical finished allocation')
    out = deepcopy(dict(production)); lines = _production_lines(out)
    bindings = out.setdefault('finished_model_bindings', {})
    for i, model in enumerate(space.models):
        count = sum(v[i] for v in vectors)
        if count:
            lid = 'finished-' + model.fingerprint + '-' + checkpoint
            require(lid not in {x['line_id'] for x in lines}, 'new line identity already exists; model switching is forbidden')
            lines.append(model.new_line(lid, count, checkpoint)); bindings[lid] = model.to_dict()
    require(sum(x['factories'] for x in lines if x.get('factory_type','mil') == 'mil') == macro['mil'], 'pending MIL capacity mismatch')
    evidence = out.pop('pending_new_mil_evidence'); out.pop('unused_mil_observation', None)
    out.update(production_bundle_schema=1, production_lines=sorted(lines,key=lambda x:x['line_id']),
               pending_new_mil_factories=0, modeled_mil_factories=macro['mil'])
    out.setdefault('allocation_audit', []).append(dict(decision_date=checkpoint, action='open_finished_model_lines',
        choice_id=action.option_id, payload=deepcopy(raw), evidence=evidence))
    validate_finished_line_bindings(out)
    return out
