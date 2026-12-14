"""Inert checks for command construction and the reported AUC convention."""
from fractions import Fraction
import unittest
from urllib.parse import parse_qs, urlsplit

from cad.campaigns.dns_command import prepare as prepare_dns
from cad.campaigns.sslmate_page_command import prepare as prepare_ct, recognize
from cad.evaluation.acquisition_auc import before_action_auc


class CommandTests(unittest.TestCase):
    def test_ct_first_page_only_builds_a_declaration(self):
        command = prepare_ct(root='example.org', after=None,
                             credential_config='/private/curl.conf')
        self.assertFalse(command['ready_to_execute'])
        self.assertEqual(recognize(command['argv']), ('example.org', None))
        params = parse_qs(urlsplit(command['argv'][-1]).query)
        self.assertNotIn('after', params)
        self.assertEqual(params['include_subdomains'], ['true'])

    def test_dns_supported_types_are_not_executed(self):
        for kind in ('A', 'NS'):
            command = prepare_dns(name='example.org', record_type=kind)
            self.assertFalse(command['ready_to_execute'])
            self.assertEqual(command['argv'][-2:], ['example.org', kind])
            self.assertIn('+tries=1', command['argv'])
        with self.assertRaises(ValueError):
            prepare_dns(name='example.org', record_type='MX')


class AUCTests(unittest.TestCase):
    def test_final_state_is_not_counted(self):
        self.assertEqual(before_action_auc([0, 1, 2], budget=2), Fraction(1, 2))

    def test_only_confirmed_stops_are_padded(self):
        with self.assertRaises(ValueError):
            before_action_auc([0, 2], budget=4)
        self.assertEqual(before_action_auc([0, 2], budget=4, confirmed_stop=True), Fraction(3, 2))


if __name__ == '__main__':
    unittest.main()
