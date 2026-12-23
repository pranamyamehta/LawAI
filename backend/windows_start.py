"""Local native launcher for Windows. Never connect to a system PostgreSQL service."""

import argparse
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import psycopg
from dotenv import dotenv_values
from psycopg import sql

import db
from migrate import migrate
from models import Role
from provision import provision

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / ".lawai" / "pgdata"
DOTENV = ROOT / ".env"


def configure():
    if not DOTENV.exists():
        if (DATA / "PG_VERSION").exists():
            raise SystemExit(
                "Restore your original .env before starting the existing database."
            )
        values = {
            "POSTGRES_PORT": "55432",
            "POSTGRES_PASSWORD": secrets.token_hex(24),
            "LAWAI_APP_PASSWORD": secrets.token_hex(24),
        }
        with DOTENV.open("x", encoding="utf-8") as out:
            for line in (ROOT / ".env.example").read_text().splitlines():
                key = line.partition("=")[0]
                print(f"{key}={values[key]}" if key in values else line, file=out)
        print("Created .env with private local database passwords.")
    config = dotenv_values(DOTENV, interpolate=False, encoding="utf-8-sig")
    for name in (
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "POSTGRES_PORT",
        "LAWAI_APP_PASSWORD",
    ):
        if not config.get(name):
            raise SystemExit(f"Set {name} in .env before starting.")
        os.environ[name] = config[name]


def free_port(port):
    with socket.socket() as sock:
        if sock.connect_ex(("127.0.0.1", port)) == 0:
            raise SystemExit(
                f"Port {port} is busy. Stop the other server before starting LawAI."
            )


def postgres(command):
    import postgresql_binaries

    folder = postgresql_binaries.bin()
    suffix = ".exe" if os.name == "nt" else ""
    ctl = [folder / ("pg_ctl" + suffix), "-D", DATA]
    running = (DATA / "PG_VERSION").exists() and subprocess.run(
        [*ctl, "status"], stdout=subprocess.DEVNULL, check=False
    ).returncode == 0
    if command == "stop":
        if running:
            subprocess.run([*ctl, "-w", "stop", "-m", "fast"], check=True)
        return
    try:
        port = int(os.environ["POSTGRES_PORT"])
    except ValueError:
        raise SystemExit("Set POSTGRES_PORT to a number in .env.") from None
    if not 1 <= port <= 65535:
        raise SystemExit("Set POSTGRES_PORT to a valid port in .env.")
    if running:
        if int((DATA / "postmaster.pid").read_text().splitlines()[3]) != port:
            raise SystemExit(
                "Database port changed. Run .\\start.cmd stop and try again."
            )
        return
    free_port(port)
    DATA.parent.mkdir(exist_ok=True)
    if not (DATA / "PG_VERSION").exists():
        # initdb reads the password from a temporary file, never the command line.
        with tempfile.TemporaryDirectory() as tmp:
            pw = Path(tmp) / "owner"
            pw.write_text(os.environ["POSTGRES_PASSWORD"], encoding="utf-8")
            subprocess.run(
                [
                    folder / ("initdb" + suffix),
                    "-D",
                    DATA,
                    "-U",
                    os.environ["POSTGRES_USER"],
                    "--auth=scram-sha-256",
                    "--encoding=UTF8",
                    "--locale=C",
                    f"--pwfile={pw}",
                ],
                check=True,
            )
    subprocess.run(
        [
            *ctl,
            "-w",
            "-l",
            DATA.parent / "postgres.log",
            "-o",
            f"-p {port} -h 127.0.0.1",
            "start",
        ],
        check=True,
    )


def prepare():
    name = os.environ["POSTGRES_DB"]
    with psycopg.connect(
        host="127.0.0.1",
        port=os.environ["POSTGRES_PORT"],
        dbname="postgres",
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        autocommit=True,
        connect_timeout=5,
    ) as conn:
        if not conn.execute(
            "SELECT 1 FROM pg_database WHERE datname=%s", (name,)
        ).fetchone():
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    migrate()
    with db.connect() as conn:
        conn.execute("SELECT 1")
    with db.connect(runtime=False) as conn:
        empty = not conn.execute("SELECT 1 FROM users LIMIT 1").fetchone()
    if empty:
        from getpass import getpass

        print(
            "Create your reviewer login for Synthetic Alpha. Type 12-256 characters. Input is hidden."
        )
        while True:
            password = getpass("New reviewer password: ")
            if 12 <= len(password) <= 256:
                break
            print("Use 12-256 characters.")
        provision("reviewer", password, "Synthetic Alpha", Role.ASSOCIATE)
        print("Sign in with username reviewer and the password you just chose.")


def serve(api_only, no_open):
    free_port(8000)
    if not api_only:
        free_port(5173)
    # Use direct child processes so closing the terminal does not strand npm wrappers.
    for key in ("POSTGRES_USER", "POSTGRES_PASSWORD"):
        os.environ.pop(key, None)
    processes = []
    try:
        api = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "main:app",
                "--app-dir",
                "backend",
                "--host",
                "127.0.0.1",
                "--port",
                "8000",
            ]
        )
        processes.append(api)
        if api_only:
            return api.wait()
        deadline = time.monotonic() + 60
        local = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        while True:
            if api.poll() is not None or time.monotonic() >= deadline:
                raise SystemExit("API startup failed. Check the terminal output above.")
            try:
                with local.open("http://127.0.0.1:8000/health", timeout=2):
                    break
            except OSError:
                time.sleep(0.5)
        print("Open http://127.0.0.1:5173/ | Ctrl+C stops both servers.", flush=True)
        web_env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith(("LLM_", "POSTGRES_", "LAWAI_"))
        }
        processes.append(
            subprocess.Popen(
                [
                    "node",
                    "node_modules/vite/bin/vite.js",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "5173",
                    "--strictPort",
                    "--clearScreen",
                    "false",
                    *([] if no_open else ["--open"]),
                ],
                cwd=ROOT / "frontend",
                env=web_env,
            )
        )
        while True:
            for process in processes:
                if process.poll() is not None:
                    return process.returncode
            time.sleep(0.5)
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()
            process.wait()


def main():
    os.chdir(ROOT)
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=["run", "api", "db", "prepare", "stop"],
        nargs="?",
        default="run",
    )
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()
    if args.action != "stop":
        configure()
    postgres(args.action)
    if args.action in ("stop", "db"):
        return 0
    prepare()
    if args.action == "prepare":
        return 0
    if (
        not shutil.which("tesseract")
        and not (
            Path(os.getenv("ProgramFiles", "")) / "Tesseract-OCR/tesseract.exe"
        ).exists()
    ):
        print("OCR unavailable. Install Tesseract with English data to read scans.")
    return serve(args.action == "api", args.no_open)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
    except psycopg.OperationalError:
        sys.exit(
            "Local database connection failed. Check .env credentials and .lawai/postgres.log."
        )
