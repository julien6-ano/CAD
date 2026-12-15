"""Render the available aggregate CSVs as LaTeX; no execution or inference."""
from __future__ import annotations

import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'experimental_results/icaps_v2/aggregated/provided'
OUT = ROOT / 'experimental_results/icaps_v2/reported_tables'


def load(name, fields):
    with (DATA / name).open(encoding='utf-8', newline='') as stream:
        reader = csv.DictReader(stream)
        if not set(fields) <= set(reader.fieldnames or ()):
            raise ValueError(f'{name}: missing columns')
        result = list(reader)
    if not result:
        raise ValueError(f'{name}: no data')
    return result


def text(value):
    if not value or any(not (ch.isalnum() or ch in ' -_.') for ch in value):
        raise ValueError('invalid label')
    return value.replace('_', r'\_')


def number(value, suffix=''):
    if value == '':
        return '---'
    try:
        if not Decimal(value).is_finite():
            raise ValueError('nonfinite value')
    except InvalidOperation as exc:
        raise ValueError('invalid numeric value') from exc
    return value + suffix


def table(name, caption, alignment, headings, data):
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / name
    result = [r'\begin{table}[ht]', r'\centering', r'\caption{' + caption + '}',
              r'\begin{tabular}{' + alignment + '}', r'\hline',
              ' & '.join(headings) + r' \\', r'\hline']
    result.extend(' & '.join(row) + r' \\' for row in data)
    result.extend([r'\hline', r'\end{tabular}', r'\end{table}', ''])
    target.write_text('\n'.join(result), encoding='utf-8')


def main():
    source = load('e1_exactness.csv', ('method', 'solved_instances', 'total_instances',
                  'max_certified_error', 'certified_error_status', 'invalid_certificates_accepted'))
    data = [[text(r['method']), number(r['solved_instances']) + '/' + number(r['total_instances']),
             'Reference' if r['certified_error_status'] == 'reference' else number(r['max_certified_error']),
             number(r['invalid_certificates_accepted'])] for r in source]
    table('exactness.tex', 'Exactness aggregates; detailed witnesses are unavailable.',
          'lrrr', ['Method', 'Solved', 'Max. error', 'Invalid accepted'], data)

    source = load('e3_normalized_auc.csv', ('method', 'oracle_normalized_auc'))
    table('planning_results.tex', 'Oracle-normalized AUC on oracle-solvable instances.',
          'lr', ['Method', 'Normalized AUC'],
          [[text(r['method']), number(r['oracle_normalized_auc'])] for r in source])

    source = load('e5_ablation.csv', ('variant', 'auc_gain_vs_playbook_percent',
                  'certification_percent', 'median_seconds'))
    table('ablation.tex', 'Ablation aggregates on fully solved instances; the independence variant assumes independence.',
          'lrrr', ['Variant', 'AUC gain', 'Certified', 'Median (s)'],
          [[text(r['variant']), number(r['auc_gain_vs_playbook_percent'], r'\%'),
            number(r['certification_percent'], r'\%'), number(r['median_seconds'])] for r in source])

    source = load('e7_easm_auc.csv', ('method', 'auc_reported'))
    table('easm_results.tex', 'EASM mean AUC aggregates; execution records are unavailable.',
          'lr', ['Method', 'AUC'], [[text(r['method']), number(r['auc_reported'])] for r in source])


if __name__ == '__main__':
    main()
