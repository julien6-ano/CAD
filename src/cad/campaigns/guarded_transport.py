"""Budget one HTTP request per call for compatible index-provider clients.

This adapter does not meter subprocesses or LLM calls. All users of an account
must use the same coordinator and ledger on reliable storage for its limit to
be global; outstanding requests cannot be recalled after a provider rejection.
"""

from __future__ import annotations

import uuid
import threading
from collections.abc import Callable

from cad.campaigns.ledger import BudgetLedger


class GuardedTransport:
    def __init__(self, ledger: BudgetLedger, account: str, transport: Callable, *,
                 additional_costs: dict[str, int] | None = None) -> None:
        self.ledger, self.account, self.transport = ledger, account, transport
        self.costs = {account: 1}
        for name, amount in (additional_costs or {}).items():
            if (not isinstance(name, str) or not name or name in self.costs
                    or isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0):
                raise ValueError("additional costs require distinct accounts and positive integer amounts")
            self.costs[name] = amount
        self.dispatches = 0
        self.dispatch_reservations = []
        self._lock = threading.Lock()

    def __call__(self, request):
        reservation = uuid.uuid4().hex
        reservations = [(account, f"{reservation}-{index}", amount)
                        for index, (account, amount) in enumerate(self.costs.items())]
        ids = [item[1] for item in reservations]
        self.ledger.reserve_many(reservations)
        self.ledger.mark_dispatch_many(ids)
        with self._lock:
            self.dispatches += 1
            self.dispatch_reservations.append({account: rid for account, rid, _ in reservations})
        try:
            response = self.transport(request)
        except BaseException:
            self.ledger.settle_many(ids, "uncertain")
            raise
        try:
            status = response[0]
            if isinstance(status, bool) or not isinstance(status, int) or not 100 <= status <= 599:
                raise ValueError("transport returned an invalid HTTP status")
        except (IndexError, KeyError, TypeError, ValueError):
            self.ledger.settle_many(ids, "uncertain", block_reason="invalid transport response")
            raise
        # Censys may use 503 for IP-level request-rate throttling. Block
        # conservatively on an ambiguous 503 for any guarded provider too.
        reason = f"HTTP {status}" if status in {401, 403, 429, 503} else None
        self.ledger.settle_many(ids, "spent", block_reason=reason)
        return response
