from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = Path(__file__).resolve().parents[2] / "app" / "streamlit_app.py"


def test_app_renders_without_running_a_check():
    at = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not at.exception
    assert "ReqAudit" in at.title[0].value
    assert any("Проверить" in b.label for b in at.button)
