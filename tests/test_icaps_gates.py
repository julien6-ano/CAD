"""Configuration locks and resumption checks; no experiment or solver runs."""
import contextlib
import hashlib
import importlib.metadata
import io
import json
import os
from pathlib import Path
import tempfile
import sys
import unittest
from unittest import mock

from experiments.icaps import e2_backend, e2_worker, runner


class CampaignLocks(unittest.TestCase):
    def test_runner_and_direct_backend_reject_disabled(self):
        config_path = Path(__file__).parents[1] / 'experiments/icaps/config.yaml'
        self.assertFalse(runner.load_config(config_path)['execution']['enabled'])
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            runner.main(['--experiment', 'E2', '--config', str(config_path), '--run-id', 'not-run'])
        with mock.patch.dict(os.environ, {'CAD_ICAPS_ALLOCATED': '1'}), \
             mock.patch.object(e2_backend, 'fingerprints') as fingerprint, \
             self.assertRaisesRegex(RuntimeError, 'disabled'):
            e2_backend.run(config_path, 'not-run')
        fingerprint.assert_not_called()

    def test_worker_rechecks_disabled_before_model_import(self):
        config = runner.load_config(Path(__file__).parents[1] / 'experiments/icaps/config.yaml')
        request = {'config_path': 'unused', 'config_sha256': '', 'source_sha256': {}, 'run_id': 'not-run'}
        with mock.patch('experiments.icaps.runner.load_config', return_value=config), \
             mock.patch('experiments.icaps.e2_backend.fingerprints') as fingerprint, \
             mock.patch('sys.stdin', io.StringIO(json.dumps(request))), \
             mock.patch.dict(os.environ, {'CAD_ICAPS_ALLOCATED': '1'}), \
             self.assertRaisesRegex(RuntimeError, 'lock'):
            e2_worker.main()
        fingerprint.assert_not_called()

    def test_resume_rejects_changed_code_without_starting_child(self):
        config = runner.load_config(Path(__file__).parents[1] / 'experiments/icaps/config.yaml')
        config['execution']['enabled'] = True
        config['experiments']['E2']['methods'] = [e2_backend.METHOD]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            config_path = path / 'config.json'
            config_path.write_text(json.dumps(config), encoding='utf-8')
            manifests = path / 'results/manifests'
            manifests.mkdir(parents=True)
            signature = hashlib.sha256(json.dumps(config, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
            try:
                scipy_version = importlib.metadata.version('scipy')
            except importlib.metadata.PackageNotFoundError:
                scipy_version = None
            (manifests / 'existing.json').write_text(json.dumps({'model': e2_backend.METHOD,
                  'config_sha256': signature, 'source_sha256': {'one': 'old'},
                  'software': {'python': sys.version, 'scipy': scipy_version}}), encoding='utf-8')
            with mock.patch.object(e2_backend, 'ROOT', path / 'results'), \
                 mock.patch.object(e2_backend, 'fingerprints', return_value={'one': 'new'}), \
                 mock.patch('experiments.icaps.e2_backend.subprocess.run') as child, \
                 mock.patch.dict(os.environ, {'CAD_ICAPS_ALLOCATED': '1'}), \
                 self.assertRaisesRegex(ValueError, 'different'):
                e2_backend.run(config_path, 'existing')
            child.assert_not_called()


if __name__ == '__main__':
    unittest.main()
