"""In-memory limit on failed login attempts per client IP address."""

import threading
import time

from backend import config


_failures_by_ip: dict[str, list[float]] = {}
_failures_lock = threading.Lock()


def _recent_failures(ip_address: str, now: float) -> list[float]:
    """Return unexpired failures for one IP address. Caller holds the lock."""
    window_start = now - config.LOGIN_FAILURE_WINDOW_SECONDS
    failures = [
        failure_time
        for failure_time in _failures_by_ip.get(ip_address, [])
        if failure_time > window_start
    ]
    if failures:
        _failures_by_ip[ip_address] = failures
    else:
        _failures_by_ip.pop(ip_address, None)
    return failures


def _purge_expired(now: float) -> None:
    """Drop every expired entry so the registry cannot grow without bound."""
    for ip_address in list(_failures_by_ip):
        _recent_failures(ip_address, now)


def get_retry_after_seconds(ip_address: str) -> int | None:
    """Return seconds to wait when the IP is blocked, otherwise None."""
    now = time.monotonic()
    with _failures_lock:
        failures = _recent_failures(ip_address, now)
        if len(failures) < config.LOGIN_FAILURE_LIMIT:
            return None
        oldest_counted = failures[-config.LOGIN_FAILURE_LIMIT]
        remaining = oldest_counted + config.LOGIN_FAILURE_WINDOW_SECONDS - now
        return max(1, int(remaining + 0.999))


def record_login_failure(ip_address: str) -> None:
    """Remember one failed login attempt for the IP address."""
    now = time.monotonic()
    with _failures_lock:
        _purge_expired(now)
        _failures_by_ip.setdefault(ip_address, []).append(now)


def clear_login_failures(ip_address: str) -> None:
    """Forget failures for the IP address after a successful login."""
    with _failures_lock:
        _failures_by_ip.pop(ip_address, None)


def reset_login_failures() -> None:
    """Forget all recorded failures. Used by tests."""
    with _failures_lock:
        _failures_by_ip.clear()
