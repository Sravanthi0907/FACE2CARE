"""
Rate limiting, account lockout, and scan abuse control (Section 8).

Rules:
- 5 failed attempts on an account within 5 minutes -> locks account for 15 minutes.
  Returns remaining wait time in minutes/seconds.
- 20 failed attempts per IP per 10 minutes.
- Max 30 scans per doctor per hour; 31st is blocked and triggers an admin alert in audit_log.
"""
import time
import threading
import logging
from collections import defaultdict
from app import config as cfg
from app.db import audit

logger = logging.getLogger(__name__)

_lock = threading.Lock()

# IP failed attempts: {ip: [timestamp, ...]}
_ip_failures = defaultdict(list)

# Account failed attempts: {identifier: [timestamp, ...]}
_account_failures = defaultdict(list)

# Account lockouts: {identifier: unlock_timestamp}
_account_lockouts = {}

# Doctor scan rate: {doctor_id: [timestamp, ...]}
_doctor_scans = defaultdict(list)


def _prune(timestamps: list, window: float) -> list:
    cutoff = time.time() - window
    return [t for t in timestamps if t > cutoff]


def check_ip_rate(ip: str) -> bool:
    """Return False if IP exceeds 20 failed attempts in 10 minutes."""
    with _lock:
        _ip_failures[ip] = _prune(_ip_failures[ip], cfg.IP_RATE_WINDOW)
        if len(_ip_failures[ip]) >= cfg.IP_RATE_LIMIT:
            logger.warning("IP rate limit exceeded for %s", ip)
            return False
        return True


def check_account_lockout(identifier: str) -> dict:
    """
    Check if account is locked out.
    Returns: {"locked": bool, "remaining_seconds": int, "minutes": int}
    """
    ident = identifier.strip().lower()
    now = time.time()
    with _lock:
        # Check active lockout
        if ident in _account_lockouts:
            unlock_time = _account_lockouts[ident]
            if now < unlock_time:
                rem = int(unlock_time - now)
                mins = max(1, (rem + 59) // 60)
                return {"locked": True, "remaining_seconds": rem, "minutes": mins}
            else:
                del _account_lockouts[ident]
                _account_failures[ident] = []

        # Check window failures
        _account_failures[ident] = _prune(_account_failures[ident], cfg.LOCKOUT_WINDOW)
        if len(_account_failures[ident]) >= cfg.LOCKOUT_ATTEMPTS:
            unlock_time = now + cfg.LOCKOUT_DURATION
            _account_lockouts[ident] = unlock_time
            return {"locked": True, "remaining_seconds": cfg.LOCKOUT_DURATION, "minutes": 15}

        return {"locked": False, "remaining_seconds": 0, "minutes": 0}


def record_failed_attempt(identifier: str, ip: str):
    """Record a failed login attempt for both identifier and IP."""
    ident = identifier.strip().lower()
    now = time.time()
    with _lock:
        _account_failures[ident].append(now)
        _ip_failures[ip].append(now)

        # Trigger lockout if threshold reached
        failures = _prune(_account_failures[ident], cfg.LOCKOUT_WINDOW)
        _account_failures[ident] = failures
        if len(failures) >= cfg.LOCKOUT_ATTEMPTS:
            _account_lockouts[ident] = now + cfg.LOCKOUT_DURATION


def reset_attempts(identifier: str):
    """Clear failed attempts upon successful login."""
    ident = identifier.strip().lower()
    with _lock:
        _account_failures.pop(ident, None)
        _account_lockouts.pop(ident, None)


def check_doctor_scan_limit(doctor_id: int, ip: str = None) -> bool:
    """
    Limit: max 30 scans per doctor per hour.
    The 31st is blocked and an admin alert is logged in audit_log.
    """
    now = time.time()
    with _lock:
        _doctor_scans[doctor_id] = _prune(_doctor_scans[doctor_id], 3600.0)
        if len(_doctor_scans[doctor_id]) >= cfg.SCAN_HOURLY_LIMIT:
            # Block and log alert to audit
            audit.log(
                action="SCAN_LIMIT_EXCEEDED",
                actor_id=doctor_id,
                actor_role="doctor",
                reason="Doctor exceeded 30 scans/hour threshold",
                method="system",
                ip=ip,
                details={"scan_count": len(_doctor_scans[doctor_id]), "limit": cfg.SCAN_HOURLY_LIMIT}
            )
            return False

        _doctor_scans[doctor_id].append(now)
        return True
