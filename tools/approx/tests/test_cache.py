"""Regressions for the parse cache (X048, PLANNING_APPROXIMATION): equality with fresh parses, invalidation,
corruption fail-closed, bypass, and the protected-tree guard. Uses a temporary cache directory only."""
import io
import json
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

import pytest

from tools.approx import cache, construction_table, country_start, focus_index, tech_index
from tools.approx.__main__ import run
from tools.approx.clausewitz import PINNED_ZIP, open_pinned


@pytest.fixture(autouse=True)
def tmp_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("HOI4_APPROX_CACHE", str(tmp_path / "cache"))
    monkeypatch.delenv("HOI4_APPROX_NO_CACHE", raising=False)
    cache.enable()
    for k in cache.stats:
        cache.stats[k] = 0
    yield tmp_path / "cache"
    cache.enable()


def _fresh(fn, zf, *args):
    cache.disable()
    try:
        return fn(zf, *args)
    finally:
        cache.enable()


# builder, args. The cached function and its uncached twin must agree for every wired index.
CASES = [
    ("focus_index", focus_index.build_index, ()),
    ("tech_index", tech_index.build_index, ()),
    ("buildings", construction_table.load_buildings, ()),
    ("state_categories", construction_table.load_state_categories, ()),
    ("ideologies", country_start.load_ideologies, ()),
    ("ideas", country_start.load_ideas, ()),
    ("characters", country_start.load_characters, ()),
    ("states", country_start.load_states, ((1936, 1, 1),)),
]


@pytest.mark.parametrize("name,fn,args", CASES, ids=[c[0] for c in CASES])
def test_cached_equals_fresh(name, fn, args):
    with open_pinned() as zf:
        fresh = _fresh(fn, zf, *args)
        first = fn(zf, *args)    # miss: parses and stores
        second = fn(zf, *args)   # hit: loaded from disk
    assert first == fresh
    assert second == fresh
    assert second is not first
    assert cache.stats["misses"] == 1 and cache.stats["hits"] == 1


def test_focus_index_keep_raw_is_a_separate_entry():
    with open_pinned() as zf:
        plain = focus_index.build_index(zf)
        raw = focus_index.build_index(zf, keep_raw=True)
        assert focus_index.build_index(zf, keep_raw=True) == raw
    assert cache.stats["misses"] == 2 and cache.stats["hits"] == 1
    assert plain == _fresh(focus_index.build_index, open_pinned())


def test_hit_returns_independent_copy(tmp_cache):
    with open_pinned() as zf:
        a = construction_table.load_state_categories(zf)
        b = construction_table.load_state_categories(zf)
        b[0].clear()
        c = construction_table.load_state_categories(zf)
    assert a == c and a != b


def test_parser_hash_change_invalidates(tmp_path, monkeypatch):
    with open_pinned() as zf:
        tech_index.build_index(zf)
        before = cache.stats["misses"]
        # a different parser source set is a different key
        k1 = cache.make_key("t", "a" * 64, cache.source_sha256([tech_index.__file__]), ())
        alt = tmp_path / "other_parser.py"
        alt.write_text("# changed parser\n")
        k2 = cache.make_key("t", "a" * 64, cache.source_sha256([alt]), ())
        assert k1 != k2
        monkeypatch.setattr(cache, "source_sha256", lambda paths: "changed-parser-hash")
        tech_index.build_index(zf)
    assert cache.stats["misses"] == before + 1 and cache.stats["hits"] == 0


def test_archive_hash_change_invalidates(tmp_path):
    def mini(path, body):
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("common/ideologies/x.txt", body)
        return path
    a = mini(tmp_path / "a.zip", "ideologies = { left = { types = { l1 = {} } } }\n")
    b = mini(tmp_path / "b.zip", "ideologies = { right = { types = { r1 = {} } } }\n")
    with zipfile.ZipFile(a) as za, zipfile.ZipFile(b) as zb:
        ga, gb = country_start.load_ideologies(za), country_start.load_ideologies(zb)
        assert cache.archive_sha256(za) != cache.archive_sha256(zb)
        assert ga != gb and ga == _fresh(country_start.load_ideologies, za)
    assert cache.stats["misses"] == 2 and cache.stats["hits"] == 0
    # rewriting the same path with new bytes is re-hashed, not served stale
    mini(a, "ideologies = { centre = { types = { c1 = {} } } }\n")
    with zipfile.ZipFile(a) as za:
        assert country_start.load_ideologies(za) == _fresh(country_start.load_ideologies, za)
        assert "centre" in country_start.load_ideologies(za)


def test_corrupt_and_foreign_entries_are_rebuilt(tmp_cache):
    with open_pinned() as zf:
        fresh = _fresh(construction_table.load_state_categories, zf)
        construction_table.load_state_categories(zf)
        entry = next(tmp_cache.glob("construction_state_categories-*.pkl"))
        for damage in (b"", b"not a pickle", entry.read_bytes()[:-20], entry.read_bytes()[:40] + b"\0" * 10):
            entry.write_bytes(damage)
            cache.stats["rebuilt_corrupt"] = 0
            assert construction_table.load_state_categories(zf) == fresh
            assert cache.stats["rebuilt_corrupt"] == 1
        # the rebuilt entry is good again
        hits = cache.stats["hits"]
        assert construction_table.load_state_categories(zf) == fresh
        assert cache.stats["hits"] == hits + 1


def test_entry_with_other_key_is_ignored(tmp_cache):
    with open_pinned() as zf:
        construction_table.load_state_categories(zf)
        entry = next(tmp_cache.glob("construction_state_categories-*.pkl"))
        other = tmp_cache / "x.pkl"
        cache._store(tmp_cache, other, "other-key", ["stale"])
        entry.write_bytes(other.read_bytes())
        assert construction_table.load_state_categories(zf) == _fresh(construction_table.load_state_categories, zf)
        assert cache.stats["rebuilt_corrupt"] == 1


def test_no_cache_bypasses_and_writes_nothing(tmp_cache, monkeypatch):
    with open_pinned() as zf:
        cache.disable()
        construction_table.load_state_categories(zf)
        cache.enable()
        monkeypatch.setenv("HOI4_APPROX_NO_CACHE", "1")
        construction_table.load_state_categories(zf)
    assert not tmp_cache.exists() or not list(tmp_cache.glob("*.pkl"))
    assert cache.stats["bypassed"] == 2 and cache.stats["hits"] == 0 and cache.stats["misses"] == 0


def test_no_cache_flag_forms(tmp_cache):
    assert cache.consume_no_cache(["--no-cache", "--tag", "ROM"]) == ["--tag", "ROM"]
    assert not cache.is_enabled()
    cache.enable()
    assert cache.consume_no_cache(["--tag", "ROM"]) == ["--tag", "ROM"]
    assert cache.is_enabled()
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert tech_index.main(["--no-cache", "--tech", "no_such_tech_zzz"]) == 2
    assert not list(tmp_cache.glob("*.pkl"))
    cache.enable()
    buf2 = io.StringIO()
    with redirect_stdout(buf2):
        assert run(["--no-cache", "tech_index", "--tech", "no_such_tech_zzz"]) == 2
    assert buf.getvalue() == buf2.getvalue()
    assert "FAILED_CLOSED" in buf.getvalue() and not list(tmp_cache.glob("*.pkl"))


def test_cli_output_identical_cached_and_uncached(tmp_cache):
    outs = []
    for flag in ("--no-cache", None, None):
        cache.enable()
        buf = io.StringIO()
        argv = ([flag] if flag else []) + ["--tag", "ROM"]
        with redirect_stdout(buf):
            assert construction_table.main(argv) == 0
        outs.append(buf.getvalue())
    assert outs[0] == outs[1] == outs[2]
    assert list(tmp_cache.glob("construction_*.pkl"))


def test_protected_trees_and_in_memory_archives_are_never_cached(monkeypatch, tmp_cache):
    repo = cache.REPO_ROOT
    for sub in ("baseline", "working", "evidence", "archive", "runs"):
        monkeypatch.setenv("HOI4_APPROX_CACHE", str(repo / sub / "sub" / "c"))
        assert cache.cache_dir() is None
    monkeypatch.setenv("HOI4_APPROX_CACHE", str(tmp_cache))
    assert cache.cache_dir() == tmp_cache.resolve()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("common/ideologies/x.txt", "ideologies = { a = { types = { a1 = {} } } }\n")
    with zipfile.ZipFile(buf) as zf:
        assert cache.archive_sha256(zf) is None
        assert country_start.load_ideologies(zf) == {"a1": "a", "a": "a"}
    assert not list(tmp_cache.glob("*.pkl"))
    monkeypatch.setenv("HOI4_APPROX_CACHE", str(repo / "baseline" / "c"))
    with open_pinned() as zf:
        construction_table.load_state_categories(zf)
    assert not (repo / "baseline" / "c").exists()


def test_unwritable_cache_dir_still_returns_fresh(tmp_path, monkeypatch):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    monkeypatch.setenv("HOI4_APPROX_CACHE", str(blocker / "sub"))
    with open_pinned() as zf:
        assert construction_table.load_state_categories(zf) == _fresh(construction_table.load_state_categories, zf)


def test_pinned_archive_is_the_keyed_archive():
    with open_pinned() as zf:
        assert cache.archive_sha256(zf) == cache.sha256_file(PINNED_ZIP)
