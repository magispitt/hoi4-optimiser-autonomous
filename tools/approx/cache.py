"""Read-through cache for parsed game-file indexes (X048, PLANNING_APPROXIMATION; a performance aid, never evidence).

An index is stored under a user cache directory (never in the repository's baseline/, working/, evidence/, archive/
or runs/ trees) keyed by the sha256 of the game-file archive it was parsed from plus the sha256 of the parser source
files and the call parameters. A hit returns a fresh copy equal to a fresh parse. A key mismatch, an unreadable or
corrupt entry, an archive that is not a file on disk, or a cache directory that is unusable all fall back to a fresh
parse (fail closed to fresh data, never to stale data). Nothing here feeds certified v0.89, designers, simulators or
evidence.

Cache directory: $HOI4_APPROX_CACHE, else $XDG_CACHE_HOME/hoi4_approx, else ~/.cache/hoi4_approx.
Bypass: `--no-cache` (front door `python -m tools.approx --no-cache <tool> ...`, or as the first argument of the
index tools) or HOI4_APPROX_NO_CACHE=1.
"""
from __future__ import annotations

import hashlib
import os
import pickle
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
FORBIDDEN_ROOTS = tuple((REPO_ROOT / d).resolve() for d in ("baseline", "working", "evidence", "archive", "runs"))
FORMAT = "hoi4-approx-index-cache-v1"
FLAG = "--no-cache"

_disabled = False
_archive_hashes = {}
stats = {"hits": 0, "misses": 0, "bypassed": 0, "rebuilt_corrupt": 0}


def disable():
    global _disabled
    _disabled = True


def enable():
    global _disabled
    _disabled = False


def consume_no_cache(argv):
    """Return argv without a leading `--no-cache` and disable the cache when it was present.
    argv None means sys.argv[1:]; the original list is not modified."""
    import sys
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == FLAG:
        disable()
        return args[1:]
    return args if argv is None else argv


def is_enabled():
    return not _disabled and os.environ.get("HOI4_APPROX_NO_CACHE", "") in ("", "0")


def cache_dir():
    """The cache directory, or None when it would sit inside a protected repository tree."""
    env = os.environ.get("HOI4_APPROX_CACHE")
    if env:
        base = Path(env)
    elif os.environ.get("XDG_CACHE_HOME"):
        base = Path(os.environ["XDG_CACHE_HOME"]) / "hoi4_approx"
    else:
        base = Path.home() / ".cache" / "hoi4_approx"
    base = base.expanduser().resolve()
    for root in FORBIDDEN_ROOTS:
        if base == root or root in base.parents:
            return None
    return base


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def archive_sha256(zf):
    """sha256 of the archive file behind an open ZipFile, or None when it is not a file on disk.
    Memoised per process on (path, size, mtime_ns); a changed file is re-hashed."""
    name = getattr(zf, "filename", None)
    if not name or not os.path.isfile(name):
        return None
    st = os.stat(name)
    sig = (os.path.abspath(name), st.st_size, st.st_mtime_ns)
    if sig not in _archive_hashes:
        _archive_hashes[sig] = sha256_file(name)
    return _archive_hashes[sig]


def source_sha256(paths):
    h = hashlib.sha256()
    for p in sorted({str(Path(p).resolve()) for p in paths}):
        h.update(p.rsplit(os.sep, 1)[-1].encode() + b"\0")
        h.update(Path(p).read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def make_key(name, archive_hash, parser_hash, params):
    return hashlib.sha256(repr((FORMAT, name, archive_hash, parser_hash, params)).encode()).hexdigest()


def _entry_path(directory, name, key):
    return directory / f"{name}-{key[:40]}.pkl"


def _load(path, key):
    try:
        outer = pickle.loads(path.read_bytes())
        if outer.get("format") != FORMAT or outer.get("key") != key:
            return False, None
        blob = outer["blob"]
        if hashlib.sha256(blob).hexdigest() != outer["blob_sha256"]:
            return False, None
        return True, pickle.loads(blob)
    except Exception:
        return False, None


def _store(directory, path, key, value):
    try:
        blob = pickle.dumps(value, protocol=4)
        outer = pickle.dumps({"format": FORMAT, "key": key, "blob_sha256": hashlib.sha256(blob).hexdigest(),
                              "blob": blob}, protocol=4)
        directory.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=directory, prefix=".tmp-")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(outer)
            os.replace(tmp, path)
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
    except Exception:
        pass  # a cache that cannot be written is only slower


def read_through(name, build, zf, params=(), sources=()):
    """Return build(zf, *params), from the cache when the archive hash, parser source hash and params match."""
    if not is_enabled():
        stats["bypassed"] += 1
        return build(zf, *params)
    directory = cache_dir()
    archive = archive_sha256(zf) if directory is not None else None
    if directory is None or archive is None:
        stats["bypassed"] += 1
        return build(zf, *params)
    clausewitz = Path(__file__).with_name("clausewitz.py")
    key = make_key(name, archive, source_sha256([*sources, clausewitz, Path(__file__)]), tuple(params))
    path = _entry_path(directory, name, key)
    if path.exists():
        ok, value = _load(path, key)
        if ok:
            stats["hits"] += 1
            return value
        stats["rebuilt_corrupt"] += 1
    stats["misses"] += 1
    value = build(zf, *params)
    _store(directory, path, key, value)
    return value
