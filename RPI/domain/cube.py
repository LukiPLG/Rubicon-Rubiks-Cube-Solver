from __future__ import annotations

from dataclasses import dataclass, field
from typing import Tuple, Union

from .face import Face, FaceletIndex, FACES
from .moves import LogicalMove, MoveSequence
from .permutations import permute


@dataclass(frozen=True)
class Cube:
    """Immutable canonical labels, including registered (possibly hidden) centers.

    Construction checks shape/alphabet; CubeValidator checks physical possibility.
    Equality compares sticker labels. Revision is a logical planning counter, not
    evidence of physical execution. Shaft/face offsets are deliberately separate.
    """

    labels: Tuple[Face, ...]
    revision: int = field(default=0, compare=False)

    def __post_init__(self) -> None:
        labels = tuple(Face(label) for label in self.labels)
        if len(labels) != 54:
            raise ValueError("A cube requires exactly 54 canonical face labels")
        if type(self.revision) is not int or self.revision < 0:
            raise ValueError("Revision must be a nonnegative integer")
        object.__setattr__(self, "labels", labels)

    @classmethod
    def solved(cls) -> Cube:
        return cls(tuple(face for face in FACES for _ in range(9)))

    @classmethod
    def from_facelets(cls, facelets: str, *, revision: int = 0) -> Cube:
        if not isinstance(facelets, str):
            raise TypeError("Facelets must be a 54-character URFDLB string")
        return cls(tuple(facelets), revision)

    def to_facelets(self) -> str:
        return "".join(label.value for label in self.labels)

    @property
    def is_solved(self) -> bool:
        return self.labels == Cube.solved().labels

    def face(self, face: Face) -> Tuple[Face, ...]:
        start = FACES.index(Face(face)) * 9
        return self.labels[start:start + 9]

    def __getitem__(self, position: Union[FaceletIndex, int]) -> Face:
        index = position if isinstance(position, FaceletIndex) else FaceletIndex(position)
        return self.labels[index.value]

    def turn(self, move: LogicalMove) -> Cube:
        if not isinstance(move, LogicalMove):
            raise TypeError("Expected a LogicalMove")
        return Cube(permute(self.labels, move), self.revision + 1)

    def apply(self, sequence: MoveSequence) -> Cube:
        if not isinstance(sequence, MoveSequence):
            raise TypeError("Expected a MoveSequence")
        result = self
        for move in sequence:
            result = result.turn(move)
        return result


# Architecture vocabulary: both names denote the same immutable domain object.
CubeState = Cube
