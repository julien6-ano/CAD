"""Interfaces for policy implementations; no LPs or acquisitions are run here.

Unimplemented comparisons are deliberately listed as unavailable. A name in a
configuration is not evidence that the corresponding algorithm exists.
"""
from __future__ import annotations

from dataclasses import dataclass
import random
from typing import Protocol, Sequence


@dataclass(frozen=True)
class ActionScore:
    action: str
    immediate: float = 0.0
    nominal: float = 0.0


class Policy(Protocol):
    def choose(self, feasible: Sequence[ActionScore]) -> str | None: ...


class Playbook:
    """Use the caller's declared order of feasible actions."""
    def choose(self, feasible: Sequence[ActionScore]) -> str | None:
        return feasible[0].action if feasible else None


class RandomPolicy:
    def __init__(self, seed: int):
        if type(seed) is not int:
            raise ValueError('seed must be an integer')
        self._random = random.Random(seed)

    def choose(self, feasible: Sequence[ActionScore]) -> str | None:
        return self._random.choice(feasible).action if feasible else None


class Greedy:
    def choose(self, feasible: Sequence[ActionScore]) -> str | None:
        return max(feasible, key=lambda x: x.immediate).action if feasible else None


class Nominal:
    """Rank caller-supplied nominal continuation values; does not calculate them."""
    def choose(self, feasible: Sequence[ActionScore]) -> str | None:
        return max(feasible, key=lambda x: x.nominal).action if feasible else None


AVAILABLE = {'Random': RandomPolicy, 'Playbook': Playbook, 'Greedy': Greedy, 'Nominal': Nominal}
UNAVAILABLE = frozenset({'Separate', 'CAD-Full', 'CAD-World', 'CAD-Unconditioned',
                         'CAD-Independent', 'MOT', 'Oracle'})


def build_policy(name: str, *, seed: int = 0) -> Policy:
    if name in UNAVAILABLE:
        raise NotImplementedError(f'{name} has no integrated policy adapter in this release')
    if name not in AVAILABLE:
        raise ValueError(f'unknown policy: {name}')
    return RandomPolicy(seed) if name == 'Random' else AVAILABLE[name]()
