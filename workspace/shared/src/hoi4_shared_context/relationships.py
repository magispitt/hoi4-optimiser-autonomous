from __future__ import annotations

"""Typed source-backed starting cross-country relationship provenance.

This module compiles only baseline relationship effects required to prove a
starting technology-sharing eligibility condition.  It is not a diplomacy or
subject-transition simulator; dated or unsupported consequential relationship
semantics fail closed.
"""

from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from pathlib import Path
from typing import Any, Iterable, Mapping
import json
import re

from .clausewitz import Assignment, Block, Scalar, ClausewitzParser, scalar
from .compiler import CountryStateCompiler
from .source import SourceFile, open_source
from .version import GAME_VERSION


STARTING_RELATIONSHIP_SCHEMA_VERSION = 1
STARTING_RELATIONSHIP_VERSION = "0.1.0"
STARTING_RELATIONSHIP_STATUS = "SOURCE_BACKED_1936_BASELINE_ONLY_NO_DYNAMIC_RELATIONSHIPS"
TECHNOLOGY_SHARING_FORMULA_SCHEMA_VERSION = 1
TECHNOLOGY_SHARING_FORMULA_VERSION = "0.1.0"
TECHNOLOGY_SHARING_COUNTING_SEMANTICS = "EXPLICIT_GROUP_MEMBERS_ALREADY_HOLDING_TECHNOLOGY"
_DATE_KEY = re.compile(r"\d{4}\.\d{1,2}\.\d{1,2}")


class StartingRelationshipError(ValueError):
    pass


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _fingerprint(prefix: str, value: Any) -> str:
    return f"{prefix}-" + sha256(_canonical(value).encode()).hexdigest()[:24]


@dataclass(frozen=True, slots=True)
class RelationshipSourceReference:
    path: str
    line: int
    file_sha256: str

    def __post_init__(self) -> None:
        if not self.path or self.line < 1 or not re.fullmatch(r"[0-9a-f]{64}", self.file_sha256):
            raise StartingRelationshipError("malformed relationship source reference")

    def to_dict(self) -> dict[str, Any]:
        return {"path": self.path, "line": self.line, "file_sha256": self.file_sha256}

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "RelationshipSourceReference":
        if not isinstance(raw, Mapping):
            raise StartingRelationshipError("relationship source reference must be a mapping")
        return cls(str(raw.get("path", "")), int(raw.get("line", 0)), str(raw.get("file_sha256", "")))


@dataclass(frozen=True, slots=True)
class FactionMembershipProvenance:
    faction_template_id: str
    faction_name: str
    leader_tag: str
    country_tag: str
    faction_template_source: RelationshipSourceReference
    creation_source: RelationshipSourceReference
    membership_source: RelationshipSourceReference

    def to_dict(self) -> dict[str, Any]:
        return {
            "faction_template_id": self.faction_template_id,
            "faction_name": self.faction_name,
            "leader_tag": self.leader_tag,
            "country_tag": self.country_tag,
            "faction_template_source": self.faction_template_source.to_dict(),
            "creation_source": self.creation_source.to_dict(),
            "membership_source": self.membership_source.to_dict(),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "FactionMembershipProvenance":
        return cls(
            str(raw["faction_template_id"]), str(raw["faction_name"]),
            str(raw["leader_tag"]), str(raw["country_tag"]),
            RelationshipSourceReference.from_dict(raw["faction_template_source"]),
            RelationshipSourceReference.from_dict(raw["creation_source"]),
            RelationshipSourceReference.from_dict(raw["membership_source"]),
        )


@dataclass(frozen=True, slots=True)
class SubjectAutonomyProvenance:
    country_tag: str
    overlord_tag: str
    autonomy_state_id: str
    freedom_level: float | None
    assignment_source: RelationshipSourceReference
    autonomy_definition_source: RelationshipSourceReference

    def to_dict(self) -> dict[str, Any]:
        return {
            "country_tag": self.country_tag, "overlord_tag": self.overlord_tag,
            "autonomy_state_id": self.autonomy_state_id,
            "freedom_level": self.freedom_level,
            "assignment_source": self.assignment_source.to_dict(),
            "autonomy_definition_source": self.autonomy_definition_source.to_dict(),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "SubjectAutonomyProvenance":
        freedom = raw.get("freedom_level")
        return cls(
            str(raw["country_tag"]), str(raw["overlord_tag"]), str(raw["autonomy_state_id"]),
            None if freedom is None else float(freedom),
            RelationshipSourceReference.from_dict(raw["assignment_source"]),
            RelationshipSourceReference.from_dict(raw["autonomy_definition_source"]),
        )


@dataclass(frozen=True, slots=True)
class TechnologySharingMembershipProvenance:
    country_tag: str
    group_id: str
    membership_source: RelationshipSourceReference

    def to_dict(self) -> dict[str, Any]:
        return {
            "country_tag": self.country_tag, "group_id": self.group_id,
            "membership_source": self.membership_source.to_dict(),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "TechnologySharingMembershipProvenance":
        return cls(
            str(raw["country_tag"]), str(raw["group_id"]),
            RelationshipSourceReference.from_dict(raw["membership_source"]),
        )


@dataclass(frozen=True, slots=True)
class AutonomyStateProvenance:
    autonomy_state_id: str
    min_freedom_level: float
    definition_source: RelationshipSourceReference

    def to_dict(self) -> dict[str, Any]:
        return {
            "autonomy_state_id": self.autonomy_state_id,
            "min_freedom_level": self.min_freedom_level,
            "definition_source": self.definition_source.to_dict(),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "AutonomyStateProvenance":
        return cls(
            str(raw["autonomy_state_id"]), float(raw["min_freedom_level"]),
            RelationshipSourceReference.from_dict(raw["definition_source"]),
        )


@dataclass(frozen=True, slots=True)
class TechnologySharingCondition:
    predicate: str
    operator: str
    value: str
    source: RelationshipSourceReference

    def to_dict(self) -> dict[str, Any]:
        return {
            "predicate": self.predicate, "operator": self.operator,
            "value": self.value, "source": self.source.to_dict(),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "TechnologySharingCondition":
        return cls(
            str(raw["predicate"]), str(raw["operator"]), str(raw["value"]),
            RelationshipSourceReference.from_dict(raw["source"]),
        )


@dataclass(frozen=True, slots=True)
class TechnologySharingGroupProvenance:
    group_id: str
    conditions: tuple[TechnologySharingCondition, ...]
    definition_source: RelationshipSourceReference

    def to_dict(self) -> dict[str, Any]:
        return {
            "group_id": self.group_id,
            "conditions": [row.to_dict() for row in self.conditions],
            "definition_source": self.definition_source.to_dict(),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "TechnologySharingGroupProvenance":
        return cls(
            str(raw["group_id"]),
            tuple(TechnologySharingCondition.from_dict(row) for row in raw.get("conditions", ()) or ()),
            RelationshipSourceReference.from_dict(raw["definition_source"]),
        )


@dataclass(frozen=True, slots=True)
class TechnologySharingFormulaProvenance:
    group_id: str
    per_country_bonus: float
    max_bonus: float
    categories: tuple[str, ...]
    common_source_set_sha256: str
    formula_source_sha256: str
    group_definition_source: RelationshipSourceReference
    per_country_bonus_source: RelationshipSourceReference
    max_bonus_source: RelationshipSourceReference
    counting_semantics: str = TECHNOLOGY_SHARING_COUNTING_SEMANTICS
    schema_version: int = TECHNOLOGY_SHARING_FORMULA_SCHEMA_VERSION
    version: str = TECHNOLOGY_SHARING_FORMULA_VERSION
    game_version: str = GAME_VERSION

    def __post_init__(self) -> None:
        if (
            self.schema_version != TECHNOLOGY_SHARING_FORMULA_SCHEMA_VERSION
            or self.version != TECHNOLOGY_SHARING_FORMULA_VERSION
            or self.game_version != GAME_VERSION
        ):
            raise StartingRelationshipError("unsupported technology-sharing formula schema/version")
        if self.counting_semantics != TECHNOLOGY_SHARING_COUNTING_SEMANTICS:
            raise StartingRelationshipError("unsupported technology-sharing member-count semantics")
        if not self.group_id or self.per_country_bonus < 0 or self.max_bonus < 0:
            raise StartingRelationshipError("malformed technology-sharing formula")
        if self.categories != tuple(sorted(set(self.categories))):
            raise StartingRelationshipError("technology-sharing formula categories must be unique and sorted")
        for value in (self.common_source_set_sha256, self.formula_source_sha256):
            if not re.fullmatch(r"[0-9a-f]{64}", value):
                raise StartingRelationshipError("technology-sharing formula source provenance is malformed")

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version,
            "version": self.version,
            "game_version": self.game_version,
            "counting_semantics": self.counting_semantics,
            "group_id": self.group_id,
            "per_country_bonus": self.per_country_bonus,
            "max_bonus": self.max_bonus,
            "categories": list(self.categories),
            "common_source_set_sha256": self.common_source_set_sha256,
            "formula_source_sha256": self.formula_source_sha256,
            "group_definition_source": self.group_definition_source.to_dict(),
            "per_country_bonus_source": self.per_country_bonus_source.to_dict(),
            "max_bonus_source": self.max_bonus_source.to_dict(),
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out

    @property
    def fingerprint(self) -> str:
        return _fingerprint("techsharingformula", self.to_dict(include_fingerprint=False))

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "TechnologySharingFormulaProvenance":
        if not isinstance(raw, Mapping):
            raise StartingRelationshipError("technology-sharing formula payload must be a mapping")
        try:
            state = cls(
                str(raw["group_id"]), float(raw["per_country_bonus"]), float(raw["max_bonus"]),
                tuple(map(str, raw.get("categories", ()) or ())),
                str(raw.get("common_source_set_sha256", "")), str(raw.get("formula_source_sha256", "")),
                RelationshipSourceReference.from_dict(raw["group_definition_source"]),
                RelationshipSourceReference.from_dict(raw["per_country_bonus_source"]),
                RelationshipSourceReference.from_dict(raw["max_bonus_source"]),
                str(raw.get("counting_semantics", "")), int(raw.get("schema_version", 0)),
                str(raw.get("version", "")), str(raw.get("game_version", "")),
            )
        except StartingRelationshipError:
            raise
        except (KeyError, TypeError, ValueError) as exc:
            raise StartingRelationshipError("malformed technology-sharing formula payload") from exc
        if raw.get("fingerprint") not in {None, state.fingerprint}:
            raise StartingRelationshipError("technology-sharing formula fingerprint mismatch")
        return state


@dataclass(frozen=True, slots=True)
class CountryStartingRelationship:
    country_tag: str
    faction: FactionMembershipProvenance | None
    subject_autonomy: SubjectAutonomyProvenance | None
    technology_sharing_memberships: tuple[TechnologySharingMembershipProvenance, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "country_tag": self.country_tag,
            "faction": None if self.faction is None else self.faction.to_dict(),
            "subject_autonomy": None if self.subject_autonomy is None else self.subject_autonomy.to_dict(),
            "technology_sharing_memberships": [row.to_dict() for row in self.technology_sharing_memberships],
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "CountryStartingRelationship":
        return cls(
            str(raw["country_tag"]),
            None if raw.get("faction") is None else FactionMembershipProvenance.from_dict(raw["faction"]),
            None if raw.get("subject_autonomy") is None else SubjectAutonomyProvenance.from_dict(raw["subject_autonomy"]),
            tuple(TechnologySharingMembershipProvenance.from_dict(row)
                  for row in raw.get("technology_sharing_memberships", ()) or ()),
        )


@dataclass(frozen=True, slots=True)
class TechnologySharingEligibility:
    country_tag: str
    group_id: str
    eligible: bool
    proven_conditions: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "country_tag": self.country_tag, "group_id": self.group_id,
            "eligible": self.eligible, "proven_conditions": list(self.proven_conditions),
        }


@dataclass(frozen=True, slots=True)
class StartingRelationshipSnapshot:
    effective_date: str
    enabled_dlcs: tuple[str, ...]
    common_source_set_sha256: str
    context_source_sha256: str
    relationship_source_sha256: str
    autonomy_states: tuple[AutonomyStateProvenance, ...]
    countries: tuple[CountryStartingRelationship, ...]
    technology_sharing_groups: tuple[TechnologySharingGroupProvenance, ...]
    schema_version: int = STARTING_RELATIONSHIP_SCHEMA_VERSION
    version: str = STARTING_RELATIONSHIP_VERSION
    game_version: str = GAME_VERSION
    status: str = STARTING_RELATIONSHIP_STATUS

    def __post_init__(self) -> None:
        if self.schema_version != STARTING_RELATIONSHIP_SCHEMA_VERSION or self.version != STARTING_RELATIONSHIP_VERSION:
            raise StartingRelationshipError("unsupported starting-relationship schema/version")
        if self.game_version != GAME_VERSION or self.status != STARTING_RELATIONSHIP_STATUS:
            raise StartingRelationshipError("incompatible starting-relationship game/status provenance")
        if date.fromisoformat(self.effective_date) != date(1936, 1, 1):
            raise StartingRelationshipError("v0.1 starting relationships support only 1936-01-01")
        for value in (self.common_source_set_sha256, self.context_source_sha256, self.relationship_source_sha256):
            if not re.fullmatch(r"[0-9a-f]{64}", value):
                raise StartingRelationshipError("starting-relationship source provenance is missing or malformed")
        tags = [row.country_tag for row in self.countries]
        if tags != sorted(set(tags)):
            raise StartingRelationshipError("starting-relationship countries must be unique and tag-sorted")
        if self.enabled_dlcs != tuple(sorted(set(self.enabled_dlcs))):
            raise StartingRelationshipError("enabled DLC provenance must be unique and sorted")
        groups = [row.group_id for row in self.technology_sharing_groups]
        if groups != sorted(set(groups)):
            raise StartingRelationshipError("technology-sharing groups must be unique and ID-sorted")
        autonomy_ids = [row.autonomy_state_id for row in self.autonomy_states]
        if autonomy_ids != sorted(set(autonomy_ids)):
            raise StartingRelationshipError("autonomy states must be unique and ID-sorted")
        autonomy_by_id = {row.autonomy_state_id: row for row in self.autonomy_states}
        group_ids = set(groups)
        for group in self.technology_sharing_groups:
            for condition in group.conditions:
                if condition.predicate == "is_in_faction_with":
                    if condition.operator != "=" or not re.fullmatch(r"[A-Z0-9]{3}", condition.value):
                        raise StartingRelationshipError("malformed technology-sharing faction condition")
                elif condition.predicate == "compare_autonomy_state":
                    if condition.operator not in {">", ">="} or condition.value not in autonomy_by_id:
                        raise StartingRelationshipError("malformed technology-sharing autonomy condition")
                else:
                    raise StartingRelationshipError(
                        f"unsupported consequential technology-sharing condition {condition.predicate!r}"
                    )
        for country in self.countries:
            if not re.fullmatch(r"[A-Z0-9]{3}", country.country_tag):
                raise StartingRelationshipError("malformed relationship country tag")
            if country.faction is not None:
                faction = country.faction
                if faction.country_tag != country.country_tag or not re.fullmatch(r"[A-Z0-9]{3}", faction.leader_tag):
                    raise StartingRelationshipError("faction provenance is not bound to its country")
                if not faction.faction_template_id or not faction.faction_name:
                    raise StartingRelationshipError("faction provenance is incomplete")
            if country.subject_autonomy is not None:
                subject = country.subject_autonomy
                definition = autonomy_by_id.get(subject.autonomy_state_id)
                if (
                    subject.country_tag != country.country_tag
                    or not re.fullmatch(r"[A-Z0-9]{3}", subject.overlord_tag)
                    or definition is None
                ):
                    raise StartingRelationshipError("subject/autonomy provenance is inconsistent")
            memberships = country.technology_sharing_memberships
            membership_ids = [row.group_id for row in memberships]
            if membership_ids != sorted(set(membership_ids)):
                raise StartingRelationshipError("technology-sharing memberships must be unique and sorted")
            if any(row.country_tag != country.country_tag or row.group_id not in group_ids for row in memberships):
                raise StartingRelationshipError("technology-sharing membership provenance is inconsistent")

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version, "version": self.version,
            "game_version": self.game_version, "status": self.status,
            "effective_date": self.effective_date, "enabled_dlcs": list(self.enabled_dlcs),
            "common_source_set_sha256": self.common_source_set_sha256,
            "context_source_sha256": self.context_source_sha256,
            "relationship_source_sha256": self.relationship_source_sha256,
            "autonomy_states": [row.to_dict() for row in self.autonomy_states],
            "countries": [row.to_dict() for row in self.countries],
            "technology_sharing_groups": [row.to_dict() for row in self.technology_sharing_groups],
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out

    @property
    def fingerprint(self) -> str:
        return _fingerprint("startingrelationships", self.to_dict(include_fingerprint=False))

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "StartingRelationshipSnapshot":
        if not isinstance(raw, Mapping):
            raise StartingRelationshipError("starting-relationship payload must be a mapping")
        try:
            state = cls(
                str(raw["effective_date"]), tuple(map(str, raw.get("enabled_dlcs", ()) or ())),
                str(raw.get("common_source_set_sha256", "")), str(raw.get("context_source_sha256", "")),
                str(raw.get("relationship_source_sha256", "")),
                tuple(AutonomyStateProvenance.from_dict(row) for row in raw.get("autonomy_states", ()) or ()),
                tuple(CountryStartingRelationship.from_dict(row) for row in raw.get("countries", ()) or ()),
                tuple(TechnologySharingGroupProvenance.from_dict(row)
                      for row in raw.get("technology_sharing_groups", ()) or ()),
                int(raw.get("schema_version", 0)), str(raw.get("version", "")),
                str(raw.get("game_version", "")), str(raw.get("status", "")),
            )
        except StartingRelationshipError:
            raise
        except (KeyError, TypeError, ValueError) as exc:
            raise StartingRelationshipError("malformed starting-relationship payload") from exc
        if raw.get("fingerprint") not in {None, state.fingerprint}:
            raise StartingRelationshipError("starting-relationship fingerprint mismatch")
        return state

    def country(self, country_tag: str) -> CountryStartingRelationship:
        tag = str(country_tag).upper()
        row = next((item for item in self.countries if item.country_tag == tag), None)
        if row is None:
            raise StartingRelationshipError(f"country {tag} is absent from relationship snapshot")
        return row

    def technology_sharing_eligibility(self, country_tag: str, group_id: str) -> TechnologySharingEligibility:
        country = self.country(country_tag)
        group = next((row for row in self.technology_sharing_groups if row.group_id == group_id), None)
        if group is None:
            raise StartingRelationshipError(f"technology-sharing group {group_id!r} is not source-proven")
        if not any(row.group_id == group_id for row in country.technology_sharing_memberships):
            raise StartingRelationshipError(
                f"{country.country_tag} technology-sharing membership in {group_id!r} is unknown"
            )
        proven = ["explicit_source_membership"]
        for condition in group.conditions:
            if condition.predicate == "is_in_faction_with" and condition.operator == "=":
                other = self.country(condition.value)
                if country.faction is None or other.faction is None:
                    raise StartingRelationshipError("technology-sharing faction condition cannot be proved")
                if country.faction.faction_template_id != other.faction.faction_template_id:
                    raise StartingRelationshipError("technology-sharing faction condition is false")
                proven.append(f"is_in_faction_with:{condition.value}")
            elif condition.predicate == "compare_autonomy_state" and condition.operator in {">", ">="}:
                if country.subject_autonomy is None:
                    raise StartingRelationshipError("technology-sharing autonomy condition cannot be proved")
                threshold = next(
                    (row for row in self.autonomy_states if row.autonomy_state_id == condition.value),
                    None,
                )
                if threshold is None:
                    raise StartingRelationshipError("technology-sharing autonomy threshold cannot be proved")
                actual_definition = next(
                    (row for row in self.autonomy_states
                     if row.autonomy_state_id == country.subject_autonomy.autonomy_state_id),
                    None,
                )
                if actual_definition is None:
                    raise StartingRelationshipError("technology-sharing autonomy state cannot be proved")
                actual = actual_definition.min_freedom_level
                passed = (
                    actual > threshold.min_freedom_level
                    if condition.operator == ">" else actual >= threshold.min_freedom_level
                )
                if not passed:
                    raise StartingRelationshipError("technology-sharing autonomy condition is false")
                proven.append(f"compare_autonomy_state:{condition.operator}:{condition.value}")
            else:
                raise StartingRelationshipError(
                    f"unsupported consequential technology-sharing condition {condition.predicate!r}"
                )
        return TechnologySharingEligibility(country.country_tag, group_id, True, tuple(proven))


class StartingRelationshipCompiler:
    """Compile a narrow, exact 1936 baseline relationship snapshot."""

    _PREFIXES = (
        "history/countries/", "common/factions/templates/",
        "common/autonomous_states/", "common/technology_sharing/",
    )

    def __init__(self, hoi4_source: str | Path, compiled_game_data: str | Path):
        self.source = open_source(hoi4_source)
        self.parser = ClausewitzParser()
        context = CountryStateCompiler(hoi4_source, compiled_game_data)
        self.context_source_sha256 = context.context_source_sha
        self.common_source_set_sha256 = str(context.game_data_source_sha or "")
        self._files: dict[str, SourceFile] = {}
        for prefix in self._PREFIXES:
            for source_file in self.source.iter_files(prefix):
                self._files[source_file.path] = source_file
        digest = sha256()
        for path, source_file in sorted(self._files.items()):
            digest.update(path.encode()); digest.update(b"\0")
            digest.update(source_file.sha256.encode()); digest.update(b"\n")
        self.relationship_source_sha256 = digest.hexdigest()

    @staticmethod
    def _ref(source_file: SourceFile, assignment: Assignment) -> RelationshipSourceReference:
        return RelationshipSourceReference(source_file.path, int(assignment.line or 0), source_file.sha256)

    def _dlc_condition(self, block: Block, enabled_dlcs: set[str]) -> bool | None:
        values: list[bool] = []
        for assignment in block.assignments():
            key = assignment.key.lower()
            if key == "has_dlc" and isinstance(assignment.value, Scalar):
                values.append(str(assignment.value.value) in enabled_dlcs)
            elif key in {"or", "and", "not"} and isinstance(assignment.value, Block):
                nested = self._dlc_condition(assignment.value, enabled_dlcs)
                if nested is None:
                    return None
                if key == "not": values.append(not nested)
                elif key == "or": values.append(any(self._condition_terms(assignment.value, enabled_dlcs)))
                else: values.append(all(self._condition_terms(assignment.value, enabled_dlcs)))
            else:
                return None
        return all(values)

    def _condition_terms(self, block: Block, enabled_dlcs: set[str]) -> list[bool]:
        out = []
        for assignment in block.assignments():
            if assignment.key.lower() == "has_dlc" and isinstance(assignment.value, Scalar):
                out.append(str(assignment.value.value) in enabled_dlcs)
            elif isinstance(assignment.value, Block):
                value = self._dlc_condition(Block((assignment,)), enabled_dlcs)
                if value is None:
                    raise StartingRelationshipError("unsupported consequential starting relationship condition")
                out.append(value)
            else:
                raise StartingRelationshipError("unsupported consequential starting relationship condition")
        return out

    @staticmethod
    def _contains_relationship_effect(block: Block) -> bool:
        keys = {
            "create_faction_from_template", "add_to_faction", "set_autonomy",
            "puppet", "add_to_tech_sharing_group",
        }
        for assignment in block.assignments():
            if assignment.key.lower() in keys:
                return True
            if isinstance(assignment.value, Block) and StartingRelationshipCompiler._contains_relationship_effect(assignment.value):
                return True
        return False

    def technology_sharing_formula(self, group_id: str) -> TechnologySharingFormulaProvenance:
        requested = str(group_id).strip()
        if not requested:
            raise StartingRelationshipError("technology-sharing group ID must be nonblank")
        found: tuple[SourceFile, Assignment, Block] | None = None
        for path, source_file in sorted(self._files.items()):
            if not path.startswith("common/technology_sharing/"):
                continue
            parsed = self.parser.parse(source_file.text())
            for assignment in parsed.assignments("technology_sharing_group"):
                if not isinstance(assignment.value, Block):
                    continue
                if str(scalar(assignment.value.getone("id"), "")) == requested:
                    if found is not None:
                        raise StartingRelationshipError(
                            f"technology-sharing group {requested!r} has duplicate source definitions"
                        )
                    found = (source_file, assignment, assignment.value)
        if found is None:
            raise StartingRelationshipError(f"technology-sharing group {requested!r} is not source-defined")
        source_file, assignment, block = found
        bonus_assignment = next(iter(block.assignments("research_sharing_per_country_bonus")), None)
        bonus = scalar(bonus_assignment.value, None) if bonus_assignment is not None else None
        if not isinstance(bonus, (int, float)) or isinstance(bonus, bool):
            raise StartingRelationshipError(f"technology-sharing group {requested!r} lacks numeric per-country bonus")
        categories_block = block.getone("categories")
        categories = (
            tuple(sorted(str(scalar(row, "")) for row in categories_block.bare_values()))
            if isinstance(categories_block, Block) else ()
        )

        define_files = tuple(self.source.iter_files("common/defines/00_defines.lua"))
        if len(define_files) != 1:
            raise StartingRelationshipError("authoritative NTechnology defines source is missing or ambiguous")
        define_file = define_files[0]
        maximum = None
        maximum_line = 0
        for line_number, line in enumerate(define_file.text().splitlines(), 1):
            match = re.search(r"\bMAX_TECH_SHARING_BONUS\s*=\s*([0-9]+(?:\.[0-9]+)?)", line)
            if match:
                if maximum is not None:
                    raise StartingRelationshipError("MAX_TECH_SHARING_BONUS is multiply defined")
                maximum = float(match.group(1)); maximum_line = line_number
        if maximum is None:
            raise StartingRelationshipError("MAX_TECH_SHARING_BONUS is absent from authoritative defines")

        digest = sha256()
        for item in sorted((source_file, define_file), key=lambda row: row.path):
            digest.update(item.path.encode()); digest.update(b"\0")
            digest.update(item.sha256.encode()); digest.update(b"\n")
        return TechnologySharingFormulaProvenance(
            requested, float(bonus), maximum, categories,
            self.common_source_set_sha256, digest.hexdigest(),
            self._ref(source_file, assignment), self._ref(source_file, bonus_assignment),
            RelationshipSourceReference(define_file.path, maximum_line, define_file.sha256),
        )

    def compile(
        self, country_tags: Iterable[str], *, effective_date: str | date = "1936-01-01",
        enabled_dlcs: Iterable[str] = (), technology_sharing_group_ids: Iterable[str] = (),
    ) -> StartingRelationshipSnapshot:
        at = effective_date if isinstance(effective_date, date) else date.fromisoformat(str(effective_date))
        if at != date(1936, 1, 1):
            raise StartingRelationshipError("v0.1 compiles only the 1936-01-01 starting relationship state")
        requested = sorted(set(str(tag).upper().strip() for tag in country_tags))
        if not requested or any(len(tag) != 3 for tag in requested):
            raise StartingRelationshipError("country_tags must contain canonical three-letter tags")
        dlcs = set(map(str, enabled_dlcs))
        requested_groups = sorted(set(map(str, technology_sharing_group_ids)))

        autonomy_defs: dict[str, tuple[float, RelationshipSourceReference]] = {}
        faction_templates: dict[str, tuple[str, RelationshipSourceReference]] = {}
        group_defs: dict[str, TechnologySharingGroupProvenance] = {}
        for path, source_file in sorted(self._files.items()):
            try:
                parsed = self.parser.parse(source_file.text())
            except Exception:
                # The narrow compiler never relies on a partially parsed file.
                # A required definition missing as a result is rejected below.
                continue
            if path.startswith("common/autonomous_states/"):
                for assignment in parsed.assignments("autonomy_state"):
                    block = assignment.value
                    if not isinstance(block, Block): continue
                    state_id = scalar(block.getone("id"), None)
                    minimum = scalar(block.getone("min_freedom_level"), None)
                    if state_id is not None and isinstance(minimum, (int, float)) and not isinstance(minimum, bool):
                        autonomy_defs[str(state_id)] = (float(minimum), self._ref(source_file, assignment))
            elif path.startswith("common/factions/templates/"):
                for assignment in parsed.assignments():
                    if not isinstance(assignment.value, Block): continue
                    name = scalar(assignment.value.getone("name"), assignment.key)
                    faction_templates[str(assignment.key)] = (str(name), self._ref(source_file, assignment))
            elif path.startswith("common/technology_sharing/"):
                for assignment in parsed.assignments("technology_sharing_group"):
                    block = assignment.value
                    if not isinstance(block, Block): continue
                    group_id = scalar(block.getone("id"), None)
                    if group_id is None or str(group_id) not in requested_groups: continue
                    available = block.getone("available")
                    conditions = []
                    if isinstance(available, Block):
                        for condition in available.assignments():
                            if not isinstance(condition.value, Scalar):
                                raise StartingRelationshipError(
                                    f"unsupported consequential technology-sharing condition {condition.key!r}"
                                )
                            predicate = condition.key.lower()
                            if predicate not in {"is_in_faction_with", "compare_autonomy_state"}:
                                raise StartingRelationshipError(
                                    f"unsupported consequential technology-sharing condition {predicate!r}"
                                )
                            conditions.append(TechnologySharingCondition(
                                predicate, condition.operator, str(condition.value.value),
                                RelationshipSourceReference(source_file.path, int(condition.line or 0), source_file.sha256),
                            ))
                    group_defs[str(group_id)] = TechnologySharingGroupProvenance(
                        str(group_id), tuple(conditions), self._ref(source_file, assignment),
                    )
        missing_groups = sorted(set(requested_groups) - set(group_defs))
        if missing_groups:
            raise StartingRelationshipError(f"technology-sharing groups are not source-defined: {missing_groups}")

        created: dict[str, tuple[str, RelationshipSourceReference]] = {}
        faction_adds: dict[str, list[tuple[str, RelationshipSourceReference]]] = {}
        autonomy_assignments: dict[str, tuple[str, str, float | None, RelationshipSourceReference]] = {}
        sharing_memberships: dict[str, list[TechnologySharingMembershipProvenance]] = {}

        def walk(block: Block, source_file: SourceFile, owner_tag: str) -> None:
            for assignment in block.assignments():
                key = assignment.key.lower()
                if _DATE_KEY.fullmatch(assignment.key):
                    continue
                if key in {"if", "if_"} and isinstance(assignment.value, Block):
                    limit = assignment.value.getone("limit")
                    decision = self._dlc_condition(limit, dlcs) if isinstance(limit, Block) else None
                    if decision is None:
                        if self._contains_relationship_effect(assignment.value):
                            raise StartingRelationshipError(
                                f"{source_file.path}:{assignment.line}: unsupported consequential starting relationship condition"
                            )
                        continue
                    if decision:
                        selected = Block(tuple(
                            row for row in assignment.value.items
                            if not (isinstance(row, Assignment) and row.key.lower() in {"limit", "else"})
                        ))
                        walk(selected, source_file, owner_tag)
                    else:
                        alternate = assignment.value.getone("else")
                        if isinstance(alternate, Block): walk(alternate, source_file, owner_tag)
                    continue
                if key == "create_faction_from_template" and isinstance(assignment.value, Scalar):
                    created[owner_tag] = (str(assignment.value.value), self._ref(source_file, assignment))
                elif key == "add_to_faction" and isinstance(assignment.value, Scalar):
                    faction_adds.setdefault(owner_tag, []).append((str(assignment.value.value).upper(), self._ref(source_file, assignment)))
                elif key == "set_autonomy" and isinstance(assignment.value, Block):
                    target = scalar(assignment.value.getone("target"), None)
                    state_id = scalar(assignment.value.getone("autonomous_state"), None)
                    freedom = scalar(assignment.value.getone("freedom_level"), None)
                    if target is None or state_id is None:
                        raise StartingRelationshipError(f"{source_file.path}:{assignment.line}: malformed set_autonomy")
                    autonomy_assignments[str(target).upper()] = (
                        owner_tag, str(state_id), None if freedom is None else float(freedom), self._ref(source_file, assignment),
                    )
                elif key == "puppet" and isinstance(assignment.value, Scalar):
                    target = str(assignment.value.value).upper()
                    autonomy_assignments[target] = (owner_tag, "autonomy_puppet", None, self._ref(source_file, assignment))
                elif key == "add_to_tech_sharing_group" and isinstance(assignment.value, Scalar):
                    group_id = str(assignment.value.value)
                    if group_id in requested_groups:
                        sharing_memberships.setdefault(owner_tag, []).append(
                            TechnologySharingMembershipProvenance(owner_tag, group_id, self._ref(source_file, assignment))
                        )

        country_files = {}
        for path, source_file in self._files.items():
            if not path.startswith("history/countries/"): continue
            tag = Path(path).name.split(" - ", 1)[0].split("-", 1)[0].strip().upper()
            country_files[tag] = source_file
        for tag in requested:
            source_file = country_files.get(tag)
            if source_file is None:
                raise StartingRelationshipError(f"country {tag} has no authoritative history source")
            walk(self.parser.parse(source_file.text()), source_file, tag)

        faction_by_member: dict[str, FactionMembershipProvenance] = {}
        for leader, (template_id, creation_source) in created.items():
            template = faction_templates.get(template_id)
            if template is None:
                raise StartingRelationshipError(f"faction template {template_id!r} is not source-defined")
            name, template_source = template
            for member, member_source in faction_adds.get(leader, ()):
                if member in faction_by_member:
                    raise StartingRelationshipError(f"country {member} has conflicting starting faction provenance")
                faction_by_member[member] = FactionMembershipProvenance(
                    template_id, name, leader, member, template_source,
                    creation_source, member_source,
                )

        countries = []
        for tag in requested:
            subject = None
            if tag in autonomy_assignments:
                overlord, state_id, freedom, assignment_source = autonomy_assignments[tag]
                definition = autonomy_defs.get(state_id)
                if definition is None:
                    raise StartingRelationshipError(f"autonomy state {state_id!r} is not source-defined")
                minimum, definition_source = definition
                subject = SubjectAutonomyProvenance(
                    tag, overlord, state_id, freedom, assignment_source, definition_source,
                )
            countries.append(CountryStartingRelationship(
                tag, faction_by_member.get(tag), subject,
                tuple(sorted(sharing_memberships.get(tag, ()), key=lambda row: row.group_id)),
            ))

        needed_autonomy_ids = {
            row.subject_autonomy.autonomy_state_id
            for row in countries if row.subject_autonomy is not None
        }
        needed_autonomy_ids.update(
            condition.value
            for group in group_defs.values()
            for condition in group.conditions
            if condition.predicate == "compare_autonomy_state"
        )
        missing_autonomy = sorted(needed_autonomy_ids - set(autonomy_defs))
        if missing_autonomy:
            raise StartingRelationshipError(
                f"autonomy states are not source-defined: {missing_autonomy}"
            )

        snapshot = StartingRelationshipSnapshot(
            at.isoformat(), tuple(sorted(dlcs)), self.common_source_set_sha256,
            self.context_source_sha256, self.relationship_source_sha256,
            tuple(AutonomyStateProvenance(key, autonomy_defs[key][0], autonomy_defs[key][1])
                  for key in sorted(needed_autonomy_ids)),
            tuple(countries), tuple(group_defs[key] for key in sorted(group_defs)),
        )
        return snapshot
