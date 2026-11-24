import json

import pytest

from source_idea_save_activation_cli import main
from test_source_idea_save_activation import candidates, snapshot


def test_cli_deterministic_and_fail_closed(tmp_path, capsys):
    source, save, output = (tmp_path / name for name in ("source.json", "save.json", "out.json"))
    source.write_text(json.dumps(candidates("Exact_ID", "missing", None)))
    save.write_text(json.dumps(snapshot()))
    args = [str(source), str(save), str(output)]
    main(args)
    first = output.read_bytes()
    result = json.loads(first)
    assert result["activation_status_counts"] == {
        "ACTIVE_EXACT_ID_MATCH": 1, "INACTIVE_EXACT_ID_ABSENT": 1, "UNRESOLVED": 1}
    assert result["source_applicability_proven"] is False
    assert result["factory_efficiency_execution_authorized"] is False
    assert result["authoritative_modifier_ledger"] is None
    assert "ACTIVE_EXACT_ID_MATCH" in capsys.readouterr().out
    main(args)
    assert output.read_bytes() == first
    save.write_text("{}")
    main(args)
    assert json.loads(output.read_bytes())["activation_status_counts"] == {"UNRESOLVED": 3}


def test_cli_rejects_authorized_input(tmp_path):
    source, save, output = (tmp_path / name for name in ("source.json", "save.json", "out.json"))
    data = candidates("Exact_ID")
    data["factory_efficiency_execution_authorized"] = True
    source.write_text(json.dumps(data))
    save.write_text(json.dumps(snapshot()))
    with pytest.raises(ValueError):
        main([str(source), str(save), str(output)])
    assert not output.exists()
