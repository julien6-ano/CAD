"""Software unit checks only; no optimizer, benchmark or external source."""
from fractions import Fraction
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from cad.evaluation.candidate_selection import Candidate, CandidateProblem
from cad.evaluation.decision_trace import read_attachment
from cad.evaluation.decision_workflow import select_and_record, search_select_and_record


def make_candidate(action, value, **kwargs):
    state = ('start',)
    key = (0, state, 0)
    flow = {'variable_nonnegative': True, 'edges': [[(state, 0, ('end',), value)]],
            'objective': {key: value},
            'constraints': [{'name': 'unit', 'coefficients': {key: 1}, 'sense': '=', 'rhs': 1}]}
    return Candidate(action, flow, {key: 1}, {'row_0': value}, 'completed', **kwargs)


class WorkflowTests(unittest.TestCase):
    def test_explicit_search_records_checked_witness_without_real_solver(self):
        candidate = make_candidate('a', Fraction(1))
        fake = SimpleNamespace(status='verified', multipliers={'row_0': Fraction(1)})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'trace.jsonl'
            with patch('cad.evaluation.candidate_selection.search_frontier_bound', return_value=fake):
                result = search_select_and_record(
                    [CandidateProblem('a', candidate.flow, candidate.primal)], time_limit_seconds=1,
                    baseline_action='playbook', candidate_selection='best_certified_bound',
                    trace_path=path, instance_id='i', episode_id='e', decision_id='d',
                    history={}, remaining_budget=1,
                )
            self.assertEqual(result.action, 'a')
            self.assertEqual(json.loads(path.read_text())['execution_status'], 'not_executed')

    def run_workflow(self, path, candidates, **kwargs):
        return select_and_record(candidates, baseline_action='playbook',
                                 candidate_selection='best_certified_bound',
                                 trace_path=path, instance_id='i', episode_id='e',
                                 decision_id='d', history={'known': ['a']},
                                 remaining_budget=1, **kwargs)

    def test_selected_candidate_and_full_witness_are_recorded(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'trace.jsonl'
            result = self.run_workflow(path, [make_candidate('a', Fraction(1)),
                                              make_candidate('b', Fraction(2))])
            self.assertEqual(result.action, 'b')
            records = [json.loads(line) for line in path.read_text().splitlines()]
            self.assertEqual(len(records), 2)
            self.assertEqual([r['candidate_action'] for r in records], ['a', 'b'])
            self.assertTrue(all(r['selected_action'] == 'b' and
                                r['execution_status'] == 'not_executed' for r in records))
            self.assertTrue(all(r['certificate_valid'] for r in records))
            attachment = read_attachment(path.parent, records[1]['certificate'])
            self.assertEqual(attachment['flow']['objective'],
                             make_candidate('b', Fraction(2)).flow['objective'])
            self.assertEqual(attachment['dual'], {'row_0': Fraction(2)})

    def test_no_candidate_and_missing_correction_fall_back(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'trace.jsonl'
            result = self.run_workflow(path, [])
            self.assertEqual(result.action, 'playbook')
            first = json.loads(path.read_text().splitlines()[0])
            self.assertEqual(first['candidate_check_reason'], 'no_candidate')
            self.assertEqual(first['solver_status'], 'not_run')
            self.run_workflow(path, [make_candidate('a', Fraction(1), omitted_mass=Fraction(1, 4))])
            second = json.loads(path.read_text().splitlines()[1])
            self.assertEqual(second['selected_action'], 'playbook')
            self.assertEqual(second['candidate_check_reason'], 'omitted_loss_bound_missing')
            self.assertTrue(second['certificate_valid'])  # listed LP only
            self.assertIsNone(second['corrected_bound'])

    def test_bad_metadata_does_not_append_a_decision(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'trace.jsonl'
            with self.assertRaises(ValueError):
                self.run_workflow(path, [make_candidate('a', Fraction(1))],
                                  timing_by_action={'a': {'checking_time': -1}})
            self.assertFalse(path.exists())

    def test_zero_budget_rejects_candidate_and_nonfinite_timing(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'trace.jsonl'
            with self.assertRaises(ValueError):
                select_and_record([make_candidate('a', Fraction(1))],
                                  baseline_action='playbook',
                                  candidate_selection='best_certified_bound',
                                  trace_path=path, instance_id='i', episode_id='e',
                                  decision_id='d', history=None, remaining_budget=0)
            with self.assertRaises(ValueError):
                self.run_workflow(path, [make_candidate('a', Fraction(1))],
                                  timing_by_action={'a': {'checking_time': float('nan')}})
            self.assertFalse(path.exists())


if __name__ == '__main__':
    unittest.main()
