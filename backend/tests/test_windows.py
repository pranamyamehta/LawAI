"""Native startup configuration and the isolated Windows extraction environment."""

import os
from types import SimpleNamespace

import pytest

import uploads
import windows_start


def test_local_config_preserves_existing_settings(monkeypatch, tmp_path):
    path = tmp_path / ".env"
    monkeypatch.setattr(windows_start, "DOTENV", path)
    monkeypatch.setattr(windows_start, "DATA", tmp_path / "cluster")
    monkeypatch.setattr(windows_start, "os", SimpleNamespace(environ={}))
    windows_start.configure()
    env = windows_start.os.environ
    assert env["POSTGRES_PORT"] == "55432"
    assert env["POSTGRES_PASSWORD"] != env["LAWAI_APP_PASSWORD"]
    settings = path.read_bytes() + b"\nLLM_API_KEY=fixture-only\n"
    path.write_bytes(settings)
    windows_start.configure()
    assert path.read_bytes() == settings
    assert "LLM_API_KEY" not in env


def test_missing_config_never_rekeys_existing_database(monkeypatch, tmp_path):
    monkeypatch.setattr(windows_start, "DOTENV", tmp_path / ".env")
    monkeypatch.setattr(windows_start, "DATA", tmp_path)
    (tmp_path / "PG_VERSION").write_text("16")
    with pytest.raises(SystemExit, match="Restore"):
        windows_start.configure()
    assert not windows_start.DOTENV.exists()


def test_windows_worker_environment(monkeypatch, tmp_path):
    monkeypatch.setattr(uploads, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setenv("SystemRoot", "Windows")
    monkeypatch.setenv("ProgramFiles", "Program Files")
    monkeypatch.setenv("LLM_API_KEY", "synthetic")
    monkeypatch.setattr(uploads.shutil, "which", lambda name: None)
    env = uploads.worker_environment(str(tmp_path))
    assert env["SystemRoot"] == os.environ["SystemRoot"]
    assert env["LAWAI_OCR_EXE"].endswith("tesseract.exe")
    assert env["TMP"] == env["TEMP"] == str(tmp_path)
    assert "LLM_API_KEY" not in env and "LAWAI_APP_PASSWORD" not in env


def test_setup_refreshes_only_changed_components(tmp_path, monkeypatch):
    import windows_setup as setup

    monkeypatch.setattr(setup, "ROOT", tmp_path)
    web = tmp_path / "frontend"
    monkeypatch.setattr(setup, "WEB", web)
    (tmp_path / ".lawai/python").mkdir(parents=True)
    (tmp_path / "backend").mkdir()
    (web / "src").mkdir(parents=True)
    (web / "dist").mkdir()
    (web / "dist/index.html").write_text("synthetic")
    (tmp_path / "backend/requirements.txt").write_text("test")
    (tmp_path / "backend/requirements-windows.txt").write_text("test")
    calls = []
    monkeypatch.setenv("LLM_API_KEY", "synthetic")
    monkeypatch.setattr(setup.shutil, "which", lambda name: name)

    def execute(command, **kwargs):
        if command[0].startswith("npm"):
            assert "LLM_API_KEY" not in kwargs["env"]
        calls.append(command)

    monkeypatch.setattr(setup.subprocess, "run", execute)
    setup.setup()
    assert len(calls) == 3
    calls.clear()
    setup.setup()
    assert not calls
    (web / "src/main.tsx").write_text("changed")
    setup.setup()
    assert [c[1:] for c in calls] == [["ci"], ["run", "build"]]
    calls.clear()
    (tmp_path / "backend/requirements.txt").write_text("changed")
    setup.setup()
    assert len(calls) == 1 and "pip" in calls[0]
