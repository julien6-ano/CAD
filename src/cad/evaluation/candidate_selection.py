"""Selection from supplied, exactly checked finite-model certificates.

This module does not generate candidates, run an optimizer, or execute actions.
The caller supplies the complete feasible candidate set and a flow compiled
from the intended comparison for each candidate.  A finite-model certificate
does not establish model coverage or the validity of omitted-outcome bounds.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Mapping, Sequence

from cad.evaluation.frontier_lp_adapter import adapt_frontier_flow, check_primal
from cad.evaluation.junction_certificate import check_dual
from cad.evaluation.frontier_numeric import search_frontier_bound


@dataclass(frozen=True)
class Candidate:
    action: str
    flow: dict
    # Primal uses the original (block, state, world) edge keys.
    primal: Mapping
    dual: Mapping[str, int | Fraction]
    solver_status: str
    nominal: int | Fraction = 0
    omitted_mass: int | Fraction = 0
    omitted_loss_mode: str = 'global'
    # Caller must justify this upper bound for omitted outcomes.
    omitted_baseline_reward_upper: int | Fraction | None = None


@dataclass(frozen=True)
class CandidateProblem:
    """One caller-constructed feasible action and its finite comparison flow."""
    action: str
    flow: dict
    primal: Mapping
    nominal: int | Fraction = 0
    omitted_mass: int | Fraction = 0
    omitted_loss_mode: str = 'global'
    omitted_baseline_reward_upper: int | Fraction | None = None


@dataclass(frozen=True)
class CandidateCheck:
    action: str
    lower: Fraction | None
    upper: Fraction | None
    reason: str
    listed_lower: Fraction | None = None


@dataclass(frozen=True)
class Selection:
    action: str
    lower: Fraction
    checks: tuple[CandidateCheck, ...]
    # Upper bound on best robust LP advantage minus selected lower bound.
    # None means at least one candidate lacked a checked primal upper bound.
    optimality_gap: Fraction | None
    fallback_reason: str | None


def _exact(value: int | Fraction) -> Fraction:
    if type(value) is not int and not isinstance(value, Fraction):
        raise ValueError('expected an exact integer or Fraction')
    return Fraction(value)


def corrected_bound(listed_lower: int | Fraction, omitted_mass: int | Fraction,
                    *, baseline_reward_upper: int | Fraction) -> Fraction:
    """Lower bound for an epsilon-contamination model, including epsilon=0.

    Caller must justify that outcomes have nonnegative candidate reward and
    that ``baseline_reward_upper`` bounds baseline reward for *all* omitted
    outcomes. A local bound can be tighter than a global one only when these
    same obligations hold. This function cannot verify those modelling claims.
    """
    lower, delta, cap = map(_exact, (listed_lower, omitted_mass, baseline_reward_upper))
    if not 0 <= delta <= 1 or cap < 0:
        raise ValueError('mass must be in [0,1] and the reward bound nonnegative')
    return min(lower, (1 - delta) * lower - delta * cap)


def _check(candidate: Candidate) -> CandidateCheck:
    if candidate.solver_status != 'completed':
        return CandidateCheck(candidate.action, None, None, 'solver_not_completed')
    try:
        program, mapping = adapt_frontier_flow(candidate.flow)
        if not isinstance(candidate.primal, Mapping) or not set(candidate.primal) <= set(mapping):
            return CandidateCheck(candidate.action, None, None, 'invalid_primal')
        primal = {mapping[key]: value for key, value in candidate.primal.items()}
        upper = check_primal(program, primal)
        if upper is None:
            return CandidateCheck(candidate.action, None, None, 'invalid_primal')
        lower = check_dual(program, candidate.dual)
        if lower is None or lower > upper:
            return CandidateCheck(candidate.action, None, upper, 'invalid_dual')
        delta = _exact(candidate.omitted_mass)
        if delta > 0 and candidate.omitted_baseline_reward_upper is None:
            return CandidateCheck(candidate.action, None, upper, 'omitted_loss_bound_missing', lower)
        cap = candidate.omitted_baseline_reward_upper
        adjusted = corrected_bound(lower, delta, baseline_reward_upper=0 if cap is None else cap)
        return CandidateCheck(candidate.action, adjusted, upper, 'checked', lower)
    except (ValueError, TypeError, KeyError):
        return CandidateCheck(candidate.action, None, None, 'invalid_flow_or_witness')


def select_candidate(candidates: Sequence[Candidate], *, baseline_action: str,
                     candidate_selection: str = 'nominal_ranked') -> Selection:
    """Choose a checked positive LP lower bound, otherwise use the baseline.

    For ``first_certified`` use caller order; ``nominal_ranked`` uses descending
    supplied exact nominal scores; ``best_certified_bound`` uses the highest
    verified lower bound. Ties use caller order. All candidates are checked to
    compute the optional gap. The gap applies only to the supplied finite LPs,
    not to an omitted-outcome correction or an incomplete candidate set. The
    correction is valid only under the assumptions in ``corrected_bound``.
    """
    if candidate_selection not in {'first_certified', 'best_certified_bound', 'nominal_ranked'}:
        raise ValueError('unknown candidate selection mode')
    if not isinstance(baseline_action, str) or not baseline_action:
        raise ValueError('baseline action must be a nonempty string')
    items = tuple(candidates)
    if any(not isinstance(c, Candidate) or not isinstance(c.action, str) or not c.action for c in items):
        raise ValueError('invalid candidate')
    if len({c.action for c in items}) != len(items) or any(c.action == baseline_action for c in items):
        raise ValueError('candidate actions must be unique and distinct from baseline')
    for candidate in items:
        _exact(candidate.nominal)
        if candidate.omitted_loss_mode not in {'global', 'local'}:
            raise ValueError('omitted loss mode must be global or local')
    checks = tuple(_check(candidate) for candidate in items)
    eligible = [i for i, check in enumerate(checks) if check.lower is not None and check.lower > 0]
    if candidate_selection == 'nominal_ranked':
        eligible.sort(key=lambda i: -_exact(items[i].nominal))
    elif candidate_selection == 'best_certified_bound':
        eligible.sort(key=lambda i: -checks[i].lower)
    selected = eligible[0] if eligible else None
    lower = checks[selected].lower if selected is not None else Fraction(0)
    upper_values = [check.upper for check in checks]
    has_correction = any(_exact(candidate.omitted_mass) != 0 for candidate in items)
    gap = (max([Fraction(0), *upper_values]) - lower
           if not has_correction and all(x is not None for x in upper_values) else None)
    return Selection(items[selected].action if selected is not None else baseline_action,
                     lower, checks, gap, None if selected is not None else 'no_positive_checked_bound')


def find_candidate_certificates(problems: Sequence[CandidateProblem], *, baseline_action: str,
                                time_limit_seconds: float, candidate_selection: str = 'nominal_ranked',
                                backend=None) -> tuple[Candidate, ...]:
    """Call the existing bounded search per supplied flow, preserving witnesses.

    This function invokes an optimizer when explicitly called; importing it or
    preparing an experiment does not. The caller supplies an exhaustive feasible
    candidate list, a valid primal witness per candidate, and trusted flows.
    The time limit is per candidate, not an overall decision deadline. Source
    acquisition, policy execution and trace storage remain caller duties.
    """
    problems = tuple(problems)
    if candidate_selection not in {'first_certified', 'best_certified_bound', 'nominal_ranked'}:
        raise ValueError('unknown candidate selection mode')
    if not isinstance(baseline_action, str) or not baseline_action:
        raise ValueError('baseline action must be a nonempty string')
    if any(not isinstance(p, CandidateProblem) or not isinstance(p.action, str) or not p.action
           for p in problems):
        raise ValueError('expected named CandidateProblem')
    if len({p.action for p in problems}) != len(problems) or any(p.action == baseline_action for p in problems):
        raise ValueError('candidate actions must be unique and distinct from baseline')
    for problem in problems:
        _exact(problem.nominal)
        delta = _exact(problem.omitted_mass)
        if not 0 <= delta <= 1 or problem.omitted_loss_mode not in {'global', 'local'}:
            raise ValueError('invalid omitted response model')
        if problem.omitted_baseline_reward_upper is not None and _exact(problem.omitted_baseline_reward_upper) < 0:
            raise ValueError('omitted baseline reward upper bound must be nonnegative')
    prepared = []
    for problem in problems:
        result = search_frontier_bound(problem.flow, problem.primal,
                                       time_limit_seconds=time_limit_seconds, backend=backend)
        prepared.append(Candidate(problem.action, problem.flow, problem.primal,
                                  result.multipliers or {},
                                  'completed' if result.status == 'verified' else result.status,
                                  problem.nominal, problem.omitted_mass, problem.omitted_loss_mode,
                                  problem.omitted_baseline_reward_upper))
    return tuple(prepared)


def search_and_select(problems: Sequence[CandidateProblem], *, baseline_action: str,
                      time_limit_seconds: float, candidate_selection: str = 'nominal_ranked',
                      backend=None) -> Selection:
    """Search supplied flows, independently recheck each witness, and select."""
    prepared = find_candidate_certificates(problems, baseline_action=baseline_action,
                                            time_limit_seconds=time_limit_seconds,
                                            candidate_selection=candidate_selection, backend=backend)
    return select_candidate(prepared, baseline_action=baseline_action,
                            candidate_selection=candidate_selection)
