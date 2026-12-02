"""A small in-memory rate limit, per client address and per kind of attempt.

One process serves Cairn, so memory is the right place for this. It forgets on restart,
which is fine: it is there to slow guessing, not to keep records. A key whose attempts have all
aged out of the window is dropped, so memory doesn't grow with every address that ever tried.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class RateLimit:
    def __init__(self, attempts: int, seconds: float) -> None:
        self.attempts = attempts
        self.seconds = seconds
        self._seen: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._swept = time.monotonic()

    def allow(self, key: str) -> bool:
        """Record an attempt for `key`; False, recording nothing, once it has had too many in
        the window, so a refused try never lengthens the wait."""
        now = time.monotonic()
        with self._lock:
            if now - self._swept > self.seconds:
                self._sweep(now)
            seen = self._seen[key]
            while seen and now - seen[0] > self.seconds:
                seen.popleft()
            if len(seen) >= self.attempts:
                return False
            seen.append(now)
            return True

    def forgive(self, key: str) -> None:
        """Take back the newest attempt for `key`: a slot reserved with `allow()` before
        checking a secret, returned when the secret was right. Reserving first holds a burst of
        concurrent wrong secrets to the same limit as wrong secrets sent one at a time."""
        with self._lock:
            seen = self._seen.get(key)
            if seen:
                seen.pop()

    def _sweep(self, now: float) -> None:
        """Forget every key whose newest attempt has left the window: at most once a window,
        so each attempt stays cheap and the table holds only keys seen within about two."""
        stale = [
            key for key, seen in self._seen.items() if not seen or now - seen[-1] > self.seconds
        ]
        for key in stale:
            del self._seen[key]
        self._swept = now

    def __len__(self) -> int:
        """How many keys are remembered (for tests)."""
        return len(self._seen)

    def reset(self) -> None:
        with self._lock:
            self._seen.clear()


# Ten tries every five minutes from one address, for each form that takes a password or a
# door code.
SIGN_IN = RateLimit(attempts=10, seconds=300)
ACCOUNT = RateLimit(attempts=10, seconds=300)  # per person signed in as (else name typed), anywhere
DOORS = RateLimit(attempts=10, seconds=300)
# Wrong API keys, per address: TOKENS at the token exchange, MCP at /mcp, apart so a miss at one
# never spends the other's tries. Only misses count (a right key costs nothing, and a standing
# /mcp connection sends its key on every request). Each reserves a try before it checks the key
# and hands it back for a right one, so a burst of wrong keys sent at once meets the same limit
# as wrong keys sent one at a time. There's no per-key-id limit: a key's secret is 256 random
# bits, so such a limit would protect nothing and would let anyone who knows an id lock the
# real key out.
TOKENS = RateLimit(attempts=20, seconds=300)
MCP = RateLimit(attempts=20, seconds=300)
