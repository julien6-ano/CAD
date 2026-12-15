"""Check supplied finite comparisons and record a proposed decision.

This adapter does not generate candidates, run a solver, acquire observations,
execute actions or establish model coverage. The caller must supply the
comparison flows, witnesses, feasible candidate set and actual history. The
records describe a selection proposal, not proof that an action took place.
"""
from __future__ import annotations

import os
import math
from pathlib import Path
import tempfile
from typing import Mapping, Sequence

from cad.evaluation.candidate_selection import (
    Candidate, CandidateProblem, Selection, find_candidate_certificates, select_candidate,
)
from cad.evaluation.decision_trace import append_decision, write_attachment


def _certificate_status(reason: str) -> bool | None:
    # A verified listed-model certificate can exist even if a separate omitted
    # outcome correction cannot be established. Neither implies coverage.
    if reason in {'checked', 'omitted_loss_bound_missing'}:
        return True
    if reason in {'invalid_primal', 'invalid_dual'}:
        return False
    return None


def select_and_record(
    candidates: Sequence[Candidate], *, baseline_action: str,
    candidate_selection: str, trace_path: str | Path,
    instance_id: str, episode_id: str, decision_id: str,
    history, remaining_budget: int, uncertainty_model=None,
    timing_by_action: Mapping[str, Mapping] | None = None,
) -> Selection:
    """Check witnesses, propose an action and append one record per candidate.

    The JSONL records and content-addressed attachments are relative to the
    parent of ``trace_path``. On an empty candidate set, one fallback record is
    written. Durations are caller-provided; unknown values are null. Nonempty
    candidate sets and flow/action correspondence are caller obligations.
    ``execution_status`` is always ``not_executed``; a separate execution
    record must establish whether an action actually ran.

    All records are first serialized to a temporary file before the JSONL is
    appended. Use separate trace files for concurrent writers. Attachments are
    immutable by digest and may remain unreferenced after an error.
    """
    for label, value in (('instance_id', instance_id), ('episode_id', episode_id),
                         ('decision_id', decision_id)):
        if not isinstance(value, str) or not value:
            raise ValueError(f'{label} must be a nonempty string')
    if type(remaining_budget) is not int or remaining_budget < 0:
        raise ValueError('remaining_budget must be a nonnegative integer')
    if timing_by_action is None:
        timing_by_action = {}
    if not isinstance(timing_by_action, Mapping):
        raise ValueError('timing_by_action must be a mapping')
    items = tuple(candidates)
    if remaining_budget == 0 and items:
        raise ValueError('no action candidate can be proposed with zero budget')
    result = select_candidate(items, baseline_action=baseline_action,
                              candidate_selection=candidate_selection)
    if set(timing_by_action) - {candidate.action for candidate in items}:
        raise ValueError('timing supplied for an unknown action')
    for timing in timing_by_action.values():
        if not isinstance(timing, Mapping) or set(timing) - {
                'construction_time', 'solving_time', 'checking_time'}:
            raise ValueError('invalid per-action timing')
        for duration in timing.values():
            if duration is not None and (isinstance(duration, bool) or
                    not isinstance(duration, (int, float)) or
                    not math.isfinite(duration) or duration < 0):
                raise ValueError('durations must be nonnegative seconds or null')

    path = Path(trace_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    root = path.parent
    records = []
    for candidate, check in zip(items, result.checks, strict=True):
        if not isinstance(candidate.solver_status, str) or not candidate.solver_status:
            raise ValueError('solver_status must be a nonempty string')
        attachment = write_attachment(root / 'attachments', {
            'action': candidate.action, 'flow': candidate.flow,
            'primal': candidate.primal, 'dual': candidate.dual,
            'solver_status': candidate.solver_status, 'nominal': candidate.nominal,
            'omitted_mass': candidate.omitted_mass,
            'omitted_loss_mode': candidate.omitted_loss_mode,
            'omitted_baseline_reward_upper': candidate.omitted_baseline_reward_upper,
        }, trace_root=root)
        timing = timing_by_action.get(candidate.action, {})
        records.append({
            'instance_id': instance_id, 'episode_id': episode_id,
            'decision_id': decision_id, 'history': history,
            'remaining_budget': remaining_budget, 'candidate_action': candidate.action,
            'baseline_action': baseline_action, 'uncertainty_model': uncertainty_model,
            'frontier': attachment, 'primal_bound': check.upper,
            'dual_bound': check.listed_lower, 'certificate': attachment,
            'certificate_valid': _certificate_status(check.reason),
            'certificate_scope': 'listed_finite_model_only',
            'corrected_bound': check.lower, 'selected_action': result.action,
            'fallback_reason': result.fallback_reason,
            'solver_status': candidate.solver_status,
            'construction_time': timing.get('construction_time'),
            'solving_time': timing.get('solving_time'),
            'checking_time': timing.get('checking_time'),
            'candidate_check_reason': check.reason,
            'candidate_selection': candidate_selection,
            'selection_lower_bound': result.lower,
            'selection_optimality_gap': result.optimality_gap,
            'execution_status': 'not_executed',
        })

    if not records:
        records.append({
            'instance_id': instance_id, 'episode_id': episode_id,
            'decision_id': decision_id, 'history': history,
            'remaining_budget': remaining_budget, 'candidate_action': None,
            'baseline_action': baseline_action, 'uncertainty_model': uncertainty_model,
            'frontier': None, 'primal_bound': None, 'dual_bound': None,
            'certificate': None, 'certificate_valid': None,
            'certificate_scope': None,
            'corrected_bound': None, 'selected_action': result.action,
            'fallback_reason': result.fallback_reason, 'solver_status': 'not_run',
            'construction_time': None, 'solving_time': None, 'checking_time': None,
            'candidate_check_reason': 'no_candidate',
            'candidate_selection': candidate_selection,
            'selection_lower_bound': result.lower,
            'selection_optimality_gap': result.optimality_gap,
            'execution_status': 'not_executed',
        })

    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=root, delete=False) as stream:
            temporary = Path(stream.name)
        for record in records:
            append_decision(temporary, record)
        with path.open('ab') as stream:
            stream.write(temporary.read_bytes())
    finally:
        if temporary is not None and temporary.exists():
            os.unlink(temporary)
    return result


def search_select_and_record(problems: Sequence[CandidateProblem], *,
                             time_limit_seconds: float, backend=None, **trace_arguments) -> Selection:
    """Search supplied flows and record the checked proposal when explicitly called.

    The caller supplies the same keyword arguments as ``select_and_record``.
    This function invokes the existing solver. It neither generates candidates
    nor executes a selected action; see the search function's per-candidate
    deadline and modelling obligations.
    """
    candidates = find_candidate_certificates(
        problems, baseline_action=trace_arguments['baseline_action'],
        candidate_selection=trace_arguments['candidate_selection'],
        time_limit_seconds=time_limit_seconds, backend=backend,
    )
    return select_and_record(candidates, **trace_arguments)
