"""Regressions for the single front door `python -m tools.approx` (X047, PLANNING_APPROXIMATION).

The dispatcher only forwards arguments and exit codes; these tests check that, and that `list` statuses equal the
README trust table. Nothing here is exactness evidence."""
import ast
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tools.approx import __main__ as door
from tools.approx import project_readiness

APPROX = Path(door.__file__).resolve().parent
ROOT = APPROX.parents[1]


def _cli(*args):
    return subprocess.run([sys.executable, "-m", *args], cwd=ROOT, capture_output=True)


def _modules_with_main():
    found = []
    for path in sorted(APPROX.glob("*.py")):
        if path.stem == "__main__":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if any(isinstance(n, ast.FunctionDef) and n.name == "main" for n in tree.body):
            found.append(path.stem)
    return found


def test_tool_list_equals_modules_with_a_command_line():
    assert sorted(door.TOOLS) == _modules_with_main()


@pytest.mark.parametrize("tool", door.TOOLS)
def test_help_reachable_through_dispatcher(tool):
    result = _cli("tools.approx", tool, "--help")
    assert result.returncode == 0, result.stderr.decode()[-300:]
    assert b"usage:" in result.stdout.lower() or b"usage:" in result.stdout


def _independent_table():
    """Re-read the README table without the dispatcher's parser: row cell 1 backticks before any '(' and cell 2."""
    rows = {}
    for line in (APPROX / "README.md").read_text(encoding="utf-8").split("## Trust status", 1)[1].splitlines():
        if not line.startswith("| `"):
            continue
        cells = line.split("|")
        names = cells[1].split("(")[0]
        status = cells[2].strip().split()[0]
        for piece in names.split(" / "):
            rows.setdefault(piece.strip().strip("`").split()[0].rstrip("`"), status)
    return rows


def test_list_statuses_equal_readme_table():
    table = _independent_table()
    out = _cli("tools.approx", "list").stdout.decode()
    lines = out.splitlines()
    tracks = project_readiness.tracks_text(project_readiness.committed_projects())
    assert [line.split(" ", 1)[0] for line in tracks] == ["V01", "V02"]
    # Layout: header, one row per tool, the V01/V02 readiness track lines, footer.
    assert lines[-len(tracks) - 1:-1] == tracks
    shown = {}
    for line in lines[1:-len(tracks) - 1]:
        name, status, _ = re.split(r"\s{2,}", line, maxsplit=2)
        shown[name] = status
    assert list(shown) == list(door.TOOLS)
    for tool, status in shown.items():
        assert status == table.get(tool, door.NOT_LISTED), tool
    assert any(s == "EXPERIMENTAL" for s in shown.values())
    assert door.trust_statuses()["tech_schedule"] == "EXPERIMENTAL"


def test_status_follows_readme_text_not_a_copy():
    text = "| Tool | Status | Reference check | Known limitations |\n|---|---|---|---|\n" \
           "| `focus_index` / `focus_path` | TRUSTED (x) | r | l |\n| `focus_index` | EXPERIMENTAL | r | l |\n" \
           "| `tech_index` (and `foo`) | maybe | r | l |\n"
    got = door.trust_statuses(text)
    assert got == {"focus_index": "TRUSTED", "focus_path": "TRUSTED", "tech_index": "UNKNOWN"}


def test_purpose_is_module_docstring_first_line():
    assert door.purpose("focus_index").startswith("Focus-tree index over the pinned")
    out = _cli("tools.approx", "list").stdout.decode()
    for tool in door.TOOLS:
        assert door.purpose(tool) in out


@pytest.mark.parametrize("tool,args", [
    ("focus_index", ["--tag", "ROM", "--format", "text"]),
    ("focus_path", ["--tag", "ROM", "--target", "ROM_join_comintern"]),
])
def test_forwarded_output_byte_equal_to_direct_call(tool, args):
    direct = _cli(f"tools.approx.{tool}", *args)
    via = _cli("tools.approx", tool, *args)
    assert direct.returncode == via.returncode == 0
    assert via.stdout == direct.stdout and len(via.stdout) > 0


def test_forwarded_exit_code_and_usage_error_equal_direct_call():
    direct = _cli("tools.approx.focus_index", "--tag")
    via = _cli("tools.approx", "focus_index", "--tag")
    assert direct.returncode == via.returncode == 2
    assert direct.stderr == via.stderr


def test_unknown_tool_exits_2_with_valid_names():
    result = _cli("tools.approx", "no_such_tool")
    assert result.returncode == 2
    err = result.stderr.decode()
    assert "no_such_tool" in err and all(t in err for t in door.TOOLS)
    assert result.stdout == b""


def test_no_arguments_exits_2_and_help_exits_0():
    assert _cli("tools.approx").returncode == 2
    assert _cli("tools.approx", "--help").returncode == 0


def test_dispatcher_has_no_tag_specific_logic_and_writes_nothing():
    src = (APPROX / "__main__.py").read_text(encoding="utf-8")
    for tag in ("ENG", "ROM", "SOV", "GER"):
        assert not re.search(rf"\b{tag}\b", src)
    assert "open(" not in src and "write_text" not in src
