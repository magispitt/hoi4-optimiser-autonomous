"""Rebuild a fresh workspace from the authoritative 16-file Project recovery set."""
from __future__ import annotations
import argparse
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import zipfile
import sys

from reconstruct_complete_source import reconstruct


def prepare(project: Path, workspace: Path) -> dict:
    # This gate is deliberately independent of Shared imports: it runs before
    # dependency recovery and catches rehashed document-role duplication.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/hoi4_campaign_orchestrator"))
    from project_packaging import validate_project_packaging
    validate_project_packaging(project)
    if workspace.exists() and any(workspace.iterdir()):
        raise ValueError("use an empty destination workspace")
    manifest = (project / "PROJECT_SOURCE_MANIFEST.txt").read_text(encoding="utf-8")
    rows = re.findall(r"(?m)^\d+\. (.+?) \| (\d+) bytes \| sha256 ([0-9a-f]{64})$", manifest)
    if len(rows) != 15:
        raise ValueError("expected 15 hashed Project files plus the self-hash-exempt manifest")
    for name, length, expected in rows:
        payload = (project / name).read_bytes()
        if len(payload) != int(length) or sha256(payload).hexdigest() != expected:
            raise ValueError("Project file integrity mismatch: " + name)
    result = reconstruct(project / "16_Campaign_Orchestrator_CURRENT_WORKING_TREE_COMPLETE_SOURCE.txt",
                         workspace / "components/orchestrator")
    shared = (project / "12_Shared_Context_CURRENT_WORKING_TREE_COMPLETE_SOURCE.txt").read_bytes()
    headers = list(re.finditer(rb"(?m)^===== FILE: (.+?) =====\r?\n\r?\n", shared))
    if not headers:
        raise ValueError("unrecognized Shared source format")
    for index, header in enumerate(headers):
        # The authoritative legacy bundle contains Windows separators. Normalize
        # them before the traversal/absolute-path check on every platform.
        name = header[1].decode("utf-8").replace("\\", "/")
        if PurePosixPath(name).is_absolute() or ".." in PurePosixPath(name).parts or ":" in name:
            raise ValueError("unsafe Shared path")
        target = workspace / "shared" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        end = headers[index+1].start() if index+1 < len(headers) else len(shared)
        # Shared retains its older blank-line-separated bundle format. The outer
        # Project file digest is verified above; no internal byte-exact claim is made.
        target.write_bytes(shared[header.end():end])
    data = workspace / "data"
    data.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(project / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt",
                    data / "HOI4_1.19.2_Compiled_Game_Data_Compact.json")
    with zipfile.ZipFile(project / "HOI4 basic information.zip") as archive:
        for member in archive.infolist():
            name = member.filename
            if PurePosixPath(name).is_absolute() or ".." in PurePosixPath(name).parts or "\\" in name or ":" in name:
                raise ValueError("unsafe raw-source archive path")
        archive.extractall(workspace / "game-source")
    return {**result, "project_files_verified": 15, "shared_files_materialized": len(headers),
            "workspace": str(workspace.resolve())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.project_root, args.workspace), indent=2))
