"""Restricted E2 execution backend; only on explicitly allocated nodes."""
from __future__ import annotations
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path('experimental_results/icaps_v2')
METHOD = 'Frontier-Fixed-Orders'
FACTORS = ('budgets', 'block_counts', 'worlds_per_block', 'frontier_widths',
           'overlap', 'dependence', 'uncertainty')
SOURCE_FILES = ('pyproject.toml', 'experiments/icaps/runner.py',
                'experiments/icaps/benchmark.py', 'experiments/icaps/e2_backend.py',
                'experiments/icaps/e2_worker.py', 'src/cad/evaluation/frontier_overlap_certificate.py',
                'src/cad/evaluation/conditional_constraints.py', 'src/cad/evaluation/frontier_numeric.py',
                'src/cad/evaluation/frontier_lp_adapter.py', 'src/cad/evaluation/junction_numeric.py',
                'src/cad/evaluation/junction_certificate.py')


def fingerprints():
    return {path: hashlib.sha256(Path(path).read_bytes()).hexdigest() for path in SOURCE_FILES}


def cases(config):
    bench = config['benchmark']
    options = {k: list(bench[k]) for k in FACTORS}
    options['frontier_widths'] = [x for x in options['frontier_widths'] if type(x) is int and x >= 1]
    if any(not values for values in options.values()):
        raise ValueError('no supported reference configuration')
    base = {key: values[0] for key, values in options.items()}
    variants = [base]
    for key, values in options.items():
        for value in values[1:]:
            variants.append({**base, key: value})
    seeds = config['experiments']['E2'].get('seeds', bench['seeds'])
    for index, variant in enumerate(variants):
        for seed in range(seeds):
            yield {'case_id': f'v{index:03d}-s{seed:04d}', 'seed': seed,
                   'budget': variant['budgets'], 'block_count': variant['block_counts'],
                   'worlds_per_block': variant['worlds_per_block'],
                   'frontier_width': variant['frontier_widths'], 'overlap': variant['overlap'],
                   'dependence': variant['dependence'], 'uncertainty': variant['uncertainty']}


def run(config_path, run_id):
    from experiments.icaps.runner import load_config
    config_path = Path(config_path).resolve()
    config = load_config(config_path)
    if config['execution']['enabled'] is not True:
        raise RuntimeError('campaign execution is disabled by configuration')
    if os.environ.get('CAD_ICAPS_ALLOCATED') != '1':
        raise RuntimeError('E2 requires CAD_ICAPS_ALLOCATED=1 on an allocated compute node')
    if config['experiments']['E2']['methods'] != [METHOD]:
        raise ValueError(f'E2 supports only {METHOD}; configured full CAD has no adapter')
    if not run_id or not run_id.replace('-', '').replace('_', '').isalnum():
        raise ValueError('run-id must use letters, digits, hyphens or underscores')
    execution = config['execution']
    code = fingerprints()
    directory = ROOT / 'raw' / run_id
    manifest_path = ROOT / 'manifests' / f'{run_id}.json'
    canonical = json.dumps(config, sort_keys=True, separators=(',', ':'))
    signature = hashlib.sha256(canonical.encode()).hexdigest()
    try:
        scipy_version = importlib.metadata.version('scipy')
    except importlib.metadata.PackageNotFoundError:
        scipy_version = None
    software = {'python': sys.version, 'scipy': scipy_version}
    manifest = {'experiment': 'E2', 'run_id': run_id, 'config': config,
                'config_sha256': signature, 'source_sha256': code, 'model': METHOD,
                'software': software,
                'limitations': 'fixed orders, common worlds, no adaptive policy evaluation'}
    if manifest_path.exists():
        previous = json.loads(manifest_path.read_text(encoding='utf-8'))
        if (previous.get('config_sha256') != signature or previous.get('source_sha256') != code
                or previous.get('software') != software
                or previous.get('model') != METHOD):
            raise ValueError('run-id exists with different configuration or source code')
    else:
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        with manifest_path.open('x', encoding='utf-8') as out:
            json.dump(manifest, out, sort_keys=True, indent=2)
    directory.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
        env[key] = str(execution['threads'])
    for case in cases(config):
        record = directory / (case['case_id'] + '.json')
        if record.exists():
            previous = json.loads(record.read_text(encoding='utf-8'))
            params = previous.get('parameters', {})
            if (previous.get('experiment') != 'E2' or previous.get('run_id') != run_id
                    or previous.get('instance_id') != case['case_id'] or previous.get('method') != METHOD
                    or previous.get('seed') != case['seed'] or not isinstance(params, dict)
                    or any(params.get(k) != v for k, v in case.items())
                    or previous.get('status') not in ('completed', 'unknown', 'timeout', 'error')
                    or not isinstance(previous.get('metrics'), dict)):
                raise ValueError(f'inconsistent existing case record: {record}')
            continue
        payload = {'case': case, 'config_path': str(config_path), 'config_sha256': signature,
                   'source_sha256': code, 'run_id': run_id}
        try:
            child = subprocess.run([sys.executable, '-m', 'experiments.icaps.e2_worker'],
                                   input=json.dumps(payload), text=True, capture_output=True,
                                   timeout=execution['timeout_seconds'], env=env, check=False)
            if child.returncode:
                result = {'status': 'error', 'error': child.stderr[-4000:]}
            else:
                result = json.loads(child.stdout)
        except subprocess.TimeoutExpired:
            result = {'status': 'timeout', 'error': 'external per-case timeout'}
        except (ValueError, OSError) as exc:
            result = {'status': 'error', 'error': str(exc)}
        measured = result.pop('parameters', {})
        item = {'experiment': 'E2', 'run_id': run_id, 'instance_id': case['case_id'],
                'seed': case['seed'], 'method': METHOD, 'parameters': case,
                'status': result.pop('status'), **result}
        item['parameters'].update(measured)
        item.setdefault('metrics', {})
        temporary = record.with_suffix('.partial')
        temporary.write_text(json.dumps(item, sort_keys=True, indent=2), encoding='utf-8')
        os.replace(temporary, record)
    raw_path = ROOT / 'raw' / f'{run_id}.jsonl'
    tmp_path = raw_path.with_suffix('.partial')
    with tmp_path.open('w', encoding='utf-8') as out:
        for record in sorted(directory.glob('*.json')):
            out.write(json.dumps(json.loads(record.read_text(encoding='utf-8')), sort_keys=True) + '\n')
    os.replace(tmp_path, raw_path)
