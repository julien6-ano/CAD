"""Transactional accounting primitives; collectors are not integrated yet.

Amounts are integer units selected per account (requests, credits, etc.).  The
database must be on storage with working SQLite locking; a single coordinator
should own it rather than sharing a SQLite file over unverified network FS.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path


class BudgetExceeded(RuntimeError):
    """The requested reservation would exceed the account limit."""


class BudgetBlocked(RuntimeError):
    """The provider account is blocked pending review."""


def inspect_ledger(path: str | Path) -> dict:
    """Inspect a received ledger without creating or mutating the archive."""
    database = Path(path).resolve(strict=True)
    if not database.is_file():
        raise ValueError("ledger must be a file")
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=30)) as db:
        db.execute("BEGIN")
        accounts = db.execute("SELECT name, unit, limit_amount FROM accounts ORDER BY name").fetchall()
        totals = db.execute("SELECT account, state, SUM(amount) FROM reservations GROUP BY account, state").fetchall()
        blocks = dict(db.execute("SELECT account, reason FROM account_blocks"))
        db.execute("COMMIT")
    sums = {(account, state): total for account, state, total in totals}
    result = []
    for name, unit, limit in accounts:
        held, spent, uncertain = (sums.get((name, state), 0) for state in ("held", "spent", "uncertain"))
        result.append({"account": name, "unit": unit, "limit": limit, "held": held, "spent": spent,
                       "uncertain": uncertain, "available": limit - held - spent - uncertain,
                       "block_reason": blocks.get(name)})
    return {"accounts": result, "scope": "ledger entries only; actual provider costs may be unknown"}


def inspect_ledger_events(path: str | Path) -> dict:
    """Read reservation transitions without changing a retained ledger."""
    database = Path(path).resolve(strict=True)
    if not database.is_file():
        raise ValueError("ledger must be a file")
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=30)) as db:
        db.execute("BEGIN")
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='reservation_events'").fetchone()
        if not exists:
            return {"history_available": False, "events": [],
                    "scope": "legacy ledger; prior transitions were not recorded"}
        rows = db.execute("SELECT sequence, reservation_id, account, amount, state, recorded_at, reason "
                          "FROM reservation_events ORDER BY sequence").fetchall()
        reservations = db.execute("SELECT id, account, amount, state FROM reservations ORDER BY id").fetchall()
        has_denials = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='reservation_denials'").fetchone()
        denial_rows = (db.execute("SELECT sequence, attempted, reason, recorded_at FROM reservation_denials "
                                  "ORDER BY sequence").fetchall() if has_denials else [])
        db.execute("COMMIT")
    events = [{"sequence": r[0], "reservation_id": r[1], "account": r[2], "amount": r[3],
               "state": r[4], "recorded_at_utc": r[5], "reason": r[6]} for r in rows]
    by_id: dict[str, list[tuple]] = {}
    for row in rows:
        by_id.setdefault(row[1], []).append(row)
    missing = []
    for reservation_id, account, amount, state in reservations:
        history = by_id.get(reservation_id, [])
        states = [event[4] for event in history]
        expected_states = ["held"] + (["dispatch_started"] if "dispatch_started" in states else [])
        if state != "held":
            expected_states.append(state)
        if (states != expected_states
                or any((event[2], event[3]) != (account, amount) for event in history)):
            missing.append(reservation_id)
    known_ids = {row[0] for row in reservations}
    extra = sorted(set(by_id) - known_ids)
    denials = [{"sequence": row[0], "attempted": json.loads(row[1]), "reason": row[2],
                "recorded_at_utc": row[3]} for row in denial_rows]
    return {"history_available": True, "consistent_with_current_reservations": not missing and not extra,
            "incomplete_reservations": missing, "orphan_event_reservations": extra, "events": events,
            "denials_available": bool(has_denials), "denials": denials,
            "scope": "transitions since event recording was enabled; earlier events may be missing; "
                     "held does not prove dispatch; dispatch_started does not prove network delivery; "
                     "spent may be a cost bound"}


class BudgetLedger:
    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        with closing(self._connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS accounts (
                    name TEXT PRIMARY KEY, unit TEXT NOT NULL,
                    limit_amount INTEGER NOT NULL CHECK (limit_amount >= 0)
                );
                CREATE TABLE IF NOT EXISTS reservations (
                    id TEXT PRIMARY KEY, account TEXT NOT NULL REFERENCES accounts(name),
                    amount INTEGER NOT NULL CHECK (amount > 0),
                    state TEXT NOT NULL CHECK (state IN ('held','spent','uncertain','released'))
                );
                CREATE TABLE IF NOT EXISTS account_blocks (
                    account TEXT PRIMARY KEY REFERENCES accounts(name), reason TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS reservation_events (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    reservation_id TEXT NOT NULL REFERENCES reservations(id),
                    account TEXT NOT NULL REFERENCES accounts(name), amount INTEGER NOT NULL,
                    state TEXT NOT NULL, recorded_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    reason TEXT
                );
                CREATE TABLE IF NOT EXISTS reservation_denials (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT, attempted TEXT NOT NULL,
                    reason TEXT NOT NULL, recorded_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
            """)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def create_account(self, name: str, unit: str, limit: int) -> None:
        if not name or not unit or isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
            raise ValueError("account requires name, unit and a nonnegative integer limit")
        with closing(self._connect()) as db:
            db.execute("INSERT INTO accounts VALUES (?, ?, ?)", (name, unit, limit))

    def reserve(self, account: str, reservation_id: str, amount: int) -> None:
        self.reserve_many([(account, reservation_id, amount)])

    def reserve_many(self, reservations: list[tuple[str, str, int]]) -> None:
        """Atomically reserve every known cost dimension before one dispatch.

        This only constrains clients using this ledger. An unknown price or an
        opaque subprocess must not be represented as a zero-cost reservation.
        """
        if not reservations:
            raise ValueError("at least one reservation is required")
        seen: set[str] = set()
        for account, reservation_id, amount in reservations:
            if (not isinstance(account, str) or not account or not isinstance(reservation_id, str)
                    or not reservation_id or isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0):
                raise ValueError("reservation requires an account, id and a positive integer amount")
            if reservation_id in seen:
                raise ValueError("duplicate reservation id")
            seen.add(reservation_id)
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("SAVEPOINT reservation_attempt")
            try:
                for account, reservation_id, amount in reservations:
                    row = db.execute("SELECT limit_amount FROM accounts WHERE name = ?", (account,)).fetchone()
                    if row is None:
                        raise ValueError("unknown account")
                    blocked = db.execute("SELECT reason FROM account_blocks WHERE account=?", (account,)).fetchone()
                    if blocked:
                        raise BudgetBlocked(f"account {account} is blocked: {blocked[0]}")
                    used = db.execute(
                        "SELECT COALESCE(SUM(amount),0) FROM reservations WHERE account=? AND state != 'released'",
                        (account,),
                    ).fetchone()[0]
                    if used + amount > row[0]:
                        raise BudgetExceeded(f"budget exceeded for account {account}")
                    db.execute("INSERT INTO reservations VALUES (?, ?, ?, 'held')", (reservation_id, account, amount))
                    db.execute("INSERT INTO reservation_events(reservation_id, account, amount, state) "
                               "VALUES (?, ?, ?, 'held')", (reservation_id, account, amount))
                db.execute("RELEASE reservation_attempt")
                db.execute("COMMIT")
            except (BudgetExceeded, BudgetBlocked) as exc:
                # Keep refusal evidence, but roll back all partial dimensions
                # before committing the denial record in the same transaction.
                db.execute("ROLLBACK TO reservation_attempt")
                db.execute("RELEASE reservation_attempt")
                db.execute("INSERT INTO reservation_denials(attempted, reason) VALUES (?, ?)",
                           (json.dumps(reservations, separators=(",", ":")), type(exc).__name__))
                db.execute("COMMIT")
                raise
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise

    def settle(self, reservation_id: str, state: str, *, block_reason: str | None = None) -> None:
        self.settle_many([reservation_id], state, block_reason=block_reason)

    def mark_dispatch_many(self, reservation_ids: list[str]) -> None:
        """Record imminent client invocation if the accounts remain unblocked.

        The check and markers share a transaction with account blocking. A
        marker recorded earlier still cannot be revoked and does not prove
        when, or whether, a client sends its request.
        """
        if (not reservation_ids or any(not isinstance(item, str) or not item for item in reservation_ids)
                or len(set(reservation_ids)) != len(reservation_ids)):
            raise ValueError("reservation ids must be distinct and nonempty")
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                for reservation_id in reservation_ids:
                    row = db.execute("SELECT account, amount FROM reservations WHERE id=? AND state='held'",
                                     (reservation_id,)).fetchone()
                    if row is None:
                        raise ValueError("reservation missing or already settled")
                    blocked = db.execute("SELECT reason FROM account_blocks WHERE account=?", (row[0],)).fetchone()
                    if blocked:
                        raise BudgetBlocked(f"account {row[0]} is blocked: {blocked[0]}")
                    if db.execute("SELECT 1 FROM reservation_events WHERE reservation_id=? AND state='dispatch_started'",
                                  (reservation_id,)).fetchone():
                        raise ValueError("dispatch already recorded")
                    db.execute("INSERT INTO reservation_events(reservation_id, account, amount, state) "
                               "VALUES (?, ?, ?, 'dispatch_started')", (reservation_id, row[0], row[1]))
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise

    def settle_many(self, reservation_ids: list[str], state: str, *, block_reason: str | None = None) -> None:
        """Settle all dimensions of a dispatch together, or none of them."""
        if state not in {"spent", "uncertain", "released"}:
            raise ValueError("invalid settlement state")
        if (not reservation_ids or any(not isinstance(item, str) or not item for item in reservation_ids)
                or len(set(reservation_ids)) != len(reservation_ids)):
            raise ValueError("reservation ids must be distinct and nonempty")
        if block_reason is not None and not block_reason:
            raise ValueError("block reason must not be empty")
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                for reservation_id in reservation_ids:
                    row = db.execute("SELECT account, amount FROM reservations WHERE id=? AND state='held'", (reservation_id,)).fetchone()
                    if row is None:
                        raise ValueError("reservation missing or already settled")
                    db.execute("UPDATE reservations SET state=? WHERE id=?", (state, reservation_id))
                    db.execute("INSERT INTO reservation_events(reservation_id, account, amount, state, reason) "
                               "VALUES (?, ?, ?, ?, ?)", (reservation_id, row[0], row[1], state, block_reason))
                    if block_reason is not None:
                        db.execute("INSERT OR IGNORE INTO account_blocks VALUES (?, ?)", (row[0], block_reason))
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise

    def balance(self, account: str) -> dict[str, int | str | bool | None]:
        with closing(self._connect()) as db:
            # Read account, reservations and block from one SQLite snapshot;
            # separate autocommit reads can straddle another worker's write.
            db.execute("BEGIN")
            row = db.execute("SELECT unit, limit_amount FROM accounts WHERE name=?", (account,)).fetchone()
            if row is None:
                raise ValueError("unknown account")
            sums = dict(db.execute("SELECT state, SUM(amount) FROM reservations WHERE account=? GROUP BY state", (account,)))
            block = db.execute("SELECT reason FROM account_blocks WHERE account=?", (account,)).fetchone()
            db.execute("COMMIT")
        consumed = sum(sums.get(state, 0) for state in ("held", "spent", "uncertain"))
        return {"unit": row[0], "limit": row[1], "held": sums.get("held", 0),
                "spent": sums.get("spent", 0), "uncertain": sums.get("uncertain", 0),
                "available": row[1] - consumed, "blocked": block is not None,
                "block_reason": block[0] if block else None}
