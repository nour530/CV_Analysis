"""Error tracking with Sentry. Off until SENTRY_DSN is set.

    SENTRY_DSN=https://<key>@o<org>.ingest.sentry.io/<project>   # from the environment only
    SENTRY_TRACES_SAMPLE_RATE=0        # 0 to 1; 0 sends errors only (the free plan's best fit)

Nothing personal leaves the server: no request bodies (CV text), cookies,
auth headers, query strings (reset links carry tokens) or user identity, and
email addresses and phone numbers are masked in error messages and logs.
"""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Mapping
from typing import Any

logger = logging.getLogger("jobmatch.ops")

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"\+?\d[\d ().-]{7,}\d")
SENSITIVE_HEADERS = {"authorization", "cookie", "set-cookie", "x-csrf-token", "proxy-authorization"}


def _mask(text: Any) -> Any:
    if not isinstance(text, str):
        return text
    return PHONE.sub("[PHONE]", EMAIL.sub("[EMAIL]", text))


def scrub_event(event: dict[str, Any], _hint: Any = None) -> dict[str, Any]:
    """Sentry `before_send` hook: strip personal data before an event leaves."""
    event.pop("user", None)
    request = event.get("request")
    if isinstance(request, dict):
        for key in ("data", "cookies", "query_string", "env"):
            request.pop(key, None)
        headers = request.get("headers")
        if isinstance(headers, dict):
            request["headers"] = {k: v for k, v in headers.items() if k.casefold() not in SENSITIVE_HEADERS}
        if isinstance(request.get("url"), str):
            request["url"] = request["url"].split("?", 1)[0]
    for exception in (event.get("exception") or {}).get("values") or []:
        if isinstance(exception, dict):
            exception["value"] = _mask(exception.get("value"))
    if isinstance(event.get("message"), str):
        event["message"] = _mask(event["message"])
    logentry = event.get("logentry")
    if isinstance(logentry, dict):
        logentry["message"] = _mask(logentry.get("message"))
        logentry.pop("params", None)
    for crumb in (event.get("breadcrumbs") or {}).get("values") or []:
        if isinstance(crumb, dict):
            crumb["message"] = _mask(crumb.get("message"))
            crumb.pop("data", None)
    return event


def _sample_rate(raw: str | None) -> float:
    try:
        return min(max(float(raw or 0), 0.0), 1.0)
    except ValueError:
        return 0.0


def init_error_tracking(*, environment: str, release: str, env: Mapping[str, str] | None = None) -> bool:
    """Start Sentry when SENTRY_DSN is set. Returns whether it is on."""
    env = os.environ if env is None else env
    dsn = (env.get("SENTRY_DSN") or "").strip()
    if not dsn:
        return False
    import sentry_sdk

    sentry_sdk.init(
        dsn=dsn,
        environment=environment,
        release=f"jobmatch-api@{release}",
        send_default_pii=False,
        include_local_variables=False,
        max_request_body_size="never",
        traces_sample_rate=_sample_rate(env.get("SENTRY_TRACES_SAMPLE_RATE")),
        before_send=scrub_event,
    )
    logger.info("error_tracking_enabled provider=sentry environment=%s", environment)
    return True
