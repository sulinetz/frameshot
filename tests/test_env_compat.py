"""Обратная совместимость переменных окружения VERTCUT → FRAMESHOT."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from vertcut import config

ROOT = Path(__file__).resolve().parent.parent


def _clear_env(monkeypatch, *names: str) -> None:
    for name in names:
        monkeypatch.delenv(name, raising=False)


def test_frameshot_has_priority(monkeypatch):
    monkeypatch.setenv("FRAMESHOT_PORT", "9000")
    monkeypatch.setenv("VERTCUT_PORT", "8000")
    assert config.get_env("PORT") == "9000"


def test_legacy_fallback_warns_once(monkeypatch, caplog):
    _clear_env(monkeypatch, "FRAMESHOT_PORT")
    monkeypatch.setenv("VERTCUT_PORT", "8000")
    config._ENV_FALLBACK_WARNED.clear()
    with caplog.at_level("WARNING", logger=config.__name__):
        assert config.get_env("PORT") == "8000"
        assert config.get_env("PORT") == "8000"
    messages = [r.getMessage() for r in caplog.records if "VERTCUT_PORT" in r.getMessage()]
    assert len(messages) == 1


def test_empty_value_is_ignored(monkeypatch):
    monkeypatch.setenv("FRAMESHOT_PORT", "  ")
    monkeypatch.setenv("VERTCUT_PORT", "8000")
    config._ENV_FALLBACK_WARNED.clear()
    assert config.get_env("PORT") == "8000"
    _clear_env(monkeypatch, "FRAMESHOT_PORT", "VERTCUT_PORT")
    assert config.get_env("PORT", "7000") == "7000"


def test_projects_dir_supports_both_names(monkeypatch, tmp_path):
    for name in ("FRAMESHOT_PROJECTS", "FRAMESHOT_PROJECTS_DIR",
                 "VERTCUT_PROJECTS", "VERTCUT_PROJECTS_DIR"):
        monkeypatch.delenv(name, raising=False)
    config._ENV_FALLBACK_WARNED.clear()
    old = tmp_path / "old-projects"
    new = tmp_path / "new-projects"
    monkeypatch.setenv("VERTCUT_PROJECTS", str(old))
    assert config.resolve_projects_dir(tmp_path) == old.resolve()
    monkeypatch.setenv("FRAMESHOT_PROJECTS", str(new))
    assert config.resolve_projects_dir(tmp_path) == new.resolve()


def _run_python(env: dict, code: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_data_dir_from_frameshot_in_subprocess(tmp_path):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("FRAMESHOT_DATA", "VERTCUT_DATA",
                                "FRAMESHOT_PROJECTS", "VERTCUT_PROJECTS",
                                "FRAMESHOT_TEMP", "VERTCUT_TEMP"))}
    target = tmp_path / "frameshot-data"
    env["FRAMESHOT_DATA"] = str(target)
    result = _run_python(env, "from vertcut import config; print(config.DATA_DIR)")
    assert result.returncode == 0, result.stderr
    assert Path(result.stdout.strip()).resolve() == target.resolve()


def test_data_dir_legacy_vertcut_in_subprocess(tmp_path):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("FRAMESHOT_DATA", "VERTCUT_DATA",
                                "FRAMESHOT_PROJECTS", "VERTCUT_PROJECTS",
                                "FRAMESHOT_TEMP", "VERTCUT_TEMP"))}
    target = tmp_path / "legacy-data"
    env["VERTCUT_DATA"] = str(target)
    result = _run_python(env, "from vertcut import config; print(config.DATA_DIR)")
    assert result.returncode == 0, result.stderr
    assert Path(result.stdout.strip()).resolve() == target.resolve()
    assert "VERTCUT_DATA" in result.stderr
