import json
from pathlib import Path

from typer.testing import CliRunner

from reqaudit.cli import app

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "requirements.md"
runner = CliRunner()


def test_cli_writes_md_and_json(tmp_path):
    out = tmp_path / "out" / "r.md"
    res = runner.invoke(app, [str(EXAMPLE), str(out)])
    assert res.exit_code == 3, res.output  # FakeLLM without responders: rules only -> incomplete
    assert out.exists()
    assert (tmp_path / "out" / "r.json").exists()


def test_cli_missing_file_exit_2(tmp_path):
    out = tmp_path / "r.md"
    res = runner.invoke(app, [str(tmp_path / "nope.pdf"), str(out)])
    assert res.exit_code == 2, res.output
    assert out.exists()
    data = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert data["diagnostic"]["code"] == "not_found"


def test_cli_warns_without_api_key(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    res = runner.invoke(app, [str(EXAMPLE), str(tmp_path / "r.md")])
    assert "ключ" in res.output.lower()
    assert res.exit_code == 3  # partial report: only deterministic checks


def test_cli_writes_questions_file_when_findings_exist(tmp_path, monkeypatch):
    from tests.test_pipeline import FULL
    from tests.conftest import FakeLLM
    monkeypatch.setattr("reqaudit.pipeline.LLM", lambda profile, **kw: FakeLLM(FULL))
    out = tmp_path / "r.md"
    res = runner.invoke(app, [str(EXAMPLE), str(out)])
    assert res.exit_code == 0, res.output
    assert (tmp_path / "r.questions.md").exists()
