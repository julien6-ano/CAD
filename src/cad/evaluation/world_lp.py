"""Explicit-world LP for the existing finite fixed-order discovery model.

This compiles, but never solves, a joint-world program. It enumerates world
sequences and evolves full fact histories, independently of frontier pruning.
It shares the existing action transition semantics and is therefore not an
independent implementation of all model semantics. It is not a general
adaptive-policy controller or a multimarginal-transport implementation.
"""
from __future__ import annotations

from fractions import Fraction
from itertools import product
from typing import Mapping

from cad.evaluation.conditional_constraints import compile_conditional_rows
from cad.evaluation.frontier_overlap_certificate import _rational, _transition, _validate
from cad.evaluation.junction_certificate import Program, Row


def compile_world_program(blocks, weights: Mapping[str, int | Fraction], initial,
                          budget: int, constraints, *, conditional_constraints=(),
                          timing='before', max_worlds=100_000) -> Program:
    """Compile an exact LP over tuples of local world indices; no optimizer runs.

    Like the frontier compiler, this handles two fixed orders with stable common
    outcomes, positive unit action costs, marginal constraints, and optional
    conditional events measurable at one retained frontier layer. Constraints
    refer to the current pre-decision history. Every joint-world variable is
    nonnegative; probability mass sums to one. The caller must establish model
    coverage, shared-world semantics, and event meanings separately.

    Runtime and output size can grow exponentially. ``max_worlds`` bounds the
    product before enumeration. Saturated rewards are not supported.
    """
    blocks, conditional_constraints = tuple(blocks), tuple(conditional_constraints)
    if type(max_worlds) is not int or max_worlds < 1:
        raise ValueError('max_worlds must be a positive integer')
    if timing not in ('before', 'after'):
        raise ValueError('timing must be before or after each acquisition')
    mentions, _ = _validate(blocks, weights, initial, budget)
    if len(constraints) != len(blocks):
        raise ValueError('one constraint set per block required')
    world_count = 1
    for block in blocks:
        world_count *= len(block.worlds)
        if world_count > max_worlds:
            raise ValueError('joint-world limit exceeded; no program')

    # These boundaries define the event interface. The objective itself is
    # computed from full histories, not from compressed frontier states.
    prior = {entity for entity, _ in initial}
    boundaries = []
    for i in range(len(blocks) + 1):
        future = set().union(*mentions[i:]) if i < len(blocks) else set()
        boundaries.append(prior & future)
        if i < len(blocks):
            prior |= mentions[i]

    worlds = tuple(product(*(range(len(block.worlds)) for block in blocks)))
    columns = {world: ('world', *map(str, world)) for world in worlds}
    objective = {}
    entries = {}
    state_sets = [set() for _ in range(len(blocks) + 1)]
    edges = [dict() for _ in blocks]
    for world in worlds:
        p_facts = q_facts = initial
        p_used = q_used = 0
        total = Fraction(0)
        entry_states = []
        for i, wi in enumerate(world):
            state = (p_used, q_used,
                     frozenset(f for f in p_facts if f[0] in boundaries[i]),
                     frozenset(f for f in q_facts if f[0] in boundaries[i]))
            entry_states.append(state)
            state_sets[i].add(state)
            block = blocks[i]
            p_facts, p_used, pv = _transition(block, block.worlds[wi], block.candidate_order,
                                              p_facts, p_used, budget, weights, timing)
            q_facts, q_used, qv = _transition(block, block.worlds[wi], block.reference_order,
                                              q_facts, q_used, budget, weights, timing)
            total += pv - qv
            edges[i][(state, wi)] = (state, wi, None, Fraction(0))
        terminal = (p_used, q_used, frozenset(), frozenset())
        state_sets[-1].add(terminal)
        entries[world] = tuple(entry_states)
        if total:
            objective[columns[world]] = total

    rows = [Row('world_normalization', {column: Fraction(1) for column in columns.values()},
                Fraction(1), True)]
    for i, block in enumerate(blocks):
        for j, (coefficients, sense, rhs) in enumerate(constraints[i]):
            if not isinstance(coefficients, dict) or sense not in ('=', '<=', '>='):
                raise ValueError('invalid marginal constraint')
            if any(type(k) is not int or not 0 <= k < len(block.worlds) for k in coefficients):
                raise ValueError('invalid local world index')
            coefficients = {k: _rational(value) for k, value in coefficients.items()}
            sign = -1 if sense == '<=' else 1
            values = {columns[w]: sign * coefficients.get(w[i], Fraction(0))
                      for w in worlds if coefficients.get(w[i], 0)}
            rows.append(Row(f'local_{i}_{j}', values, sign * _rational(rhs), sense == '='))

    # Reuse the same input and measurability validation as the frontier path.
    compile_conditional_rows(conditional_constraints, state_sets,
                             [list(layer.values()) for layer in edges], blocks)
    for j, constraint in enumerate(conditional_constraints):
        i = constraint.block_id
        lower, upper = Fraction(constraint.lower_bound), Fraction(constraint.upper_bound)
        for label, fn in (('lower', lambda hit: hit - lower),
                          ('upper', lambda hit: upper - hit)):
            coeff = {}
            for world in worlds:
                if entries[world][i] in constraint.context_states:
                    value = fn(Fraction(int(world[i] in constraint.response_worlds)))
                    if value:
                        coeff[columns[world]] = value
            rows.append(Row(f'conditional_{j}_{label}', coeff, Fraction(0)))
    return Program(tuple(columns.values()), objective, tuple(rows))
