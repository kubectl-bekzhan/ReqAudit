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


def test_cli_fix_and_jira_outputs(tmp_path, monkeypatch):
    import csv
    from tests.test_pipeline import FULL
    from tests.conftest import FakeLLM
    monkeypatch.setattr("reqaudit.pipeline.LLM", lambda profile, **kw: FakeLLM(FULL))
    out = tmp_path / "r.md"
    res = runner.invoke(app, [str(EXAMPLE), str(out), "--fix"])
    assert res.exit_code == 0, res.output
    assert (tmp_path / "r.fixed.md").exists() and (tmp_path / "r.redline.md").exists()
    rows = list(csv.DictReader((tmp_path / "r.jira.csv").open(encoding="utf-8-sig")))
    assert rows and set(rows[0]) == {"Summary", "Description", "Priority", "Labels"}
    assert rows[0]["Priority"] in {"Highest", "High"} and "reqaudit" in rows[0]["Labels"]


def test_runs_and_effort_are_independent(tmp_path, monkeypatch):
    seen = {}

    async def fake_run(path, **kw):
        seen.update(kw)
        from reqaudit.models import AuditResult, RunMeta
        from datetime import datetime, timezone
        return AuditResult(meta=RunMeta(doc_name="x", sha256=None, started_at=datetime.now(timezone.utc),
                                        agent_version="t", profile="dev", runs=kw["runs"], models={}))
    monkeypatch.setattr("reqaudit.pipeline.run", fake_run)
    res = runner.invoke(app, [str(EXAMPLE), str(tmp_path / "a.md"), "--runs", "2", "--effort", "high"])
    assert res.exit_code == 0, res.output
    assert seen["runs"] == 2 and seen["effort"] == "high"
    runner.invoke(app, [str(EXAMPLE), str(tmp_path / "b.md")])
    assert seen["runs"] == 1 and seen["effort"] is None  # profile defaults
    assert runner.invoke(app, [str(EXAMPLE), str(tmp_path / "c.md"), "--effort", "max"]).exit_code != 0
