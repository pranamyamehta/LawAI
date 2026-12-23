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


@pytest.mark.parametrize(
    ("code", "status", "message"),
    [
        (1, 503, "W06"),
        (2, 503, "W06"),
        (0, 503, "W06"),
        (10, 422, "Invalid"),
        (11, 503, "W04"),
        (12, 503, "OCR"),
        (13, 503, "W05"),
        (3221225477, 503, "W06"),
    ],
)
def test_worker_failure_is_distinct_from_invalid_input(
    monkeypatch, code, status, message
):
    def run(cmd, **kwargs):
        assert "-I" in cmd and "utf8" in cmd
        assert kwargs["stderr"] == uploads.subprocess.DEVNULL
        return SimpleNamespace(returncode=code, stdout=b"synthetic private content")

    monkeypatch.setattr(uploads.subprocess, "run", run)
    with pytest.raises(uploads.HTTPException) as err:
        uploads.extract(b"sample", "pdf")
    assert err.value.status_code == status
    assert message in err.value.detail
    assert "private" not in err.value.detail


def test_windows_server_owns_job_through_worker_exit(monkeypatch):
    import sys

    import extract

    events = []
    info = {"BasicLimitInformation": {}}
    owner = SimpleNamespace(Close=lambda: events.append("parent close"))
    child = SimpleNamespace(Close=lambda: events.append("child close"))
    api = SimpleNamespace(
        CreateJobObject=lambda _, name: owner,
        QueryInformationJobObject=lambda job, key: info,
        JobObjectExtendedLimitInformation=9,
        JOB_OBJECT_LIMIT_PROCESS_MEMORY=1,
        JOB_OBJECT_LIMIT_PROCESS_TIME=2,
        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE=4,
        JOB_OBJECT_ASSIGN_PROCESS=1,
        SetInformationJobObject=lambda *args: events.append("limits"),
        OpenJobObject=lambda access, inherit, name: child,
        AssignProcessToJobObject=lambda job, process: events.append("assign"),
    )

    class WindowsErrorForTest(Exception):
        pass

    monkeypatch.setitem(
        sys.modules, "pywintypes", SimpleNamespace(error=WindowsErrorForTest)
    )
    monkeypatch.setitem(sys.modules, "win32job", api)
    monkeypatch.setitem(
        sys.modules, "win32api", SimpleNamespace(GetCurrentProcess=lambda: 7)
    )
    for module in (uploads, extract):
        monkeypatch.setattr(module, "sys", SimpleNamespace(platform="win32"))
    env = {}
    with uploads.worker_job(env):
        monkeypatch.setenv("LAWAI_JOB", env["LAWAI_JOB"])
        extract.worker_limits()
        assert events == ["limits", "assign", "child close"]
        assert info["ProcessMemoryLimit"] == 768 * 1024**2
        assert info["BasicLimitInformation"] == {
            "LimitFlags": 7,
            "PerProcessUserTimeLimit": 250_000_000,
        }
    assert events[-1] == "parent close"

    def deny_limits(*args):
        raise WindowsErrorForTest("private system error")

    api.SetInformationJobObject = deny_limits
    events.clear()
    with pytest.raises(uploads.HTTPException) as err, uploads.worker_job({}):
        pytest.fail("unprotected worker started")
    assert "W02" in err.value.detail and "private" not in err.value.detail
    assert events == ["parent close"]


def test_isolated_worker_handles_synthetic_email_without_ocr():
    parts = uploads.extract(
        b"From: demo@example.test\r\nSubject: Loan\r\n\r\nLoan repayment overdue.",
        "eml",
    )
    assert parts[0]["text"] == "Loan repayment overdue."
