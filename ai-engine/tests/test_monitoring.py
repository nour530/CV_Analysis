"""Sentry error tracking: off without a DSN, and no personal data in events.
No event is ever sent: sentry_sdk.init is replaced with a recorder."""

from __future__ import annotations

import sentry_sdk

from app.core.monitoring import init_error_tracking, scrub_event


def test_error_tracking_is_off_without_a_dsn(monkeypatch) -> None:
    calls: list[dict] = []
    monkeypatch.setattr(sentry_sdk, "init", lambda **kwargs: calls.append(kwargs))
    assert init_error_tracking(environment="production", release="1.0.0", env={}) is False
    assert calls == []


def test_error_tracking_starts_without_personal_data(monkeypatch) -> None:
    calls: list[dict] = []
    monkeypatch.setattr(sentry_sdk, "init", lambda **kwargs: calls.append(kwargs))
    env = {"SENTRY_DSN": "https://key@o0.ingest.sentry.io/0", "SENTRY_TRACES_SAMPLE_RATE": "7"}
    assert init_error_tracking(environment="production", release="1.2.3", env=env) is True
    (options,) = calls
    assert options["send_default_pii"] is False
    assert options["include_local_variables"] is False
    assert options["max_request_body_size"] == "never"
    assert options["traces_sample_rate"] == 1.0, "clamped to 0..1"
    assert options["release"] == "jobmatch-api@1.2.3"
    assert options["before_send"] is scrub_event


def test_scrub_removes_bodies_tokens_auth_and_contacts() -> None:
    event = {
        "user": {"id": "u1", "email": "a@b.com"},
        "request": {
            "url": "https://jobmatch.example.com/api/v1/auth/verify-email?token=secret",
            "query_string": "token=secret",
            "data": {"cv_text": "Amira Ben Salah, amira@mail.tn"},
            "cookies": {"jobmatch_refresh": "r"},
            "headers": {"Authorization": "Bearer x", "Cookie": "c", "X-CSRF-Token": "t", "User-Agent": "UA"},
        },
        "exception": {"values": [{"type": "ValueError", "value": "bad email amira@mail.tn or +216 22 333 444"}]},
        "logentry": {"message": "failed for amira@mail.tn", "params": ["amira@mail.tn"]},
        "breadcrumbs": {"values": [{"message": "sent to amira@mail.tn", "data": {"to": "amira@mail.tn"}}]},
    }
    scrubbed = scrub_event(event)
    text = repr(scrubbed)
    for secret in ("amira@mail.tn", "secret", "Bearer", "cv_text", "jobmatch_refresh", "22 333 444", "a@b.com"):
        assert secret not in text, secret
    assert scrubbed["request"]["url"].endswith("/verify-email")
    assert scrubbed["request"]["headers"] == {"User-Agent": "UA"}
    assert "[EMAIL]" in scrubbed["exception"]["values"][0]["value"]
