

from datetime import date

from hoi4_shared_context.clausewitz import Block, ClausewitzParser

from hoi4_campaign_orchestrator.strategic import StrategicTransitionEngine


def _apply(text: str):
    root = ClausewitzParser().parse(text)
    block = root.getone("effects")
    assert isinstance(block, Block)
    engine = object.__new__(StrategicTransitionEngine)
    engine.shared = object()
    engine._economic_events = []
    engine._progression_events = []
    boundaries = []
    pp, changed = engine._apply_source_effect_block(
        block,
        current=date(1936, 1, 1), country={"country_tag": "ENG", "flags": []}, world={},
        active_ideas=set(), country_overrides={}, completed=[], pp=0.0,
        action_id="fixture", source="fixture.txt", boundaries=boundaries, scheduled_effects=[],
    )
    return pp, changed, boundaries


def test_ui_only_and_ai_behavior_effects_are_preserved_as_non_player_state_boundaries():
    pp, changed, boundaries = _apply('''
        effects = {
            mark_focus_tree_layout_dirty = yes
            add_ai_strategy = { type = protect value = 10 }
            POL = { add_ai_strategy = { type = antagonize value = 20 } }
        }
    ''')
    assert pp == 0.0
    assert changed is False
    assert {x["status"] for x in boundaries} == {
        "SOURCE_UI_ONLY_EFFECT_OUTSIDE_MECHANICAL_STATE",
        "SOURCE_AI_BEHAVIOR_EFFECT_OUTSIDE_CURRENT_PLAYER_STATE_MODEL",
    }


def test_unknown_foreign_country_mechanical_scope_still_fails_closed_as_boundary():
    _, _, boundaries = _apply('''
        effects = {
            POL = { add_political_power = 25 }
        }
    ''')
    assert len(boundaries) == 1
    assert boundaries[0]["status"] == "SOURCE_EFFECT_NOT_YET_TRANSITIONED"


def test_unprovable_condition_guarding_only_ui_effect_does_not_become_mechanical_failure():
    _, _, boundaries = _apply('''
        effects = {
            if = {
                limit = { has_war = yes }
                mark_focus_tree_layout_dirty = yes
            }
        }
    ''')
    assert len(boundaries) == 1
    assert boundaries[0]["status"] == "SOURCE_UI_ONLY_CONDITION_OUTSIDE_MECHANICAL_STATE"

