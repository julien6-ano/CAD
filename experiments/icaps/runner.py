"""Plan ICAPS experiments, or run the restricted E2 backend when unlocked.

E2 only supports fixed-order frontier models on an allocated node. Full CAD,
other experiments and live EASM lack integrated execution backends.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


DEFAULT_CONFIG = Path(__file__).with_name('config.yaml')
KNOWN_TYPES = {'E1': 'exactness', 'E2': 'scalability', 'E3': 'planning',
               'E4': 'robustness', 'E5': 'ablation', 'E6': 'calibration', 'E7': 'easm'}


def load_config(path: Path) -> dict:
    # JSON is a strict subset of YAML: no optional parser or tag evaluation.
    with path.open(encoding='utf-8') as stream:
        config = json.load(stream)
    if not isinstance(config, dict):
        raise ValueError('configuration must be a mapping')
    execution = config.get('execution')
    benchmark = config.get('benchmark')
    experiments = config.get('experiments')
    if not all(isinstance(item, dict) for item in (execution, benchmark, experiments)):
        raise ValueError('execution, benchmark and experiments mappings are required')
    if type(execution.get('enabled')) is not bool:
        raise ValueError('execution.enabled must be a boolean')
    for key in ('timeout_seconds', 'memory_limit_gib', 'threads'):
        if type(execution.get(key)) not in (int, float) or execution[key] <= 0:
            raise ValueError(f'execution.{key} must be positive')
    if type(execution['threads']) is not int:
        raise ValueError('execution.threads must be an integer')
    if type(benchmark.get('seeds')) is not int or benchmark['seeds'] < 1:
        raise ValueError('benchmark.seeds must be a positive integer')
    for key in ('budgets', 'block_counts', 'worlds_per_block', 'frontier_widths',
                'overlap', 'dependence', 'uncertainty'):
        if not isinstance(benchmark.get(key), list) or not benchmark[key]:
            raise ValueError(f'benchmark.{key} must be a nonempty list')
    for exp_id, kind in KNOWN_TYPES.items():
        exp = experiments.get(exp_id)
        if not isinstance(exp, dict) or exp.get('type') != kind:
            raise ValueError(f'missing or invalid {exp_id}')
        if not isinstance(exp.get('methods'), list) or not exp['methods']:
            raise ValueError(f'{exp_id} requires methods')
    if type(experiments['E7'].get('live_enabled')) is not bool:
        raise ValueError('E7.live_enabled must be a boolean')
    return config


def describe_plan(config: dict, experiment: str) -> dict:
    """Describe a one-factor-at-a-time plan, without constructing instances."""
    if experiment not in KNOWN_TYPES:
        raise ValueError('unknown experiment')
    bench = config['benchmark']
    exp = config['experiments'][experiment]
    seeds = exp.get('seeds', bench['seeds'])
    if type(seeds) is not int or seeds < 1:
        raise ValueError('seeds must be a positive integer')
    cases = None
    if experiment == 'E1':
        cases = exp.get('instances')
        if type(cases) is not int or cases < 1:
            raise ValueError('E1.instances must be a positive integer')
    elif experiment == 'E2':
        keys = ('budgets', 'block_counts', 'worlds_per_block', 'frontier_widths',
                'overlap', 'dependence', 'uncertainty')
        # The current restricted generator needs a retained root in every
        # block and cannot represent width zero. Exclude rather than silently
        # label an unsupported point as an executable configuration.
        widths = [w for w in bench['frontier_widths'] if type(w) is int and w >= 1]
        if not widths:
            raise ValueError('E2 has no supported frontier width (minimum is 1)')
        # One shared reference point; every other value varies one factor.
        cases = seeds * (1 + sum((len(widths) if k == 'frontier_widths' else len(bench[k])) - 1 for k in keys))
    elif experiment in ('E3', 'E4', 'E6'):
        key = {'E3': 'budgets', 'E4': 'contamination', 'E6': 'sample_sizes'}[experiment]
        if not isinstance(exp.get(key), list) or not exp[key]:
            raise ValueError(f'{experiment}.{key} must be a nonempty list')
        cases = seeds * len(exp[key])
    elif experiment == 'E5':
        cases = seeds
    # E7 has no declared manifest or episode count: do not invent one.
    unsupported_widths = [w for w in bench['frontier_widths'] if type(w) is not int or w < 1]
    return {'experiment': experiment, 'type': exp['type'], 'instances': cases,
            'methods': exp['methods'], 'seeds': seeds,
            'unsupported_frontier_widths': unsupported_widths,
            'execution_enabled': config['execution']['enabled'],
            'live_enabled': config['experiments']['E7']['live_enabled'],
            'status': 'plan only; E2 backend is restricted, other backends not implemented'}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--experiment', choices=tuple(KNOWN_TYPES), required=True)
    parser.add_argument('--config', type=Path, default=DEFAULT_CONFIG)
    parser.add_argument('--dry-run', action='store_true', help='display plan only')
    parser.add_argument('--run-id', help='required for a permitted E2 execution')
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
        if args.dry_run:
            print(json.dumps(describe_plan(config, args.experiment), indent=2))
            return 0
        if not config['execution']['enabled']:
            parser.error('campaign execution is disabled by configuration')
        if args.experiment == 'E7' and config['experiments']['E7'].get('mode') == 'live' and not config['experiments']['E7']['live_enabled']:
            parser.error('live EASM execution is disabled by configuration')
        if args.experiment != 'E2':
            parser.error('execution backend is not implemented; no campaign was started')
        if not args.run_id:
            parser.error('E2 requires an explicit --run-id')
        # Import no generator, solver, or backend until after the config lock.
        from .e2_backend import run
        run(args.config, args.run_id)
        return 0
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
