"""Search for exact rational lower certificates using a numerical LP backend.

The numerical result is only a proposal. Every reported bound is checked with
exact arithmetic by :func:`junction_certificate.check_dual`. Neither this
module nor that check establishes model coverage or source authenticity. The
caller must keep real inference on an allocated remote node.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass
from fractions import Fraction
from typing import Callable, Mapping

from cad.evaluation.junction_certificate import (
    Assignment, Model, Program, check_dual, check_joint_witness,
    compile_event_lower_program, compile_program, rational,
)


@dataclass(frozen=True)
class NumericBound:
    """A verified lower bound and its rational dual, or an unknown status."""

    status: str
    bound: Fraction | None = None
    multipliers: Mapping[str, Fraction] | None = None
    reason: str = ''


def _finite(value: object) -> float:
    try:
        result = float(rational(value))
    except (OverflowError, ValueError) as exc:
        raise ValueError('coefficient cannot be represented numerically') from exc
    if not math.isfinite(result):
        raise ValueError('coefficient cannot be represented numerically')
    return result


def _form(program: Program, max_cells: int):
    if type(max_cells) is not int or max_cells < 1:
        raise ValueError('positive matrix-size limit required')
    columns = {key: idx for idx, key in enumerate(program.variables)}
    if len(columns) != len(program.variables) or not columns:
        raise ValueError('invalid columns')
    if len(program.rows) * len(columns) > max_cells:
        raise ValueError('numerical matrix exceeds declared limit')
    if len({row.name for row in program.rows}) != len(program.rows):
        raise ValueError('duplicate rows')
    if not set(program.objective) <= set(columns):
        raise ValueError('unknown objective column')
    c = [_finite(program.objective.get(key, 0)) for key in program.variables]
    equalities, inequalities, eq_rhs, ineq_rhs, eq_names, ineq_names = [], [], [], [], [], []
    for row in program.rows:
        if type(row.equality) is not bool or not set(row.coefficients) <= set(columns):
            raise ValueError('invalid row')
        values = [0.0] * len(columns)
        for key, value in row.coefficients.items():
            values[columns[key]] = _finite(value)
        if row.equality:
            equalities.append(values)
            eq_rhs.append(_finite(row.rhs))
            eq_names.append(row.name)
        else:
            # HiGHS uses A_ub x <= b_ub, while our exact form uses >=.
            inequalities.append([-v for v in values])
            ineq_rhs.append(-_finite(row.rhs))
            ineq_names.append(row.name)
    return c, equalities, inequalities, eq_rhs, ineq_rhs, eq_names, ineq_names


def search_dual(program: Program, *, time_limit_seconds: float, backend: Callable | None = None,
                max_cells: int = 2_000_000, max_denominator: int = 1_000_000) -> NumericBound:
    """Propose a dual with HiGHS, then verify it exactly; never trust floats.

    Interrupted, infeasible, invalid and numerically uncertain results are all
    ``unknown``. A rationalized proposal may fail even when a certificate exists.
    Dense conversion is intentionally bounded; computation time and memory still
    require external supervision in a real deployment. The monotonic deadline
    is checked after each stage, but cannot interrupt a stuck backend or exact
    check. ``backend`` is injectable for inert tests. Only an optimal solver
    status received and exactly checked before the deadline is considered.
    """
    if (isinstance(time_limit_seconds, bool) or not isinstance(time_limit_seconds, (int, float))
            or not math.isfinite(time_limit_seconds) or not 0 < time_limit_seconds <= 3600
            or type(max_denominator) is not int or max_denominator < 1):
        raise ValueError('bounded time and rational denominator are required')
    deadline = time.monotonic() + time_limit_seconds
    try:
        c, aeq, aub, beq, bub, eq_names, ineq_names = _form(program, max_cells)
        if time.monotonic() >= deadline:
            return NumericBound('unknown', reason='deadline during program conversion')
        if backend is None:
            from scipy.optimize import linprog  # type: ignore[import-not-found]
            backend = linprog
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return NumericBound('unknown', reason='deadline before solver')
        try:
            result = backend(c, A_ub=aub or None, b_ub=bub or None,
                             A_eq=aeq or None, b_eq=beq or None, bounds=(0, None),
                             method='highs', options={'time_limit': float(remaining)})
        except Exception as exc:
            return NumericBound('unknown', reason=f'solver failed: {type(exc).__name__}')
        if time.monotonic() >= deadline:
            return NumericBound('unknown', reason='solver returned after deadline')
        status = getattr(result, 'status', None)
        if getattr(result, 'success', False) is not True or type(status) is not int or status != 0:
            return NumericBound('unknown', reason='solver did not report an optimum')
        eq = list(result.eqlin.marginals) if eq_names else []
        ub = list(result.ineqlin.marginals) if ineq_names else []
        if len(eq) != len(eq_names) or len(ub) != len(ineq_names):
            return NumericBound('unknown', reason='solver returned invalid dual dimensions')
        raw = dict(zip(eq_names, eq)) | dict(zip(ineq_names, (-x for x in ub)))
        best_bound = None
        best_proposal = None
        for denominator in sorted({1, min(1000, max_denominator), max_denominator}):
            proposal = {}
            for name, value in raw.items():
                f = float(value)
                if not math.isfinite(f):
                    return NumericBound('unknown', reason='solver returned a nonfinite dual')
                proposal[name] = Fraction(str(f)).limit_denominator(denominator)
            bound = check_dual(program, proposal)
            if time.monotonic() >= deadline:
                return NumericBound('unknown', reason='deadline during exact verification')
            if bound is not None and (best_bound is None or bound > best_bound):
                best_bound, best_proposal = bound, proposal
        if best_bound is not None:
            return NumericBound('verified', best_bound, best_proposal)
        return NumericBound('unknown', reason='no reconstructed dual passed exact verification')
    except Exception as exc:
        return NumericBound('unknown', reason=f'cannot establish numerical certificate: {type(exc).__name__}')


@dataclass(frozen=True)
class CertificateSearch:
    status: str
    event: NumericBound
    advantage: NumericBound
    reason: str


def search_certificate(model: Model, witness: Mapping[Assignment, Fraction], *,
                       time_limit_seconds: float, backend: Callable | None = None) -> CertificateSearch:
    """Check non-emptiness and search for two exact dual lower certificates.

    ``positive`` is a statement about the declared finite model only. Invalid
    models, unsupported events, interruption and weak bounds never become a
    positive certificate. The time limit is shared between both programs; it
    is a checked deadline, not process containment. No action is chosen and no
    live policy is modified.
    """
    unknown = NumericBound('unknown', reason='not attempted')
    try:
        if (isinstance(time_limit_seconds, bool) or not isinstance(time_limit_seconds, (int, float))
                or not math.isfinite(time_limit_seconds) or not 0 < time_limit_seconds <= 3600):
            raise ValueError('bounded time is required')
        deadline = time.monotonic() + time_limit_seconds
        if not check_joint_witness(model, witness):
            return CertificateSearch('unknown', unknown, unknown, 'invalid non-emptiness witness')
        event_program = compile_event_lower_program(model)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return CertificateSearch('unknown', unknown, unknown, 'deadline before event certificate')
        event = search_dual(event_program, time_limit_seconds=remaining, backend=backend)
        if event.status != 'verified' or event.bound is None or event.bound < rational(model.delta):
            return CertificateSearch('unknown', event, unknown, 'uniform event probability not certified')
        advantage_program = compile_program(model)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return CertificateSearch('unknown', event, unknown, 'deadline before advantage certificate')
        advantage = search_dual(advantage_program, time_limit_seconds=remaining, backend=backend)
        if time.monotonic() >= deadline:
            return CertificateSearch('unknown', event, unknown, 'deadline during advantage certificate')
        if advantage.status != 'verified' or advantage.bound is None:
            return CertificateSearch('unknown', event, advantage, 'advantage lower bound not certified')
        return CertificateSearch('positive' if advantage.bound > 0 else 'not_positive', event, advantage,
                                 'exact dual lower bound for the declared finite model')
    except Exception as exc:
        return CertificateSearch('unknown', unknown, unknown, f'invalid model: {type(exc).__name__}')
