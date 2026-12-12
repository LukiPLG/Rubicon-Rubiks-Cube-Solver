from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Tuple

from RPI.domain import CUBE_CONVENTION, Cube, CubeValidator, MoveSequence


class StalePlanError(ValueError):
    pass


@dataclass(frozen=True)
class LogicalPlan:
    """Immutable prediction with explicit capture boundaries, never a dispatch API.

    The starting labels AND revision must match. Revision is a local logical
    counter; the future executor must additionally enforce session/trust identity.
    """

    start_cube: Cube
    moves: MoveSequence
    capture_after: Tuple[int, ...] = ()

    def __post_init__(self) -> None:
        CubeValidator().require_valid(self.start_cube)
        if not isinstance(self.moves, MoveSequence):
            raise TypeError("Expected a MoveSequence")
        captures = tuple(self.capture_after)
        if (any(type(n) is not int or not 0 <= n <= len(self.moves) for n in captures)
                or tuple(sorted(set(captures))) != captures):
            raise ValueError("Capture boundaries must be strictly increasing completed-move counts")
        object.__setattr__(self, "capture_after", captures)

    @property
    def cube_convention(self) -> str:
        return CUBE_CONVENTION

    @property
    def start_revision(self) -> int:
        return self.start_cube.revision

    def transform(self, cube: Cube) -> Cube:
        if cube != self.start_cube or cube.revision != self.start_revision:
            raise StalePlanError("Plan input labels or revision no longer match")
        return cube.apply(self.moves)


class SideRotationPlanner:
    """Compile supplied face turns without remapping faces or moving boundaries.

    This is not whole-cube rotation. Physical harness alignment is provided by
    GripperAlignmentPlanner; motor translation belongs to CommandTransmitter.
    """

    def compile_logical(self, cube: Cube, sequence: MoveSequence, *,
                        capture_after: Iterable[int] = ()) -> LogicalPlan:
        return LogicalPlan(cube, sequence, tuple(capture_after))
