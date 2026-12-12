"""Sticker-preserving logical alignment; no mechanical trajectory qualification.

Promotes the independently replayed experiment's macro basis into the domain
layer. Search is over 2048 offset corrections, never over camera scan listings.
"""
from dataclasses import dataclass
from functools import lru_cache
import heapq
from itertools import product
from typing import Iterable, Tuple

from RPI.domain import (Cube, CubeValidator, FACES, SIDE_FACES, LogicalFaceOffsets,
                        MoveSequence)
from RPI.domain.permutations import IDENTITY, permutation_for

_ZERO = (0,) * 6


class UnreachableAlignment(ValueError):
    pass


@dataclass(frozen=True)
class _Macro:
    moves: MoveSequence
    delta: Tuple[int, ...]


def _add(a, b):
    return tuple((x + y) % 4 for x, y in zip(a, b))


def _correction(current, target):
    return tuple((t - c) % 4 for c, t in zip(current, target))


def _macro_library():
    sequences = []
    for target in FACES:
        a, b = ("U", "D") if target.value in "RL" else ("R", "L")
        block = f"{a} {b} {target.value}2 {a}' {b}' {target.value}"
        sequences.append(MoveSequence.parse(f"{block} {block}"))
    for a, b, c in (("U", "R", "F"), ("U", "F", "L"), ("U", "L", "B"),
                    ("U", "B", "R"), ("D", "R", "B")):
        sequence = MoveSequence.parse(" ".join([f"{a} {b} {c}2"] * 9))
        sequences.extend((sequence, sequence.inverse()))
    macros = []
    for sequence in sequences:
        delta = LogicalFaceOffsets.zero().after(sequence).values
        if permutation_for(sequence) != IDENTITY or sum(delta) % 2:
            raise RuntimeError("Invalid sticker-preserving alignment macro")
        macros.append(_Macro(sequence, delta))
    return tuple(macros)


@lru_cache(maxsize=1)
def _correction_table():
    """Minimum command count within the chosen macro basis, not global optimum."""
    macros = _macro_library()
    previous, costs = {_ZERO: None}, {_ZERO: 0}
    queue = [(0, _ZERO)]
    while queue:
        cost, current = heapq.heappop(queue)
        if costs[current] != cost:
            continue
        for index, macro in enumerate(macros):
            dest = _add(current, macro.delta)
            total = cost + len(macro.moves)
            if total < costs.get(dest, float("inf")):
                costs[dest] = total
                previous[dest] = (current, index)
                heapq.heappush(queue, (total, dest))
    if len(costs) != 2048:
        raise RuntimeError("Incomplete alignment correction basis")
    return macros, previous, costs


def _sequence_for(correction):
    macros, previous, _ = _correction_table()
    if correction not in previous:
        raise UnreachableAlignment("Sticker-preserving correction must have even total quarter-turn parity")
    chain = []
    node = correction
    while previous[node] is not None:
        node, macro_index = previous[node]
        chain.append(macros[macro_index].moves)
    return MoveSequence(tuple(move for sequence in reversed(chain) for move in sequence))


class GripperAlignmentPlanner:
    """Restore all stickers while making R/F/L/B offsets zero; U/D are free.

    Intermediate moves disturb the cube. Known side offsets are required; unknown
    U/D offsets remain unknown and do not block four-side release planning.
    """

    def plan(self, cube: Cube, offsets: LogicalFaceOffsets) -> MoveSequence:
        CubeValidator().require_valid(cube)
        offsets.require_known(SIDE_FACES)
        # Arbitrary U/D references for calculation; never physical registration.
        baseline = LogicalFaceOffsets(tuple(offsets[face] if face in SIDE_FACES else 0
                                            for face in FACES))
        targets = (LogicalFaceOffsets((u, 0, 0, d, 0, 0)) for u, d in product(range(4), repeat=2))
        return self.plan_to_any(cube, baseline, targets)

    def plan_exact(self, cube: Cube, current: LogicalFaceOffsets,
                   target: LogicalFaceOffsets) -> MoveSequence:
        CubeValidator().require_valid(cube)
        current.require_known()
        target.require_known()
        return _sequence_for(_correction(current.values, target.values))

    def plan_to_any(self, cube: Cube, current: LogicalFaceOffsets,
                    allowed_targets: Iterable[LogicalFaceOffsets]) -> MoveSequence:
        CubeValidator().require_valid(cube)
        current.require_known()
        _, _, costs = _correction_table()
        candidates = []
        for target in allowed_targets:
            target.require_known()
            correction = _correction(current.values, target.values)
            if correction in costs:
                candidates.append((costs[correction], target.values, correction))
        if not candidates:
            raise UnreachableAlignment("No allowed target has a reachable sticker-preserving correction")
        return _sequence_for(min(candidates)[2])
