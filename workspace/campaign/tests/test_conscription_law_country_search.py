
from __future__ import annotations

from hoi4_campaign_orchestrator.conscription_law_country_search import (
    ConscriptionLawCandidate,
    ConscriptionLawFieldableMetrics,
    _fieldability_winners,
    _pp_fieldability_pareto,
)
from hoi4_campaign_orchestrator.strategic import StrategicConditionEvaluator
from hoi4_shared_context.clausewitz import ClausewitzParser


def _metric(law: str, deployed: int, pp: float, last: str | None):
    return ConscriptionLawFieldableMetrics(
        law, None, 0.0, 0.01, deployed, "1936-04-08" if deployed else None, last,
        0.0, 0.0, pp, 1.0, 1.0, 1.0, (),
    )


def test_fieldability_winner_can_differ_from_pp_fieldability_pareto():
    rows = (
        ConscriptionLawCandidate("law:volunteer_only", _metric("volunteer_only", 1, 555.0, "1936-04-08"), "a", "b", "c"),
        ConscriptionLawCandidate("law:limited_conscription", _metric("limited_conscription", 16, 405.0, "1936-12-15"), "d", "e", "f"),
    )
    assert _fieldability_winners(rows) == ("law:limited_conscription",)
    assert _pp_fieldability_pareto(rows) == ("law:limited_conscription", "law:volunteer_only")


def test_source_scripted_trigger_false_short_circuits_unrelated_country_if_gate():
    parser = ClausewitzParser()
    ast = parser.parse('''
DEN_aat_is_subject = {
    original_tag = DEN
    has_dlc = "Arms Against Tyranny"
    is_subject = yes
}
available = {
    if = {
        limit = { DEN_aat_is_subject = yes }
        always = no
    }
}
''')
    trigger = ast.getone("DEN_aat_is_subject")
    available = ast.getone("available")
    ev = StrategicConditionEvaluator(
        country={"country_tag": "ENG", "enabled_dlcs": ["Arms Against Tyranny"]},
        world={}, shared=object(), scripted_triggers={"den_aat_is_subject": trigger},
    )
    # The Denmark-only limit is provably false for ENG, so the IF body is skipped.
    assert ev.eval(available) is True

