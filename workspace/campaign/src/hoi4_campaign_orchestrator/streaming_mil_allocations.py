"""Complete existing-line allocation subsearch with bounded working memory.

Each labelled count vector is evaluated, including no-change. No partial-state
dominance, line symmetry, arithmetic cache or global Cartesian list is used.
The caller owns evaluation and the sink owns storage of complete result rows.
"""
from copy import deepcopy
from math import comb
from types import SimpleNamespace

from .checkpoint_frontier_artifacts import digest
from .existing_mil_reassignments import _owner_evidence, _integer, _require, apply_existing_mil_reassignment, _option_for_vector


def iter_factory_count_vectors(total, line_count):
    _integer(total, "total factories")
    _integer(line_count, "line count", 1)
    def walk(prefix, remaining, slots):
        if slots == 1:
            yield (*prefix, remaining)
        else:
            for n in range(remaining + 1):
                yield from walk((*prefix, n), remaining - n, slots - 1)
    yield from walk((), total, line_count)


class ExistingMilAllocationSpace:
    """An immutable snapshot of one complete owner-bound assignment universe."""
    def __init__(self, state):
        self._state = SimpleNamespace(country_tag=state.country_tag, checkpoint_date=state.checkpoint_date,
            production=deepcopy(dict(state.production)), macro_continuation=deepcopy(dict(state.macro_continuation)))
        self._evidence, _, self._lines = _owner_evidence(self._state)
        self.count = comb(self._evidence['capacity'] + len(self._lines) - 1, len(self._lines) - 1)
        self._evidence_sha = digest(self._evidence)
        self.fingerprint = 'existingmilspace-' + digest(self.to_dict())

    def to_dict(self):
        return dict(schema=1, contract='complete_existing_mil_allocation_space_v1',
                    evidence=deepcopy(self._evidence), assignment_count=self.count,
                    order='lexicographic labelled-line count vectors',
                    boundary='EXACT full count universe over BOUNDED existing models; NO_MODEL_SWITCH; no HEURISTIC pruning')

    def options(self):
        before = {x['line_id']: x['factories'] for x in self._lines}
        for vector in iter_factory_count_vectors(self._evidence['capacity'], len(self._lines)):
            # Each option owns its evidence so a consumer cannot mutate future rows.
            yield _option_for_vector(vector, self._lines, before, deepcopy(self._evidence), self._evidence_sha)

    def evaluate(self, evaluator, sink):
        """Evaluate and emit EVERY row; return a completion receipt only on success.

        evaluator(production, macro, checkpoint_date) returns a JSON-compatible
        result. It must invoke the relevant authoritative owner(s). Its input is
        isolated for every allocation; timing belongs outside these identities.
        Partial sink output after an exception is not a complete result artifact.
        """
        chain = digest(self.to_dict())
        completed = 0
        no_change = 0
        for action in self.options():
            production = apply_existing_mil_reassignment(self._state.production, self._state.macro_continuation,
                                                        self._state.checkpoint_date, action)
            result = evaluator(production, deepcopy(self._state.macro_continuation), self._state.checkpoint_date)
            row = dict(index=completed, action_id=action.option_id,
                       line_factories=deepcopy(action.payload['line_factories']), result=result)
            chain = digest([chain, row])
            sink(row)
            completed += 1
            no_change += int(action.payload['is_no_change'])
        _require(completed == self.count and no_change == 1, 'streamed allocation coverage incomplete')
        receipt = dict(schema=1, status='COMPLETE', space_fingerprint=self.fingerprint,
                       assignment_count=completed, no_change_count=no_change, ordered_results_sha256=chain)
        receipt['fingerprint'] = 'existingmilsubsearch-' + digest(receipt)
        return receipt
