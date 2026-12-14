"""Bound search for an explicitly compiled frontier flow; no decisions.

For inert software controls, inject a fake backend. Real optimization must run
on an allocated remote node, not on the local workstation. A verified dual is
conditional on the finite declared LP and does not establish model coverage.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import math
import time
from typing import Callable, Mapping

from cad.evaluation.frontier_lp_adapter import adapt_frontier_flow, check_primal
from cad.evaluation.junction_certificate import check_dual
from cad.evaluation.junction_numeric import search_dual


@dataclass(frozen=True)
class FrontierSearch:
    # ``verified`` means the numerical bound has an exact proof for this LP.
    # Only a strictly positive ``bound`` would establish an improvement.
    status: str
    bound: Fraction | None = None
    multipliers: Mapping[str, Fraction] | None = None
    reason: str = ''


def search_frontier_bound(flow: dict, primal: Mapping, *, time_limit_seconds: float,
                          backend: Callable | None = None, max_cells: int = 2_000_000,
                          max_denominator: int = 1_000_000) -> FrontierSearch:
    """Find a checked lower bound for this LP; never choose an EASM action.

    ``primal`` maps original flow edge keys to exact integer/Fraction masses;
    omitted edges are zero. A valid witness is required even for a negative
    bound, so an empty uncertainty set is never presented as a certificate.
    The caller must supply a trusted flow compiled from the intended frozen
    inputs and justify model coverage separately. A ``verified`` status does
    not itself imply improvement: the exact bound must also be strictly positive.

    A single monotonic deadline covers adaptation, exact primal checking,
    numerical search and final exact dual rechecking. It is checked between
    stages: it does not preempt a stuck backend or an exact computation. A
    solver that reports interruption, returns too late or lacks an exactly
    verified dual gives ``unknown``. KeyboardInterrupt is not swallowed.
    """
    if (isinstance(time_limit_seconds, bool) or not isinstance(time_limit_seconds, (int, float))
            or not math.isfinite(time_limit_seconds) or not 0 < time_limit_seconds <= 3600):
        raise ValueError('bounded time is required')
    deadline = time.monotonic() + time_limit_seconds
    try:
        program, mapping = adapt_frontier_flow(flow)
        if time.monotonic() >= deadline:
            return FrontierSearch('unknown', reason='deadline during flow adaptation')
        if not isinstance(primal, Mapping) or not set(primal) <= set(mapping):
            return FrontierSearch('unknown', reason='invalid primal witness columns')
        witness = {mapping[k]: v for k, v in primal.items()}
        if check_primal(program, witness) is None:
            return FrontierSearch('unknown', reason='invalid primal witness')
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return FrontierSearch('unknown', reason='deadline during primal verification')
        proposal = search_dual(program, time_limit_seconds=remaining, backend=backend,
                               max_cells=max_cells, max_denominator=max_denominator)
        if time.monotonic() >= deadline:
            return FrontierSearch('unknown', reason='deadline during dual search')
        if proposal.status != 'verified' or proposal.bound is None or proposal.multipliers is None:
            return FrontierSearch('unknown', reason='dual certificate unavailable: ' + proposal.reason)
        checked = check_dual(program, proposal.multipliers)
        if time.monotonic() >= deadline:
            return FrontierSearch('unknown', reason='deadline during final dual verification')
        if checked is None or checked != proposal.bound:
            return FrontierSearch('unknown', reason='dual certificate failed exact recheck')
        return FrontierSearch('verified', checked, dict(proposal.multipliers),
                              'exact lower bound for declared finite LP; no coverage assertion')
    except Exception as exc:
        return FrontierSearch('unknown', reason=f'cannot establish bound: {type(exc).__name__}')
