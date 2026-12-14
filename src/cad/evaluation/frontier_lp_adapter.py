"""Exact bridge from frontier flow LPs to the junction module's dual checker.

Research control only. A valid LP witness says nothing about coverage,
counterfactual stability, missing outcomes, or an EASM model's fidelity. The
caller must construct the LP from trusted, frozen inputs and check those duties.
"""
from __future__ import annotations

from fractions import Fraction
from typing import Mapping

from cad.evaluation.junction_certificate import Program, Row, check_dual


def _number(value):
    if type(value) is not int and not isinstance(value, Fraction):
        raise ValueError('only exact integer or Fraction coefficients are accepted')
    return Fraction(value)


def adapt_frontier_flow(flow: dict) -> tuple[Program, dict]:
    """Translate >=/<=/= sparse rows, preserving variables and all coefficients.

    Returns the generic program and a mapping from original edge keys to its
    string-tuple column keys. Adaptation never solves or authorizes a decision.
    """
    if not isinstance(flow, dict) or flow.get('variable_nonnegative') is not True:
        raise ValueError('expected a nonnegative frontier flow')
    edges = flow.get('edges')
    objective = flow.get('objective')
    constraints = flow.get('constraints')
    if not isinstance(edges, list) or not edges or not isinstance(objective, dict) or not isinstance(constraints, list):
        raise ValueError('invalid flow structure')
    mapping = {}
    for i, block in enumerate(edges):
        if not isinstance(block, list) or not block:
            raise ValueError('each block needs explicit edges')
        for edge in block:
            if not isinstance(edge, tuple) or len(edge) != 4:
                raise ValueError('invalid edge')
            state, world, _, _ = edge
            try:
                original = (i, state, world)
                if original in mapping:
                    raise ValueError('duplicate edge key')
                mapping[original] = ('edge', str(i), str(len(mapping)))
            except TypeError as exc:
                raise ValueError('unhashable edge key') from exc
    original_columns = set(mapping)
    if not set(objective) <= original_columns:
        raise ValueError('undeclared objective column')
    obj = {mapping[k]: _number(v) for k, v in objective.items()}
    rows = []
    for i, row in enumerate(constraints):
        if not isinstance(row, dict) or set(row) != {'name', 'coefficients', 'sense', 'rhs'}:
            raise ValueError('invalid row')
        coeff = row['coefficients']
        if not isinstance(coeff, dict) or not set(coeff) <= original_columns:
            raise ValueError('undeclared row column')
        sense = row['sense']
        if sense not in ('=', '<=', '>='):
            raise ValueError('unknown row sense')
        sign = -1 if sense == '<=' else 1
        rows.append(Row('row_' + str(i), {mapping[k]: sign * _number(v) for k, v in coeff.items()},
                        sign * _number(row['rhs']), sense == '='))
    return Program(tuple(mapping.values()), obj, tuple(rows)), mapping


def check_primal(program: Program, witness: Mapping[tuple[str, ...], int | Fraction]) -> Fraction | None:
    """Verify nonnegative primal feasibility exactly; return value or None.

    Zero is a valid value and must not be tested by truthiness. Omitted columns
    are zero. This verifies the finite LP only, not whether it covers reality.
    """
    if not isinstance(witness, Mapping):
        return None
    try:
        variables = set(program.variables)
        if len(variables) != len(program.variables) or not set(witness) <= variables:
            return None
        if not set(program.objective) <= variables:
            return None
        x = {k: _number(v) for k, v in witness.items()}
        if any(value < 0 for value in x.values()):
            return None
        for row in program.rows:
            if type(row.equality) is not bool or not set(row.coefficients) <= variables:
                return None
            lhs = sum((_number(c) * x.get(k, Fraction(0)) for k, c in row.coefficients.items()), Fraction(0))
            rhs = _number(row.rhs)
            if (row.equality and lhs != rhs) or (not row.equality and lhs < rhs):
                return None
        return sum((_number(c) * x.get(k, Fraction(0)) for k, c in program.objective.items()), Fraction(0))
    except (ValueError, TypeError):
        return None


def check_finite_improvement(flow: dict, dual: Mapping[str, int | Fraction],
                             primal: Mapping[tuple[str, ...], int | Fraction], *, solver_status: str) -> Fraction | None:
    """Return a verified positive lower bound, or None.

    The primal proves nonemptiness and the dual proves the strict lower bound;
    exact equality of primal and dual values is not required. ``flow`` must be
    freshly compiled from the intended frozen problem; this function does not
    accept a separately supplied program. Only an explicitly completed solve can
    produce a certificate; an interrupted or unknown solve always abstains.
    """
    if solver_status != 'completed':
        return None
    program, _ = adapt_frontier_flow(flow)
    if check_primal(program, primal) is None:
        return None
    bound = check_dual(program, dual)
    return bound if bound is not None and bound > 0 else None
