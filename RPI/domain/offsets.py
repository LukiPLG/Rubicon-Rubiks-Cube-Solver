from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Optional, Tuple

from .face import Face, FACES, SIDE_FACES
from .moves import MoveSequence


class UnknownFaceOffset(ValueError):
    pass


@dataclass(frozen=True)
class LogicalFaceOffsets:
    """Registered logical quarter-turn offsets, independent of sticker labels.

    None means unknown. Arithmetic on known offsets is only a prediction; it
    neither registers a physical shaft nor upgrades physical state trust.
    """

    values: Tuple[Optional[int], ...]

    def __post_init__(self) -> None:
        values = tuple(self.values)
        if len(values) != 6 or any(v is not None and (type(v) is not int or v not in range(4))
                                   for v in values):
            raise ValueError("Expected six URFDLB offsets, each an integer in 0..3 or None")
        object.__setattr__(self, "values", values)

    @classmethod
    def unknown(cls) -> LogicalFaceOffsets:
        return cls((None,) * 6)

    @classmethod
    def zero(cls) -> LogicalFaceOffsets:
        """Explicit mathematical zero; calling this does not measure the robot."""
        return cls((0,) * 6)

    @classmethod
    def from_mapping(cls, offsets: Mapping[Face, Optional[int]]) -> LogicalFaceOffsets:
        normalized = {Face(face): value for face, value in offsets.items()}
        return cls(tuple(normalized.get(face) for face in FACES))

    def __getitem__(self, face: Face) -> Optional[int]:
        return self.values[FACES.index(Face(face))]

    def require_known(self, faces=FACES) -> None:
        missing = [Face(face).value for face in faces if self[face] is None]
        if missing:
            raise UnknownFaceOffset("Unknown logical face offsets: " + ", ".join(missing))

    @property
    def sides_aligned(self) -> bool:
        return all(self[face] == 0 for face in SIDE_FACES)

    def after(self, sequence: MoveSequence) -> LogicalFaceOffsets:
        if not isinstance(sequence, MoveSequence):
            raise TypeError("Expected a MoveSequence")
        result = list(self.values)
        for move in sequence:
            i = FACES.index(move.face)
            if result[i] is not None:
                result[i] = (result[i] + move.quarter_turns) % 4
        return LogicalFaceOffsets(tuple(result))
