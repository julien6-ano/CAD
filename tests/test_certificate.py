"""In-memory unit checks for the finite certificate components.

These examples exercise software behaviour only; they are not experimental data
and make no assertion about coverage of an acquisition model. No real solver,
network request, or acquisition is used.
"""
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from cad.evaluation.frontier_overlap_certificate import Action, Block, Outcome, compile_frontier_flow
from cad.evaluation.frontier_lp_adapter import adapt_frontier_flow, check_finite_improvement, check_primal
from cad.evaluation.frontier_numeric import search_frontier_bound
from cad.evaluation.junction_certificate import Program, Row, check_dual
from cad.evaluation.junction_numeric import NumericBound, search_dual


class AvailabilityTimingTests(unittest.TestCase):
    def test_final_acquisition_is_excluded_by_default(self):
        # Candidate discovers x on its sole acquisition; reference discovers none.
        actions = (Action('find', 'root', 'seed'), Action('empty', 'root', 'seed'))
        outcomes = (Outcome(False, frozenset({('x', 'src')})), Outcome(False, frozenset()))
        block = Block(actions, (outcomes,), ('find', 'empty'), ('empty', 'find'))
        args = ((block,), {'root': 0, 'x': 1}, frozenset({('root', 'seed')}), 1, ((),))
        default = compile_frontier_flow(*args)
        before = compile_frontier_flow(*args, timing='before')
        after = compile_frontier_flow(*args, timing='after')
        self.assertEqual(default['timing'], 'before')
        self.assertEqual(default['objective'], before['objective'])
        self.assertEqual(sum(default['objective'].values(), Fraction(0)), 0)
        self.assertEqual(sum(after['objective'].values(), Fraction(0)), 1)


class ExactWitnessTests(unittest.TestCase):
    def setUp(self):
        self.x = ('x',)
        # min 3/2 x subject to x >= 2/3: optimal value 1.
        self.program = Program((self.x,), {self.x: Fraction(3, 2)},
                               (Row('lower', {self.x: 1}, Fraction(2, 3)),))

    def test_exact_primal_and_dual(self):
        primal = check_primal(self.program, {self.x: Fraction(2, 3)})
        dual = check_dual(self.program, {'lower': Fraction(3, 2)})
        self.assertEqual(primal, Fraction(1))
        self.assertEqual(dual, Fraction(1))
        self.assertIsInstance(primal, Fraction)
        self.assertIsInstance(dual, Fraction)

    def test_infeasible_and_inexact_witnesses_are_rejected(self):
        for witness in ({self.x: Fraction(1, 2)}, {self.x: -1}, {self.x: 2 / 3}, {('other',): 1}):
            with self.subTest(witness=witness):
                self.assertIsNone(check_primal(self.program, witness))
        for dual in ({'lower': -1}, {'lower': 2}, {'lower': 1.5}, {'other': 1}):
            with self.subTest(dual=dual):
                self.assertIsNone(check_dual(self.program, dual))

    def test_zero_bound_is_valid_but_not_positive(self):
        self.assertEqual(check_dual(self.program, {}), Fraction(0))


class FailClosedTests(unittest.TestCase):
    def setUp(self):
        # A one-edge, unit-mass flow with objective 1. The equality's dual is 1.
        state = ('start',)
        edge = (state, 0, ('end',), Fraction(1))
        self.key = (0, state, 0)
        self.flow = {'variable_nonnegative': True, 'edges': [[edge]],
                     'objective': {self.key: Fraction(1)},
                     'constraints': [{'name': 'unit', 'coefficients': {self.key: 1},
                                      'sense': '=', 'rhs': 1}]}
        self.program, mapping = adapt_frontier_flow(self.flow)
        self.primal = {mapping[self.key]: Fraction(1)}

    def test_interrupted_or_invalid_certificate_never_positive(self):
        self.assertEqual(check_finite_improvement(self.flow, {'row_0': 1}, self.primal,
                                                 solver_status='completed'), Fraction(1))
        self.assertIsNone(check_finite_improvement(self.flow, {'row_0': 1}, self.primal,
                                                  solver_status='interrupted'))
        self.assertIsNone(check_finite_improvement(self.flow, {'row_0': 2}, self.primal,
                                                  solver_status='completed'))
        self.assertIsNone(check_finite_improvement(self.flow, {'row_0': 1}, {},
                                                  solver_status='completed'))
        self.assertIsNone(check_finite_improvement(self.flow, {}, self.primal,
                                                  solver_status='completed'))

    def test_fake_interrupted_solver_is_unknown(self):
        def interrupted(*args, **kwargs):
            return SimpleNamespace(success=False, status=1)
        result = search_dual(self.program, time_limit_seconds=10, backend=interrupted)
        self.assertEqual(result.status, 'unknown')
        self.assertIsNone(result.bound)

    def test_fake_solver_invalid_dual_is_unknown(self):
        def invalid(*args, **kwargs):
            return SimpleNamespace(success=True, status=0,
                                   eqlin=SimpleNamespace(marginals=[2.0]))
        result = search_dual(self.program, time_limit_seconds=10, backend=invalid)
        self.assertEqual(result.status, 'unknown')
        self.assertIsNone(result.bound)

    def test_frontier_rechecks_even_a_claimed_verified_dual(self):
        fake = NumericBound('verified', Fraction(2), {'row_0': Fraction(2)})
        with patch('cad.evaluation.frontier_numeric.search_dual', return_value=fake):
            result = search_frontier_bound(self.flow, {self.key: 1}, time_limit_seconds=10)
        self.assertEqual(result.status, 'unknown')
        self.assertIsNone(result.bound)

    def test_invalid_primal_stops_before_fake_solver(self):
        def forbidden(*args, **kwargs):
            self.fail('backend must not be called for an infeasible primal witness')
        result = search_frontier_bound(self.flow, {}, time_limit_seconds=10, backend=forbidden)
        self.assertEqual(result.status, 'unknown')
        self.assertIsNone(result.bound)


if __name__ == '__main__':
    unittest.main()
