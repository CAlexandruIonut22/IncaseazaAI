"""Start a private PostgreSQL instance and the demo on Windows."""

import os
import secrets
import subprocess as sp
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
DATA = ROOT / ".local"
BIN = ROOT / ".work/node_modules/@embedded-postgres/windows-x64/native/bin"
CTL = BIN / "pg_ctl.exe"
DB = DATA / "postgres"
PY = ROOT / ".venv/Scripts/python.exe"
STOP = DATA / "stop-web"
ACTIVE = DATA / "web-active"


def run(*args, **kw):
    return sp.run(args, check=True, **kw)


def main():
    os.environ["PYTHONIOENCODING"] = "utf8"
    if "db" not in sys.argv and "stop" not in sys.argv:
        try:
            with urllib.request.urlopen("http://127.0.0.1:8765/azi", timeout=1) as page:
                running = b'content="IncaseazaAI"' in page.read()
        except OSError:
            running = False
        if running:
            if "--silent" not in sys.argv:
                import webbrowser

                webbrowser.open("http://127.0.0.1:8765/azi")
            return
    if os.getenv("APP_MODE", "local") != "local" or any(
        k.startswith("POSTGRES_") for k in os.environ
    ):
        raise SystemExit("Lansatorul este rezervat instanței locale.")
    DATA.mkdir(exist_ok=True)
    if not CTL.exists():
        run(
            "npm.cmd",
            "install",
            "--prefix",
            ".work",
            "--no-audit",
            "--no-fund",
            "@embedded-postgres/windows-x64@17.12.0-beta.19",
        )
    if "stop" in sys.argv:
        if ACTIVE.exists():
            STOP.touch()
            for _ in range(50):
                if not ACTIVE.exists():
                    break
                time.sleep(0.1)
        if not sp.run(
            [CTL, "-D", DB, "status"], capture_output=True, check=False
        ).returncode:
            run(CTL, "-D", DB, "-m", "fast", "stop")
        return
    if not PY.exists():
        run(sys.executable, "-m", "venv", ".venv")
    if (
        not (DATA / "installed").exists()
        or (DATA / "installed").read_bytes() != Path("requirements.txt").read_bytes()
    ):
        run(PY, "-m", "pip", "install", "-r", "requirements.txt")
        (DATA / "installed").write_bytes(Path("requirements.txt").read_bytes())
    if Path(sys.executable).resolve() != PY.resolve():
        run(PY, "local.py", *sys.argv[1:])
        return
    import psycopg

    password = DATA / "pgpass"
    if not (DB / "PG_VERSION").exists():
        password.write_text(secrets.token_urlsafe(36) + "\n")
        run(
            BIN / "initdb.exe",
            "-D",
            DB,
            "-U",
            "incaseaza",
            "-A",
            "scram-sha-256",
            "--pwfile",
            password,
            "--encoding=UTF8",
            "--locale=C",
        )
    if sp.run([CTL, "-D", DB, "status"], capture_output=True, check=False).returncode:
        run(
            CTL,
            "-D",
            DB,
            "-l",
            DATA / "pg.log",
            "-o",
            "-p 55439 -h 127.0.0.1",
            "-w",
            "start",
        )
    with psycopg.connect(
        host="127.0.0.1",
        port=55439,
        user="incaseaza",
        dbname="postgres",
        password=password.read_text().strip(),
        autocommit=True,
    ) as db:
        if not db.execute(
            "SELECT 1 FROM pg_database WHERE datname='incaseaza'"
        ).fetchone():
            db.execute("CREATE DATABASE incaseaza")
    if "db" in sys.argv:
        return
    run(PY, "manage.py", "migrate", "--noinput")
    run(PY, "manage.py", "seed_demo")
    run(PY, "manage.py", "collectstatic", "--noinput", "-v0")
    import webbrowser
    from threading import Thread

    from waitress import create_server

    from config.wsgi import application

    url = "http://127.0.0.1:8765/azi"
    server = create_server(
        application, host="127.0.0.1", port=8765, max_request_body_size=6 * 1024**2
    )
    STOP.unlink(missing_ok=True)
    ACTIVE.touch()
    worker = Thread(target=server.run, daemon=True)
    worker.start()
    print(url, flush=True)
    try:
        if "--silent" not in sys.argv:
            webbrowser.open(url)
        while worker.is_alive() and not STOP.exists():
            worker.join(timeout=0.4)
    except KeyboardInterrupt:
        pass
    finally:
        server.close()
        ACTIVE.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
