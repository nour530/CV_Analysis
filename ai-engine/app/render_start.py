"""Start command for single-container hosts such as Render's free plan.

Runs what docker-compose splits into separate services, in one process:
1. database migrations (the `migrate` service),
2. the API itself, on the port the host gives in PORT,
3. the job-board sync (the `job-sync` service) as a background thread
   inside the API process.

The sync runs in the same process on purpose: a second Python process loads
every module again, and API + sync process together go over the 512 MB
memory limit of Render's free plan. As a thread it shares the loaded code.

SYNC_JOBS_ON_START:
  auto  (default) sync only when there are no active postings, or the newest
        one was last seen more than JOB_SYNC_MAX_AGE_HOURS ago (default 24)
  true  always sync after start
  false never sync
While the instance stays up, the sync repeats every JOB_SYNC_MAX_AGE_HOURS.

Usage (Render "Docker Command"):  python -m app.render_start
"""
from __future__ import annotations

import os
import subprocess
import threading
import time
from datetime import timedelta


def _log(message: str) -> None:
    print(f"render_start: {message}", flush=True)


def _sync_mode() -> str:
    value = os.environ.get("SYNC_JOBS_ON_START", "auto").strip().lower()
    if value in {"0", "false", "no", "off"}:
        return "off"
    if value in {"1", "true", "yes", "on", "always"}:
        return "always"
    return "auto"


def _max_age_hours() -> float:
    try:
        return max(1.0, float(os.environ.get("JOB_SYNC_MAX_AGE_HOURS", "24")))
    except ValueError:
        return 24.0


def _jobs_need_sync(max_age_hours: float) -> bool:
    from sqlalchemy import func, select

    from app.db.models import JobPosting, utcnow
    from app.db.session import get_session_factory

    with get_session_factory()() as db:
        newest = db.scalar(
            select(func.max(JobPosting.last_seen_at)).where(JobPosting.is_active.is_(True))
        )
    if newest is None:
        return True
    return utcnow() - newest > timedelta(hours=max_age_hours)


def _run_sync_once() -> None:
    import json

    from app.api.settings import get_api_settings
    from app.db.session import get_session_factory
    from app.services.jobs.sources import (
        build_http_client,
        build_sources,
        load_source_configs,
    )
    from app.services.jobs.sync import sync_jobs

    configs = load_source_configs(get_api_settings().job_sources_path)
    with build_http_client() as client, get_session_factory()() as db:
        result = sync_jobs(db, build_sources(configs, client))
    payload = result.to_payload()
    _log(
        "job sync finished: "
        + json.dumps({"active_total": payload.get("active_total")}, sort_keys=True)
    )


def _sync_loop(mode: str, max_age_hours: float) -> None:
    time.sleep(int(os.environ.get("JOB_SYNC_DELAY_SECONDS", "20")))  # let the API answer the host's health checks first
    while True:
        try:
            if mode == "always" or _jobs_need_sync(max_age_hours):
                _log("job sync starting")
                _run_sync_once()
            else:
                _log("job postings are fresh, skipping sync")
        except Exception as exc:  # never let the sync take the API down
            _log(f"job sync failed: {type(exc).__name__}: {str(exc)[:200]}")
        mode = "auto"
        time.sleep(max_age_hours * 3600)


def main() -> None:
    _log("running database migrations")
    subprocess.run(["alembic", "upgrade", "head"], check=True)

    # Import the app (and the sync code) here, in the main thread, before the
    # sync thread starts: importing the same modules from two threads at once
    # can deadlock.
    import uvicorn

    from app.main import app as asgi_app
    import app.services.jobs.sources  # noqa: F401
    import app.services.jobs.sync  # noqa: F401

    mode = _sync_mode()
    if mode != "off":
        _log(f"job sync thread enabled (mode={mode})")
        threading.Thread(
            target=_sync_loop,
            args=(mode, _max_age_hours()),
            name="job-sync",
            daemon=True,
        ).start()

    port = int(os.environ.get("PORT", "8000"))
    _log(f"starting the API on port {port}")
    uvicorn.run(
        asgi_app,
        host="0.0.0.0",
        port=port,
        workers=1,
        access_log=False,
    )


if __name__ == "__main__":
    main()
