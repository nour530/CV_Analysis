"""Start command for single-container hosts such as Render's free plan.

Runs what docker-compose splits into separate services, in order:
1. database migrations (the `migrate` service),
2. one job-board sync in the background (the `job-sync` service),
3. the API itself, on the port the host gives in PORT.

Usage (Render "Docker Command"):  python -m app.render_start
"""
from __future__ import annotations

import os
import subprocess
import sys


def main() -> None:
    print("render_start: running database migrations", flush=True)
    subprocess.run(["alembic", "upgrade", "head"], check=True)

    if os.environ.get("SYNC_JOBS_ON_START", "true").strip().lower() not in {"0", "false", "no"}:
        print("render_start: starting one job sync in the background", flush=True)
        subprocess.Popen(
            [sys.executable, "-m", "app.cli", "sync-jobs"],
            stdout=sys.stdout,
            stderr=sys.stderr,
            start_new_session=True,
        )

    port = os.environ.get("PORT", "8000")
    workers = os.environ.get("UVICORN_WORKERS", "1")
    print(f"render_start: starting the API on port {port}", flush=True)
    os.execvp(
        "uvicorn",
        [
            "uvicorn",
            "app.main:app",
            "--host",
            "0.0.0.0",
            "--port",
            port,
            "--workers",
            workers,
            "--no-access-log",
        ],
    )


if __name__ == "__main__":
    main()
