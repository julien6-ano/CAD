"""Build data-driven summaries from existing ICAPS v2 JSONL records only.

No source acquisition, experiment, LP solver or fabricated fallback values.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from .metrics import summarize

RESULT_ROOT = Path('experimental_results/icaps_v2')


def load_records(path: Path) -> list[dict]:
    if not path.is_file():
        raise FileNotFoundError(f'no results file: {path}')
    rows = []
    with path.open(encoding='utf-8') as stream:
        for lineno, line in enumerate(stream, 1):
            if not line.strip():
                continue
            item = json.loads(line)
            if (not isinstance(item, dict) or not {'experiment', 'instance_id', 'seed',
                    'method', 'status', 'metrics', 'run_id'} <= item.keys()
                    or not isinstance(item['metrics'], dict)):
                raise ValueError(f'line {lineno}: incomplete result record')
            rows.append(item)
    if not rows:
        raise ValueError('result file is empty')
    return rows


def aggregate(rows: list[dict], experiment: str, metric: str) -> list[dict]:
    groups = {}
    excluded = {}
    for row in rows:
        if row['experiment'] != experiment:
            continue
        method = row['method']
        if row['status'] != 'completed' or metric not in row['metrics']:
            excluded[method] = excluded.get(method, 0) + 1
            continue
        groups.setdefault(method, []).append(row['metrics'][metric])
    if not groups:
        raise ValueError(f'no completed {experiment} measurements for {metric}')
    return [{'experiment': experiment, 'metric': metric, 'method': method,
             **summarize(values), 'excluded': excluded.get(method, 0)}
            for method, values in sorted(groups.items())]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--experiment', choices=[f'E{i}' for i in range(1, 8)], required=True)
    parser.add_argument('--metric', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    root = RESULT_ROOT.resolve()
    output = args.output.resolve()
    if not output.is_relative_to(root / 'aggregated'):
        parser.error('output must be inside experimental_results/icaps_v2/aggregated')
    try:
        result = aggregate(load_records(args.input), args.experiment, args.metric)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open('x', encoding='utf-8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=['experiment', 'metric', 'method', 'n', 'mean', 'min', 'max', 'excluded'])
            writer.writeheader()
            writer.writerows(result)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
