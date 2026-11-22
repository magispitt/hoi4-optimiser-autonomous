

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Mapping, Sequence
import json, math, zipfile

from .model import CampaignModelError, parse_date, fingerprint

FIELDABILITY_VERSION = "0.2.0"
FIELDABILITY_STATUS = "SOURCE_BACKED_EFFECT_ADJUSTED_BASELINE_PLUS_EXPLICIT_TRAINING_POLICY"
TRAINING_TIME_STATUS = "SOURCE_INFERRED_MAX_SUBUNIT_TRAINING_TIME_EXECUTABLE_VALIDATION_PENDING"
MANPOWER_STATUS = "SOURCE_BASELINE_POPULATION_OOB_AND_EFFECT_MODIFIERS_NO_DYNAMIC_LEDGER"


def _scalar(v: Any, default=None):
    try:
        from hoi4_shared_context.clausewitz import Scalar
    except Exception as exc:
        raise CampaignModelError(f"fieldability source compiler requires Shared Context parser: {exc}") from exc
    return v.value if isinstance(v, Scalar) else default


def _block_type():
    try:
        from hoi4_shared_context.clausewitz import Block
    except Exception as exc:
        raise CampaignModelError(f"fieldability source compiler requires Shared Context parser: {exc}") from exc
    return Block


def _parser():
    try:
        from hoi4_shared_context.clausewitz import ClausewitzParser
    except Exception as exc:
        raise CampaignModelError(f"fieldability source compiler requires Shared Context parser: {exc}") from exc
    return ClausewitzParser()


class _SourceReader:
    def __init__(self, source: str | Path):
        self.path = Path(source)
        self._zip = zipfile.ZipFile(self.path) if self.path.is_file() and zipfile.is_zipfile(self.path) else None
        if self._zip is None and not self.path.is_dir():
            raise CampaignModelError(f"HOI4 source must be a directory or ZIP: {self.path}")

    def close(self):
        if self._zip is not None:
            self._zip.close()

    def read(self, rel: str) -> str:
        rel = rel.lstrip("./")
        if self._zip is not None:
            names = {n.lstrip("./"): n for n in self._zip.namelist()}
            if rel not in names:
                raise CampaignModelError(f"HOI4 source missing {rel}")
            data = self._zip.read(names[rel])
        else:
            p = self.path / rel
            if not p.exists():
                raise CampaignModelError(f"HOI4 source missing {rel}")
            data = p.read_bytes()
        for enc in ("utf-8-sig", "utf-8", "cp1252"):
            try:
                return data.decode(enc)
            except UnicodeDecodeError:
                pass
        return data.decode("utf-8", errors="replace")

    def names(self, prefix: str) -> list[str]:
        prefix = prefix.lstrip("./")
        if self._zip is not None:
            return sorted(n.lstrip("./") for n in self._zip.namelist() if n.lstrip("./").startswith(prefix) and not n.endswith("/"))
        base = self.path / prefix
        if not base.exists():
            return []
        return sorted(p.relative_to(self.path).as_posix() for p in base.rglob("*") if p.is_file())


@dataclass(frozen=True, slots=True)
class StartingForceBaseline:
    country_tag: str
    conscription_law: str
    conscription_factor: float
    core_population: float
    noncore_population: float
    noncore_access_factor: float
    gross_recruitable_manpower: float
    army_divisions: int
    army_fielded_manpower: float
    air_equipment_count: float
    air_fielded_manpower: float
    naval_ship_count: int
    naval_fielded_manpower: float
    total_starting_committed_manpower: float
    baseline_available_manpower: float
    training_capacity_manpower: float
    starting_army_equipment_commitments: tuple[tuple[str, float], ...]
    army_oob_id: str | None
    air_oob_id: str | None
    naval_oob_id: str | None
    conscription_addition: float = 0.0
    conscription_factor_modifier: float = 0.0
    effective_recruitable_fraction: float = 0.0
    monthly_population_factor: float = 0.0
    weekly_manpower: float = 0.0
    mobilization_speed_factor: float = 0.0
    status: str = MANPOWER_STATUS

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["starting_army_equipment_commitments"] = dict(self.starting_army_equipment_commitments)
        d["fingerprint"] = fingerprint("forcebaseline", d)
        return d


@dataclass(frozen=True, slots=True)
class FieldableForceResult:
    evaluation_date: str
    force_quantity_equipment: int
    force_quantity_manpower: int
    force_quantity_training_capacity: int
    force_quantity_training_time: int
    fieldable_force_quantity: int
    manpower_per_force: float
    available_manpower: float
    reserved_manpower: float
    usable_manpower: float
    training_capacity_manpower: float
    template_training_time_days: float
    minimum_deployment_training_fraction: float
    minimum_training_days: int
    training_start_date: str
    earliest_deployment_date: str
    training_window_days: int
    limiting_dimensions: tuple[str, ...]
    status: str = FIELDABILITY_STATUS

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ForceBaselineCompiler:
    """Compile source-backed starting manpower/equipment commitments.

    This compiler deliberately owns only source extraction/aggregation. It does not
    invent dynamic mobilisation, combat casualties, or replacement arithmetic.
    """

    def __init__(self, hoi4_source: str | Path, compact: Mapping[str, Any]):
        self.source = _SourceReader(hoi4_source)
        self.compact = compact
        self.parser = _parser()
        self.Block = _block_type()
        self.subunits = {str(x.get("id")): x for x in compact.get("records", {}).get("sub_unit", ()) if isinstance(x, Mapping)}
        self.equipment = {str(x.get("id")): x for x in compact.get("records", {}).get("equipment", ()) if isinstance(x, Mapping)}
        defines = compact.get("defines", {})
        military = defines.get("NMilitary", {})
        country = defines.get("NCountry", {})
        self.noncore_access = float(country.get("LOCAL_MANPOWER_ACCESSIBLE_NON_CORE_FACTOR", military.get("LOCAL_MANPOWER_ACCESSIBLE_NON_CORE_FACTOR", 0.02)))
        self.min_training_manpower = float(military.get("MIN_POSSIBLE_TRAINING_MANPOWER", 100000.0))
        self.field_to_training_ratio = float(military.get("MIN_FIELD_TO_TRAINING_MANPOWER_RATIO", 0.75))
        self.min_deployment_training = float(military.get("MIN_DIVISION_DEPLOYMENT_TRAINING", 0.2))

    def close(self):
        self.source.close()

    def _law_conscription(self, law_id: str) -> float:
        for name in self.source.names("common/ideas/"):
            if not name.endswith(".txt"):
                continue
            try:
                ast = self.parser.parse(self.source.read(name))
            except Exception:
                continue
            for ideas in ast.getall("ideas"):
                if not isinstance(ideas, self.Block):
                    continue
                for group in ideas.assignments():
                    if group.key != "mobilization_laws" or not isinstance(group.value, self.Block):
                        continue
                    law = group.value.getone(law_id)
                    if not isinstance(law, self.Block):
                        continue
                    mod = law.getone("modifier")
                    if not isinstance(mod, self.Block):
                        raise CampaignModelError(f"mobilization law {law_id} has no modifier block")
                    value = _scalar(mod.getone("conscription"), None)
                    if isinstance(value, (int, float)) and not isinstance(value, bool):
                        return float(value)
        raise CampaignModelError(f"could not resolve conscription modifier for law {law_id}")

    def _population(self, tag: str) -> tuple[float, float]:
        core = 0.0
        non = 0.0
        for name in self.source.names("history/states/"):
            if not name.endswith(".txt"):
                continue
            try:
                ast = self.parser.parse(self.source.read(name))
            except Exception:
                continue
            state = ast.getone("state")
            if not isinstance(state, self.Block):
                state = ast
            hist = state.getone("history")
            # HOI4 state files put owner/core under history, while manpower is on the state block.
            owner = None
            cores: set[str] = set()
            if isinstance(hist, self.Block):
                owner = _scalar(hist.getone("owner"), None)
                cores = {str(_scalar(x, "")) for x in hist.getall("add_core_of")}
            else:
                owner = _scalar(state.getone("owner"), None)
                cores = {str(_scalar(x, "")) for x in state.getall("add_core_of")}
            if str(owner) != tag:
                continue
            pop = _scalar(state.getone("manpower"), None)
            if pop is None and isinstance(hist, self.Block):
                pop = _scalar(hist.getone("manpower"), None)
            if not isinstance(pop, (int, float)) or isinstance(pop, bool):
                continue
            if tag in cores:
                core += float(pop)
            else:
                non += float(pop)
        return core, non

    def _equipment_manpower(self, equipment_id: str) -> float:
        row = self.equipment.get(equipment_id)
        if row is None:
            return 0.0
        data = row.get("data", {}) or {}
        value = data.get("manpower")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value)
        archetype = data.get("archetype")
        if archetype:
            base = self.equipment.get(str(archetype))
            if base:
                value = (base.get("data", {}) or {}).get("manpower")
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    return float(value)
        return 0.0

    def _army_oob(self, oob_id: str | None) -> tuple[int, float, dict[str, float]]:
        if not oob_id:
            return 0, 0.0, {}
        ast = self.parser.parse(self.source.read(f"history/units/{oob_id}.txt"))
        templates: dict[str, dict[str, Any]] = {}
        for raw in ast.getall("division_template"):
            if not isinstance(raw, self.Block):
                continue
            name = str(_scalar(raw.getone("name"), "")).strip()
            if not name:
                continue
            units: list[str] = []
            for section in ("regiments", "support"):
                b = raw.getone(section)
                if isinstance(b, self.Block):
                    units.extend(x.key for x in b.assignments() if isinstance(x.value, self.Block))
            manpower = 0.0
            equipment: dict[str, float] = {}
            training = 0.0
            for uid in units:
                row = self.subunits.get(uid)
                if row is None:
                    raise CampaignModelError(f"OOB template {name} references unknown sub-unit {uid}")
                data = row.get("data", {}) or {}
                manpower += float(data.get("manpower", 0.0) or 0.0)
                training = max(training, float(data.get("training_time", 0.0) or 0.0))
                for key, value in dict(data.get("need", {}) or {}).items():
                    equipment[str(key)] = equipment.get(str(key), 0.0) + float(value)
            templates[name] = {"manpower": manpower, "equipment": equipment, "training_time": training}
        units = ast.getone("units")
        if not isinstance(units, self.Block):
            return 0, 0.0, {}
        count = 0
        manpower = 0.0
        eq: dict[str, float] = {}
        for a in units.assignments("division"):
            if not isinstance(a.value, self.Block):
                continue
            tname = str(_scalar(a.value.getone("division_template"), "")).strip()
            if tname not in templates:
                raise CampaignModelError(f"OOB division references unknown template {tname!r}")
            start_manpower = _scalar(a.value.getone("start_manpower_factor"), 1.0)
            start_equipment = _scalar(a.value.getone("start_equipment_factor"), 1.0)
            mf = float(start_manpower) if isinstance(start_manpower, (int, float)) and not isinstance(start_manpower, bool) else 1.0
            ef = float(start_equipment) if isinstance(start_equipment, (int, float)) and not isinstance(start_equipment, bool) else 1.0
            count += 1
            manpower += templates[tname]["manpower"] * mf
            for key, value in templates[tname]["equipment"].items():
                eq[key] = eq.get(key, 0.0) + value * ef
        return count, manpower, eq

    def _air_oob(self, oob_id: str | None, tag: str) -> tuple[float, float]:
        if not oob_id:
            return 0.0, 0.0
        ast = self.parser.parse(self.source.read(f"history/units/{oob_id}.txt"))
        root = ast.getone("air_wings")
        if not isinstance(root, self.Block):
            return 0.0, 0.0
        total_count = 0.0
        total_mp = 0.0
        def walk(b):
            nonlocal total_count, total_mp
            for a in b.assignments():
                if not isinstance(a.value, self.Block):
                    continue
                amount = _scalar(a.value.getone("amount"), None)
                owner = _scalar(a.value.getone("owner"), None)
                if isinstance(amount, (int, float)) and not isinstance(amount, bool) and (owner is None or str(owner) == tag) and a.key in self.equipment:
                    n = float(amount)
                    total_count += n
                    total_mp += n * self._equipment_manpower(a.key)
                else:
                    walk(a.value)
        walk(root)
        return total_count, total_mp

    def _naval_oob(self, oob_id: str | None, tag: str) -> tuple[int, float]:
        if not oob_id:
            return 0, 0.0
        ast = self.parser.parse(self.source.read(f"history/units/{oob_id}.txt"))
        root = ast.getone("units")
        if not isinstance(root, self.Block):
            return 0, 0.0
        ships = 0
        manpower = 0.0
        def walk(b):
            nonlocal ships, manpower
            for a in b.assignments():
                if not isinstance(a.value, self.Block):
                    continue
                if a.key == "ship":
                    equip = a.value.getone("equipment")
                    if isinstance(equip, self.Block):
                        for erow in equip.assignments():
                            if not isinstance(erow.value, self.Block):
                                continue
                            amount = _scalar(erow.value.getone("amount"), 1)
                            owner = _scalar(erow.value.getone("owner"), tag)
                            if str(owner) == tag and isinstance(amount, (int, float)) and not isinstance(amount, bool):
                                n = int(amount)
                                ships += n
                                manpower += n * self._equipment_manpower(erow.key)
                    continue
                walk(a.value)
        walk(root)
        return ships, manpower


    @staticmethod
    def _country_manpower_modifiers(country: Mapping[str, Any], *, active_conscription_law: str | None = None) -> dict[str, float]:
        out = {
            "conscription": 0.0,
            "conscription_factor": 0.0,
            "monthly_population": 0.0,
            "weekly_manpower": 0.0,
            "mobilization_speed": 0.0,
        }
        for raw in country.get("modifier_patches", ()) or ():
            if not isinstance(raw, Mapping) or str(raw.get("operation", "add")) != "add":
                continue
            key = str(raw.get("key", ""))
            if key not in out:
                continue
            # The active mobilisation law itself is already resolved exactly via
            # _law_conscription above. Do not count its own `conscription` patch twice.
            if key == "conscription" and active_conscription_law and str(raw.get("origin_id", "")) == active_conscription_law:
                continue
            value = raw.get("value", 0.0)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                out[key] += float(value)
        return out

    def compile(self, country: Mapping[str, Any], markers: Mapping[str, Any] | None = None) -> StartingForceBaseline:
        tag = str(country.get("country_tag", "")).upper().strip()
        if not tag:
            raise CampaignModelError("fieldability baseline requires country_tag")
        markers = dict(markers or {})
        active_laws = dict(markers.get("active_laws", {}) or {})
        law = str(active_laws.get("mobilization_laws") or "volunteer_only")
        conscription = self._law_conscription(law)
        mods = self._country_manpower_modifiers(country, active_conscription_law=law)
        effective_fraction = max(0.0, (conscription + mods["conscription"]) * max(0.0, 1.0 + mods["conscription_factor"]))
        core, non = self._population(tag)
        gross = core * effective_fraction + non * self.noncore_access * effective_fraction
        oob = dict(country.get("oob_refs", {}) or {})
        army_id = oob.get("set_oob")
        air_id = oob.get("set_air_oob")
        naval_id = oob.get("set_naval_oob")
        army_count, army_mp, army_eq = self._army_oob(None if army_id is None else str(army_id))
        air_count, air_mp = self._air_oob(None if air_id is None else str(air_id), tag)
        ship_count, naval_mp = self._naval_oob(None if naval_id is None else str(naval_id), tag)
        committed = army_mp + air_mp + naval_mp
        available = max(0.0, gross - committed)
        capacity = max(self.min_training_manpower, self.field_to_training_ratio * army_mp)
        return StartingForceBaseline(
            tag, law, conscription, core, non, self.noncore_access, gross, army_count, army_mp, air_count, air_mp, ship_count, naval_mp, committed, available, capacity, tuple(sorted(army_eq.items())),
            None if army_id is None else str(army_id), None if air_id is None else str(air_id), None if naval_id is None else str(naval_id),
            mods["conscription"], mods["conscription_factor"], effective_fraction, mods["monthly_population"], mods["weekly_manpower"], mods["mobilization_speed"],
        )


def template_training_time_from_candidate(candidate: Any, compact: Mapping[str, Any]) -> float:
    """Return the source-backed max sub-unit training_time for a Designer candidate."""
    stats = getattr(candidate, "stats", candidate)
    units = getattr(stats, "units", None)
    if units is None and isinstance(stats, Mapping):
        units = stats.get("units", ())
    sub = {str(x.get("id")): x for x in compact.get("records", {}).get("sub_unit", ()) if isinstance(x, Mapping)}
    times = []
    for raw in units or ():
        if isinstance(raw, Mapping):
            uid = raw.get("battalion_id") or raw.get("battalion") or raw.get("unit_id")
        else:
            uid = getattr(raw, "battalion_id", None) or getattr(raw, "battalion", None)
        if not uid or str(uid) not in sub:
            continue
        value = (sub[str(uid)].get("data", {}) or {}).get("training_time", 0)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            times.append(float(value))
    if not times:
        raise CampaignModelError("cannot derive template training_time from candidate units")
    return max(times)


def fieldable_force_quantity(
    *,
    equipment_force_quantity: int,
    manpower_per_force: float,
    available_manpower: float,
    training_capacity_manpower: float,
    template_training_time_days: float,
    training_start_date: str | date,
    evaluation_date: str | date,
    reserved_manpower: float = 0.0,
    minimum_deployment_training_fraction: float = 0.2,
    require_full_deployment_training: bool = False,
) -> FieldableForceResult:
    if equipment_force_quantity < 0:
        raise CampaignModelError("equipment_force_quantity must be nonnegative")
    for name, value in (("manpower_per_force", manpower_per_force), ("available_manpower", available_manpower), ("training_capacity_manpower", training_capacity_manpower), ("template_training_time_days", template_training_time_days), ("reserved_manpower", reserved_manpower)):
        if not math.isfinite(float(value)) or float(value) < 0:
            raise CampaignModelError(f"{name} must be finite and nonnegative")
    if manpower_per_force <= 0 or template_training_time_days <= 0:
        raise CampaignModelError("manpower_per_force and template_training_time_days must be positive")
    frac = 1.0 if require_full_deployment_training else float(minimum_deployment_training_fraction)
    if not 0 < frac <= 1:
        raise CampaignModelError("minimum deployment training fraction must be in (0,1]")
    start = parse_date(training_start_date)
    end = parse_date(evaluation_date)
    if end < start:
        raise CampaignModelError("evaluation_date precedes training_start_date")
    min_days = max(1, int(math.ceil(template_training_time_days * frac - 1e-12)))
    earliest = start + timedelta(days=min_days)
    window = (end - start).days + 1
    usable_mp = max(0.0, available_manpower - reserved_manpower)
    by_manpower = int(math.floor(usable_mp / manpower_per_force + 1e-12))
    simultaneous = int(math.floor(training_capacity_manpower / manpower_per_force + 1e-12))
    # Source comments indicate the country may train at least MIN_POSSIBLE_TRAINING_MANPOWER
    # or MIN_FIELD_TO_TRAINING_MANPOWER_RATIO of field manpower. The exact executable
    # queue-release timing is not source documented, so use deterministic cohorts.
    cohorts = 0 if window < min_days else max(1, window // min_days)
    by_training = simultaneous * cohorts
    fieldable = min(int(equipment_force_quantity), by_manpower, by_training)
    dims = []
    minima = {"equipment": int(equipment_force_quantity), "manpower": by_manpower, "training_capacity_time": by_training}
    low = min(minima.values()) if minima else 0
    for key, value in minima.items():
        if value == low:
            dims.append(key)
    return FieldableForceResult(
        end.isoformat(), int(equipment_force_quantity), by_manpower, simultaneous, by_training, fieldable,
        float(manpower_per_force), float(available_manpower), float(reserved_manpower), usable_mp,
        float(training_capacity_manpower), float(template_training_time_days), frac, min_days,
        start.isoformat(), earliest.isoformat(), window, tuple(dims)
    )

