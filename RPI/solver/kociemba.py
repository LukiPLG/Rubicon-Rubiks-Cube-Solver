"""Optional Kociemba integration; the core has no mandatory solver dependency."""
from importlib import import_module
from typing import Callable, Optional, Protocol

from RPI.domain import Cube, CubeValidator, MovePlanner, MoveSequence


class SolverError(RuntimeError):
    pass


class SolverUnavailableError(SolverError):
    pass


class SolutionBackend(Protocol):
    def solve(self, facelets54: str) -> MoveSequence:
        ...


def _verify_solution(cube: Cube, moves: MoveSequence) -> MoveSequence:
    if not isinstance(moves, MoveSequence):
        raise SolverError("Solver backend must return a MoveSequence")
    if not cube.apply(moves).is_solved:
        raise SolverError("Backend returned moves that do not solve the input cube")
    return moves


class KociembaAdapter:
    """Canonical facelets -> verified logical moves, with a replaceable text backend.

    With no backend injected, lazily imports the optional kociemba package on an
    unsolved request. No import, constructor or solver call accesses hardware.
    """

    def __init__(self, backend: Optional[Callable[[str], str]] = None, *, max_depth: int = 24):
        if type(max_depth) is not int or not 1 <= max_depth <= 24:
            raise ValueError("max_depth must be an integer in 1..24")
        self._backend = backend
        self._max_depth = max_depth

    def solve(self, facelets54: str) -> MoveSequence:
        cube = Cube.from_facelets(facelets54)
        CubeValidator().require_valid(cube)
        if cube.is_solved:
            return MoveSequence()
        backend = self._backend
        if backend is None:
            try:
                module = import_module("kociemba")
            except ImportError as error:
                raise SolverUnavailableError(
                    "Install the optional solver dependency: pip install '.[solver]'"
                ) from error
            backend = lambda facelets: module.solve(facelets, max_depth=self._max_depth)
        try:
            text = backend(cube.to_facelets())
        except Exception as error:
            raise SolverError("Kociemba backend failed to produce a solution") from error
        try:
            moves = MoveSequence.parse(text)
        except (TypeError, ValueError) as error:
            raise SolverError("Backend returned invalid face-turn notation") from error
        if len(moves) > self._max_depth:
            raise SolverError("Backend exceeded the configured solution length bound")
        return _verify_solution(cube, moves)


class RubiksSolver(MovePlanner):
    def __init__(self, adapter: Optional[SolutionBackend] = None):
        self._adapter = adapter if adapter is not None else KociembaAdapter()
        self._validator = CubeValidator()

    def plan(self, cube: Cube) -> MoveSequence:
        self._validator.require_valid(cube)
        if cube.is_solved:
            return MoveSequence()
        return _verify_solution(cube, self._adapter.solve(cube.to_facelets()))

    def generate_solution(self, cube: Cube) -> MoveSequence:
        return self.plan(cube)
