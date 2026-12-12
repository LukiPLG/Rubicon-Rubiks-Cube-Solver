from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator, TYPE_CHECKING, Tuple

from .face import Face

if TYPE_CHECKING:
    from .cube import Cube


@dataclass(frozen=True)
class LogicalMove:
    face: Face
    quarter_turns: int = 1

    def __post_init__(self) -> None:
        object.__setattr__(self, "face", Face(self.face))
        if type(self.quarter_turns) is not int or self.quarter_turns not in (1, 2, 3):
            raise ValueError("A logical move requires 1, 2 or 3 clockwise quarter turns")

    @classmethod
    def parse(cls, token: str) -> LogicalMove:
        if (not isinstance(token, str) or not token or token[0] not in "URFDLB"
                or token[1:] not in ("", "2", "'")):
            raise ValueError(f"Invalid move: {token!r}")
        return cls(Face(token[0]), {"": 1, "2": 2, "'": 3}[token[1:]])

    def inverse(self) -> LogicalMove:
        return LogicalMove(self.face, 4 - self.quarter_turns)

    def __str__(self) -> str:
        return self.face.value + {1: "", 2: "2", 3: "'"}[self.quarter_turns]


@dataclass(frozen=True)
class MoveSequence:
    moves: Tuple[LogicalMove, ...] = ()

    def __post_init__(self) -> None:
        moves = tuple(self.moves)
        if any(not isinstance(move, LogicalMove) for move in moves):
            raise TypeError("MoveSequence contains LogicalMove objects; use parse for text")
        object.__setattr__(self, "moves", moves)

    @classmethod
    def parse(cls, algorithm: str) -> MoveSequence:
        if not isinstance(algorithm, str):
            raise TypeError("Algorithm must be a string in standard face-turn notation")
        return cls(tuple(LogicalMove.parse(token) for token in algorithm.split()))

    def inverse(self) -> MoveSequence:
        return MoveSequence(tuple(move.inverse() for move in reversed(self.moves)))

    def then(self, other: MoveSequence) -> MoveSequence:
        if not isinstance(other, MoveSequence):
            raise TypeError("Expected a MoveSequence")
        return MoveSequence(self.moves + other.moves)

    def simplified(self) -> MoveSequence:
        """Combine adjacent same-face turns only. Changes intermediate states.

        Never apply across a scan capture or another required observation boundary.
        Logical offsets modulo four are preserved; physical paths are not certified.
        """
        result = []
        for move in self.moves:
            if result and result[-1].face == move.face:
                turns = (result.pop().quarter_turns + move.quarter_turns) % 4
                if turns:
                    result.append(LogicalMove(move.face, turns))
            else:
                result.append(move)
        return MoveSequence(tuple(result))

    def transform(self, cube: Cube) -> Cube:
        return cube.apply(self)

    @property
    def quarter_turn_metric(self) -> int:
        return sum(2 if move.quarter_turns == 2 else 1 for move in self.moves)

    def __iter__(self) -> Iterator[LogicalMove]:
        return iter(self.moves)

    def __len__(self) -> int:
        return len(self.moves)

    def __str__(self) -> str:
        return " ".join(map(str, self.moves))
