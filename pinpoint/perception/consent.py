"""Screen-awareness consent. Off unless CJ turns it on.

The consent file (``<PINPOINT_HOME>/screen_consent.json``) is written only by
the human-facing controls: ``scripts/pinpoint_screen.py`` and the indicator's
Pause/Stop buttons. The agent cannot write it: the path is on the Gate 0
protected list, so write_file and shell commands that name it are hard-blocked.

A missing, unreadable or malformed file means **disabled** (fail closed).

Levels:
  enabled=True               window titles + app names, sampled every interval_s
  enabled=True, pixels=True  additionally, a local vision model may describe
                             the screen; the image stays in memory and is discarded
  cloud                      always False in Round 3: sending screen content to
                             a cloud model needs a separate authorization that
                             does not exist yet (and the D8 egress guard blocks
                             images to cloud providers regardless)
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import List

from pinpoint import jsonstore, paths

FILE_NAME = "screen_consent.json"

# Window titles containing these are never observed (case-insensitive).
DEFAULT_SENSITIVE_KEYWORDS = [
    "password", "passwort", "sign in", "sign-in", "signin", "log in", "login", "log on",
    "2fa", "two-factor", "verification code", "one-time", "otp", "authenticator",
    "credential", "private key", "seed phrase", "recovery code", "bank", "paypal",
    "checkout", "payment", "credit card", "incognito", "inprivate", "private browsing",
]
# Apps never observed: password managers and OS security prompts...
DEFAULT_EXCLUDED_APPS = [
    "keepass", "keepassxc", "1password", "bitwarden", "lastpass", "dashlane",
    "credentialuibroker", "consent", "logonui", "lockapp", "winlogon", "authenticator",
    # ...and apps whose window titles show other people's names and messages.
    "discord", "whatsapp", "telegram", "signal", "teams", "ms-teams", "zoom", "slack",
    "messenger", "skype", "facetime", "messages",
]


@dataclass
class Consent:
    enabled: bool = False
    pixels: bool = False
    paused: bool = False
    cloud: bool = False
    interval_s: int = 30
    exclude_apps: List[str] = field(default_factory=lambda: list(DEFAULT_EXCLUDED_APPS))
    sensitive_keywords: List[str] = field(default_factory=lambda: list(DEFAULT_SENSITIVE_KEYWORDS))
    granted_at: str = ""
    revoked_at: str = ""
    changed_by: str = ""

    @property
    def active(self) -> bool:
        return self.enabled and not self.paused

    def allows_pixels(self) -> bool:
        return self.active and self.pixels


def path() -> str:
    return paths.state_path(FILE_NAME)


def load() -> Consent:
    try:
        with open(path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return Consent()
        known = {k: v for k, v in data.items() if k in Consent.__dataclass_fields__}
        c = Consent(**known)
        # Type-check the switches; anything odd means off.
        if not all(isinstance(getattr(c, k), bool) for k in ("enabled", "pixels", "paused", "cloud")):
            return Consent()
        c.cloud = False                      # no cloud authorization exists in Round 3
        c.interval_s = max(5, min(int(c.interval_s), 3600))
        return c
    except (OSError, ValueError, TypeError):
        return Consent()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _save(c: Consent, by: str) -> Consent:
    c.changed_by = by
    jsonstore.write_json(path(), asdict(c))
    try:
        from pinpoint.security import audit
        audit.record("screen_consent_changed", params={"enabled": c.enabled, "pixels": c.pixels,
                                                       "paused": c.paused, "by": by})
    except Exception:
        pass
    return c


# ── Human-facing controls (called by scripts/pinpoint_screen.py and the indicator) ──

def enable(*, pixels: bool = False, interval_s: int = 30, by: str = "human-cli") -> Consent:
    c = load()
    c.enabled, c.pixels, c.paused, c.cloud = True, bool(pixels), False, False
    c.interval_s = max(5, min(int(interval_s), 3600))
    c.granted_at, c.revoked_at = _now(), ""
    return _save(c, by)


def pause(by: str = "human") -> Consent:
    c = load()
    c.paused = True
    return _save(c, by)


def resume(by: str = "human") -> Consent:
    c = load()
    c.paused = False
    return _save(c, by)


def revoke(by: str = "human") -> Consent:
    c = load()
    c.enabled, c.pixels, c.paused = False, False, False
    c.revoked_at = _now()
    return _save(c, by)


def set_exclusions(apps: List[str], keywords: List[str], by: str = "human-cli") -> Consent:
    c = load()
    c.exclude_apps = sorted({a.strip().lower() for a in apps if a.strip()})
    c.sensitive_keywords = sorted({k.strip().lower() for k in keywords if k.strip()})
    return _save(c, by)


def exists() -> bool:
    return os.path.exists(path())
