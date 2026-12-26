"""PIN pairing and token store (sha256 only on disk)."""
from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

from .util import read_json, write_json

log = logging.getLogger("hub.pairing")


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class PairingManager:
    def __init__(
        self,
        path: Path,
        *,
        clock: Callable[[], float] = time.monotonic,
        on_pin: Callable[[str], None] | None = None,
        pin_ttl: float = 600,
        max_fails: int = 5,
        lockout: float = 60,
    ) -> None:
        self.path = Path(path)
        self.clock = clock
        self.on_pin = on_pin
        self.pin_ttl = pin_ttl
        self.max_fails = max_fails
        self.lockout = lockout
        self._fails = 0
        self._locked_until = 0.0
        self._pin = ""
        self._pin_expires = 0.0
        data = read_json(self.path, {"devices": []}) or {"devices": []}
        self._devices: list[dict] = list(data.get("devices", []))
        self.new_pin()

    def new_pin(self) -> str:
        self._pin = f"{secrets.randbelow(1_000_000):06d}"
        self._pin_expires = self.clock() + self.pin_ttl
        if self.on_pin:
            self.on_pin(self._pin)
        return self._pin

    @property
    def pin(self) -> str:
        if self.clock() >= self._pin_expires:
            self.new_pin()
        return self._pin

    @property
    def retry_after(self) -> int:
        return max(0, int(self._locked_until - self.clock() + 0.999))

    def pair(self, pin: str, device: str = "") -> str | None:
        """Return a new token, or None (wrong PIN, expired, or locked out)."""
        now = self.clock()
        if now < self._locked_until:
            return None
        current = self.pin  # regenerates when expired
        if isinstance(pin, str) and hmac.compare_digest(pin.encode(), current.encode()):
            token = secrets.token_hex(32)
            self._devices.append(
                {"hash": _hash(token), "device": str(device)[:80], "created": datetime.now().isoformat(timespec="seconds")}
            )
            write_json(self.path, {"devices": self._devices})
            self._fails = 0
            self.new_pin()
            log.info("paired device: %s", device)
            return token
        self._fails += 1
        if self._fails >= self.max_fails:
            self._fails = 0
            self._locked_until = now + self.lockout
            log.warning("too many wrong PINs, locked for %ss", self.lockout)
        return None

    def verify(self, token: str) -> bool:
        if not token:
            return False
        h = _hash(token)
        return any(hmac.compare_digest(h, d.get("hash", "")) for d in self._devices)
