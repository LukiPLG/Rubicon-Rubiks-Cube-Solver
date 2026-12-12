"""Cube legality in the fixed frame; no physical-observation claims.

Numerical cubie membership/orientation convention:
https://www.kociemba.org/math/CubeDefs.htm
https://www.kociemba.org/math/cubielevel.htm
"""
from dataclasses import dataclass
from typing import Tuple

from .cube import Cube
from .face import FaceletIndex, FACES

_CORNER_LABELS = ("U9 R1 F3", "U7 F1 L3", "U1 L1 B3", "U3 B1 R3",
                  "D3 F9 R7", "D1 L9 F7", "D7 B9 L7", "D9 R9 B7")
_EDGE_LABELS = ("U6 R2", "U8 F2", "U4 L2", "U2 B2", "D6 R8", "D2 F8",
                "D4 L8", "D8 B8", "F6 R4", "F4 L6", "B6 L4", "B4 R6")
_CORNERS = tuple(tuple(FaceletIndex.parse(s).value for s in group.split())
                 for group in _CORNER_LABELS)
_EDGES = tuple(tuple(FaceletIndex.parse(s).value for s in group.split())
               for group in _EDGE_LABELS)
_CORNER_COLORS = tuple(tuple(s[0] for s in group.split()) for group in _CORNER_LABELS)
_EDGE_COLORS = tuple(tuple(s[0] for s in group.split()) for group in _EDGE_LABELS)


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    message: str


@dataclass(frozen=True)
class ValidationResult:
    issues: Tuple[ValidationIssue, ...] = ()

    @property
    def valid(self) -> bool:
        return not self.issues

    def require_valid(self) -> None:
        if not self.valid:
            raise InvalidCubeError(self)


class InvalidCubeError(ValueError):
    def __init__(self, result: ValidationResult):
        self.result = result
        super().__init__("; ".join(f"{issue.code}: {issue.message}" for issue in result.issues))


def _parity(permutation):
    return sum(a > b for i, a in enumerate(permutation) for b in permutation[i + 1:]) % 2


def _decode(labels, slots, colors):
    permutation, orientations = [], []
    for group in slots:
        observed = tuple(labels[index] for index in group)
        matches = [(piece, orientation) for piece, home in enumerate(colors)
                   for orientation in range(len(group))
                   if all(observed[(orientation + k) % len(group)] == home[k]
                          for k in range(len(group)))]
        if len(matches) != 1:
            return None
        piece, orientation = matches[0]
        permutation.append(piece)
        orientations.append(orientation)
    return permutation, orientations


class CubeValidator:
    def validate(self, cube: Cube) -> ValidationResult:
        if not isinstance(cube, Cube):
            raise TypeError("Expected a Cube")
        issues = []
        for face in FACES:
            if cube.labels.count(face) != 9:
                issues.append(ValidationIssue("COLOR_COUNT", f"Expected nine {face.value} labels"))
            if cube.face(face)[4] != face:
                issues.append(ValidationIssue("CENTER_MISMATCH", f"Center of {face.value} is incorrect"))
        if issues:
            return ValidationResult(tuple(issues))

        corners = _decode(cube.labels, _CORNERS, _CORNER_COLORS)
        edges = _decode(cube.labels, _EDGES, _EDGE_COLORS)
        for name, decoded, count, modulus in (("CORNER", corners, 8, 3), ("EDGE", edges, 12, 2)):
            if decoded is None:
                issues.append(ValidationIssue(f"INVALID_{name}", f"Unrecognized or mirrored {name.lower()}"))
            elif len(set(decoded[0])) != count:
                issues.append(ValidationIssue(f"DUPLICATE_{name}", f"Each {name.lower()} must occur once"))
            elif sum(decoded[1]) % modulus:
                code = "CORNER_TWIST" if name == "CORNER" else "EDGE_FLIP"
                issues.append(ValidationIssue(code, f"{name.title()} orientation sum must be 0 modulo {modulus}"))
        if (corners is not None and edges is not None and len(set(corners[0])) == 8
                and len(set(edges[0])) == 12 and _parity(corners[0]) != _parity(edges[0])):
            issues.append(ValidationIssue("PERMUTATION_PARITY", "Corner and edge permutation parity differ"))
        return ValidationResult(tuple(issues))

    def require_valid(self, cube: Cube) -> None:
        self.validate(cube).require_valid()
