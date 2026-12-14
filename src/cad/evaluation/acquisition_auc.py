"""Exact before-action acquisition AUC for acknowledged utility states.

This pure metric does not reconstruct states, determine ownership, establish
that a source response is complete, or decide whether a stop is valid.
"""
from fractions import Fraction


def before_action_auc(utilities, *, budget, confirmed_stop=False):
    """Return (1/B) sum W(K_t), t=0..B-1, for persistent evidence.

    ``utilities`` contains W(K_0), then one value after each acknowledged
    acquisition. If fewer than B acquisitions appear, the caller must declare
    a *confirmed* early stop. The last acknowledged state then persists to the
    budget horizon. An interrupted or missing trace must not be passed as a
    confirmed stop merely to obtain a number. Counts and exact rational weights
    are supported; this function cannot validate their provenance or the stop.
    """
    if type(budget) is not int or budget <= 0:
        raise ValueError('Budget must be a positive integer')
    if type(confirmed_stop) is not bool:
        raise ValueError('Stop status must be explicit')
    if not isinstance(utilities, (tuple, list)) or not 1 <= len(utilities) <= budget + 1:
        raise ValueError('Expected initial utility and at most budget outcomes')
    if any(type(x) not in {int, Fraction} or x < 0 for x in utilities):
        raise ValueError('Utilities must be nonnegative exact values')
    if any(a > b for a, b in zip(utilities, utilities[1:])):
        raise ValueError('Evidence utility must be nondecreasing')
    acquisitions = len(utilities) - 1
    if acquisitions < budget and not confirmed_stop:
        raise ValueError('Incomplete horizon requires a confirmed early stop')
    values = [Fraction(value) for value in utilities]
    # Complete traces include K_B, but K_B has no weight in this objective.
    # A confirmed stop pads with the last acknowledged state only up to B-1.
    observed = values[:budget]
    return (sum(observed, Fraction()) + values[-1] * (budget - len(observed))) / budget
