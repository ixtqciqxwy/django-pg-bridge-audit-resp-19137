"""Live PostgreSQL verification for both adaptations.

Starts a throwaway PostgreSQL server through the pgserver package (real
PostgreSQL 16 binaries, unix socket), then for the reference and the
alternate implementation: copies the pristine workspace, applies the
patch, creates a fresh database, and runs the full 82 test verifier
against PostgreSQL through the django_pg8000 backend. This complements
the SQLite run in run_verifier.sh and the Compose stack definition.

Usage: python3 verifier/postgres_live_check.py
Requires: django, pg8000, django-pg8000, pgserver in the interpreter.
"""
import contextlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run_case(server, socket_dir, label, apply_script, db_name):
    work = Path(tempfile.mkdtemp(prefix=f"bridge-pg-{label}-"))
    target = work / "workspace"
    shutil.copytree(ROOT / "workspace", target)
    subprocess.run(["bash", str(ROOT / apply_script), str(target)],
                   check=True, capture_output=True, text=True)
    server.psql(f'DROP DATABASE IF EXISTS "{db_name}";')
    server.psql(f'CREATE DATABASE "{db_name}";')
    env = dict(os.environ)
    env.update({
        "BRIDGE_USE_POSTGRES": "1",
        "POSTGRES_HOST": str(socket_dir),
        "POSTGRES_PORT": "5432",
        "POSTGRES_DB": db_name,
        "POSTGRES_USER": "postgres",
        "POSTGRES_PASSWORD": "",
        "TARGET_WORKSPACE": str(target),
        "PYTHON": sys.executable,
        "PYTHONDONTWRITEBYTECODE": "1",
    })
    print(f"case: {label} on PostgreSQL database {db_name}")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "verifier/test_bridge_audit.py")],
        env=env, capture_output=True, text=True, check=False,
    )
    tail = [line for line in (proc.stdout + proc.stderr).splitlines()
            if line.startswith(("Ran ", "OK", "FAILED", "bridges list"))]
    for line in tail:
        print(line)
    print(f"exit_code: {proc.returncode}")
    shutil.rmtree(work, ignore_errors=True)
    return proc.returncode


def main():
    import pgserver

    pgdata = Path(tempfile.mkdtemp(prefix="bridge-pgdata-")) / "pgdata"
    server = pgserver.get_server(pgdata)
    version = server.psql("select version();")
    print("server:", version.splitlines()[2].strip() if len(version.splitlines()) > 2 else version)
    codes = [
        run_case(server, pgdata, "reference", "solution/solve.sh", "bridge_ref"),
        run_case(server, pgdata, "alternate", "solution/alt_impl/apply_alt_impl.sh", "bridge_alt"),
    ]
    ok = all(code == 0 for code in codes)
    print("postgres live check:", "OK" if ok else "FAILED")
    with contextlib.suppress(Exception):
        server.cleanup()
    shutil.rmtree(pgdata.parent, ignore_errors=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
