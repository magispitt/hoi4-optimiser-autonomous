"""Country summary from a compatible HOI4 1.19.2 save (PLANNING_APPROXIMATION, X028).

Save-state start (1/2). For any tag in a plaintext or melted 1.19.2 save (``HOI4txt``), report what the
certified save parser in ``workspace/campaign/src/hoi4_campaign_orchestrator/binary_save_import.py``
represents, by importing it unmodified:

  * ``_extract_melted`` (bounded streaming extraction of the tag's ``countries`` block, the equipment
    registry and ``strategic_air``), ``_parse_country``, ``_equipment_registry``, ``_parse_version`` and
    ``_parse_game_date`` (``save_state_foundation.Hoi4SerializedClock``).

Values the parser reads from the save are SOURCE_DERIVED (observed). Requested fields it does not
represent are listed UNRESOLVED and never defaulted (construction lines, building slots, available
manpower, the law/idea split).

Owned and controlled states, civilian/military factories, dockyards and owned-state building levels are not
represented by the certified parser either. When the save has a top-level ``states`` block they are read by the
``tools.approx.save_start`` states-block reader and tagged APPROXIMATED (X092); otherwise UNRESOLVED.

``HOI4bin5`` (ironman/binary) saves are decoded only by the pinned Rakaly 0.8.19 identity recorded in
``working/v090/save_state_evidence/V090_EXISTING_EVIDENCE_FREEZE_1.19.2.json`` ``decoder_provenance``,
and only when that executable is supplied locally (``--decoder PATH`` or env ``HOI4_RAKALY``) and its
byte count, sha256 and version match (the certified ``RakalyHoi4BinaryDecoder._verify``). Nothing is
downloaded. Otherwise the save fails closed with ``DECODER_UNAVAILABLE`` (exit 2).

Never writes to or feeds back into certified v0.89, exact owners, evidence or audits; never exactness
evidence. Nothing here is specific to a country.

CLI:  python -m tools.approx.save_summary --save PATH --tag <TAG> [--decoder PATH] [--format text|json|markdown]
      python -m tools.approx.save_summary --uk-freeze-check [--uk-save PATH] [--decoder PATH]   (SKIP when unavailable)
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from tools.approx import save_start as sst
from tools.approx.clausewitz import REPO_ROOT
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "save_summary/1"
SAVE_SRC = (REPO_ROOT / "workspace" / "campaign" / "src", REPO_ROOT / "workspace" / "shared" / "src")
FREEZE = REPO_ROOT / "working" / "v090" / "save_state_evidence" / "V090_EXISTING_EVIDENCE_FREEZE_1.19.2.json"
FIXTURE = REPO_ROOT / "workspace" / "campaign" / "tests" / "fixtures" / "v085_minimal_1_19_2.melted.hoi4"
VERSION_PREFIX = "1.19.2."
PARSER = "workspace/campaign/src/hoi4_campaign_orchestrator/binary_save_import.py (imported unmodified)"
_STATES = "the certified parser does not represent the save's states block"
UNRESOLVED_FIELDS = {
    "owned_states": f"{_STATES} (ownership)",
    "controlled_states": f"{_STATES} (control)",
    "civilian_factories": f"{_STATES} (state buildings)",
    "military_factories": f"{_STATES} (state buildings)",
    "dockyards": f"{_STATES} (state buildings)",
    "state_buildings": f"{_STATES} (state buildings, including infrastructure)",
    "building_slots": "building slots per state are not read from the save",
    "construction_lines": "construction queue is not represented by the certified parser, and no other reader "
                          "of its format exists here",
    "available_manpower": "the parser reads only the raw manpower ratio field and marks its mapping to "
                          "available manpower unsupported",
    "laws_vs_ideas": "the save lists laws and ideas together under politics.ideas; the split is not made",
}


class SaveSummaryError(ValueError):
    """Fail-closed error (CLI exit 2)."""

    def __init__(self, message, code="FAILED_CLOSED"):
        super().__init__(message)
        self.code = code


def _parser():
    for p in SAVE_SRC:
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    from hoi4_campaign_orchestrator import binary_save_import as bsi
    return bsi


def decoder_provenance():
    """The pinned Rakaly identity recorded in the frozen v0.90 evidence (read-only)."""
    prov = json.loads(FREEZE.read_text(encoding="utf-8")).get("decoder_provenance")
    if not prov or prov.get("decoder") != "rakaly" or prov.get("version") != "0.8.19":
        raise SaveSummaryError("frozen evidence has no Rakaly 0.8.19 decoder_provenance", "DECODER_UNAVAILABLE")
    return prov


def melt_binary(save, decoder=None):
    """Decode a HOI4bin5 save with the verified pinned decoder into a temp melt; returns its Path."""
    bsi = _parser()
    decoder = decoder or os.environ.get("HOI4_RAKALY")
    if not decoder or not Path(decoder).is_file():
        raise SaveSummaryError("HOI4bin5 save needs the pinned Rakaly 0.8.19 executable recorded in "
                               f"{FREEZE.name} decoder_provenance; none supplied locally (--decoder / HOI4_RAKALY). "
                               "No decoder is downloaded.", "DECODER_UNAVAILABLE")
    prov = decoder_provenance()
    dec = bsi.RakalyHoi4BinaryDecoder(decoder, provenance=prov)
    try:
        dec._verify()
    except bsi.BinarySaveImportError as exc:
        raise SaveSummaryError(f"decoder rejected: {exc}", "DECODER_UNAVAILABLE") from exc
    out = Path(tempfile.mkdtemp(prefix="hoi4_save_summary_")) / "melted.hoi4"
    args = [str(dec.executable)] + [str(save) if a == "<save>" else str(out) if a == "<output>" else a
                                    for a in prov["invocation"]]
    res = subprocess.run(args, capture_output=True, text=True, check=False)
    if res.returncode not in (0, 1) or not out.is_file():
        raise SaveSummaryError(f"decoder exited {res.returncode}: {res.stderr.strip()[-300:]}")
    return out


FACTORY_FIELDS = {"civilian_factories": "industrial_complex", "military_factories": "arms_factory",
                  "dockyards": "dockyard"}
STATE_FIELDS = ("owned_states", "controlled_states", *FACTORY_FIELDS, "state_buildings")


def _ids(ids):
    return sorted((int(i) if i.isdigit() else i for i in ids), key=lambda i: (isinstance(i, str), i))


def state_values(melted, tag):
    """({field: tagged APPROXIMATED value}, {field: why unavailable}) from the save's states block."""
    try:
        info, note = sst.read_states(melted, tag)
    except (sst.SaveStartError, UnicodeDecodeError) as exc:
        info, note = None, f"states block unreadable: {exc}"
    if info is not None and not info["owned"] and not info["controlled"]:
        info, note = None, f"{tag} owns or controls no state in the save states block"
    if info is None:
        return {}, {f: note for f in STATE_FIELDS}
    values, why = {}, {}

    def put(field, value, extra):
        values[field] = tagged(value, "APPROXIMATED", f"{extra}; {sst.STATES_READER}")

    if info["owned"]:
        put("owned_states", _ids(info["owned"]), "states whose owner is the tag")
        put("state_buildings", {str(s): dict(sorted(v.items())) for s, v in info["owned"].items()},
            "building levels per owned state; a building not listed was not read"
            + (f"; entries without a readable level: {info['unread']}" if info["unread"] else "")
            + (f"; owned states without a buildings block: {_ids(info['no_buildings'])}"
               if info["no_buildings"] else ""))
    else:
        why["owned_states"] = why["state_buildings"] = f"{tag} owns no state in the save states block"
    if info["controlled"] is None:
        why["controlled_states"] = "no state in the save states block names a controller"
    else:
        put("controlled_states", _ids(info["controlled"]),
            f"states whose controller is the tag; {info['without_controller']} states name no controller "
            "and are not assumed controlled")
    gap = sst.factory_gap(info, tag)
    for field, building in FACTORY_FIELDS.items():
        if gap:
            why[field] = gap
        else:
            put(field, sum(v.get(building, 0) for v in info["owned"].values()),
                f"sum of {building} levels over {len(info['owned'])} owned states"
                + (f" ({len(info['no_buildings'])} without a buildings block count as none)"
                   if info["no_buildings"] else ""))
    return values, why


def summarize(save, tag, decoder=None):
    """Summary dict for ``tag`` in ``save``; every value tagged."""
    bsi = _parser()
    save = Path(save)
    try:
        kind = bsi.detect_hoi4_save_type(save)
    except bsi.BinarySaveImportError as exc:
        raise SaveSummaryError(str(exc)) from exc
    melted = melt_binary(save, decoder) if kind["save_type"] == "HOI4BIN5_BINARY" else save
    tag = str(tag).strip().upper()
    if not (len(tag) == 3 and tag.isalnum()):
        raise SaveSummaryError(f"--tag must be a three-character country tag, got {tag!r}")
    try:
        ex = bsi._extract_melted(melted, tag)
    except bsi.BinarySaveImportError as exc:
        raise SaveSummaryError(f"tag {tag} not summarisable from this save: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise SaveSummaryError(f"save is not UTF-8 text: {exc}") from exc
    try:
        build = bsi._parse_version(ex.metadata.get("version", ""))
        if not build["game_version"].startswith(VERSION_PREFIX):
            raise SaveSummaryError(f"save game version {build['game_version']} is not 1.19.2")
        sdate, shour = bsi._parse_game_date(ex.metadata.get("date", ""))
        parsed_tag, obs, used = bsi._parse_country(ex.country_text)
        registry = bsi._equipment_registry(bsi._as_block(
            bsi.ClausewitzParser().parse(ex.equipment_text).getone("equipments"), "equipments"))
    except (bsi.BinarySaveImportError, ValueError, TypeError, KeyError) as exc:
        if isinstance(exc, SaveSummaryError):
            raise
        raise SaveSummaryError(f"certified parser rejected the {tag} block: {exc}") from exc
    if parsed_tag != tag:
        raise SaveSummaryError(f"country block parsed as {parsed_tag}, expected {tag}")
    S = "SOURCE_DERIVED"
    obsn = "observed in the save by the certified parser"

    def model(eid):
        m = registry.get(int(eid))
        return None if m is None else {k: m[k] for k in ("archetype", "name", "creator", "version") if k in m}

    lines = [{**ln, "model": model(ln["equipment_id"])} for ln in obs["economy"]["military_production_lines"]]
    stock = [{**r, "model": model(r["equipment_id"])} for r in obs["economy"]["equipment_stockpile"]]
    states, why = state_values(melted, tag)
    unresolved = [tagged(f"{k}: {v}" + (f" ({why[k]})" if k in why else ""), "UNRESOLVED")
                  for k, v in UNRESOLVED_FIELDS.items() if k not in states]
    missing = sorted(i for i in used if i not in registry)
    if missing:
        unresolved.append(tagged(f"equipment ids not in the save's registry: {missing}", "UNRESOLVED"))
    tokens = [t["token_id"] for t in ex.unknown_tokens if t.get("scopes", {}).get(f"countries/{tag}")]
    if tokens:
        unresolved.append(tagged(f"unresolved decoder tokens in the {tag} block: {tokens}", "UNRESOLVED"))
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "tag": tag, "parser": PARSER,
        "save": {"file": save.name, "format": kind["save_type"], "bytes": kind["bytes"],
                 "decoded_by": "pinned Rakaly 0.8.19 (verified)" if melted is not save else None},
        "player": tagged(ex.metadata.get("player", "").strip('"') or None, S, "save header"),
        "is_player": ex.metadata.get("player", "").strip('"') == tag,
        "game_version": tagged(build["game_version"], S, "save header build string"),
        "date": tagged(sdate, S, "save header"), "hour": tagged(shour, S, "save header"),
        "ideology": tagged(obs["politics"]["ruling_party"], S, obsn + " (politics.ruling_party)"),
        "ideas_and_laws": tagged(obs["politics"]["ideas"], S, obsn + " (politics.ideas; laws and ideas together)"),
        "political_power": tagged(obs["politics"]["political_power"], S, obsn),
        "stability": tagged(obs["public_support"]["stability"], S, obsn),
        "war_support": tagged(obs["public_support"]["war_support"], S, obsn),
        "manpower_raw_ratio": tagged(obs["manpower"]["raw_ratio"], S, obsn + "; " + obs["manpower"]["semantic_status"]),
        "research_slots": tagged(obs["research"]["research_slots"], S, obsn),
        "researched_technologies": tagged(sorted(t["technology"] for t in obs["research"]["completed"]), S,
                                          obsn + " (technology entries with a level)"),
        "active_research": tagged([{k: t[k] for k in ("technology", "research_points", "points_factor") if k in t}
                                   for t in obs["research"]["active"]], S, obsn),
        "focus": tagged(obs["focus"], S, obsn),
        "military_production_lines": tagged(lines, S, obsn + "; models from the save's equipment registry"),
        "equipment_stockpile": tagged(stock, S, obsn),
        "country_buildings_raw": tagged(obs["economy"]["country_buildings_raw"], S,
                                        obsn + " (country-level buildings block only; not state factories)"),
        "experience": tagged(obs["experience"], S, obsn),
        "force_record_counts": tagged({k: obs["forces"][k] for k in
                                       ("division_record_count", "fleet_record_count", "deployment_queue_record_count")},
                                      S, obsn + "; " + obs["forces"]["mapping_status"]),
        **states,
        "unresolved": unresolved,
        "_observed": obs,
    }


def uk_freeze_check(uk_save=None, decoder=None):
    """UK frozen evidence: a supplied UK save, identified by its raw sha256 among the freeze's
    ``boundaries[*].raw``, must reproduce that boundary's frozen military line fields (line id, equipment
    model id, active factories, cost, produced progress, factory efficiencies). The boundary's factory
    capacity counts are listed as not checkable, because this summary leaves factories UNRESOLVED.

    Runs only when a UK save and the verified decoder are both available locally; otherwise SKIP with the
    reason. Never fetches either."""
    import hashlib
    freeze = json.loads(FREEZE.read_text(encoding="utf-8"))
    by_sha = {b["raw"]["sha256"]: b for b in freeze["boundaries"]}
    names = sorted(b["raw"]["filename"] for b in freeze["boundaries"])
    if not uk_save or not Path(uk_save).is_file():
        return {"status": "SKIP", "reason": f"no UK frozen-evidence save available locally (one of {names}); never fetched"}
    digest = hashlib.sha256(Path(uk_save).read_bytes()).hexdigest()
    boundary = by_sha.get(digest)
    if boundary is None:
        raise SaveSummaryError(f"--uk-save sha256 {digest} is not one of the frozen UK saves {names}")
    try:
        rep = summarize(uk_save, "ENG", decoder)
    except SaveSummaryError as exc:
        if exc.code == "DECODER_UNAVAILABLE":
            return {"status": "SKIP", "reason": str(exc), "boundary": boundary["raw"]["filename"]}
        raise
    got = {ln["line_id"]: ln for ln in rep["military_production_lines"]["value"]}
    checks = []
    for row in boundary["military_lines"]:
        ln = got.get(row["line_id"])
        ok = (ln is not None and ln["equipment_id"] == row["equipment_model_id"]
              and ln["active_factories"] == row["active_factories"]
              and ln["cost"] == float(row["cost"]) and ln["produced_progress"] == float(row["produced_progress"])
              and ln["factory_efficiencies"] == [float(x) for x in row["factory_efficiencies"]])
        checks.append({"line_id": row["line_id"], "status": "AGREE" if ok else "CONTRADICTION"})
    extra = sorted(set(got) - {r["line_id"] for r in boundary["military_lines"]})
    return {"status": "PASS" if checks and all(c["status"] == "AGREE" for c in checks) and not extra else "CONTRADICTION",
            "boundary": boundary["raw"]["filename"], "checks": checks, "lines_not_in_freeze": extra,
            "not_checkable": tagged(boundary["capacity_observation"], "UNRESOLVED",
                                    "factory capacity counts are UNRESOLVED in this summary (state buildings not parsed)")}


def render_text(rep, markdown=False):
    b = "- " if markdown else "  "
    v = lambda k: rep[k]["value"]
    L = [("## " if markdown else "") + f"{rep['classification']} save summary for {rep['tag']} "
         f"(not exactness evidence; schema {rep['schema']})",
         f"{b}save {rep['save']['file']} [{rep['save']['format']}], game {v('game_version')}, "
         f"date {v('date')} hour {v('hour')}, player {v('player')} [SOURCE_DERIVED]",
         f"{b}ideology {v('ideology')}; PP {v('political_power')}; stability {v('stability')}; "
         f"war support {v('war_support')} [SOURCE_DERIVED]",
         f"{b}ideas and laws: {', '.join(v('ideas_and_laws')) or '(none)'} [SOURCE_DERIVED]",
         f"{b}manpower raw ratio {v('manpower_raw_ratio')} [SOURCE_DERIVED raw field; available manpower UNRESOLVED]",
         f"{b}{len(v('researched_technologies'))} researched technologies, {len(v('active_research'))} active; "
         f"{v('research_slots')} slots [SOURCE_DERIVED]"]
    for ln in v("military_production_lines"):
        m = ln["model"] or {}
        L.append(f"{b}line {ln['line_id']}: {m.get('archetype', 'UNRESOLVED model')} {m.get('name', '')} "
                 f"x{ln['active_factories']} factories, efficiencies {ln['factory_efficiencies']} [SOURCE_DERIVED]")
    for k in STATE_FIELDS:
        if k in rep and k != "state_buildings":
            L.append(f"{b}{k}: {v(k)} [{rep[k]['status']}: save states-block reader, not the certified parser]")
    for u in rep["unresolved"]:
        L.append(f"{b}[{u['status']}] {u['value']}")
    return "\n".join(L)


def public(rep):
    return {k: val for k, val in rep.items() if not k.startswith("_")}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Country summary from a 1.19.2 save (PLANNING_APPROXIMATION)")
    ap.add_argument("--save")
    ap.add_argument("--tag")
    ap.add_argument("--decoder", default=None, help="local pinned Rakaly 0.8.19 executable (HOI4bin5 only)")
    ap.add_argument("--format", choices=("json", "text", "markdown"), default="json")
    ap.add_argument("--uk-freeze-check", action="store_true")
    ap.add_argument("--uk-save", default=None)
    a = ap.parse_args(argv)
    try:
        if a.uk_freeze_check:
            print(json.dumps({"classification": CLASSIFICATION, **uk_freeze_check(a.uk_save, a.decoder)}))
            return 0
        if not a.save or not a.tag:
            raise SaveSummaryError("--save and --tag are required")
        rep = summarize(a.save, a.tag, a.decoder)
    except SaveSummaryError as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": exc.code, "tag": "UNRESOLVED",
                          "error": str(exc)}))
        return 2
    print(json.dumps(public(rep), indent=1) if a.format == "json" else render_text(rep, a.format == "markdown"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
