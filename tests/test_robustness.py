"""Every broken input must end with exit code 2 and a diagnostic report, never a traceback."""
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reqaudit.cli import app

FX = Path(__file__).resolve().parent / "fixtures"
runner = CliRunner()


@pytest.mark.parametrize("name", ["corrupted.pdf", "encrypted.pdf", "empty.pdf", "corrupted.docx"])
def test_broken_inputs_give_diagnostic(tmp_path, name):
    out = tmp_path / "r.md"
    res = runner.invoke(app, [str(FX / name), str(out), "--no-ocr"])
    assert res.exit_code == 2, res.output
    assert "Диагностика входного файла" in out.read_text(encoding="utf-8")


def test_scan_without_ocr_gives_diagnostic(tmp_path):
    out = tmp_path / "r.md"
    res = runner.invoke(app, [str(FX / "scan.pdf"), str(out), "--no-ocr"])
    assert res.exit_code == 2 and "Диагностика входного файла" in out.read_text(encoding="utf-8")


def test_binary_and_empty_files(tmp_path):
    for name, data in (("g.bin", bytes(range(30))), ("e.md", b"")):
        p = tmp_path / name
        p.write_bytes(data)
        res = runner.invoke(app, [str(p), str(tmp_path / f"{name}.md")])
        assert res.exit_code == 2


def test_html_format_flag(tmp_path):
    out = tmp_path / "r.md"
    res = runner.invoke(app, [str(FX / "corrupted.pdf"), str(out), "--format", "html"])
    assert res.exit_code == 2 and (tmp_path / "r.html").exists() and (tmp_path / "r.json").exists()
