import json
import os
import sys

import pytest

from backend.reference import BLUEPRINTS
from scripts import demo


def test_injection_is_scoped_and_consumed_once():
    blueprint = BLUEPRINTS["expense"]
    with demo.wrong_summary_once():
        assert "includes" in blueprint.example("frontend")
        assert blueprint.example("backend") == "-1"
        assert blueprint.example("backend") == blueprint.fixture
    assert blueprint.example("backend") == blueprint.fixture
    with pytest.raises(RuntimeError, match="Expected one summary failure"):
        demo.trace([], True)


def test_live_demo_rejects_fault_injection(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["demo", "--live", "--repair-demo"])
    with pytest.raises(SystemExit) as exc:
        demo.main()
    assert exc.value.code == 2


@pytest.mark.skipif(
    os.getenv("TEST_BROWSER") != "1", reason="Requires sandbox and Chromium"
)
def test_repair_demo_exports_verified_zip(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["demo", "--template", "expense", "--repair-demo"])
    demo.main()
    (output,) = (tmp_path / ".runs").glob("demo-*/expense")
    report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert report["injected_summary"] == -1
    assert report["usage"]["repairs"] == 1
    assert report["run"]["status"] == "succeeded"
    assert (output / "source.zip").is_file()
    assert (output / "preview.png").is_file()
    text = capsys.readouterr().out
    assert "backend repaired app.py" in text
    assert "clean-container replay passed" in text
