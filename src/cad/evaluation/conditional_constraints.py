"""Conditional constraints measurable on a compiled frontier layer.

An event is represented extensionally, not by an arbitrary history predicate.
Consequently, a context that distinguishes histories merged into the same
frontier state cannot be expressed here and must be rejected by the caller.
The caller is responsible for matching these abstract events to its model.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class ConditionalConstraint:
    """An interval for P(world in response_worlds | state in context_states).

    State tuples are exactly the retained entry states of ``block_id``;
    world indices refer to that block's explicitly enumerated local worlds.
    Identical local response tuples cannot be assigned different membership:
    the response event must be measurable from the represented responses.
    This does not assign a conditional probability when the context has zero
    mass: both inequalities are then vacuous.
    """

    block_id: int
    context_states: frozenset[tuple]
    response_worlds: frozenset[int]
    lower_bound: int | Fraction
    upper_bound: int | Fraction


def compile_conditional_rows(constraints, state_sets, edges, blocks):
    """Compile exact inequalities; reject events outside retained domains."""
    rows = []
    for index, constraint in enumerate(constraints):
        if not isinstance(constraint, ConditionalConstraint):
            raise ValueError('expected ConditionalConstraint')
        i = constraint.block_id
        if type(i) is not int or not 0 <= i < len(blocks):
            raise ValueError('invalid conditional block')
        states, worlds = constraint.context_states, constraint.response_worlds
        if not isinstance(states, frozenset) or not states <= state_sets[i]:
            raise ValueError('context must be a set of retained entry states')
        if (not isinstance(worlds, frozenset)
                or any(type(w) is not int or not 0 <= w < len(blocks[i].worlds) for w in worlds)):
            raise ValueError('response event must be a set of local world indices')
        membership_by_world = {}
        for wi, world in enumerate(blocks[i].worlds):
            represented_responses = tuple(world)
            selected = wi in worlds
            previous = membership_by_world.setdefault(represented_responses, selected)
            if previous != selected:
                raise ValueError('response event distinguishes identical local responses')
        lower, upper = constraint.lower_bound, constraint.upper_bound
        if (type(lower) is not int and not isinstance(lower, Fraction)) or (
                type(upper) is not int and not isinstance(upper, Fraction)):
            raise ValueError('conditional bounds must be exact rational numbers')
        lower, upper = Fraction(lower), Fraction(upper)
        if not 0 <= lower <= upper <= 1:
            raise ValueError('conditional bounds must satisfy 0 <= lower <= upper <= 1')
        low_coeff, high_coeff = {}, {}
        for state, wi, _, _ in edges[i]:
            if state not in states:
                continue
            hit = Fraction(int(wi in worlds))
            key = (i, state, wi)
            if hit - lower:
                low_coeff[key] = hit - lower
            if upper - hit:
                high_coeff[key] = upper - hit
        for label, coeff in (('lower', low_coeff), ('upper', high_coeff)):
            rows.append({'name': ('conditional', i, index, label),
                         'coefficients': coeff, 'sense': '>=', 'rhs': Fraction(0)})
    return rows
