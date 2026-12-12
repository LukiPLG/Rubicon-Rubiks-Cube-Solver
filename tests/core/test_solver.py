import random

import pytest

from RPI.domain import Cube, CubeValidator, InvalidCubeError, LogicalFaceOffsets, MoveSequence
from RPI.planning import GripperAlignmentPlanner, SideRotationPlanner
from RPI.solver import (KociembaAdapter, RubiksSolver, Scrambler, SolverError,
                        SolverUnavailableError)
from reference import replay


def test_seeded_scrambles_replay_without_mutation_or_global_rng_changes():
    random.seed(123)
    rng_before = random.getstate()
    cube = Cube.solved()
    generator = Scrambler(seed=891, length=50)
    record = generator.record(cube)
    assert record.moves == generator.generate(cube) == generator.plan(cube)
    assert record.seed == 891 and record.generator_version == "random-moves-v1"
    assert len(record.moves) == 50
    assert all(a.face != b.face for a, b in zip(record.moves.moves, record.moves.moves[1:]))
    assert random.getstate() == rng_before
    assert CubeValidator().validate(cube.apply(record.moves)).valid
    assert cube.apply(record.moves).apply(record.moves.inverse()) == cube
    assert cube.is_solved and cube.revision == 0
    assert len(Scrambler(length=0).plan(cube)) == 0


@pytest.mark.parametrize("options", ({"length": -1}, {"length": True}, {"length": 1.5},
                                    {"seed": True}, {"seed": "42"}))
def test_invalid_scrambler_settings_rejected(options):
    with pytest.raises(ValueError):
        Scrambler(**options)


def test_injected_solver_receives_canonical_cube_and_is_replayed():
    cube = Cube.solved().apply(MoveSequence.parse("U R2 F'"))
    calls = []

    def backend(text):
        calls.append(text)
        return "F R2 U'"

    solution = RubiksSolver(KociembaAdapter(backend)).generate_solution(cube)
    assert calls == [cube.to_facelets()]
    assert cube.apply(solution).is_solved
    assert "".join(replay(str(solution), cube.to_facelets())[0]) == Cube.solved().to_facelets()


@pytest.mark.parametrize("answer", ("", "R", "x U", "U2'", None, 123))
def test_bad_backend_solutions_rejected(answer):
    cube = Cube.solved().apply(MoveSequence.parse("F"))
    with pytest.raises(SolverError):
        RubiksSolver(KociembaAdapter(lambda _: answer)).plan(cube)


def test_backend_failure_preserves_cause():
    def backend(_):
        raise ValueError("backend failure")

    with pytest.raises(SolverError) as raised:
        KociembaAdapter(backend).solve(Cube.solved().apply(MoveSequence.parse("U")).to_facelets())
    assert isinstance(raised.value.__cause__, ValueError)


@pytest.mark.parametrize("depth", (0, 25, True, 1.5))
def test_invalid_solver_depth_rejected(depth):
    with pytest.raises(ValueError):
        KociembaAdapter(max_depth=depth)


def test_backend_cannot_exceed_configured_length_bound():
    cube = Cube.solved().apply(MoveSequence.parse("U"))
    with pytest.raises(SolverError, match="length bound"):
        KociembaAdapter(lambda _: "R R R R U'", max_depth=1).solve(cube.to_facelets())


def test_optional_dependency_failure_is_explicit_and_solved_state_needs_none(monkeypatch):
    def unavailable(_):
        raise ImportError("intentionally absent backend")

    monkeypatch.setattr("RPI.solver.kociemba.import_module", unavailable)
    assert len(RubiksSolver().plan(Cube.solved())) == 0
    with pytest.raises(SolverUnavailableError):
        RubiksSolver().plan(Cube.solved().apply(MoveSequence.parse("U")))


def test_illegal_input_is_rejected_before_backend_and_other_planners():
    labels = list(Cube.solved().labels)
    labels[5], labels[10] = labels[10], labels[5]  # One flipped UR edge.
    illegal = Cube(labels)
    calls = []
    with pytest.raises(InvalidCubeError):
        RubiksSolver(KociembaAdapter(lambda text: calls.append(text))).plan(illegal)
    assert not calls
    with pytest.raises(InvalidCubeError):
        Scrambler().plan(illegal)
    with pytest.raises(InvalidCubeError):
        GripperAlignmentPlanner().plan(illegal, LogicalFaceOffsets.zero())
    with pytest.raises(InvalidCubeError):
        SideRotationPlanner().compile_logical(illegal, MoveSequence())


def test_replaceable_domain_backend_is_also_checked():
    class BadAdapter:
        def solve(self, _):
            return MoveSequence()

    with pytest.raises(SolverError):
        RubiksSolver(BadAdapter()).plan(Cube.solved().apply(MoveSequence.parse("F")))


@pytest.mark.solver
def test_real_kociemba_solves_published_and_seeded_states_with_independent_replay():
    pytest.importorskip("kociemba")
    cubes = [Cube.from_facelets("DRLUUBFBRBLURRLRUBLRDDFDLFUFUFFDBRDUBRUFLLFDDBFLUBLRBD")]
    cubes += [Cube.solved().apply(Scrambler(seed=seed).plan(Cube.solved())) for seed in range(12)]
    solver = RubiksSolver()
    for cube in cubes:
        moves = solver.plan(cube)
        expected, _ = replay(str(moves), cube.to_facelets())
        assert "".join(expected) == Cube.solved().to_facelets()
        assert cube.apply(moves).is_solved


@pytest.mark.solver
def test_hand_scrambled_input_solve_then_four_side_release():
    pytest.importorskip("kociemba")
    solver = RubiksSolver()
    alignment = GripperAlignmentPlanner()
    for scramble in ("U", "R", "F U R2 D' L B2"):
        # Hand scrambling precedes insertion: grippers start up independently.
        inserted = Cube.solved().apply(MoveSequence.parse(scramble))
        offsets = LogicalFaceOffsets.zero()
        solution = solver.plan(inserted)
        solved = inserted.apply(solution)
        offsets = offsets.after(solution)
        release = alignment.plan(solved, offsets)
        assert solved.apply(release).is_solved
        assert offsets.after(release).sides_aligned
        actual, _ = replay(str(solution.then(release)), inserted.to_facelets())
        assert "".join(actual) == Cube.solved().to_facelets()
