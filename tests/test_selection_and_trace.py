"""Small exact software checks; no experiment, optimizer, or network."""
from fractions import Fraction
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from cad.evaluation.candidate_selection import Candidate, CandidateProblem, corrected_bound, select_candidate, search_and_select
from cad.evaluation.decision_trace import REQUIRED_FIELDS, append_decision, write_attachment, read_attachment


def candidate(name, value, **kwargs):
    state = ('start',)
    key = (0, state, 0)
    flow = {'variable_nonnegative': True, 'edges': [[(state, 0, ('end',), value)]],
            'objective': {key: value},
            'constraints': [{'name': 'unit', 'coefficients': {key: 1}, 'sense': '=', 'rhs': 1}]}
    return Candidate(name, flow, {key: 1}, {'row_0': value}, 'completed', **kwargs)


class SelectionTests(unittest.TestCase):
    def test_modes_and_checked_gap(self):
        a = candidate('a', Fraction(1), nominal=3)
        b = candidate('b', Fraction(2), nominal=1)
        for mode, expected, gap in [('first_certified', 'a', 1), ('nominal_ranked', 'a', 1),
                                    ('best_certified_bound', 'b', 0)]:
            selection = select_candidate([a, b], baseline_action='base', candidate_selection=mode)
            self.assertEqual(selection.action, expected)
            self.assertEqual(selection.optimality_gap, gap)

    def test_invalid_witness_or_interruption_falls_back_and_gap_unknown(self):
        valid = candidate('a', Fraction(1))
        invalid = Candidate('bad', valid.flow, valid.primal, {'row_0': 2}, 'completed')
        selected = select_candidate([invalid], baseline_action='base')
        self.assertEqual(selected.action, 'base')
        self.assertEqual(selected.checks[0].reason, 'invalid_dual')
        self.assertEqual(selected.optimality_gap, 1)  # feasible primal still bounds this LP
        interrupted = Candidate('b', valid.flow, valid.primal, valid.dual, 'interrupted')
        self.assertIsNone(select_candidate([valid, interrupted], baseline_action='base').optimality_gap)

    def test_correction_is_conservative_and_can_force_fallback(self):
        self.assertEqual(corrected_bound(1, Fraction(1, 4), baseline_reward_upper=1), Fraction(1, 2))
        self.assertEqual(corrected_bound(-2, Fraction(1, 4), baseline_reward_upper=1), -2)
        a = candidate('a', Fraction(1), omitted_mass=Fraction(1, 2),
                      omitted_loss_mode='local', omitted_baseline_reward_upper=1)
        result = select_candidate([a], baseline_action='base')
        self.assertEqual(result.action, 'base')
        self.assertIsNone(result.optimality_gap)
        missing = candidate('missing', Fraction(1), omitted_mass=Fraction(1, 4))
        result = select_candidate([missing], baseline_action='base')
        self.assertEqual(result.action, 'base')
        self.assertEqual(result.checks[0].reason, 'omitted_loss_bound_missing')
        with self.assertRaises(ValueError):
            corrected_bound(1, Fraction(3, 2), baseline_reward_upper=1)

    def test_search_uses_existing_backend_and_rechecks_witness(self):
        a = candidate('a', Fraction(1))
        fake = SimpleNamespace(status='verified', multipliers={'row_0': 2})
        with patch('cad.evaluation.candidate_selection.search_frontier_bound', return_value=fake) as search:
            result = search_and_select([CandidateProblem('a', a.flow, a.primal)],
                                       baseline_action='base', time_limit_seconds=1)
        self.assertEqual(search.call_count, 1)
        self.assertEqual(result.action, 'base')  # fabricated "verified" dual is rechecked


class TraceTests(unittest.TestCase):
    def test_jsonl_attachment_and_fraction(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            ref = write_attachment(root / 'blobs', {'weight': Fraction(1, 3)})
            self.assertEqual(ref, write_attachment(root / 'blobs', {'weight': Fraction(1, 3)}))
            native = {('edge', 1): frozenset({('x', 'src')})}
            native_ref = write_attachment(root / 'blobs', native)
            self.assertEqual(read_attachment(root, native_ref), native)
            record = {key: None for key in REQUIRED_FIELDS}
            record.update(instance_id='i', episode_id='e', decision_id='d', selected_action='a',
                          solver_status='completed', remaining_budget=1, certificate_valid=True,
                          certificate=ref, corrected_bound=Fraction(1, 3))
            append_decision(root / 'trace.jsonl', record)
            payload = json.loads((root / 'trace.jsonl').read_text())
            self.assertEqual(payload['corrected_bound'], {'__cad_type__': 'fraction', 'numerator': 1, 'denominator': 3})
            self.assertEqual(payload['certificate'], ref)
            with self.assertRaises(ValueError):
                append_decision(root / 'trace.jsonl', {'instance_id': 'incomplete'})


if __name__ == '__main__':
    unittest.main()
