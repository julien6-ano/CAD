"""Write explicit decision records and content-addressed JSON attachments.

No acquisition, policy execution, or solver is run by this module. The caller
is responsible for recording actual observations and for excluding secrets.
"""
from __future__ import annotations

from fractions import Fraction
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
from typing import Mapping


REQUIRED_FIELDS = frozenset({
    'instance_id', 'episode_id', 'decision_id', 'history', 'remaining_budget',
    'candidate_action', 'baseline_action', 'uncertainty_model', 'frontier',
    'primal_bound', 'dual_bound', 'certificate', 'certificate_valid',
    'corrected_bound', 'selected_action', 'fallback_reason', 'solver_status',
    'construction_time', 'solving_time', 'checking_time',
})


def _jsonable(value):
    if isinstance(value, Fraction):
        return {'__cad_type__': 'fraction', 'numerator': value.numerator, 'denominator': value.denominator}
    if value is None or type(value) in (str, bool, int, float):
        return value
    if isinstance(value, list):
        return [_jsonable(item) for item in value]
    if isinstance(value, tuple):
        return {'__cad_type__': 'tuple', 'items': [_jsonable(item) for item in value]}
    if isinstance(value, (set, frozenset)):
        items = [_jsonable(item) for item in value]
        items.sort(key=lambda item: json.dumps(item, sort_keys=True, ensure_ascii=False))
        return {'__cad_type__': 'frozenset' if isinstance(value, frozenset) else 'set', 'items': items}
    if isinstance(value, Mapping) and all(isinstance(key, str) for key in value) and '__cad_type__' not in value:
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, Mapping):
        items = [[_jsonable(key), _jsonable(item)] for key, item in value.items()]
        items.sort(key=lambda pair: json.dumps(pair[0], sort_keys=True, ensure_ascii=False))
        return {'__cad_type__': 'mapping', 'items': items}
    raise TypeError('trace values must be JSON values or exact Fractions')


def _encode(value) -> bytes:
    return json.dumps(_jsonable(value), ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')


def write_attachment(directory: str | Path, value, *, trace_root: str | Path | None = None) -> dict[str, str]:
    """Store canonical JSON by SHA-256 and return a reference relative to trace_root.

    If unspecified, trace_root is the attachment directory's parent. Pass the
    JSONL file's parent explicitly when a different layout is used.
    """
    payload = _encode(value)
    digest = sha256(payload).hexdigest()
    directory = Path(directory).resolve()
    root = Path(trace_root).resolve() if trace_root is not None else directory.parent
    if not directory.is_relative_to(root):
        raise ValueError('attachment directory must be inside trace_root')
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / (digest + '.json')
    if target.exists():
        if target.read_bytes() != payload:
            raise ValueError('existing content does not match attachment digest')
    else:
        name = None
        try:
            with tempfile.NamedTemporaryFile(dir=directory, delete=False) as stream:
                name = stream.name
                stream.write(payload)
            os.replace(name, target)
        finally:
            if name is not None and os.path.exists(name):
                os.unlink(name)
    return {'sha256': digest, 'path': str(target.relative_to(root))}


def _decode(value):
    if isinstance(value, list):
        return [_decode(item) for item in value]
    if not isinstance(value, dict):
        return value
    kind = value.get('__cad_type__')
    if kind == 'fraction':
        return Fraction(value['numerator'], value['denominator'])
    if kind == 'tuple':
        return tuple(_decode(item) for item in value['items'])
    if kind in ('set', 'frozenset'):
        items = (_decode(item) for item in value['items'])
        return set(items) if kind == 'set' else frozenset(items)
    if kind == 'mapping':
        return {_decode(key): _decode(item) for key, item in value['items']}
    if kind is not None:
        raise ValueError('unknown trace encoding')
    return {key: _decode(item) for key, item in value.items()}


def read_attachment(trace_root: str | Path, reference: Mapping):
    """Read and verify a content-addressed attachment using the declared root."""
    root = Path(trace_root).resolve()
    target = (root / reference['path']).resolve()
    if not target.is_relative_to(root):
        raise ValueError('attachment path is outside trace_root')
    payload = target.read_bytes()
    if sha256(payload).hexdigest() != reference['sha256']:
        raise ValueError('attachment digest mismatch')
    return _decode(json.loads(payload))


def append_decision(path: str | Path, record: Mapping) -> None:
    """Append one complete JSONL record; unknown values must be explicit nulls.

    A caller may replace a large field with a reference from write_attachment.
    This is a serializer, not a certificate or decision validator: the caller
    must check all semantic relationships before recording. For concurrent
    writers use separate JSONL files and merge them afterwards.
    """
    if not isinstance(record, Mapping) or not REQUIRED_FIELDS <= set(record):
        raise ValueError('decision record is missing required fields')
    for key in ('instance_id', 'episode_id', 'decision_id', 'selected_action', 'solver_status'):
        if not isinstance(record[key], str) or not record[key]:
            raise ValueError(f'{key} must be a nonempty string')
    if type(record['remaining_budget']) is not int or record['remaining_budget'] < 0:
        raise ValueError('remaining_budget must be a nonnegative integer')
    if record['certificate_valid'] is not None and type(record['certificate_valid']) is not bool:
        raise ValueError('certificate_valid must be boolean or null')
    encoded = _encode({**record, 'schema': 'cad-decision-trace-v1'}) + b'\n'
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('ab') as stream:
        stream.write(encoded)
