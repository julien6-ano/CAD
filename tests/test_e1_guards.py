"""E1 lock and probability arithmetic; no benchmark or solver is run."""
from fractions import Fraction
from pathlib import Path
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from experiments.icaps.e1_backend import evaluate_case, _independent_frontier_primal, _independent_world_primal


class E1GuardTests(unittest.TestCase):
    def test_disabled_allocation_and_supervision_are_independent_guards(self):
        # None would fail downstream; the guard must fire before any instance access.
        original = json.loads((Path(__file__).resolve().parents[1] / 'experiments/icaps/config.yaml').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'config.json'
            original['execution']['enabled'] = False
            path.write_text(json.dumps(original))
            with patch.dict(os.environ, {'CAD_ICAPS_ALLOCATED': '1', 'CAD_ICAPS_SUPERVISED': '1'}, clear=True):
                with self.assertRaises(PermissionError):
                    evaluate_case(path, None)
            original['execution']['enabled'] = True
            path.write_text(json.dumps(original))
            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(PermissionError):
                    evaluate_case(path, None)
            with patch.dict(os.environ, {'CAD_ICAPS_ALLOCATED': '1'}, clear=True):
                with self.assertRaises(PermissionError):
                    evaluate_case(path, None)

    def test_exact_independent_distribution_and_merged_state(self):
        root, left, right, end = ('root',), ('left',), ('right',), ('end',)
        flow = {'states': [{root}], 'edges': [
            [(root, 0, left, 0), (root, 1, right, 0)],
            [(left, 0, end, 0), (left, 1, end, 0), (right, 0, end, 0), (right, 1, end, 0)],
        ]}
        marginals = ((Fraction(1, 2), Fraction(1, 2)), (Fraction(1, 4), Fraction(3, 4)))
        edge_mass = _independent_frontier_primal(flow, marginals)
        self.assertEqual(edge_mass[(1, left, 0)], Fraction(1, 8))
        self.assertEqual(edge_mass[(1, right, 1)], Fraction(3, 8))
        joint_mass = _independent_world_primal(marginals)
        self.assertEqual(joint_mass[('world', '1', '1')], Fraction(3, 8))
        self.assertEqual(sum(joint_mass.values()), 1)


if __name__ == '__main__':
    unittest.main()
