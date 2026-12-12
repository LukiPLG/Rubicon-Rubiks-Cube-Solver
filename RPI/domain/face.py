"""URFDLB-v1: fixed robot frame, clockwise viewed from outside each face."""
from dataclasses import dataclass
from enum import Enum


class Face(str, Enum):
    U = "U"
    R = "R"
    F = "F"
    D = "D"
    L = "L"
    B = "B"

    @property
    def opposite(self) -> "Face":
        return FACES[(FACES.index(self) + 3) % 6]

    @property
    def normal(self):
        """Outward unit vector in the fixed x=R, y=U, z=F frame."""
        return _FRAME[self][0]

    @property
    def right(self):
        """Direction of increasing face-local column, looking at the face."""
        return _FRAME[self][1]

    @property
    def down(self):
        """Direction of increasing face-local row, looking at the face."""
        return _FRAME[self][2]


FACES = tuple(Face)
CUBE_CONVENTION = "URFDLB-v1"
SIDE_FACES = (Face.R, Face.F, Face.L, Face.B)
_FRAME = {
    Face.U: ((0, 1, 0), (1, 0, 0), (0, 0, 1)),
    Face.R: ((1, 0, 0), (0, 0, -1), (0, -1, 0)),
    Face.F: ((0, 0, 1), (1, 0, 0), (0, -1, 0)),
    Face.D: ((0, -1, 0), (1, 0, 0), (0, 0, -1)),
    Face.L: ((-1, 0, 0), (0, 0, 1), (0, -1, 0)),
    Face.B: ((0, 0, -1), (-1, 0, 0), (0, -1, 0)),
}


@dataclass(frozen=True, order=True)
class FaceletIndex:
    """Zero-based canonical position; face-local rows/columns are also zero-based."""

    value: int

    def __post_init__(self) -> None:
        if type(self.value) is not int or not 0 <= self.value < 54:
            raise ValueError("Facelet index must be an integer in 0..53")

    @classmethod
    def parse(cls, label: str) -> "FaceletIndex":
        if (not isinstance(label, str) or len(label) != 2
                or label[0] not in "URFDLB" or label[1] not in "123456789"):
            raise ValueError(f"Invalid facelet label: {label!r}")
        return cls(FACES.index(Face(label[0])) * 9 + int(label[1]) - 1)

    @classmethod
    def at(cls, face: Face, row: int, column: int) -> "FaceletIndex":
        if any(type(n) is not int or n not in range(3) for n in (row, column)):
            raise ValueError("Face-local row and column must be integers in 0..2")
        return cls(FACES.index(Face(face)) * 9 + row * 3 + column)

    @property
    def face(self) -> Face:
        return FACES[self.value // 9]

    @property
    def row(self) -> int:
        return self.value % 9 // 3

    @property
    def column(self) -> int:
        return self.value % 3

    @property
    def is_center(self) -> bool:
        return self.value % 9 == 4

    def __str__(self) -> str:
        return self.face.value + str(self.value % 9 + 1)
