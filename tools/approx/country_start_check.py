"""Check ``country_start`` 1936 values against a parsed 1.19.2 save (X052, PLANNING_APPROXIMATION; fix 1/3).

For each tag, the ``country_start`` values at 1936.1.1 are compared with the same fields read through the X028
``save_summary`` (certified parser, imported unmodified). Each field is reported as:

  PASS            both sources hold the field, the save is at the start date, and the values agree;
  CONTRADICTION   as above but the values differ;
  NOT_COMPARABLE  with the reason: ``save_summary`` does not represent the field, or the save is not at the start
                  date and the field can have changed by then, or ``country_start`` leaves it UNRESOLVED.

Owned states, factories and dockyards come from ``save_summary``'s states-block reader (APPROXIMATED, not the
certified parser; X092), so a PASS or CONTRADICTION on them carries that status in ``save_status``. Without a
readable states block they stay NOT_COMPARABLE.

NOT_COMPARABLE is never a pass. The default save is the repository's small melted fixture, a test fixture and not
a campaign start; no reference is made up when it cannot supply one. Read-only on the pinned game files and the
save; never writes to or feeds back into certified v0.89, exact owners, evidence or audits; never exactness
evidence; nothing is specific to a country.

CLI:  python -m tools.approx.country_start_check [--save PATH] [--tag TAG ...] [--decoder PATH] [--dlc NAME ...] [--format text|json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from tools.approx import save_summary as ss
from tools.approx.clausewitz import entries, open_pinned, parse_text
from tools.approx.country_start import CountryStartError, build_summary
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "country_start_check/1"
START = "1936.1.1"
SAVE_START_DATE = "1936-01-01"  # save_summary's date form
PASS, CONTRADICTION, NOT_COMPARABLE = "PASS", "CONTRADICTION", "NOT_COMPARABLE"
# field -> (save_summary key or None, why it can change after the start date)
FIELDS = {
    "owned_states": ("owned_states", "states change owner during play"),
    "civilian_factories": ("civilian_factories", "factories are built, converted and lost during play"),
    "military_factories": ("military_factories", "factories are built, converted and lost during play"),
    "dockyards": ("dockyards", "dockyards are built and lost during play"),
    "researched_technologies": ("researched_technologies", "research completes during play"),
    "laws_and_ideas": ("ideas_and_laws", "laws and ideas are changed by political power, focuses and events"),
    "ruling_ideology": ("ideology", "elections, focuses, events and civil wars can change the ruling party"),
}
FACTORY_KEYS = {"civilian_factories": "industrial_complex", "military_factories": "arms_factory",
                "dockyards": "dockyard"}


class CountryStartCheckError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def save_tags(save):
    """Tags with a block under ``countries`` in a plaintext/melted save."""
    try:
        text = Path(save).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise CountryStartCheckError(f"cannot read the save as melted text ({exc}); give --tag") from exc
    block, _ = parse_text(text.removeprefix("HOI4txt"))
    tags = sorted({e["key"] for top in entries(block, "countries") if isinstance(top["value"], list)
                   for e in top["value"] if e["key"] and re.fullmatch(r"[A-Z][A-Z0-9]{2}", e["key"])})
    if not tags:
        raise CountryStartCheckError("no country block found in the save; give --tag")
    return tags


def history_values(report):
    """{field: (value, note)} from a ``country_start`` report; value None = UNRESOLVED."""
    factories = report["owned_totals"]["factories"]["value"]
    out = {"owned_states": (sorted(s["id"] for s in report["owned_states"]), "")}
    for field, key in FACTORY_KEYS.items():
        out[field] = (factories[key], "")
    out["researched_technologies"] = (sorted(report["technologies"]["value"]), "unconditional set_technology")
    out["laws_and_ideas"] = ({"ideas": sorted(i["id"] for i in report["ideas"]),
                              "laws": {c: v for c, v in sorted(report["laws"].items()) if v["value"] is not None}},
                             "history add_ideas; unset laws are category defaults (APPROXIMATED)")
    out["ruling_ideology"] = (report["ruling_ideology"]["value"], "unconditional set_politics.ruling_party")
    return out


def _agree(field, history, observed):
    """(agrees, difference). For laws/ideas the save lists both together and may omit default laws."""
    if field == "researched_technologies":
        diff = {"only_in_history": sorted(set(history) - set(observed)),
                "only_in_save": sorted(set(observed) - set(history))}
    elif field == "laws_and_ideas":
        required = set(history["ideas"])  # includes every law history sets itself
        allowed = required | {v["value"] for v in history["laws"].values()}
        diff = {"only_in_history": sorted(required - set(observed)), "only_in_save": sorted(set(observed) - allowed)}
    else:
        diff = {} if history == observed else {"history": history, "save": observed}
    return not any(diff.values()), diff


def compare(history, summary):
    """Field rows for one tag from ``history_values`` and a ``save_summary`` report."""
    date = summary["date"]["value"]
    at_start = date == SAVE_START_DATE
    rows = []
    for field, (save_key, changes) in FIELDS.items():
        value, note = history[field]
        row = {"field": field, "history": value, "history_note": note, "save": None}
        if save_key not in summary and field in ss.UNRESOLVED_FIELDS:
            row.update(result=NOT_COMPARABLE, reason="absent from save_summary: " + ss.UNRESOLVED_FIELDS[field])
        else:
            row["save"] = summary[save_key]["value"]
            row["save_status"] = summary[save_key].get("status")
            if not at_start:
                row.update(result=NOT_COMPARABLE,
                           reason=f"save date {date} is not the start date {SAVE_START_DATE}; {changes}")
            elif value is None or row["save"] is None:
                row.update(result=NOT_COMPARABLE, reason="UNRESOLVED in one source")
            else:
                ok, diff = _agree(field, value, row["save"])
                row["result"] = PASS if ok else CONTRADICTION
                if not ok:
                    row["difference"] = diff
        rows.append(row)
    return rows


def build_report(zf, save=None, tags=None, decoder=None, dlcs=None):
    save = Path(save) if save else ss.FIXTURE
    if not save.is_file():
        raise CountryStartCheckError(f"save not found: {save}")
    tags = [t.strip().upper() for t in tags] if tags else save_tags(save)
    countries = []
    for tag in tags:
        try:
            summary = ss.summarize(save, tag, decoder)
            built = build_summary(zf, tag, START, dlcs)
            history = history_values(built)
        except (ss.SaveSummaryError, CountryStartError) as exc:
            raise CountryStartCheckError(f"{tag}: {exc}") from exc
        declared = built.get("declared")
        countries.append({"tag": tag, "save_date": summary["date"], "fields": compare(history, summary)})
    counts = {r: sum(f["result"] == r for c in countries for f in c["fields"])
              for r in (PASS, CONTRADICTION, NOT_COMPARABLE)}
    verdict = (CONTRADICTION if counts[CONTRADICTION] else
               "NO_REFERENCE" if not counts[PASS] else "AGREES_ON_COMPARED_FIELDS")
    return {"schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
            "start": START, "declared_dlcs": declared["dlcs"] if declared else None, "save": save.name, "is_repository_fixture": save.resolve() == ss.FIXTURE.resolve(),
            "countries": countries, "counts": counts,
            "verdict": tagged(verdict, "APPROXIMATED", "NO_REFERENCE means no field could be compared; it is not "
                                                       "a pass and country_start stays EXPERIMENTAL")}


def render_text(rep):
    out = [f"{rep['classification']} country_start check against {rep['save']} (start {rep['start']}; "
           f"not exactness evidence; schema {rep['schema']})",
           f"declared DLC set: {'not declared' if rep['declared_dlcs'] is None else rep['declared_dlcs'] or 'none'}"]
    for c in rep["countries"]:
        out.append(f"{c['tag']} (save date {c['save_date']['value']}):")
        for f in c["fields"]:
            why = f.get("reason") or f.get("difference") or ""
            out.append(f"  {f['field']}: {f['result']}" + (f" - {why}" if why else ""))
    out.append(f"counts: {rep['counts']}; verdict: {rep['verdict']['value']}")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check country_start against a 1.19.2 save (PLANNING_APPROXIMATION)")
    ap.add_argument("--save", default=None, help="1.19.2 save (default: the repository's melted fixture)")
    ap.add_argument("--tag", nargs="+", default=None, help="tags to compare (default: every tag in the save)")
    ap.add_argument("--decoder", default=None, help="local pinned Rakaly 0.8.19 executable (HOI4bin5 only)")
    ap.add_argument("--dlc", nargs="*", default=None, help="declared DLC names, 'none' or 'all' (see country_start)")
    ap.add_argument("--format", choices=("text", "json"), default="text")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    try:
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.save, a.tag, a.decoder, a.dlc)
    except CountryStartCheckError as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 1 if rep["counts"][CONTRADICTION] else 0


if __name__ == "__main__":
    sys.exit(main())
