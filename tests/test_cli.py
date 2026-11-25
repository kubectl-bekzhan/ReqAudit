import json
from pathlib import Path

from typer.testing import CliRunner

from reqaudit.cli import app

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "requirements.md"
runner = CliRunner()


def test_cli_writes_md_and_json(tmp_path):
    out = tmp_path / "out" / "r.md"
    res = runner.invoke(app, [str(EXAMPLE), str(out)])
    assert res.exit_code == 0, res.output
    assert out.exists()
    assert (tmp_path / "out" / "r.json").exists()


def test_cli_missing_file_exit_2(tmp_path):
    out = tmp_path / "r.md"
    res = runner.invoke(app, [str(tmp_path / "nope.pdf"), str(out)])
    assert res.exit_code == 2, res.output
    assert out.exists()
    data = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert data["diagnostic"]["code"] == "not_found"
