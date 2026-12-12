"""Exact integer geometry, independent of cameras, colors and motor bindings.

Permutations map old position -> new position. The cube net matches the numerical
reference at https://www.kociemba.org/math/CubeDefs.htm (tested independently).
"""
from types import MappingProxyType
from typing import Iterable, Tuple, TypeVar

from .face import FACES
from .moves import LogicalMove, MoveSequence

T = TypeVar("T")
IDENTITY = tuple(range(54))


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _clockwise(vector, axis):
    x, y, z = axis
    a, b, c = vector
    cross = (y * c - z * b, z * a - x * c, x * b - y * a)
    return tuple(_dot(vector, axis) * n - k for n, k in zip(axis, cross))


def _make_permutations():
    stickers = []
    for face in FACES:
        for cell in range(9):
            row, column = divmod(cell, 3)
            position = tuple(face.normal[j] + (column - 1) * face.right[j]
                             + (row - 1) * face.down[j] for j in range(3))
            stickers.append((position, face.normal))
    lookup = {sticker: index for index, sticker in enumerate(stickers)}
    result = {}
    for face in FACES:
        axis = face.normal
        quarter = tuple(lookup[(_clockwise(pos, axis), _clockwise(normal, axis))
                               if _dot(pos, axis) == 1 else (pos, normal)]
                        for pos, normal in stickers)
        permutation = IDENTITY
        for turns in (1, 2, 3):
            permutation = tuple(quarter[p] for p in permutation)
            result[LogicalMove(face, turns)] = permutation
    return MappingProxyType(result)


PERMUTATIONS = _make_permutations()


def permutation_for(sequence: MoveSequence) -> Tuple[int, ...]:
    """Return a full 54-sticker identity permutation, not just color equivalence."""
    result = IDENTITY
    for move in sequence:
        forward = PERMUTATIONS[move]
        result = tuple(forward[p] for p in result)
    return result


def permute(values: Iterable[T], move: LogicalMove) -> Tuple[T, ...]:
    values = tuple(values)
    if len(values) != 54:
        raise ValueError("Expected 54 facelet values")
    # Gather with the inverse forward map; handles arbitrary unique sticker IDs too.
    backward = PERMUTATIONS[move.inverse()]
    return tuple(values[backward[p]] for p in range(54))
