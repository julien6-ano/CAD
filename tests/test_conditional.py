"""Exact unit tests for conditional arc constraints; no optimization or I/O."""

from fractions import Fraction
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from cad.evaluation.conditional_constraints import ConditionalConstraint
from cad.evaluation.frontier_lp_adapter import adapt_frontier_flow, check_primal
from cad.evaluation.frontier_overlap_certificate import Action, Block, Outcome, compile_frontier_flow
from cad.evaluation.junction_certificate import check_dual


def one_block():
    actions = (Action('find', 'root', 'seed'), Action('empty', 'root', 'seed'))
    found = Outcome(False, frozenset({('x', 'src')}))
    empty = Outcome(False, frozenset())
    block = Block(actions, ((found, empty), (empty, empty)),
                  ('find', 'empty'), ('empty', 'find'))
    return ((block,), {'root': 0, 'x': 1}, frozenset({('root', 'seed')}), 2, ((),))


class ConditionalArcTests(unittest.TestCase):
    def test_exact_conditional_rows_and_primal_dual_certificate(self):
        args = one_block()
        base = compile_frontier_flow(*args)
        state = next(iter(base['states'][0]))
        c = ConditionalConstraint(0, frozenset({state}), frozenset({0}),
                                  Fraction(1, 3), Fraction(2, 3))
        flow = compile_frontier_flow(*args, conditional_constraints=(c,))
        k0, k1 = (0, state, 0), (0, state, 1)
        lower, upper = flow['constraints'][-2:]
        self.assertEqual(lower['coefficients'], {k0: Fraction(2, 3), k1: Fraction(-1, 3)})
        self.assertEqual(upper['coefficients'], {k0: Fraction(-1, 3), k1: Fraction(2, 3)})
        self.assertEqual((lower['sense'], lower['rhs']), ('>=', 0))
        self.assertEqual((upper['sense'], upper['rhs']), ('>=', 0))

        # min x0/2 with x0+x1=1 and 1/3 <= x0 <= 2/3.
        # The supplied exact witnesses both give 1/6. No solver is invoked.
        program, mapping = adapt_frontier_flow(flow)
        primal = {mapping[k0]: Fraction(1, 3), mapping[k1]: Fraction(2, 3)}
        dual = {'row_0': Fraction(1, 6), 'row_1': Fraction(1, 2)}
        self.assertEqual(check_primal(program, primal), Fraction(1, 6))
        self.assertEqual(check_dual(program, dual), Fraction(1, 6))
        primal[mapping[k0]], primal[mapping[k1]] = Fraction(1, 4), Fraction(3, 4)
        self.assertIsNone(check_primal(program, primal))
        self.assertIsNone(check_dual(program, {'row_0': Fraction(1, 6), 'row_1': -1}))

    def test_zero_mass_context_is_vacuous(self):
        # The context is a valid retained state but receives zero probability.
        found = Outcome(False, frozenset({('x', 'src')}))
        empty = Outcome(False, frozenset())
        first = Block((Action('a', 'root', 'seed'),), ((found,), (empty,)), ('a',), ('a',))
        second = Block((Action('b', 'x', 'src'),), ((found,), (empty,)), ('b',), ('b',))
        args = ((first, second), {'root': 0, 'x': 1}, frozenset({('root', 'seed')}), 2, ((), ()))
        base = compile_frontier_flow(*args)
        context = next(s for s in base['states'][1] if ('x', 'src') in s[2])
        c = ConditionalConstraint(1, frozenset({context}), frozenset({0}), 1, 1)
        flow = compile_frontier_flow(*args, conditional_constraints=(c,))
        root = next(iter(flow['states'][0]))
        absent = next(s for s in flow['states'][1] if ('x', 'src') not in s[2])
        program, mapping = adapt_frontier_flow(flow)
        primal = {mapping[(0, root, 1)]: Fraction(1), mapping[(1, absent, 1)]: Fraction(1)}
        self.assertEqual(check_primal(program, primal), 0)
        for row in flow['constraints'][-2:]:
            self.assertTrue(all(k[1] == context for k in row['coefficients']))

        # A nonzero context uses conditional, not unconditional, mass. The
        # event has global mass 1/5 but context mass 1/2: its conditional
        # probability 2/5 satisfies [1/3, 2/3].
        interval = ConditionalConstraint(1, frozenset({context}), frozenset({0}),
                                         Fraction(1, 3), Fraction(2, 3))
        weighted = compile_frontier_flow(*args, conditional_constraints=(interval,))
        weighted_program, columns = adapt_frontier_flow(weighted)
        mass = {columns[(0, root, 0)]: Fraction(1, 2),
                columns[(0, root, 1)]: Fraction(1, 2),
                columns[(1, context, 0)]: Fraction(1, 5),
                columns[(1, context, 1)]: Fraction(3, 10),
                columns[(1, absent, 1)]: Fraction(1, 2)}
        self.assertEqual(check_primal(weighted_program, mass), 0)
        # Here the conditional probability is 4/5, above the upper limit.
        mass[columns[(1, context, 0)]] = Fraction(2, 5)
        mass[columns[(1, context, 1)]] = Fraction(1, 10)
        self.assertIsNone(check_primal(weighted_program, mass))

    def test_invalid_or_unrepresentable_events_are_rejected(self):
        args = one_block()
        state = next(iter(compile_frontier_flow(*args)['states'][0]))
        cases = (
            ConditionalConstraint(1, frozenset({state}), frozenset({0}), 0, 1),
            ConditionalConstraint(0, frozenset({('unretained-history',)}), frozenset({0}), 0, 1),
            ConditionalConstraint(0, {state}, frozenset({0}), 0, 1),
            ConditionalConstraint(0, frozenset({state}), frozenset({2}), 0, 1),
            ConditionalConstraint(0, frozenset({state}), frozenset({True}), 0, 1),
            ConditionalConstraint(0, frozenset({state}), frozenset({0}), 0.1, 1),
            ConditionalConstraint(0, frozenset({state}), frozenset({0}), Fraction(3, 4), Fraction(1, 2)),
        )
        for constraint in cases:
            with self.subTest(constraint=constraint), self.assertRaises(ValueError):
                compile_frontier_flow(*args, conditional_constraints=(constraint,))

    def test_event_cannot_distinguish_identical_response_worlds(self):
        args = one_block()
        original = args[0][0]
        duplicate = Block(original.actions, (original.worlds[0], original.worlds[0]),
                          original.candidate_order, original.reference_order)
        duplicate_args = ((duplicate,), *args[1:])
        state = next(iter(compile_frontier_flow(*duplicate_args)['states'][0]))
        c = ConditionalConstraint(0, frozenset({state}), frozenset({0}), 0, 1)
        with self.assertRaisesRegex(ValueError, 'identical local responses'):
            compile_frontier_flow(*duplicate_args, conditional_constraints=(c,))

    def test_existing_marginal_formulation_is_unchanged(self):
        args = one_block()
        implicit = compile_frontier_flow(*args)
        explicit = compile_frontier_flow(*args, conditional_constraints=iter(()))
        self.assertEqual(implicit, explicit)
        self.assertEqual(implicit['scope'],
                         'fixed scripts; common stable outcomes; local marginal constraints only')


if __name__ == '__main__':
    unittest.main()
