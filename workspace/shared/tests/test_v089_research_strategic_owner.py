from __future__ import annotations

import importlib.util
from decimal import Decimal
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    import sys
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod

research = load("v089_research_date_turn", ROOT / "src/hoi4_shared_context/research_date_turn.py")
strategic = load("v089_strategic_date_turn", ROOT / "src/hoi4_shared_context/strategic_date_turn.py")


class ResearchOwnerAcceptance(unittest.TestCase):
    def _run(self, **kw):
        return research.apply_active_research_date_turn(research.ActiveResearchDateTurnInput(**kw))

    def test_fire_control_methods_3_exact(self):
        r = self._run(slot=0, technology_id="fire_control_methods_3",
            progress_points_before="208.74", metadata_research_points_before="208.74",
            saved_effective_daily_points="1.34", mio_organization_id="ENG_john_brown_organization",
            mio_daily_points_addition="0.10", research_points_per_mio_before="208.74",
            research_points_from_design_team_before="20.874", design_team_bookkeeping_rate="0.10",
            use_experience=True, xp_research_bonus_points="1.50", completion_threshold_points="275")
        self.assertEqual(r.status, research.STATUS_APPLIED)
        self.assertEqual(r.exactness_class, research.EXACTNESS_BOUNDED_CANDIDATE)
        self.assertIsNone(r.blocker_reason)
        self.assertTrue(r.mutations)
        self.assertEqual(r.effective_progress_delta, Decimal("2.94"))
        self.assertEqual(r.progress_points_after, Decimal("211.68"))
        self.assertEqual(r.research_points_per_mio_after, Decimal("211.68"))
        self.assertEqual(r.research_points_from_design_team_after, Decimal("21.1680"))
        self.assertEqual(r.locked_design_team_after, "ENG_john_brown_organization")

    def test_logistics_company2_exact(self):
        r = self._run(slot=1, technology_id="tech_logistics_company2",
            progress_points_before="98.94", metadata_research_points_before="98.94",
            saved_effective_daily_points="1.84", mio_organization_id="ENG_vauxhall_automotive_organization",
            mio_daily_points_addition="0.10", research_points_per_mio_before="98.94",
            research_points_from_design_team_before="9.894", design_team_bookkeeping_rate="0.10",
            completion_threshold_points="165")
        self.assertEqual(r.effective_progress_delta, Decimal("1.94"))
        self.assertEqual(r.progress_points_after, Decimal("100.88"))
        self.assertEqual(r.research_points_from_design_team_after, Decimal("10.0880"))

    def test_magnetic_detonator_exact(self):
        r = self._run(slot=2, technology_id="magnetic_detonator",
            progress_points_before="23.52", metadata_research_points_before="23.52",
            saved_effective_daily_points="1.34", mio_organization_id="ENG_john_brown_organization",
            mio_daily_points_addition="0.10", research_points_per_mio_before="23.52",
            research_points_from_design_team_before="2.352", design_team_bookkeeping_rate="0.10",
            use_experience=True, xp_research_bonus_points="1.50", completion_threshold_points="275")
        self.assertEqual(r.effective_progress_delta, Decimal("2.94"))
        self.assertEqual(r.progress_points_after, Decimal("26.46"))
        self.assertEqual(r.research_points_from_design_team_after, Decimal("2.6460"))

    def test_mechanised_infantry_exact(self):
        r = self._run(slot=3, technology_id="mechanised_infantry",
            progress_points_before="90.71", metadata_research_points_before="90.71",
            saved_effective_daily_points="1.83", mio_organization_id="ENG_vauxhall_automotive_organization",
            mio_daily_points_addition="0.10", research_points_per_mio_before="90.71",
            research_points_from_design_team_before="9.071", design_team_bookkeeping_rate="0.10",
            completion_threshold_points="220")
        self.assertEqual(r.effective_progress_delta, Decimal("1.93"))
        self.assertEqual(r.progress_points_after, Decimal("92.64"))
        self.assertEqual(r.research_points_from_design_team_after, Decimal("9.2640"))

    def test_radar_fails_closed_with_typed_reason(self):
        r = self._run(slot=4, technology_id="centimetric_radar",
            progress_points_before="15.1297", metadata_research_points_before="15.1297",
            saved_effective_daily_points="2.51745", limited_use_bonus_ids=(5,),
            limited_use_bonus_saved_bonus="1", is_special_project_technology=True,
            completion_threshold_points="137.5")
        self.assertEqual(r.status, research.STATUS_BLOCKED)
        self.assertEqual(r.blocker_reason, research.RADAR_BASIC_RESEARCH_BINDING_UNRESOLVED)
        self.assertEqual(r.exactness_class, research.EXACTNESS_BOUNDED_CANDIDATE)
        self.assertEqual(r.mutations, ())

    def test_saved_idle_research_is_separate_and_cannot_be_reconsumed(self):
        r = self._run(slot=0, technology_id="fire_control_methods_3", progress_points_before="1",
            metadata_research_points_before="1", saved_idle_research_days="5",
            saved_effective_daily_points="1")
        self.assertEqual(r.status, research.STATUS_BLOCKED)
        self.assertEqual(r.blocker_reason, research.NONZERO_IDLE_RESEARCH_CARRY_UNSUPPORTED)

    def test_ahead_of_time_cannot_be_double_applied(self):
        r = self._run(slot=0, technology_id="fire_control_methods_3", progress_points_before="1",
            metadata_research_points_before="1", saved_effective_daily_points="1",
            ahead_of_time_semantics="RECOMPUTE_FROM_DATE")
        self.assertEqual(r.status, research.STATUS_BLOCKED)
        self.assertEqual(r.blocker_reason, research.UNSUPPORTED_RESEARCH_PROFILE)

    def test_xp_bonus_requires_existing_use_experience_commitment(self):
        with self.assertRaisesRegex(research.ResearchDateTurnError, "use_experience=false"):
            self._run(slot=0, technology_id="fire_control_methods_3", progress_points_before="1",
                metadata_research_points_before="1", saved_effective_daily_points="1",
                xp_research_bonus_points="1.5")

    def test_completion_boundary_is_explicit_event(self):
        r = self._run(slot=0, technology_id="fire_control_methods_3", progress_points_before="99",
            metadata_research_points_before="99", saved_effective_daily_points="2",
            completion_threshold_points="100")
        self.assertEqual(r.status, research.STATUS_BOUNDARY)
        self.assertEqual(r.blocker_reason, research.RESEARCH_COMPLETION_BOUNDARY)
        self.assertEqual(r.mutations, ())
        self.assertEqual(r.events[0]["slot"], 0)
        self.assertEqual(r.events[0]["technology_id"], "fire_control_methods_3")
        self.assertEqual(r.events[0]["progress_before"], Decimal("99"))
        self.assertEqual(r.events[0]["applied_delta"], Decimal("2"))
        self.assertEqual(r.events[0]["threshold"], Decimal("100"))

    def test_unsupported_research_profile_is_typed_blocker(self):
        r = self._run(slot=0, technology_id="electronic_mechanical_engineering",
            progress_points_before="1", metadata_research_points_before="1",
            saved_effective_daily_points="1")
        self.assertEqual(r.status, research.STATUS_BLOCKED)
        self.assertEqual(r.blocker_reason, research.UNSUPPORTED_RESEARCH_PROFILE)

    def test_limited_use_bonus_is_typed_blocker(self):
        r = self._run(slot=0, technology_id="fire_control_methods_3",
            progress_points_before="1", metadata_research_points_before="1",
            saved_effective_daily_points="1", limited_use_bonus_ids=(7,))
        self.assertEqual(r.status, research.STATUS_BLOCKED)
        self.assertEqual(r.blocker_reason, research.LIMITED_USE_BONUS_SEMANTICS_UNRESOLVED)

    def test_post_turn_lock_clear_does_not_advance_progress(self):
        r = research.apply_research_post_turn_housekeeping(research.ResearchPostTurnInput(
            slot=0, technology_id="fire_control_methods_3",
            mio_organization_id="ENG_john_brown_organization",
            locked_design_team_before="ENG_john_brown_organization"))
        self.assertIsNone(r.locked_design_team_after)
        self.assertEqual(r.phase, research.POST_TURN_PHASE)


class StrategicOwnerAcceptance(unittest.TestCase):
    def test_focus_progress_57_to_58_exact(self):
        r = strategic.apply_active_focus_date_turn(strategic.ActiveFocusDateTurnInput(
            focus_id="tizard_mission_focus", progress_before="57", paused=False, at_war=True,
            source_focus_progress_peace="1", source_focus_progress_war="1"))
        self.assertEqual(r.status, strategic.STATUS_APPLIED)
        self.assertEqual(r.exactness_class, strategic.EXACTNESS_BOUNDED_CANDIDATE)
        self.assertIsNone(r.blocker_reason)
        self.assertTrue(r.mutations)
        self.assertEqual(r.progress_delta, Decimal("1"))
        self.assertEqual(r.progress_after, Decimal("58"))

    def test_focus_completion_boundary_is_typed_event(self):
        r = strategic.apply_active_focus_date_turn(strategic.ActiveFocusDateTurnInput(
            focus_id="tizard_mission_focus", progress_before="69", paused=False, at_war=False,
            source_focus_progress_peace="1", source_focus_progress_war="1", completion_threshold="70"))
        self.assertEqual(r.status, strategic.STATUS_BOUNDARY)
        self.assertEqual(r.blocker_reason, strategic.FOCUS_COMPLETION_BOUNDARY)
        self.assertEqual(r.events[0]["progress_before"], Decimal("69"))
        self.assertEqual(r.events[0]["applied_delta"], Decimal("1"))
        self.assertEqual(r.events[0]["threshold"], Decimal("70"))

    def test_paused_focus_fails_closed(self):
        r = strategic.apply_active_focus_date_turn(strategic.ActiveFocusDateTurnInput(
            focus_id="tizard_mission_focus", progress_before="5", paused=True, at_war=False,
            source_focus_progress_peace="1", source_focus_progress_war="1"))
        self.assertEqual(r.status, strategic.STATUS_BLOCKED)
        self.assertEqual(r.blocker_reason, strategic.PAUSED_FOCUS_UNSUPPORTED)

    def test_pp_contract_forbids_observed_delta_as_formula(self):
        c = strategic.political_power_interface_contract()
        self.assertIn("+1.16", c["forbidden_shortcut"])
        self.assertEqual(c["status"], strategic.STATUS_BLOCKED)
        self.assertEqual(c["blocker_reason"], strategic.POLITICAL_POWER_TRANSITION_UNRESOLVED)

    def test_country_xp_contract_preserves_absence(self):
        c = strategic.country_xp_interface_contract()
        self.assertIn("never numeric zero", c["absence_rule"])
        self.assertEqual(c["status"], strategic.STATUS_BLOCKED)
        self.assertEqual(c["blocker_reason"], strategic.COUNTRY_XP_TRANSITION_UNRESOLVED)


if __name__ == "__main__":
    unittest.main()
