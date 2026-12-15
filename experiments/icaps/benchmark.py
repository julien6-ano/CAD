"""Construct restricted, explicitly synthetic fixed-order benchmark inputs.

This generator is never invoked by the planning CLI. It targets the existing
frontier compiler, not the paper's full adaptive-policy model. The reported
frontier width is measured from the constructed blocks, not merely requested.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import random

from cad.evaluation.frontier_overlap_certificate import Action, Block, Outcome


@dataclass(frozen=True)
class Benchmark:
    blocks: tuple[Block, ...]
    weights: dict[str, int]
    initial: frozenset[tuple[str, str]]
    budget: int
    constraints: tuple[tuple, ...]
    nominal_marginals: tuple[tuple[Fraction, ...], ...]
    dependence: str
    outside_support_worlds: tuple[tuple[Outcome, ...], ...]
    metadata: dict


def _frontier_width(blocks: tuple[Block, ...], initial: frozenset) -> int:
    """Reproduce the compiler's entity-boundary definition without compiling."""
    mentions = []
    for block in blocks:
        entities = {a.target for a in block.actions}
        entities.update(entity for world in block.worlds for outcome in world
                        for entity, _origin in outcome.facts)
        mentions.append(entities)
    prior = {entity for entity, _origin in initial}
    widths = []
    for index in range(len(blocks) + 1):
        future = set().union(*mentions[index:]) if index < len(blocks) else set()
        widths.append(len(prior & future))
        if index < len(blocks):
            prior |= mentions[index]
    return max(widths, default=0)


def generate(*, seed: int, budget: int, block_count: int, worlds_per_block: int,
             frontier_width: int, overlap: str, dependence: str,
             uncertainty: str) -> Benchmark:
    """Build a finite benchmark with an exact uniform nominal marginal.

    This restricted constructor uses an initially known root in every block,
    so width zero is unsupported, and requires at least two blocks and worlds.
    Local/world dependence refers to the separate true-world sampler below;
    nominal marginal intervals remain valid for all three dependence choices.
    The outside-support world is a labelled test response, not an observation.
    """
    for name, value, minimum in (('seed', seed, 0), ('budget', budget, 1),
                                 ('block_count', block_count, 2),
                                 ('worlds_per_block', worlds_per_block, 2),
                                 ('frontier_width', frontier_width, 1)):
        if type(value) is not int or value < minimum:
            raise ValueError(f'{name} must be an integer >= {minimum}')
    if overlap not in ('low', 'medium', 'high'):
        raise ValueError('unsupported overlap')
    if dependence not in ('independent', 'local', 'global'):
        raise ValueError('unsupported dependence')
    if uncertainty not in ('exact', 'low', 'medium', 'high'):
        raise ValueError('unsupported uncertainty')
    rng = random.Random(seed)
    initial = frozenset({('root', 'seed')})
    weights = {'root': 0}
    anchors = [f'anchor_{j}' for j in range(frontier_width - 1)]
    weights.update({name: 0 for name in anchors})
    shared_count = {'low': 0, 'medium': 1, 'high': 2}[overlap]
    blocks = []
    outside = []
    for i in range(block_count):
        permit = f'b{i}_permit'
        weights[permit] = 0
        # The second action becomes eligible only after the first delivers its
        # permit. In the reverse order it is skipped; there is no lookahead.
        actions = (Action(f'b{i}_a', 'root', 'seed'), Action(f'b{i}_b', permit, 'observed'))
        worlds = []
        for wi in range(worlds_per_block):
            item_a, item_b = f'b{i}_w{wi}_a', f'b{i}_w{wi}_b'
            shared = [f'b{i}_w{wi}_shared{j}' for j in range(shared_count)]
            for name in (item_a, item_b, *shared):
                weights[name] = 1
            first = {(item_a, 'observed'), (permit, 'observed'), *((name, 'observed') for name in shared)}
            second = {(item_b, 'observed'), *((name, 'observed') for name in shared)}
            # All anchors occur in every block, so retained boundary width is known.
            first.update((name, 'anchor') for name in anchors)
            worlds.append((Outcome(False, frozenset(first)), Outcome(False, frozenset(second))))
        order = tuple(action.name for action in actions)
        if rng.randrange(2):
            order = tuple(reversed(order))
        blocks.append(Block(actions, tuple(worlds), order, tuple(reversed(order))))
        missing = f'b{i}_outside_support'
        weights[missing] = 1
        outside.append((Outcome(False, frozenset({(missing, 'observed')})), Outcome(False, frozenset())))
    blocks = tuple(blocks)
    measured = _frontier_width(blocks, initial)
    if measured != frontier_width:
        raise ValueError(f'requested width {frontier_width} but constructed width {measured}')
    probability = Fraction(1, worlds_per_block)
    radius = {'exact': Fraction(0), 'low': Fraction(1, 20),
              'medium': Fraction(1, 10), 'high': Fraction(1, 5)}[uncertainty]
    lo, hi = max(Fraction(0), probability - radius), min(Fraction(1), probability + radius)
    marginal_rows = tuple((({j: 1}, '>=', lo), ({j: 1}, '<=', hi))
                          for j in range(worlds_per_block))
    rows = tuple(tuple(row for pair in marginal_rows for row in pair) for _ in blocks)
    nominal = tuple(tuple(probability for _ in range(worlds_per_block)) for _ in blocks)
    measured_overlap = tuple(tuple(len({entity for entity, _ in world[0].facts} &
                                           {entity for entity, _ in world[1].facts})
                                   for world in block.worlds) for block in blocks)
    # Analytical probability of equal successive world indices under the
    # configured joint law; not an estimate from sampled trajectories.
    equal_probability = {'independent': probability,
                         'local': Fraction(3, 4) + probability / 4,
                         'global': Fraction(1)}[dependence]
    return Benchmark(blocks, weights, initial, budget, rows, nominal, dependence,
                     tuple(outside), {'seed': seed, 'synthetic': True,
                     'requested_frontier_width': frontier_width,
                     'measured_frontier_width': measured,
                     'measured_overlap_by_block_and_world': measured_overlap,
                     'adjacent_equal_index_probability': str(equal_probability),
                     'eligibility': 'second action requires permit delivered by first',
                     'dependence': dependence, 'uncertainty': uncertainty,
                     'scope': 'two fixed orders; no adaptive-policy implementation'})


def sample_true_world_indices(benchmark: Benchmark, seed: int) -> tuple[int, ...]:
    """Sample a joint world with uniform marginals and the declared dependence.

    'local' is a Markov copy/reset law; 'global' shares one latent index.
    This method performs no source requests, policy execution, or LP solve.
    """
    if type(seed) is not int or seed < 0:
        raise ValueError('seed must be a nonnegative integer')
    rng = random.Random(seed)
    count = len(benchmark.blocks[0].worlds)
    previous = rng.randrange(count)
    result = [previous]
    for _ in benchmark.blocks[1:]:
        if benchmark.dependence == 'independent':
            previous = rng.randrange(count)
        elif benchmark.dependence == 'local':
            previous = previous if rng.randrange(4) else rng.randrange(count)
        result.append(previous)
    return tuple(result)
