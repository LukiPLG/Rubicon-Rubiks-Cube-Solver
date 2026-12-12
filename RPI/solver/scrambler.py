from dataclasses import dataclass
import random
from typing import Optional

from RPI.domain import Cube, CubeValidator, FACES, LogicalMove, MovePlanner, MoveSequence


@dataclass(frozen=True)
class ScrambleRecord:
    seed: Optional[int]
    generator_version: str
    moves: MoveSequence


class Scrambler(MovePlanner):
    """Seeded random-move scrambling; not uniform sampling of cube states.

    Save the actual listing as well as the seed for durable replay. Each call with
    an integer seed reproduces its listing without changing global random state.
    """

    GENERATOR_VERSION = "random-moves-v1"

    def __init__(self, *, seed: Optional[int] = None, length: int = 25):
        if seed is not None and type(seed) is not int:
            raise ValueError("seed must be an integer or None")
        if type(length) is not int or length < 0:
            raise ValueError("length must be a nonnegative integer")
        self.seed = seed
        self.length = length

    def plan(self, cube: Cube) -> MoveSequence:
        CubeValidator().require_valid(cube)
        rng = random.Random(self.seed)
        moves = []
        for _ in range(self.length):
            candidates = tuple(face for face in FACES if not moves or face != moves[-1].face)
            moves.append(LogicalMove(rng.choice(candidates), rng.randint(1, 3)))
        return MoveSequence(tuple(moves))

    def generate(self, cube: Cube) -> MoveSequence:
        return self.plan(cube)

    def record(self, cube: Cube) -> ScrambleRecord:
        return ScrambleRecord(self.seed, self.GENERATOR_VERSION, self.plan(cube))
