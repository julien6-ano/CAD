"""Plot the available aggregate tables; never run an experiment or a solver.

Each curve is drawn directly from a CSV of aggregate values. Timeouts remain
missing values, not substituted timing measurements. The calibration plot is
an illustration of a formula, not an empirical coverage experiment.
"""
from __future__ import annotations

import csv
import math
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'experimental_results/icaps_v2/aggregated/provided'
OUT = ROOT / 'experimental_results/icaps_v2/reported_figures'
COLORS = {'CAD': '#bf4a30', 'WORLD-LP': '#325b87', 'MOT': '#489274',
          'Greedy': '#8d689a', 'Separate': '#b08330', 'Nominal': '#397ca0'}


def rows(filename, columns):
    with (DATA / filename).open(encoding='utf-8', newline='') as stream:
        reader = csv.DictReader(stream)
        if not set(columns) <= set(reader.fieldnames or ()):
            raise ValueError(f'{filename}: missing required columns')
        data = list(reader)
    if not data:
        raise ValueError(f'{filename}: empty input')
    return data


def numbers(data, column):
    result = [float(item[column]) for item in data]
    if not all(math.isfinite(value) for value in result):
        raise ValueError(f'{column}: nonfinite value')
    return result


def panel():
    fig, ax = plt.subplots(figsize=(4.5, 2.8), constrained_layout=True)
    ax.spines[['top', 'right']].set_visible(False)
    ax.grid(axis='y', color='#dddddd', linewidth=.6)
    return fig, ax


def save(fig, filename):
    # This directory is separate from results generated from individual records.
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / filename
    fig.savefig(target, metadata={'Title': filename, 'Subject': 'Available aggregate values'})
    plt.close(fig)


def scaling_variables():
    data = rows('e2_variables.csv', ('blocks', 'world_lp_variables', 'cad_variables'))
    fig, ax = panel()
    x = numbers(data, 'blocks')
    for label, column in (('WORLD-LP: $4^n$', 'world_lp_variables'), ('CAD', 'cad_variables')):
        ax.plot(x, numbers(data, column), marker='o', label=label,
                color=COLORS['WORLD-LP' if label.startswith('WORLD') else 'CAD'])
    ax.set_yscale('log')
    ax.set_xlabel('Blocks')
    ax.set_ylabel('Variables (log scale)')
    ax.legend(fontsize=8)
    save(fig, 'scaling_variables.pdf')


def scaling_runtime():
    data = rows('e2_runtime.csv', ('blocks', 'world_lp_seconds', 'world_lp_status', 'mot_seconds', 'cad_seconds'))
    fig, ax = panel()
    for label, key in (('WORLD-LP', 'world_lp_seconds'), ('MOT', 'mot_seconds'), ('CAD', 'cad_seconds')):
        available = [r for r in data if r[key] != '']
        ax.plot(numbers(available, 'blocks'), numbers(available, key), marker='o', label=label, color=COLORS[label])
    censored = [r['blocks'] for r in data if r['world_lp_status'] == 'timeout']
    if censored:
        ax.text(.02, .98, 'WORLD-LP timeouts: ' + ', '.join(censored) + ' blocks',
                transform=ax.transAxes, ha='left', va='top', fontsize=7)
    ax.set_yscale('log')
    ax.set_xlabel('Blocks')
    ax.set_ylabel('Runtime (seconds, log scale)')
    ax.legend(fontsize=8, loc='lower right')
    save(fig, 'scaling_runtime.pdf')


def frontier_width():
    data = rows('e2_frontier.csv', ('frontier_width', 'cad_median_seconds', 'time_status', 'solved_percent'))
    fig, ax = panel()
    valid = [r for r in data if r['cad_median_seconds'] != '']
    ax.plot(numbers(valid, 'frontier_width'), numbers(valid, 'cad_median_seconds'),
            marker='o', color=COLORS['CAD'], label='Median runtime')
    ax.set_yscale('log')
    ax.set_xlabel('Frontier width')
    ax.set_ylabel('Median runtime (s, log scale)', color=COLORS['CAD'])
    right = ax.twinx()
    right.plot(numbers(data, 'frontier_width'), numbers(data, 'solved_percent'),
               marker='s', color=COLORS['WORLD-LP'], label='Solved')
    right.set_ylabel('Solved (%)', color=COLORS['WORLD-LP'])
    right.set_ylim(0, 105)
    censored = [r['frontier_width'] for r in data if r['time_status'] == 'median_timeout']
    if censored:
        ax.text(.98, .04, 'Median timeout at width ' + ', '.join(censored),
                transform=ax.transAxes, ha='right', va='bottom', fontsize=7)
    save(fig, 'frontier_width.pdf')


def line_chart(filename, xkey, specs, xlabel, ylabel, output, categorical=False):
    data = rows(filename, (xkey, *(key for _, key in specs)))
    fig, ax = panel()
    x = list(range(len(data))) if categorical else numbers(data, xkey)
    for label, key in specs:
        ax.plot(x, numbers(data, key), marker='o', label=label, color=COLORS[label])
    if categorical:
        ax.set_xticks(x, [r[xkey].replace('_', ' ') for r in data], rotation=12)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.legend(fontsize=8)
    save(fig, output)


def calibration():
    data = rows('e6_calibration_formula.csv', ('sample_size', 'interval_lower_rounded', 'interval_upper_rounded'))
    fig, ax = panel()
    n = numbers(data, 'sample_size')
    low, high = numbers(data, 'interval_lower_rounded'), numbers(data, 'interval_upper_rounded')
    ax.fill_between(n, low, high, color='#9ec3d4', alpha=.6, label='Calculated interval')
    ax.axhline(.55, color=COLORS['CAD'], linestyle='--', label='Frequency 0.55')
    ax.set_xscale('log')
    ax.set_xlabel('Sample size $N$')
    ax.set_ylabel('Interval endpoint')
    ax.set_ylim(0, 1)
    ax.legend(fontsize=8)
    save(fig, 'calibration.pdf')


def main():
    scaling_variables()
    scaling_runtime()
    frontier_width()
    line_chart('e3_budget.csv', 'budget', [('Greedy', 'greedy_percent'), ('Separate', 'separate_percent'),
               ('Nominal', 'nominal_percent'), ('CAD', 'cad_percent')],
               'Budget', 'Gain over playbook (%)', 'auc_budget.pdf')
    line_chart('e4_robustness.csv', 'uncertainty_level', [('Nominal', 'nominal_percent'),
               ('Separate', 'separate_percent'), ('CAD', 'cad_percent')],
               'Uncertainty', 'Gain over playbook (%)', 'robustness.pdf', categorical=True)
    line_chart('e4_certification.csv', 'uncertainty_level', [('Separate', 'separate_percent'),
               ('CAD', 'cad_percent')], 'Uncertainty', 'Certified departures (%)',
               'certification_rate.pdf', categorical=True)
    calibration()


if __name__ == '__main__':
    main()
