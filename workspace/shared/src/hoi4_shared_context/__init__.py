from .version import __version__, GAME_VERSION
from .model import CountryStateRequest, CountryState, StrategyOverlay, MioSelection
from .compiler import CountryStateCompiler, ContextCompilerError
from .index import SharedContextIndexCompiler
from .effects import (
    ScriptedEffectModifierResolver, StateConditionEvaluator, EffectResolution,
    ModifierPatch, ResearchBonusPatch, StateEffectPatch,
)

__all__ = [
    "__version__", "GAME_VERSION", "CountryStateRequest", "CountryState",
    "StrategyOverlay", "MioSelection", "CountryStateCompiler",
    "ContextCompilerError", "SharedContextIndexCompiler",
    "ScriptedEffectModifierResolver", "StateConditionEvaluator", "EffectResolution",
    "ModifierPatch", "ResearchBonusPatch", "StateEffectPatch",
]
from .timeline import TechnologyCatalog, TechnologyCatalogProvenance, ResearchTimelineOracle, TimelineRequest, ResearchTask, DatedCapabilityEvent, TimelineError, TECHNOLOGY_CATALOG_AUTHORITATIVE, TECHNOLOGY_CATALOG_TEST_FIXTURE, TECHNOLOGY_CATALOG_UNBOUND

__all__ += [
    "TechnologyCatalog", "TechnologyCatalogProvenance", "ResearchTimelineOracle",
    "TimelineRequest", "ResearchTask", "DatedCapabilityEvent", "TimelineError",
    "TECHNOLOGY_CATALOG_AUTHORITATIVE", "TECHNOLOGY_CATALOG_TEST_FIXTURE",
    "TECHNOLOGY_CATALOG_UNBOUND",
]

from .macro import MacroConstants, BuildingSpec, StateEconomy, CountryEconomySnapshot, FactoryEnergyBalance, ProductionLineInput, ConstructionOrder, TradeImportInput, MacroStrategy, MacroResult, MacroDynamicResult, MacroEconomyEvent, load_macro_constants, load_buildings, load_state_economies, country_snapshot, factory_energy_balance, simulate_macro, simulate_macro_dynamic, macro_modifiers_from_country_state, normalized_macro_modifiers_from_country_state

from .country_events import CountryEventCatalog, CountryEventRuntime, CountryEventError, CountryEventDefinition, CountryEventOption, CountryEventFireResult, materialized_schedule_date

from .relationships import (
    StartingRelationshipCompiler, StartingRelationshipSnapshot,
    StartingRelationshipError, RelationshipSourceReference,
    FactionMembershipProvenance, SubjectAutonomyProvenance,
    AutonomyStateProvenance, TechnologySharingMembershipProvenance,
    TechnologySharingCondition, TechnologySharingGroupProvenance,
    TechnologySharingFormulaProvenance,
    CountryStartingRelationship, TechnologySharingEligibility,
    STARTING_RELATIONSHIP_SCHEMA_VERSION, STARTING_RELATIONSHIP_VERSION,
    STARTING_RELATIONSHIP_STATUS,
    TECHNOLOGY_SHARING_FORMULA_SCHEMA_VERSION, TECHNOLOGY_SHARING_FORMULA_VERSION,
    TECHNOLOGY_SHARING_COUNTING_SEMANTICS,
)

__all__ += [
    "StartingRelationshipCompiler", "StartingRelationshipSnapshot",
    "StartingRelationshipError", "RelationshipSourceReference",
    "FactionMembershipProvenance", "SubjectAutonomyProvenance",
    "AutonomyStateProvenance", "TechnologySharingMembershipProvenance",
    "TechnologySharingCondition", "TechnologySharingGroupProvenance",
    "TechnologySharingFormulaProvenance",
    "CountryStartingRelationship", "TechnologySharingEligibility",
    "STARTING_RELATIONSHIP_SCHEMA_VERSION", "STARTING_RELATIONSHIP_VERSION",
    "STARTING_RELATIONSHIP_STATUS",
    "TECHNOLOGY_SHARING_FORMULA_SCHEMA_VERSION", "TECHNOLOGY_SHARING_FORMULA_VERSION",
    "TECHNOLOGY_SHARING_COUNTING_SEMANTICS",
]


# v0.89 bounded date-turn owner interfaces. These remain candidate owner arithmetic
# until Campaign real-save acceptance promotes the represented root-specific rows.
from .owner_transition import (
    OwnerTransitionResult, STATUS_EXECUTED, STATUS_UNRESOLVED_DEPENDENCY,
    STATUS_ILLEGAL_OR_MALFORMED_INPUT, STATUS_COMPLETION_OR_BOUNDARY,
    EXACTNESS_OBSERVED_EXACT, EXACTNESS_BOUNDED_EXECUTABLE_CANDIDATE,
    EXACTNESS_BOUNDED_ROOT_EXACT, EXACTNESS_EMPIRICALLY_RECONCILED_PLANNING,
    EXACTNESS_UNRESOLVED_FAIL_CLOSED, MALFORMED_OWNER_INPUT,
    normalize_owner_status, envelope_from_owner_result, safe_owner_call,
)
from .research_date_turn import (
    ActiveResearchDateTurnInput, ActiveResearchDateTurnResult, ResearchPostTurnInput,
    ResearchPostTurnResult, apply_active_research_date_turn,
    apply_research_post_turn_housekeeping,
)
from .strategic_date_turn import (
    ActiveFocusDateTurnInput, ActiveFocusDateTurnResult, apply_active_focus_date_turn,
    political_power_interface_contract, country_xp_interface_contract,
    focus_completion_interface_contract,
)
from .macro_date_turn import (
    MacroDateTurnResult, ConstructionDateTurnInput, MilitaryProductionDateTurnInput,
    NavalProductionDateTurnInput, apply_construction_date_turn,
    apply_military_production_date_turn, apply_naval_production_date_turn,
    post_turn_automatic_dockyard_allocation_contract,
)
__all__ += [
    'OwnerTransitionResult','STATUS_EXECUTED','STATUS_UNRESOLVED_DEPENDENCY',
    'STATUS_ILLEGAL_OR_MALFORMED_INPUT','STATUS_COMPLETION_OR_BOUNDARY',
    'EXACTNESS_OBSERVED_EXACT','EXACTNESS_BOUNDED_EXECUTABLE_CANDIDATE',
    'EXACTNESS_BOUNDED_ROOT_EXACT','EXACTNESS_EMPIRICALLY_RECONCILED_PLANNING',
    'EXACTNESS_UNRESOLVED_FAIL_CLOSED','MALFORMED_OWNER_INPUT',
    'normalize_owner_status','envelope_from_owner_result','safe_owner_call',
    'ActiveResearchDateTurnInput','ActiveResearchDateTurnResult','ResearchPostTurnInput',
    'ResearchPostTurnResult','apply_active_research_date_turn','apply_research_post_turn_housekeeping',
    'ActiveFocusDateTurnInput','ActiveFocusDateTurnResult','apply_active_focus_date_turn',
    'political_power_interface_contract','country_xp_interface_contract','focus_completion_interface_contract',
    'MacroDateTurnResult','ConstructionDateTurnInput','MilitaryProductionDateTurnInput',
    'NavalProductionDateTurnInput','apply_construction_date_turn','apply_military_production_date_turn',
    'apply_naval_production_date_turn','post_turn_automatic_dockyard_allocation_contract',
]
