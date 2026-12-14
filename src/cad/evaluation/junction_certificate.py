"""Rational LP construction and certificate checking for finite junction models.

This is a research control, not an EASM policy or a solver.  The caller must
supply complete finite domains, support, reward, a valid model of both policies,
and uncertainty constraints.  A valid LP certificate does not establish that a
real-world distribution belongs to that model.  Randomized policies require
explicit joint constraints excluding correlations with unseen future outcomes.

All rows use A x >= b, E x = f and all variables are nonnegative.  The LP is the
Charnes--Cooper conditional program described in the accompanying research note.
No numerical optimization, acquisition, or inference is performed here.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from itertools import product
from typing import Mapping

Q = Fraction
Assignment = tuple[str, ...]
Key = tuple[str, ...]


def rational(value: object) -> Fraction:
    if isinstance(value, float) or isinstance(value, bool):
        raise ValueError('only exact rational inputs are allowed')
    try:
        return Fraction(value)  # type: ignore[arg-type]
    except (TypeError, ValueError, ZeroDivisionError) as exc:
        raise ValueError('invalid exact rational') from exc


@dataclass(frozen=True)
class Atom:
    """Probability of one assignment to a named scope."""
    scope: tuple[str, ...]
    values: Assignment
    coefficient: Fraction = Q(1)


@dataclass(frozen=True)
class Constraint:
    terms: tuple[Atom, ...]
    relation: str  # >=, <=, =
    rhs: Fraction


@dataclass(frozen=True)
class Support:
    scope: tuple[str, ...]
    allowed: frozenset[Assignment]


@dataclass(frozen=True)
class Reward:
    scope: tuple[str, ...]
    values: Mapping[Assignment, Fraction]  # complete table, candidate minus baseline


@dataclass(frozen=True)
class Model:
    domains: Mapping[str, tuple[str, ...]]
    bags: tuple[tuple[str, ...], ...]
    edges: tuple[tuple[int, int], ...]
    event: str  # binary variable: '1' iff the complete history is observed
    delta: Fraction
    support: tuple[Support, ...] = ()
    uncertainty: tuple[Constraint, ...] = ()
    rewards: tuple[Reward, ...] = ()


@dataclass(frozen=True)
class Row:
    name: str
    coefficients: Mapping[Key, Fraction]
    rhs: Fraction
    equality: bool = False


@dataclass(frozen=True)
class Program:
    variables: tuple[Key, ...]
    objective: Mapping[Key, Fraction]
    rows: tuple[Row, ...]


def assignments(scope: tuple[str, ...], domains: Mapping[str, tuple[str, ...]]):
    return product(*(domains[v] for v in scope))


def _scope(scope: tuple[str, ...], model: Model) -> None:
    if len(set(scope)) != len(scope) or any(v not in model.domains for v in scope):
        raise ValueError('invalid factor scope')


def _bag(scope: tuple[str, ...], model: Model) -> int:
    _scope(scope, model)
    return next((i for i, bag in enumerate(model.bags) if set(scope) <= set(bag)), -1)


def _in_bag(scope: tuple[str, ...], model: Model) -> int:
    idx = _bag(scope, model)
    if idx < 0:
        raise ValueError('scope is not covered by any bag')
    return idx


def _project(bag: tuple[str, ...], values: Assignment, scope: tuple[str, ...]) -> Assignment:
    return tuple(values[bag.index(var)] for var in scope)


def validate(model: Model, max_local_states: int = 100_000) -> None:
    if not model.domains or not model.bags or max_local_states < 1:
        raise ValueError('empty model, bags, or invalid size limit')
    for var, domain in model.domains.items():
        if not isinstance(var, str) or not var or not domain or len(set(domain)) != len(domain) or any(not isinstance(v, str) for v in domain):
            raise ValueError('variables need unique nonempty explicit string domains')
    if model.event not in model.domains or set(model.domains[model.event]) != {'0', '1'}:
        raise ValueError('event must have binary domain 0, 1')
    delta = rational(model.delta)
    if not 0 < delta <= 1:
        raise ValueError('delta must lie in (0,1]')
    state_count = 0
    for bag in model.bags:
        _scope(bag, model)
        if model.event not in bag:
            raise ValueError('each bag must contain the event variable')
        size = 1
        for var in bag:
            size *= len(model.domains[var])
        state_count += size
        if state_count > max_local_states:
            raise ValueError('junction model exceeds local state limit')
    if set().union(*map(set, model.bags)) != set(model.domains):
        raise ValueError('bags must cover all variables')
    n = len(model.bags)
    edges = set()
    adj: list[set[int]] = [set() for _ in range(n)]
    for a, b in model.edges:
        if not (0 <= a < n and 0 <= b < n) or a == b or tuple(sorted((a, b))) in edges:
            raise ValueError('invalid or duplicate junction edge')
        edges.add(tuple(sorted((a, b))))
        adj[a].add(b)
        adj[b].add(a)
    if len(edges) != n - 1:
        raise ValueError('bags must form a tree')
    seen, stack = set(), [0]
    while stack:
        node = stack.pop()
        if node not in seen:
            seen.add(node)
            stack.extend(adj[node] - seen)
    if len(seen) != n:
        raise ValueError('bags must form a connected tree')
    for var in model.domains:
        nodes = {i for i, bag in enumerate(model.bags) if var in bag}
        seen = set()
        stack = [next(iter(nodes))]
        while stack:
            node = stack.pop()
            if node not in seen:
                seen.add(node)
                stack.extend((adj[node] & nodes) - seen)
        if seen != nodes:
            raise ValueError('running intersection property violated')
    for factor in model.support:
        _in_bag(factor.scope, model)
        valid = set(assignments(factor.scope, model.domains))
        if not factor.allowed <= valid:
            raise ValueError('support has an invalid assignment')
    for factor in model.rewards:
        _in_bag(factor.scope, model)
        if set(factor.values) != set(assignments(factor.scope, model.domains)):
            raise ValueError('reward table must cover the entire scope')
        for value in factor.values.values():
            rational(value)
    for constraint in model.uncertainty:
        if constraint.relation not in {'>=', '<=', '='}:
            raise ValueError('invalid relation')
        rational(constraint.rhs)
        for term in constraint.terms:
            _in_bag(term.scope, model)
            if term.values not in set(assignments(term.scope, model.domains)):
                raise ValueError('invalid marginal atom')
            rational(term.coefficient)


def compile_program(model: Model, max_local_states: int = 100_000) -> Program:
    """Construct an exact LP, without solving it or asserting nonemptiness."""
    validate(model, max_local_states)
    variables: list[Key] = [('z',)]
    obj: dict[Key, Fraction] = {}
    rows: list[Row] = []
    local: list[list[Assignment]] = []
    for idx, bag in enumerate(model.bags):
        states = list(assignments(bag, model.domains))
        local.append(states)
        variables.extend(('bag', str(idx), *state) for state in states)
        rows.append(Row(f'normalization_{idx}', {**{('bag', str(idx), *s): Q(1) for s in states}, ('z',): Q(-1)}, Q(0), True))
        rows.append(Row(f'event_{idx}', {('bag', str(idx), *s): Q(1) for s in states if s[bag.index(model.event)] == '1'}, Q(1), True))
    rows.append(Row('z_lower', {('z',): Q(1)}, Q(1)))
    rows.append(Row('z_upper', {('z',): Q(-1)}, -Q(1)/rational(model.delta)))
    for edge_id, (a, b) in enumerate(model.edges):
        sep = tuple(v for v in model.bags[a] if v in model.bags[b])
        for index, value in enumerate(assignments(sep, model.domains)):
            coeff = {('bag', str(a), *s): Q(1) for s in local[a] if _project(model.bags[a], s, sep) == value}
            coeff.update({('bag', str(b), *s): Q(-1) for s in local[b] if _project(model.bags[b], s, sep) == value})
            rows.append(Row(f'separator_{edge_id}_{index}', coeff, Q(0), True))
    for fidx, factor in enumerate(model.support):
        b = _in_bag(factor.scope, model)
        for idx, state in enumerate(local[b]):
            if _project(model.bags[b], state, factor.scope) not in factor.allowed:
                rows.append(Row(f'support_{fidx}_{idx}', {('bag', str(b), *state): Q(1)}, Q(0), True))
    for cidx, constraint in enumerate(model.uncertainty):
        coeff: dict[Key, Fraction] = {('z',): -rational(constraint.rhs)}
        for atom in constraint.terms:
            b = _in_bag(atom.scope, model)
            for state in local[b]:
                if _project(model.bags[b], state, atom.scope) == atom.values:
                    key = ('bag', str(b), *state)
                    coeff[key] = coeff.get(key, Q(0)) + rational(atom.coefficient)
        if constraint.relation == '<=':
            coeff = {k: -v for k, v in coeff.items()}
        rows.append(Row(f'uncertainty_{cidx}', coeff, Q(0), constraint.relation == '='))
    for factor in model.rewards:
        b = _in_bag(factor.scope, model)
        for state in local[b]:
            if state[model.bags[b].index(model.event)] == '1':
                key = ('bag', str(b), *state)
                obj[key] = obj.get(key, Q(0)) + rational(factor.values[_project(model.bags[b], state, factor.scope)])
    return Program(tuple(variables), obj, tuple(rows))


def check_joint_witness(model: Model, distribution: Mapping[Assignment, Fraction], *, max_global_states: int = 100_000) -> bool:
    """Validate an explicit joint distribution against U0 and Q(event) >= delta.

    Assignments follow domains insertion order. This proves non-emptiness and
    positivity for this witness only; the caller must separately establish the
    stated uniform delta bound for the whole initial uncertainty set.
    """
    validate(model)
    order = tuple(model.domains)
    count = 1
    for domain in model.domains.values():
        count *= len(domain)
        if count > max_global_states:
            raise ValueError('global witness exceeds state limit')
    valid = set(assignments(order, model.domains))
    try:
        probs = {s: rational(p) for s, p in distribution.items()}
        if not set(probs) <= valid or any(p < 0 for p in probs.values()) or sum(probs.values(), Q(0)) != 1:
            return False
        for state, prob in probs.items():
            if prob and any(_project(order, state, f.scope) not in f.allowed for f in model.support):
                return False
        for constraint in model.uncertainty:
            lhs = sum((rational(atom.coefficient) * sum((p for s, p in probs.items() if _project(order, s, atom.scope) == atom.values), Q(0)) for atom in constraint.terms), Q(0))
            rhs = rational(constraint.rhs)
            if (constraint.relation == '>=' and lhs < rhs) or (constraint.relation == '<=' and lhs > rhs) or (constraint.relation == '=' and lhs != rhs):
                return False
        return sum((p for s, p in probs.items() if s[order.index(model.event)] == '1'), Q(0)) >= rational(model.delta)
    except ValueError:
        return False


def check_dual(program: Program, multipliers: Mapping[str, Fraction]) -> Fraction | None:
    """Check exact dual feasibility and return a lower bound, or None.

    For >= rows the multiplier must be nonnegative; equality multipliers are
    free. Every omitted multiplier is zero. Unknown names, undeclared columns,
    duplicate variables and inexact input coefficients are rejected.
    """
    try:
        # Program is public and can be constructed by callers, not only by
        # compile_program. Reject undeclared columns and inexact coefficients:
        # silently ignoring a column can turn an infeasible dual into a bound.
        variables = set(program.variables)
        if len(variables) != len(program.variables):
            return None
        by_name = {row.name: row for row in program.rows}
        if len(by_name) != len(program.rows) or not set(multipliers) <= set(by_name):
            return None
        if not set(program.objective) <= variables:
            return None
        objective = {key: rational(value) for key, value in program.objective.items()}
        coefficients = {}
        rhs = {}
        for row in program.rows:
            if not isinstance(row.equality, bool) or not set(row.coefficients) <= variables:
                return None
            coefficients[row.name] = {key: rational(value) for key, value in row.coefficients.items()}
            rhs[row.name] = rational(row.rhs)
        dual = {name: rational(value) for name, value in multipliers.items()}
    except (ValueError, TypeError):
        return None
    if any(value < 0 and not by_name[name].equality for name, value in dual.items()):
        return None
    # Accumulate only recorded nonzero multipliers and sparse row entries.
    # Every declared column is still checked, including columns absent from
    # both the objective and all selected rows.
    left = {}
    for name, multiplier in dual.items():
        if multiplier:
            for variable, coefficient in coefficients[name].items():
                left[variable] = left.get(variable, Q(0)) + multiplier * coefficient
    for variable in program.variables:
        if left.get(variable, Q(0)) > objective.get(variable, Q(0)):
            return None
    return sum((dual.get(row.name, Q(0))*rhs[row.name] for row in program.rows), Q(0))


def compile_event_lower_program(model: Model) -> Program:
    """Build the unconditional LP for inf_Q Q(event), with the same U0.

    A dual lower bound >= delta proves the uniform event-positivity assumption,
    in contrast to an individual witness, which only proves non-emptiness.
    """
    conditional = compile_program(model)
    rows = tuple(row for row in conditional.rows if not row.name.startswith('event_')
                 and row.name not in {'z_lower', 'z_upper'})
    rows += (Row('z_fixed', {('z',): Q(1)}, Q(1), True),)
    bag = model.bags[0]
    objective = {('bag', '0', *state): Q(1) for state in assignments(bag, model.domains)
                 if state[bag.index(model.event)] == '1'}
    return Program(conditional.variables, objective, rows)


def certified_positive(model: Model, program: Program, multipliers: Mapping[str, Fraction],
                       event_multipliers: Mapping[str, Fraction], witness: Mapping[Assignment, Fraction]) -> bool:
    """A positive finite-model certificate requires both exact checks.

    Recompile the supplied model: a dual certificate for a different program
    must never be accepted. This checks internal mathematical consistency only;
    policy semantics and unknown outcomes remain caller duties. An independent
    rational dual certificate establishes the uniform delta assumption.
    """
    if compile_program(model) != program or not check_joint_witness(model, witness):
        return False
    event_bound = check_dual(compile_event_lower_program(model), event_multipliers)
    if event_bound is None or event_bound < rational(model.delta):
        return False
    bound = check_dual(program, multipliers)
    return bound is not None and bound > 0
