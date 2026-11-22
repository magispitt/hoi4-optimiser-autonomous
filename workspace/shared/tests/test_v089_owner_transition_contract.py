from hoi4_shared_context.owner_transition import *
from hoi4_shared_context import research_date_turn as research


def test_required_normalized_status_semantics_include_malformed():
    r=safe_owner_call(research.apply_active_research_date_turn,
        research.ActiveResearchDateTurnInput(slot=-1,technology_id='x',progress_points_before=0,metadata_research_points_before=0),
        owner='Research',phase='DATE_TURN_BATCH')
    assert r.status==STATUS_ILLEGAL_OR_MALFORMED_INPUT
    assert r.blocker_reason==MALFORMED_OWNER_INPUT
    assert r.mutations==()
