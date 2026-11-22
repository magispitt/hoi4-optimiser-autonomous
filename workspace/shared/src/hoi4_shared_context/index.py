from __future__ import annotations
import json
from .compiler import CountryStateCompiler
from .model import CountryStateRequest
from .clausewitz import Block, to_python
from .effects import ScriptedEffectModifierResolver
from .version import GAME_VERSION,__version__


class SharedContextIndexCompiler:
    """Compile Project-friendly metadata and active starting-effect ledgers."""
    def __init__(self,compiler:CountryStateCompiler): self.compiler=compiler

    def compile(self,enabled_dlcs=()):
        countries={}
        total_mods=total_research=total_state=total_resolver_unresolved=0
        family_counts={}; consumer_counts={}
        for tag,sf in sorted(self.compiler._country_files.items()):
            try:
                s=self.compiler.compile(CountryStateRequest.from_dict({"country_tag":tag,"enabled_dlcs":list(enabled_dlcs)}))
                countries[tag]={
                    "source":sf.path,"technologies":sorted(s.technologies),"ideas":sorted(s.ideas),
                    "grand_doctrines":sorted(s.grand_doctrines),"subdoctrines":sorted(s.subdoctrines),
                    "special_projects":sorted(s.special_projects),"research_slots":s.research_slots,
                    "stability":s.stability,"war_support":s.war_support,"capital":s.capital,"oob_refs":s.oob_refs,
                    "variables":dict(sorted(s.variables.items())),"dynamic_modifiers":sorted(s.dynamic_modifiers),
                    "state_dynamic_modifiers":{str(k):sorted(v) for k,v in sorted(s.state_dynamic_modifiers.items())},
                    "recruited_characters":sorted(s.recruited_characters),
                    "commander_profiles":[dict(x) for x in s.commander_profiles],
                    "scheduled_country_events":[dict(x) for x in s.scheduled_country_events],
                    "timed_ideas":dict(sorted(s.timed_ideas.items())),
                    "unresolved_effect_count":len(s.unresolved_effects),
                    "modifier_patches":s.modifier_patches,
                    "research_bonus_patches":s.research_bonus_patches,
                    "state_effect_patches":s.state_effect_patches,
                    "resolver_unresolved_effect_count":len(s.resolver_unresolved_effects),
                    "effect_warnings":s.effect_warnings,
                    "effect_summary":s.effect_summary,
                }
                total_mods+=len(s.modifier_patches); total_research+=len(s.research_bonus_patches); total_state+=len(s.state_effect_patches); total_resolver_unresolved+=len(s.resolver_unresolved_effects)
                for k,v in s.effect_summary.get("modifier_families",{}).items(): family_counts[k]=family_counts.get(k,0)+v
                for k,v in s.effect_summary.get("modifier_consumers",{}).items(): consumer_counts[k]=consumer_counts.get(k,0)+v
            except Exception as e:
                countries[tag]={"source":sf.path,"compile_error":str(e)}

        focuses={k:v.summary() for k,v in sorted(self.compiler._focus_catalog().items())}
        resolver=self.compiler._effect_resolver or ScriptedEffectModifierResolver(self.compiler)

        projects={}
        for pid,(source,line,block) in sorted(resolver._project_catalog().items()):
            po=block.getone("project_output")
            projects[pid]={
                "id":pid,"source":source,"line":line,
                "keys":sorted(set(x.key for x in block.assignments())),
                "project_output":to_python(po) if isinstance(po,Block) else None,
            }

        # Compatibility/source audit: v0.1 reported 218 "special projects", but
        # that heuristic counted every sp_-prefixed block, including prototype
        # rewards. v0.2 separates actual project definitions from the broader
        # prefixed source-block count.
        special_project_source_blocks={}
        def walk_sp(b,source):
            for a in b.assignments():
                if isinstance(a.value,Block):
                    if a.key.startswith("sp_"):
                        special_project_source_blocks.setdefault(a.key,{"id":a.key,"source":source,"keys":sorted(set(x.key for x in a.value.assignments()))})
                    walk_sp(a.value,source)
        for sf in self.compiler.source.iter_files("common/special_projects/"):
            try: walk_sp(self.compiler.parser.parse(sf.text()),sf.path)
            except Exception: pass

        ideas={}
        for iid,(source,line,block) in sorted(resolver._idea_catalog().items()):
            row={"id":iid,"source":source,"line":line,"keys":sorted(set(x.key for x in block.assignments()))}
            for key in ("modifier","research_bonus","equipment_bonus","rule"):
                v=block.getone(key)
                if isinstance(v,Block): row[key]=to_python(v)
            if source in resolver._repaired_idea_sources: row["source_recovery"]="EOF_CLOSING_BRACE_RECOVERY"
            ideas[iid]=row

        return {
            "schema_version":2,
            "compiler_version":__version__,
            "game_version":GAME_VERSION,
            "context_source_sha256":self.compiler.context_source_sha,
            "compiled_game_data_source_sha256":self.compiler.game_data_source_sha,
            "enabled_dlcs_for_starting_snapshot":sorted(enabled_dlcs),
            "counts":{
                "country_histories":len(countries),"focuses":len(focuses),"special_project_definitions":len(projects),"special_project_prefixed_blocks":len(special_project_source_blocks),"idea_definitions_indexed":len(ideas),
                "starting_modifier_patches":total_mods,"starting_research_bonus_patches":total_research,"starting_state_effect_patches":total_state,"starting_resolver_unresolved":total_resolver_unresolved,
            },
            "effect_ledger_summary":{
                "modifier_families":dict(sorted(family_counts.items())),
                "modifier_consumers":dict(sorted(consumer_counts.items())),
                "ownership_rule":"Downstream consumer applies only patches assigned to its owner; designer-owned MIO/equipment patches are audit entries and must not be re-applied by shared context.",
            },
            "countries":countries,"focuses":focuses,"special_projects":projects,"special_project_source_blocks":special_project_source_blocks,"ideas":ideas,
            "known_boundaries":[
                "Country+date does not imply a unique optimal-play state; strategy choices are explicit overlays.",
                "starting_only applies source baseline history but no dated bookmark blocks.",
                "scripted_bookmark applies dated country-history blocks and models scenario/bookmark snapshots, not organic campaign progression.",
                "Modifier patches record exact source values and ownership; downstream oracles retain responsibility for game-mechanic stacking/arithmetic.",
                "Consumable research/doctrine bonuses are recorded as granted with consumption state unknown until the Research Timeline Oracle schedules their use.",
                "Scheduled country_event windows using days/random_days are preserved; unsupported schedule units/shapes remain fail-closed unresolved effects.",
                "Country-event runtime executes only provable triggers/effects and seeded random-list branches; unsupported event semantics fail closed.",
                "Recruited military characters are materialized into source role/skill/trait profiles; ambiguous role instances remain fail-closed unresolved effects.",
                "Random/state/map/war/faction/government effects remain unresolved when CountryState cannot prove their conditions.",
                "Active dynamic modifiers are resolved when their values are literals or exact initialized CountryState variables; expressions or missing variables remain fail-closed unresolved effects.",
                "MIO trait path/size/country prerequisites remain explicit strategy inputs; selected MIO bonuses are ledgered with designer/macro/research ownership.",
            ],
        }
