"""Render named outputs strictly from previously measured v2 results."""
from __future__ import annotations

import argparse
import csv
import math
from collections import defaultdict
from pathlib import Path

from .analysis import RESULT_ROOT, load_records
from .metrics import summarize

FIGURES = {
    'scaling_variables.pdf': ('E2', 'block_count', 'lp_variables'),
    'scaling_runtime.pdf': ('E2', 'block_count', 'runtime_seconds'),
    'frontier_width.pdf': ('E2', 'measured_frontier_width', 'runtime_seconds'),
    'auc_budget.pdf': ('E3', 'budget', 'auc'),
    'robustness.pdf': ('E4', 'contamination', 'auc'),
    'certification_rate.pdf': ('E4', 'contamination', 'certification_rate'),
    'calibration.pdf': ('E6', 'sample_size', 'coverage_rate'),
}
TABLES = {'exactness.md': 'E1', 'planning_results.md': 'E3',
          'ablation.md': 'E5', 'easm_results.md': 'E7'}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifact', choices=tuple(FIGURES) + tuple(TABLES) + ('easm_confidence_intervals.pdf',), required=True)
    parser.add_argument('--input', type=Path, required=True)
    args = parser.parse_args(argv)
    if not args.input.is_file():
        parser.error('input measurements are absent; no artifact was written')
    if args.artifact in TABLES:
        with args.input.open(encoding='utf-8', newline='') as stream:
            rows = list(csv.DictReader(stream))
        required = {'experiment', 'metric', 'method', 'n', 'mean', 'min', 'max', 'excluded'}
        if not rows or any(not required <= row.keys() for row in rows):
            parser.error('input lacks aggregate measurements or their experiment and metric')
        if any(row['experiment'] != TABLES[args.artifact] for row in rows):
            parser.error('aggregate belongs to a different experiment')
        if len({row['metric'] for row in rows}) != 1:
            parser.error('table requires one explicitly named metric')
        metric = rows[0]['metric']
        if not metric.replace('-', '').replace('_', '').isalnum():
            parser.error('invalid metric label')
        for row in rows:
            if not row['method'].replace('-', '').replace('_', '').isalnum():
                parser.error('invalid method label')
            try:
                if int(row['n']) < 1 or int(row['excluded']) < 0:
                    raise ValueError()
                if not all(math.isfinite(float(row[k])) for k in ('mean', 'min', 'max')):
                    raise ValueError()
            except ValueError:
                parser.error('invalid aggregate values')
        target = RESULT_ROOT / 'tables' / args.artifact
        lines = [f"# {args.artifact.removesuffix('.md').replace('_', ' ').title()}", '',
                 f"Metric: `{metric}`", '',
                 '| Method | n | Mean | Min | Max | Excluded |',
                 '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
        for row in rows:
            label = row['method'].replace('_', r'\_')
            lines.append(f"| {label} | {row['n']} | {row['mean']} | {row['min']} | {row['max']} | {row['excluded']} |")
        lines.append('')
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('x', encoding='utf-8') as stream:
            stream.write('\n'.join(lines) + '\n')
        return 0
    if args.artifact == 'easm_confidence_intervals.pdf':
        # Repetitions within an organization are averaged before computing a
        # t interval across organizations; they are not independent samples.
        try:
            clusters = defaultdict(list)
            for row in load_records(args.input):
                if row['experiment'] != 'E7' or row['status'] != 'completed':
                    continue
                org = row.get('organization_id')
                if not org or 'auc' not in row['metrics']:
                    raise ValueError('E7 intervals require organization_id and AUC')
                value = float(row['metrics']['auc'])
                if not math.isfinite(value):
                    raise ValueError('AUC must be finite')
                clusters[(row['method'], org)].append(value)
            methods = sorted({method for method, _ in clusters})
            if not methods:
                raise ValueError('no completed E7 measurements')
            from scipy.stats import t
            import matplotlib
            matplotlib.use('Agg')
            import matplotlib.pyplot as plt
            estimates = []
            for method in methods:
                means = [sum(v) / len(v) for (m, _), v in clusters.items() if m == method]
                n = len(means)
                if n < 3:
                    raise ValueError(f'{method}: at least three organizations required')
                mean = sum(means) / n
                sd = math.sqrt(sum((x - mean) ** 2 for x in means) / (n - 1))
                estimates.append((mean, float(t.ppf(.975, n - 1)) * sd / math.sqrt(n)))
            fig, ax = plt.subplots()
            ax.errorbar(range(len(methods)), [v[0] for v in estimates],
                        yerr=[v[1] for v in estimates], fmt='o', capsize=3)
            ax.set_xticks(range(len(methods)), methods, rotation=20)
            ax.set_ylabel('AUC (95% t interval across organizations)')
            target = RESULT_ROOT / 'figures' / args.artifact
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                raise FileExistsError(target)
            fig.savefig(target)
            plt.close(fig)
        except (OSError, ValueError, ImportError) as exc:
            parser.error(str(exc))
        return 0
    experiment, axis, metric = FIGURES[args.artifact]
    try:
        groups = {}
        rows = load_records(args.input)
        if args.artifact in ('scaling_runtime.pdf', 'frontier_width.pdf') and any(
                row['experiment'] == experiment and row['status'] != 'completed' for row in rows):
            raise ValueError('runtime plot would omit censored or failed records; use a censor-aware analysis')
        for row in rows:
            if row['experiment'] != experiment or row['status'] != 'completed':
                continue
            params = row.get('parameters', {})
            if axis not in params or metric not in row['metrics']:
                raise ValueError(f'completed {experiment} row lacks {axis} or {metric}')
            x = float(params[axis])
            if not math.isfinite(x):
                raise ValueError('parameter must be finite')
            groups.setdefault((row['method'], x), []).append(row['metrics'][metric])
        if not groups:
            raise ValueError(f'no completed {experiment} measurements')
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots()
        for method in sorted({key[0] for key in groups}):
            xvals = sorted(x for m, x in groups if m == method)
            means = [float(summarize(groups[(method, x)])['mean']) for x in xvals]
            ax.plot(xvals, means, marker='o', label=method)
        ax.set_xlabel(axis)
        ax.set_ylabel(metric)
        ax.legend()
        target = RESULT_ROOT / 'figures' / args.artifact
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise FileExistsError(target)
        fig.savefig(target)
        plt.close(fig)
    except (OSError, ValueError, ImportError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
