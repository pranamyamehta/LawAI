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
