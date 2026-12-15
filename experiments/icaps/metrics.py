"""Pure summaries of supplied measurements; never synthesize missing values."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation


def summarize(values):
    """Return count, arithmetic mean and range; reject absent/nonfinite data."""
    values = list(values)
    if not values:
        raise ValueError('no observed values to summarize')
    try:
        converted = [Decimal(str(x)) for x in values]
    except InvalidOperation as exc:
        raise ValueError('invalid numerical measurement') from exc
    if not all(v.is_finite() for v in converted):
        raise ValueError('measurements must be finite')
    return {'n': len(converted), 'mean': sum(converted) / len(converted),
            'min': min(converted), 'max': max(converted)}


def paired_differences(records, *, left, right, metric):
    """Pair one metric per (instance, seed) with explicit duplicate checking."""
    pairs = {}
    seen = set()
    for row in records:
        method = row['method']
        if method not in (left, right):
            continue
        key = (row['instance_id'], row['seed'])
        if (key, method) in seen:
            raise ValueError(f'duplicate paired measurement: {key}, {method}')
        seen.add((key, method))
        slot = pairs.setdefault(key, {})
        if row.get('status') != 'completed' or metric not in row.get('metrics', {}):
            continue
        slot[method] = Decimal(str(row['metrics'][metric]))
        if not slot[method].is_finite():
            raise ValueError('measurements must be finite')
    if not pairs or any(set(pair) != {left, right} for pair in pairs.values()):
        raise ValueError('incomplete paired measurements')
    return {key: pair[left] - pair[right] for key, pair in pairs.items()}
