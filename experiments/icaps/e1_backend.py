"""Restricted E1 comparison, intended only for a supervised compute worker.

No work occurs at import. ``evaluate_case`` requires an explicitly enabled
configuration and an allocated node. It compares certified intervals for the
same two fixed orders; it does not implement full adaptive CAD or MOT. The
caller must enforce an external process timeout and memory limits.
"""
from __future__ import annotations

from fractions import Fraction
from itertools import product
import os
from pathlib import Path
import time

from cad.evaluation.frontier_lp_adapter import adapt_frontier_flow, check_primal
from cad.evaluation.frontier_numeric import search_frontier_bound
from cad.evaluation.frontier_overlap_certificate import compile_frontier_flow
from cad.evaluation.junction_numeric import search_dual
from cad.evaluation.world_lp import compile_world_program


def _independent_frontier_primal(flow, marginals):
    """Arc masses induced by independent, exactly represented marginals."""
    initial = flow['states'][0]
    if len(initial) != 1 or len(marginals) != len(flow['edges']):
        raise ValueError('invalid initial state or marginal layers')
    states = {next(iter(initial)): Fraction(1)}
    primal = {}
    for i, edges in enumerate(flow['edges']):
        dist = marginals[i]
        if not dist or any(not isinstance(p, Fraction) or p < 0 for p in dist) or sum(dist) != 1:
            raise ValueError('nominal probabilities must be nonnegative exact fractions summing to one')
        successor = {}
        encountered = set()
        for state, wi, nxt, _ in edges:
            if type(wi) is not int or wi < 0 or wi >= len(dist):
                raise ValueError('invalid world index')
            key = (i, state, wi)
            if key in encountered:
                raise ValueError('duplicate edge')
            encountered.add(key)
            value = states.get(state, Fraction(0)) * dist[wi]
            if value:
                primal[key] = value
                successor[nxt] = successor.get(nxt, Fraction(0)) + value
        if sum(successor.values()) != 1:
            raise ValueError('flow is missing probability-carrying transitions')
        states = successor
    return primal


def _independent_world_primal(marginals):
    primal = {}
    for indices in product(*(range(len(dist)) for dist in marginals)):
        probability = Fraction(1)
        for i, wi in enumerate(indices):
            probability *= marginals[i][wi]
        if probability:
            primal[('world', *(str(wi) for wi in indices))] = probability
    return primal


def evaluate_case(config_path, instance, *, max_worlds=100_000):
    """Return checked intervals, not a claim that both solvers found optima.

    A positive execution lock, a separately declared allocation and an outer
    timeout/memory supervisor are required. The supplied instance must contain
    fixed-order blocks and exact nominal marginals. The two formulations share
    the transition implementation; agreement does not independently validate it.
    MOT is intentionally unavailable.
    """
    # Read the approved on-disk configuration, never a caller-supplied dict.
    from experiments.icaps.runner import load_config
    config = load_config(Path(config_path))
    execution = config['execution']
    if execution.get('enabled') is not True:
        raise PermissionError('experiment execution is disabled')
    if os.environ.get('CAD_ICAPS_ALLOCATED') != '1':
        raise PermissionError('an explicitly allocated compute node is required')
    if os.environ.get('CAD_ICAPS_SUPERVISED') != '1':
        raise PermissionError('an external timeout and memory supervisor is required')
    timeout = execution.get('timeout_seconds')
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 0 < timeout <= 3600:
        raise ValueError('invalid solver deadline')

    started = time.monotonic()
    args = (instance.blocks, instance.weights, instance.initial, instance.budget, instance.constraints)
    flow = compile_frontier_flow(*args)
    frontier_program, mapping = adapt_frontier_flow(flow)
    world_program = compile_world_program(*args, max_worlds=max_worlds)
    primal = _independent_frontier_primal(flow, instance.nominal_marginals)
    frontier_upper = check_primal(frontier_program, {mapping[k]: v for k, v in primal.items()})
    world_primal = _independent_world_primal(instance.nominal_marginals)
    world_upper = check_primal(world_program, world_primal)
    if frontier_upper is None or world_upper is None:
        raise ValueError('independent nominal witness is infeasible')
    if frontier_upper != world_upper:
        raise ValueError('the same joint witness has incompatible objective values')

    frontier = search_frontier_bound(flow, primal, time_limit_seconds=timeout)
    world = search_dual(world_program, time_limit_seconds=timeout)
    flo = frontier.bound if frontier.status == 'verified' else None
    wlo = world.bound if world.status == 'verified' else None
    if flo is not None and flo > frontier_upper or wlo is not None and wlo > world_upper:
        raise ValueError('checked lower bound exceeds feasible primal value')
    if flo is not None and flo > world_upper or wlo is not None and wlo > frontier_upper:
        raise ValueError('incompatible bounds across the two formulations')
    if flo is not None and wlo is not None and flo == frontier_upper == wlo == world_upper:
        comparison = 'equal_optima_certified'
    else:
        comparison = 'indeterminate'
    return {
        'comparison': comparison,
        'frontier': {'status': frontier.status, 'lower': str(flo) if flo is not None else None,
                     'upper': str(frontier_upper), 'reason': frontier.reason},
        'world': {'status': world.status, 'lower': str(wlo) if wlo is not None else None,
                  'upper': str(world_upper), 'reason': world.reason},
        'mot': {'status': 'unavailable'},
        'elapsed_seconds': time.monotonic() - started,
        'scope': 'fixed orders, shared transition semantics and independent nominal witness',
    }
