"""Prepare a DNS command adapted from existing A and NS action templates.

This module only constructs argv; it does not execute commands or establish
scope, rate limits, output capture, timeout enforcement, or authorization.
"""
from __future__ import annotations

import shlex
from cad.campaigns.validation import _name


def prepare(*, name: str, record_type: str) -> dict:
    """Prepare one dig invocation with the paper's setting: 2 s resolver timeout, one attempt."""
    if _name(name) != name:
        raise ValueError('canonical DNS name required')
    if record_type not in ('A', 'NS'):
        raise ValueError('record type must be A or NS')
    argv = ['dig', '+noall', '+comments', '+question', '+answer', '+time=2', '+tries=1', name, record_type]
    return {'argv': argv, 'raw_action': shlex.join(argv), 'ready_to_execute': False}
