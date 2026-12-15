"""Small exact LP construction checks; no experiment or numerical solver."""
from fractions import Fraction
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from cad.evaluation.conditional_constraints import ConditionalConstraint
from cad.evaluation.frontier_lp_adapter import adapt_frontier_flow, check_primal
from cad.evaluation.frontier_overlap_certificate import Action, Block, Outcome, compile_frontier_flow
from cad.evaluation.junction_certificate import check_dual
from cad.evaluation.world_lp import compile_world_program


def small_problem():
    empty = Outcome(False, frozenset())
    x = Outcome(False, frozenset({('x', 'src')}))
    z = Outcome(False, frozenset({('z', 'src')}))
    first = Block((Action('a', 'root', 'seed'),), ((x,), (empty,)), ('a',), ('a',))
    second = Block((Action('b', 'x', 'src'), Action('c', 'root', 'seed')),
                   ((z, empty), (empty, empty)), ('b', 'c'), ('c', 'b'))
    marginals = tuple((({0: 1}, '=', Fraction(1, 2)),) for _ in range(2))
    return (first, second), {'root': 0, 'x': 1, 'z': 1}, frozenset({('root', 'seed')}), 3, marginals


class WorldProgramTests(unittest.TestCase):
    def test_world_and_frontier_values_on_same_feasible_joint_witness(self):
        args = small_problem()
        flow = compile_frontier_flow(*args)
        state = next(s for s in flow['states'][1] if ('x', 'src') in s[2])
        condition = ConditionalConstraint(1, frozenset({state}), frozenset({0}), 1, 1)
        flow = compile_frontier_flow(*args, conditional_constraints=(condition,))
        frontier_program, mapping = adapt_frontier_flow(flow)
        world_program = compile_world_program(*args, conditional_constraints=(condition,))
        joint = {(0, 0): Fraction(1, 2), (1, 1): Fraction(1, 2)}
        world_mass = {('world', *(str(i) for i in key)): mass for key, mass in joint.items()}
        frontier_mass = {}
        root = next(iter(flow['states'][0]))
        for world, mass in joint.items():
            state_at_layer = root
            for layer, wi in enumerate(world):
                arc = next(e for e in flow['edges'][layer] if e[0] == state_at_layer and e[1] == wi)
                key = mapping[(layer, state_at_layer, wi)]
                frontier_mass[key] = frontier_mass.get(key, 0) + mass
                state_at_layer = arc[2]
        self.assertEqual(check_primal(world_program, world_mass), Fraction(1, 6))
        self.assertEqual(check_primal(frontier_program, frontier_mass), Fraction(1, 6))

        # These marginals are unchanged, but the conditional event is violated.
        bad = {('world', '0', '1'): Fraction(1, 2), ('world', '1', '0'): Fraction(1, 2)}
        self.assertIsNone(check_primal(world_program, bad))

    def test_exact_dual_uses_normalization_and_conditional_row(self):
        empty = Outcome(False, frozenset())
        found = Outcome(False, frozenset({('x', 'src')}))
        block = Block((Action('find', 'root', 'seed'), Action('empty', 'root', 'seed')),
                      ((found, empty), (empty, empty)), ('find', 'empty'), ('empty', 'find'))
        args = ((block,), {'root': 0, 'x': 1}, frozenset({('root', 'seed')}), 2, ((),))
        state = next(iter(compile_frontier_flow(*args)['states'][0]))
        condition = ConditionalConstraint(0, frozenset({state}), frozenset({0}),
                                          Fraction(1, 3), Fraction(2, 3))
        program = compile_world_program(*args, conditional_constraints=(condition,))
        self.assertEqual(check_primal(program, {('world', '0'): Fraction(1, 3),
                                                ('world', '1'): Fraction(2, 3)}), Fraction(1, 6))
        self.assertEqual(check_dual(program, {'world_normalization': Fraction(1, 6),
                                               'conditional_0_lower': Fraction(1, 2)}), Fraction(1, 6))

    def test_size_cap_and_invalid_event_rejected_before_solving(self):
        args = small_problem()
        with self.assertRaisesRegex(ValueError, 'joint-world limit'):
            compile_world_program(*args, max_worlds=3)
        with self.assertRaisesRegex(ValueError, 'retained entry states'):
            compile_world_program(*args, conditional_constraints=(
                ConditionalConstraint(0, frozenset({('unrepresented',)}), frozenset({0}), 0, 1),))


if __name__ == '__main__':
    unittest.main()
