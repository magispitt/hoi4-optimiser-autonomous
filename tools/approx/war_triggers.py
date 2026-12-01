"""Index of war-starting effects (PLANNING_APPROXIMATION, X030).

Conflict-date suggestions (1/2). Reads the pinned game files read-only from
``baseline/v089/project/HOI4 basic information.zip`` and indexes, for one country tag, the national focuses
(its lexically matched focus trees, ``focus_index``), decisions (``common/decisions``) and events
(``events/``) whose effect blocks lexically contain a war-starting effect:

  ``declare_war_on``, ``create_wargoal``, ``start_civil_war``, ``annex_country``, ``puppet``.

Each hit records the enclosing focus/decision/event id, its file and line, the effect block it sits in
(e.g. ``completion_reward``, ``complete_effect``, ``option``), the actor scope and the target:

  * actor: the container's owner (focus: the tag; decision: the tag when its ``allowed``/``visible`` lexically
    names it, otherwise UNRESOLVED; event: the event recipient, UNRESOLVED) unless a nested literal tag scope
    (``GER = { ... }``) sets it (SOURCE_DERIVED); any other scope (``FROM``, ``every_country``, variables, ...)
    makes the actor UNRESOLVED.
  * target: a literal tag is SOURCE_DERIVED; ``ROOT``/``FROM``/``PREV``/variables/event targets are
    UNRESOLVED (raw text kept); ``start_civil_war`` targets the actor itself.
  * display_only: an effect under ``effect_tooltip`` is shown to the player but not executed.
  * conditional: an effect nested under ``if``/``else_if``/``else``/``limit``/``random_list``/``random`` (or
    another trigger-gated block) is marked conditional and its condition is UNRESOLVED.

Scripted effects are not followed; those referenced inside an indexed container are listed. Event firing
(``mean_time_to_happen``, AI option choice) and decision/focus availability are never evaluated: no trigger
is assumed to fire. Decisions and events are selected lexically (a decision whose ``allowed``/``visible``
names the tag, or an event whose ``trigger`` names it, or any container whose effect has a literal scope or
target naming it), never by evaluating conditions.

Never writes to or feeds back into certified v0.89, frozen designers/simulators, exact owners, evidence or
audits; never exactness evidence. Nothing here is specific to a country.

CLI:  python -m tools.approx.war_triggers --tag <TAG> [--enemy <TAG>] [--format json|text] [--zip PATH]
"""
from __future__ import annotations

import argparse
import json
import re
import sys

from tools.approx.clausewitz import first_scalar, open_pinned, parse_text, read_member
from tools.approx.tech_index import tagged

SCHEMA = "war_triggers/1"
CLASSIFICATION = "PLANNING_APPROXIMATION"
WAR_EFFECTS = ("declare_war_on", "create_wargoal", "start_civil_war", "annex_country", "puppet")
CONDITIONAL_KEYS = {"if", "else_if", "else", "limit", "random_list", "random", "random_select_amount"}
TAG_RE = re.compile(r"[A-Z][A-Z0-9]{2}\Z")
DECISIONS_DIR, EVENTS_DIR = "common/decisions/", "events/"
SCRIPTED_DIR = "common/scripted_effects/"
COUNTRY_TAGS = "common/country_tags/"
FOCUS_EFFECT_BLOCKS = ("completion_reward", "select_effect")
DECISION_EFFECT_BLOCKS = ("complete_effect", "remove_effect", "timeout_effect", "cancel_effect")
EVENT_EFFECT_BLOCKS = ("immediate", "option")
TAG_SCOPE_KEYS = ("allowed", "visible", "available", "trigger")


class WarTriggersError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def known_tags(zf):
    tags = set()
    for n in zf.namelist():
        if n.startswith(COUNTRY_TAGS) and n.endswith(".txt"):
            block, _ = parse_text(read_member(zf, n))
            tags |= {e["key"] for e in block if isinstance(e["key"], str) and TAG_RE.match(e["key"])}
    return tags


def scripted_effect_names(zf):
    names = set()
    for n in zf.namelist():
        if n.startswith(SCRIPTED_DIR) and n.endswith(".txt"):
            block, _ = parse_text(read_member(zf, n))
            names |= {e["key"] for e in block if isinstance(e["key"], str) and isinstance(e["value"], list)}
    return names


def _target(effect, value):
    if effect == "start_civil_war":
        ideology = first_scalar(value, "ideology") if isinstance(value, list) else None
        return tagged("actor (civil war)", "SOURCE_DERIVED", f"start_civil_war ideology={ideology}")
    raw = value if isinstance(value, str) else (first_scalar(value, "target") if isinstance(value, list) else None)
    if raw is None:
        return tagged(None, "UNRESOLVED", "no literal target")
    if TAG_RE.match(raw):
        return tagged(raw, "SOURCE_DERIVED")
    return tagged(raw, "UNRESOLVED", "non-literal target (scope keyword, variable or event target)")


def scan_effects(block, actor, path, file, scripted, hits, used_scripted, conds=()):
    """Collect war effects in an effect ``block``; ``actor`` is a tagged value; ``conds`` the gating keys."""
    for e in block:
        k, v = e["key"], e["value"]
        if k in WAR_EFFECTS:
            hits.append({"effect": k, "line": e["line"], "file": file, "block_path": list(path),
                         "display_only": "effect_tooltip" in path,
                         "actor": actor, "target": _target(k, v),
                         "conditional": tagged(bool(conds), "SOURCE_DERIVED" if not conds else "UNRESOLVED",
                                               None if not conds else
                                               f"nested under {list(conds)}; condition not evaluated")})
            continue
        if not isinstance(v, list):
            if isinstance(k, str) and k in scripted:
                used_scripted.add((k, file, e["line"]))
            continue
        if isinstance(k, str) and k in scripted:
            used_scripted.add((k, file, e["line"]))
        if k == "limit":
            continue
        if isinstance(k, str) and TAG_RE.match(k):
            sub_actor = tagged(k, "SOURCE_DERIVED", "literal tag scope")
        elif k in CONDITIONAL_KEYS or (isinstance(k, str) and re.fullmatch(r"\d+(\.\d+)?", k)
                                       and "random_list" in conds):
            sub_actor = actor
        elif k in ("hidden_effect", "effect_tooltip"):
            sub_actor = actor
        else:
            # any other block: a non-tag scope (FROM, every_country, var:..., state id, ...) or an effect body
            sub_actor = actor if k in WAR_EFFECTS else tagged(None, "UNRESOLVED", f"scope {k!r} not evaluated")
            if k in ("custom_effect_tooltip",):
                sub_actor = actor
        new_conds = conds + ((k,) if k in CONDITIONAL_KEYS else ())
        if k == "effect_tooltip":
            new_conds = conds + ("effect_tooltip (display only)",)
        scan_effects(v, sub_actor, path + (k,), file, scripted, hits, used_scripted, new_conds)


def _names_tag(block, tag):
    """True if any ``tag = X`` / ``original_tag = X`` (X == tag) appears lexically in ``block``."""
    for e in block:
        if e["key"] in ("tag", "original_tag") and e["value"] == tag:
            return True
        if isinstance(e["value"], list) and _names_tag(e["value"], tag):
            return True
    return False


def _focus_hits(zf, tag, scripted):
    from tools.approx.focus_index import build_index, candidate_trees
    index = build_index(zf, keep_raw=True)
    matched, defaults = candidate_trees(index, tag)
    out, used = [], set()
    for t in matched:
        for f in t["focuses"]:
            raw = index["raw_focus_blocks"][(f["file"], f["line"])]
            hits = []
            for b in raw:
                if b["key"] in FOCUS_EFFECT_BLOCKS and isinstance(b["value"], list):
                    scan_effects(b["value"], tagged(tag, "SOURCE_DERIVED", "focus owner"), (b["key"],),
                                 f["file"], scripted, hits, used)
            for h in hits:
                out.append({"kind": "focus", "id": f["id"], "tree": t["id"], "container_line": f["line"], **h})
    return out, used, [t["id"] for t in matched], [t["id"] for t in defaults]


def _container_mentions(block, tag):
    for e in block:
        if e["key"] == tag or e["value"] == tag:
            return True
        if isinstance(e["value"], list) and _container_mentions(e["value"], tag):
            return True
    return False


def _decision_hits(zf, tag, scripted):
    out, used = [], set()
    for n in sorted(x for x in zf.namelist() if x.startswith(DECISIONS_DIR) and x.endswith(".txt")):
        block, _ = parse_text(read_member(zf, n))
        for cat in block:
            if not isinstance(cat["value"], list):
                continue
            for d in cat["value"]:
                if not isinstance(d["key"], str) or not isinstance(d["value"], list):
                    continue
                gate = [e for e in d["value"] if e["key"] in TAG_SCOPE_KEYS and isinstance(e["value"], list)]
                own = any(_names_tag(g["value"], tag) for g in gate)
                if not own and not _container_mentions(d["value"], tag):
                    continue
                actor = (tagged(tag, "APPROXIMATED", "decision allowed/visible lexically names the tag; "
                                                     "availability not evaluated") if own
                         else tagged(None, "UNRESOLVED", "decision taker not determined (no lexical tag gate)"))
                hits = []
                for b in d["value"]:
                    if b["key"] in DECISION_EFFECT_BLOCKS and isinstance(b["value"], list):
                        scan_effects(b["value"], actor, (b["key"],), n, scripted, hits, used)
                for h in hits:
                    out.append({"kind": "decision", "id": d["key"], "category": cat["key"],
                                "container_line": d["line"], "tag_gated": own, **h})
    return out, used


def _event_hits(zf, tag, scripted):
    out, used = [], set()
    for n in sorted(x for x in zf.namelist() if x.startswith(EVENTS_DIR) and x.endswith(".txt")):
        block, _ = parse_text(read_member(zf, n))
        for ev in block:
            if ev["key"] not in ("country_event", "news_event") or not isinstance(ev["value"], list):
                continue
            trig = [e for e in ev["value"] if e["key"] == "trigger" and isinstance(e["value"], list)]
            own = any(_names_tag(t["value"], tag) for t in trig)
            if not own and not _container_mentions(ev["value"], tag):
                continue
            actor = tagged(tag if own else None, "UNRESOLVED",
                           "event recipient not determined; firing (mean_time_to_happen, other effects) and AI "
                           "option choice not evaluated" + ("; trigger lexically names the tag" if own else ""))
            hits = []
            for b in ev["value"]:
                if b["key"] in EVENT_EFFECT_BLOCKS and isinstance(b["value"], list):
                    conds = ("option (AI/player choice)",) if b["key"] == "option" else ()
                    scan_effects(b["value"], actor, (b["key"],), n, scripted, hits, used, conds)
            for h in hits:
                out.append({"kind": "event", "id": first_scalar(ev["value"], "id"), "container_line": ev["line"],
                            "trigger_names_tag": own,
                            "fires": tagged(None, "UNRESOLVED", "event firing and option choice not evaluated"),
                            **h})
    return out, used


def _relevant(h, tag, enemy):
    """Kept: the tag acts (lexically), or the tag is the literal target, or an undetermined actor in a
    container gated on the tag (decision allowed/visible or event trigger naming it)."""
    actor, target = h["actor"]["value"], h["target"]["value"]
    gated = h.get("tag_gated") or h.get("trigger_names_tag") or h["kind"] == "focus"
    if not (actor == tag or target == tag or (actor is None and gated)):
        return False
    if enemy is not None:
        return target == enemy or (target is None or h["target"]["status"] == "UNRESOLVED") or actor == enemy
    return True


def build_report(zf, tag, enemy=None):
    tag = str(tag).strip().upper()
    tags = known_tags(zf)
    for t, name in ((tag, "--tag"), (enemy, "--enemy")):
        if t is None:
            continue
        if not TAG_RE.match(str(t).strip().upper()) or str(t).strip().upper() not in tags:
            raise WarTriggersError(f"{name} {t!r} is not a country tag in common/country_tags")
    enemy = None if enemy is None else str(enemy).strip().upper()
    scripted = scripted_effect_names(zf)
    f_hits, f_used, matched, defaults = _focus_hits(zf, tag, scripted)
    d_hits, d_used = _decision_hits(zf, tag, scripted)
    e_hits, e_used = _event_hits(zf, tag, scripted)
    hits = [h for h in f_hits + d_hits + e_hits if _relevant(h, tag, enemy)]
    hits.sort(key=lambda h: (h["kind"], h["file"], h["line"]))
    counts = {k: {e: sum(1 for h in hits if h["kind"] == k and h["effect"] == e) for e in WAR_EFFECTS}
              for k in ("focus", "decision", "event")}
    used = sorted({(k, f, ln) for k, f, ln in f_used | d_used | e_used})
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "tag": tag, "enemy": enemy,
        "focus_trees": tagged(matched, "SOURCE_DERIVED", "lexical tag matches (focus_index)"),
        "default_trees_not_scanned": tagged(defaults, "UNRESOLVED", "used only when no other tree is selected"),
        "effects_searched": list(WAR_EFFECTS),
        "counts": counts,
        "triggers": hits,
        "scripted_effects_not_followed": tagged([{"name": k, "file": f, "line": ln} for k, f, ln in used],
                                                "UNRESOLVED", "scripted effects referenced in indexed "
                                                              "containers; their bodies are not followed"),
        "unresolved": [
            tagged("event firing (mean_time_to_happen, firing by other effects) and AI option choice are not "
                   "evaluated; no trigger is assumed to fire", "UNRESOLVED"),
            tagged("focus/decision availability and every if/limit/random_list condition are not evaluated",
                   "UNRESOLVED"),
            tagged("containers that reach the tag only through variables, event targets or scripted effects are "
                   "not found", "UNRESOLVED"),
        ],
    }


def render_text(rep):
    L = [f"{rep['classification']} war-starting effects for {rep['tag']}"
         + (f" vs {rep['enemy']}" if rep["enemy"] else "") + " (not exactness evidence)",
         f"  focus trees: {rep['focus_trees']['value']}; counts: {json.dumps(rep['counts'])}"]
    for h in rep["triggers"]:
        cond = "conditional[UNRESOLVED]" if h["conditional"]["value"] else "unconditional"
        L.append(f"  {h['kind']:<8} {h['id']} {h['effect']} actor={h['actor']['value']}[{h['actor']['status']}] "
                 f"target={h['target']['value']}[{h['target']['status']}] {cond} {h['file']}:{h['line']}")
    L.append(f"  scripted effects not followed: {len(rep['scripted_effects_not_followed']['value'])}")
    L += [f"  UNRESOLVED: {u['value']}" for u in rep["unresolved"]]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="War-starting effect index (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--enemy", default=None)
    ap.add_argument("--format", choices=("json", "text"), default="json")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    try:
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.tag, a.enemy)
    except WarTriggersError as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
