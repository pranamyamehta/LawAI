"""Prepare the Windows app on first use and after dependencies or UI change."""

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "frontend"


def fingerprint(paths):
    digest = hashlib.sha256()
    for path in sorted(paths):
        if path.is_file():
            digest.update(path.name.encode())
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def setup():
    state = ROOT / ".lawai"
    state.mkdir(exist_ok=True)
    deps = state / "python" / "installed"
    requirements = ROOT / "backend" / "requirements-windows.txt"
    version = fingerprint([requirements, requirements.with_name("requirements.txt")])
    if not deps.exists() or deps.read_text() != version:
        print("Installing backend and local PostgreSQL...", flush=True)
        subprocess.run(
            [sys.executable, "-I", "-m", "pip", "install", "-r", requirements],
            check=True,
        )
        deps.write_text(version)

    build = state / "web-build"
    version = fingerprint([*WEB.glob("*.*"), *(WEB / "src").rglob("*")])
    if (
        (WEB / "dist/index.html").exists()
        and build.exists()
        and build.read_text() == version
    ):
        return
    print("Building the interface. This can take a few minutes...", flush=True)
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("LLM_", "POSTGRES_", "LAWAI_"))
    }
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise SystemExit("Install Node.js LTS with npm and try again.")
    for args in (["ci"], ["run", "build"]):
        subprocess.run([npm, *args], cwd=WEB, env=env, check=True)
    build.write_text(version)


if __name__ == "__main__":
    try:
        setup()
    except subprocess.CalledProcessError:
        sys.exit(
            "Installation failed. Check the messages above and your internet connection."
        )
