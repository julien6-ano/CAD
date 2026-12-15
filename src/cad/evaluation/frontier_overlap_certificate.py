"""Research-only flow compiler for two fixed, bounded-overlap discovery scripts.

No network access, solver, calibration, or operational certificate. Exact
rational LP coefficients; model assumptions are in the accompanying note.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Mapping


def _stable_key(value):
    """Canonical ordering for nested state data, independent of hash seed."""
    if isinstance(value, tuple):
        return ('tuple', tuple(_stable_key(item) for item in value))
    if isinstance(value, frozenset):
        return ('set', tuple(sorted(_stable_key(item) for item in value)))
    if type(value) is int:
        return ('int', value)
    if isinstance(value, Fraction):
        return ('fraction', value.numerator, value.denominator)
    if isinstance(value, str):
        return ('str', value)
    raise ValueError('unsupported state component')


@dataclass(frozen=True)
class Action:
    name: str
    target: str
    required_origin: str


@dataclass(frozen=True)
class Outcome:
    # failed=True is distinct from a successful response containing no facts.
    failed: bool
    facts: frozenset[tuple[str, str]]


@dataclass(frozen=True)
class Block:
    actions: tuple[Action, ...]
    worlds: tuple[tuple[Outcome, ...], ...]
    candidate_order: tuple[str, ...]
    reference_order: tuple[str, ...]


def _rational(value):
    if type(value) is not int and not isinstance(value, Fraction):
        raise ValueError('rational coefficients required')
    return Fraction(value)


def _validate(blocks, weights, initial, budget):
    if not blocks or type(budget) is not int or budget < 1:
        raise ValueError('nonempty blocks and positive integer budget required')
    if not isinstance(initial, frozenset):
        raise ValueError('initial facts must be a frozenset')
    if any(not isinstance(k, str) or not k or _rational(v) < 0 for k, v in weights.items()):
        raise ValueError('invalid weights')
    seen = set()
    origins = set()
    mentions = []
    for entity, origin in initial:
        if entity not in weights or not isinstance(origin, str) or not origin:
            raise ValueError('invalid initial fact')
        origins.add(origin)
    for block in blocks:
        if not isinstance(block, Block) or not block.actions or not block.worlds:
            raise ValueError('blocks require explicit actions and worlds')
        names = [a.name for a in block.actions]
        if (len(set(names)) != len(names) or any(not isinstance(n, str) or not n for n in names)
                or set(names) & seen):
            raise ValueError('action identities must be globally unique')
        seen.update(names)
        for order in (block.candidate_order, block.reference_order):
            if len(order) != len(names) or set(order) != set(names):
                raise ValueError('each script must order each local action once')
        entities = set()
        for action in block.actions:
            if action.target not in weights or not isinstance(action.required_origin, str) or not action.required_origin:
                raise ValueError('invalid target or required origin')
            origins.add(action.required_origin)
            entities.add(action.target)
        for world in block.worlds:
            if len(world) != len(names):
                raise ValueError('each world requires one outcome per action')
            for outcome in world:
                if (not isinstance(outcome, Outcome) or type(outcome.failed) is not bool
                        or not isinstance(outcome.facts, frozenset) or (outcome.failed and outcome.facts)):
                    raise ValueError('invalid outcome')
                for entity, origin in outcome.facts:
                    if entity not in weights or not isinstance(origin, str) or not origin:
                        raise ValueError('invalid output fact')
                    origins.add(origin)
                    entities.add(entity)
        mentions.append(entities)
    return mentions, origins


def _transition(block, world, order, facts, used, budget, weights, timing='before'):
    by_name = {action.name: (action, outcome) for action, outcome in zip(block.actions, world)}
    facts = set(facts)
    score = Fraction(0)
    for name in order:
        action, outcome = by_name[name]
        if used == budget or (action.target, action.required_origin) not in facts:
            continue
        used += 1
        if outcome.failed:
            continue
        already = {entity for entity, _ in facts}
        new = {entity for entity, _ in outcome.facts} - already
        slots = budget - used + (1 if timing == 'after' else 0)
        score += sum((_rational(weights[entity]) for entity in new), Fraction(0)) * slots / budget
        facts.update(outcome.facts)
    return frozenset(facts), used, score


def _transition_saturated(block, world, order, facts, used, budget, weights, timing, value, cap):
    """Same transition with a cap on cumulative incremental reward."""
    by_name = {action.name: (action, outcome) for action, outcome in zip(block.actions, world)}
    facts = set(facts)
    score = Fraction(0)
    for name in order:
        action, outcome = by_name[name]
        if used == budget or (action.target, action.required_origin) not in facts:
            continue
        used += 1
        if outcome.failed:
            continue
        already = {entity for entity, _ in facts}
        new = {entity for entity, _ in outcome.facts} - already
        raw_gain = sum((_rational(weights[entity]) for entity in new), Fraction(0))
        updated = min(cap, value + raw_gain)
        slots = budget - used + (1 if timing == 'after' else 0)
        score += (updated - value) * slots / budget
        value = updated
        facts.update(outcome.facts)
    return frozenset(facts), used, score, value


def compile_frontier_flow(blocks, weights: Mapping[str, int | Fraction], initial, budget, constraints, *,
                          max_states=100000, max_edges=1000000, timing='before', saturation_cap=None,
                          conditional_constraints=()):
    """Return a sparse rational LP; exact if solved with verified rational bounds.

    Marginal constraints use local indices: ``(dict[index, coefficient], sense,
    rhs)``. They constrain the *unconditional* local worlds in the supplied
    model set, so a pre-decision history must already be correctly conditioned.
    The same local world is used for both counterfactual scripts. No other
    joint constraints or assumptions about correlation between blocks. Optional
    conditional intervals are defined only on a retained entry state and the
    local world index. They add linear arc constraints without division by the
    context probability. The caller must ensure these events have the intended
    meaning; histories merged into one state cannot be distinguished.
    ``timing='before'`` is the default and averages availability before each
    acquisition, as in the CAD article. ``'after'`` preserves the source's
    alternative convention and does not implement that article's AUC. Both
    conventions pad unused budget with the terminal state.
    ``saturation_cap`` caps the cumulative weight of newly delivered distinct
    identities separately for each script. It adds both cumulative values to
    the state and can increase the number of states exponentially in the input;
    the unsaturated complexity bound does not automatically apply. The state
    limit is per layer and the edge limit is cumulative; exceeding either
    raises an error and does not return a partial certificate.
    """
    blocks = tuple(blocks)
    # Freeze optional iterables once so metadata reflects the actual compiled LP.
    conditional_constraints = tuple(conditional_constraints)
    if type(max_states) is not int or max_states < 1:
        raise ValueError('max_states must be a positive integer')
    if type(max_edges) is not int or max_edges < 1:
        raise ValueError('max_edges must be a positive integer')
    if timing not in ('before', 'after'):
        raise ValueError('timing must be before or after each acquisition')
    if saturation_cap is not None:
        saturation_cap = _rational(saturation_cap)
        if saturation_cap < 0:
            raise ValueError('saturation cap must be nonnegative')
    mentions, origins = _validate(blocks, weights, initial, budget)
    if len(constraints) != len(blocks):
        raise ValueError('one constraint set per block required')
    # Entry frontier contains all observed or previously mentioned identities
    # which can still be targeted or delivered in this or a future block.
    prior = {entity for entity, _ in initial}
    boundaries = []
    for i in range(len(blocks) + 1):
        future = set().union(*mentions[i:]) if i < len(blocks) else set()
        boundaries.append(prior & future)
        if i < len(blocks):
            prior |= mentions[i]
    init = frozenset((entity, origin) for entity, origin in initial if entity in boundaries[0])
    # States carry used budget and currently relevant facts for each script.
    initial_state = ((0, 0, init, init) if saturation_cap is None else
                     (0, 0, init, init, Fraction(0), Fraction(0)))
    states = {initial_state}
    state_sets = [states]
    edges = []
    edge_count = 0
    for i, block in enumerate(blocks):
        block_edges = []
        next_states = set()
        for state in sorted(states, key=_stable_key):
            p_used, q_used, p_facts, q_facts = state[:4]
            for wi, world in enumerate(block.worlds):
                if edge_count >= max_edges:
                    raise ValueError('frontier edge limit exceeded; no certificate')
                if saturation_cap is None:
                    p_new, pu, p_score = _transition(block, world, block.candidate_order, p_facts, p_used, budget, weights, timing)
                    q_new, qu, q_score = _transition(block, world, block.reference_order, q_facts, q_used, budget, weights, timing)
                else:
                    p_new, pu, p_score, pv = _transition_saturated(block, world, block.candidate_order, p_facts,
                                                                   p_used, budget, weights, timing, state[4], saturation_cap)
                    q_new, qu, q_score, qv = _transition_saturated(block, world, block.reference_order, q_facts,
                                                                   q_used, budget, weights, timing, state[5], saturation_cap)
                p_new = frozenset(f for f in p_new if f[0] in boundaries[i + 1])
                q_new = frozenset(f for f in q_new if f[0] in boundaries[i + 1])
                nxt = ((pu, qu, p_new, q_new) if saturation_cap is None else (pu, qu, p_new, q_new, pv, qv))
                block_edges.append((state, wi, nxt, p_score - q_score))
                edge_count += 1
                next_states.add(nxt)
                if len(next_states) > max_states:
                    raise ValueError('frontier state limit exceeded; no certificate')
        edges.append(block_edges)
        state_sets.append(next_states)
        states = next_states
    objective = {}
    rows = []
    for i, block_edges in enumerate(edges):
        # Index adjacent arcs once. Re-scanning every arc for every state made
        # flow-row construction quadratic in the size of a wide layer.
        outgoing = {state: {} for state in state_sets[i]}
        incoming = {state: {} for state in state_sets[i]} if i else None
        for st, wi, _, _ in block_edges:
            outgoing[st][(i, st, wi)] = Fraction(1)
        if i:
            for st, wi, nxt, _ in edges[i - 1]:
                incoming[nxt][(i - 1, st, wi)] = Fraction(-1)
        for state in sorted(state_sets[i], key=_stable_key):
            row = outgoing[state]
            if i:
                row.update(incoming[state])
            rows.append({'name': ('flow', i, state), 'coefficients': row, 'sense': '=',
                         'rhs': Fraction(int(i == 0 and state == initial_state))})
        for st, wi, _, reward in block_edges:
            if reward:
                objective[(i, st, wi)] = reward
        for j, (coefficients, sense, rhs) in enumerate(constraints[i]):
            if not isinstance(coefficients, dict) or sense not in ('=', '<=', '>='):
                raise ValueError('invalid marginal constraint')
            if any(type(k) is not int or k < 0 or k >= len(blocks[i].worlds) for k in coefficients):
                raise ValueError('invalid local world index')
            expanded = {(i, st, wi): _rational(coefficients.get(wi, 0))
                        for st, wi, _, _ in block_edges if coefficients.get(wi, 0)}
            rows.append({'name': ('local', i, j), 'coefficients': expanded,
                         'sense': sense, 'rhs': _rational(rhs)})
    from cad.evaluation.conditional_constraints import compile_conditional_rows
    rows.extend(compile_conditional_rows(conditional_constraints, state_sets, edges, blocks))
    return {'variable_nonnegative': True, 'objective': objective, 'constraints': rows,
            'edges': edges, 'states': state_sets, 'frontiers': boundaries,
            'origins': origins, 'budget': budget, 'timing': timing, 'saturation_cap': saturation_cap,
            'scope': ('fixed scripts; common stable outcomes; local marginals and retained-state conditional constraints'
                      if conditional_constraints else
                      'fixed scripts; common stable outcomes; local marginal constraints only')}
