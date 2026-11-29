"""Spend ledger with a hard stop shared by every lane and process.

Layout (outside any git worktree):

    <spend_dir>/<lane>.jsonl        one line per API call: usage, $ and estimate (no content)
    <spend_dir>/.lock               flock that serialises check-and-reserve across processes
    <spend_dir>/.pending/<id>.json  reservations of calls in flight (worst-case $)
    <trace_dir>/<lane>.jsonl        the same line plus a redacted prompt description (the submitted trace)

Before a call, `reserve()` takes the lock, sums every ledger file plus live
reservations, and refuses when the worst-case cost of the new call would push
the project over the global cap or the lane over its own budget. After the call,
`settle()` appends the real line and drops the reservation, under the same lock.
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import threading
import time
import uuid
from decimal import Decimal
from pathlib import Path

from .pricing import to_float

GLOBAL_CAP_USD = Decimal("8.00")  # project-wide hard stop; the hackathon limit is $10
STALE_PENDING_S = 30 * 60
_LANE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,40}$")


class BudgetExceeded(RuntimeError):
    """Raised before a call whose worst-case cost would break the global cap or the lane budget."""

    def __init__(self, message: str, *, scope: str, spent: Decimal, pending: Decimal, estimate: Decimal, cap: Decimal):
        super().__init__(message)
        self.scope, self.spent, self.pending, self.estimate, self.cap = scope, spent, pending, estimate, cap


def utc_now() -> str:
    t = time.time()
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + f".{int((t % 1) * 1000):03d}Z"


def _dec(x) -> Decimal:
    return Decimal(str(x)) if x is not None else Decimal(0)


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class Ledger:
    def __init__(self, spend_dir: str | Path, trace_dir: str | Path, lane: str,
                 lane_budget_usd: Decimal | float | str, global_cap_usd: Decimal | float | str = GLOBAL_CAP_USD):
        if not _LANE_RE.match(lane):
            raise ValueError(f"lane must match {_LANE_RE.pattern}: {lane!r}")
        self.lane = lane
        self.spend_dir = Path(spend_dir)
        self.trace_dir = Path(trace_dir)
        self.pending_dir = self.spend_dir / ".pending"
        for d in (self.spend_dir, self.trace_dir, self.pending_dir):
            d.mkdir(parents=True, exist_ok=True)
        self.lane_budget = _dec(lane_budget_usd)
        # The cap can only be lowered from code, never raised above the project stop.
        self.global_cap = min(_dec(global_cap_usd), GLOBAL_CAP_USD)
        self._tlock = threading.Lock()
        self._cache: dict[str, tuple[int, Decimal]] = {}  # file -> (bytes read, sum usd)

    # ---- locking -------------------------------------------------------
    def _locked(self):
        ledger = self

        class _Ctx:
            def __enter__(self_inner):
                ledger._tlock.acquire()
                self_inner.fh = open(ledger.spend_dir / ".lock", "a+")
                fcntl.flock(self_inner.fh, fcntl.LOCK_EX)
                return self_inner

            def __exit__(self_inner, *exc):
                try:
                    fcntl.flock(self_inner.fh, fcntl.LOCK_UN)
                    self_inner.fh.close()
                finally:
                    ledger._tlock.release()

        return _Ctx()

    # ---- sums ----------------------------------------------------------
    def _sum_file(self, path: Path) -> Decimal:
        key = str(path)
        off, total = self._cache.get(key, (0, Decimal(0)))
        size = path.stat().st_size
        if size < off:  # file rewritten: start over
            off, total = 0, Decimal(0)
        if size > off:
            with open(path, "rb") as fh:
                fh.seek(off)
                chunk = fh.read(size - off)
            end = chunk.rfind(b"\n") + 1  # only complete lines
            for line in chunk[:end].splitlines():
                if line.strip():
                    total += _dec(json.loads(line).get("usd"))
            off += end
        self._cache[key] = (off, total)
        return total

    def _spent(self) -> tuple[Decimal, Decimal]:
        all_total, lane_total = Decimal(0), Decimal(0)
        for p in sorted(self.spend_dir.glob("*.jsonl")):
            s = self._sum_file(p)
            all_total += s
            if p.stem == self.lane:
                lane_total += s
        return all_total, lane_total

    def _pending(self) -> tuple[Decimal, Decimal]:
        all_p, lane_p = Decimal(0), Decimal(0)
        now = time.time()
        for p in self.pending_dir.glob("*.json"):
            try:
                rec = json.loads(p.read_text())
            except (OSError, ValueError):
                continue
            if now - rec.get("t", 0) > STALE_PENDING_S or not _pid_alive(int(rec.get("pid", 0))):
                p.unlink(missing_ok=True)  # a crashed caller; its call never settled
                continue
            amt = _dec(rec.get("usd"))
            all_p += amt
            if rec.get("lane") == self.lane:
                lane_p += amt
        return all_p, lane_p

    def totals(self) -> dict:
        with self._locked():
            all_s, lane_s = self._spent()
            all_p, lane_p = self._pending()
        return {"spent_all": all_s, "spent_lane": lane_s, "pending_all": all_p, "pending_lane": lane_p,
                "global_cap": self.global_cap, "lane_budget": self.lane_budget}

    # ---- reserve / settle ---------------------------------------------
    def reserve(self, estimate_usd: Decimal) -> str:
        with self._locked():
            all_s, lane_s = self._spent()
            all_p, lane_p = self._pending()
            if all_s + all_p + estimate_usd > self.global_cap:
                raise BudgetExceeded(
                    f"global cap ${self.global_cap}: spent ${all_s} + in flight ${all_p} + this call ≤${estimate_usd}",
                    scope="global", spent=all_s, pending=all_p, estimate=estimate_usd, cap=self.global_cap)
            if lane_s + lane_p + estimate_usd > self.lane_budget:
                raise BudgetExceeded(
                    f"lane '{self.lane}' budget ${self.lane_budget}: spent ${lane_s} + in flight ${lane_p} "
                    f"+ this call ≤${estimate_usd}",
                    scope="lane", spent=lane_s, pending=lane_p, estimate=estimate_usd, cap=self.lane_budget)
            rid = uuid.uuid4().hex
            tmp = self.pending_dir / f".{rid}.tmp"
            tmp.write_text(json.dumps({"lane": self.lane, "usd": to_float(estimate_usd), "pid": os.getpid(),
                                       "t": time.time()}))
            os.replace(tmp, self.pending_dir / f"{rid}.json")
            return rid

    def settle(self, reservation_id: str | None, spend_record: dict, trace_record: dict | None = None) -> None:
        line = json.dumps(spend_record, ensure_ascii=False) + "\n"
        with self._locked():
            with open(self.spend_dir / f"{self.lane}.jsonl", "a", encoding="utf-8") as fh:
                fh.write(line)
                fh.flush()
                os.fsync(fh.fileno())
            if trace_record is not None:
                with open(self.trace_dir / f"{self.lane}.jsonl", "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(trace_record, ensure_ascii=False) + "\n")
            if reservation_id:
                (self.pending_dir / f"{reservation_id}.json").unlink(missing_ok=True)

    def release(self, reservation_id: str | None) -> None:
        if reservation_id:
            with self._locked():
                (self.pending_dir / f"{reservation_id}.json").unlink(missing_ok=True)
