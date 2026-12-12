from itertools import product
import json

import pytest

from RPI.domain import (Cube, Face, FaceletIndex, FACES, LogicalFaceOffsets, LogicalMove, MoveSequence,
                        SIDE_FACES, UnknownFaceOffset)
from RPI.domain.permutations import permute
from RPI.planning import (GripperAlignmentPlanner, LogicalPlan, SideRotationPlanner,
                          StalePlanError, UnreachableAlignment)
from reference import ROOT, replay


def test_logical_plan_preserves_capture_boundaries_and_rejects_stale_inputs():
    cube = Cube.solved()
    sequence = MoveSequence.parse("U U R2 R2")
    plan = SideRotationPlanner().compile_logical(cube, sequence, capture_after=(0, 1, 2, 4))
    assert plan.moves == sequence
    assert str(plan.moves) == "U U R2 R2"
    assert plan.capture_after == (0, 1, 2, 4)
    assert plan.transform(cube) == cube.apply(sequence)
    for stale in (cube.apply(MoveSequence.parse("F")), cube.apply(MoveSequence.parse("U U U U"))):
        with pytest.raises(StalePlanError):
            plan.transform(stale)
    with pytest.raises(StalePlanError):
        plan.transform(Cube(cube.apply(MoveSequence.parse("F")).labels, 0))


@pytest.mark.parametrize("captures", ((-1,), (2,), (True,), (0, 0), (1, 0), (0.0,)))
def test_invalid_capture_boundaries_rejected(captures):
    with pytest.raises(ValueError):
        LogicalPlan(Cube.solved(), MoveSequence.parse("U"), captures)


def test_existing_static_scan_routes_match_core_without_regeneration():
    config = json.loads((ROOT / "config/scan/ufr-corner.simulated.json").read_text())
    original = Cube.solved().apply(MoveSequence.parse("R U2 F' L B D2 R' F2 U"))
    cube = original
    identities = tuple(range(54))
    seen = set()
    listing = MoveSequence()
    for step in config["steps"]:
        moves = MoveSequence(tuple(LogicalMove(
            move["face"], move["quarter_turns"]) for move in step["moves_before_capture"]))
        listing = listing.then(moves)
        cube = cube.apply(moves)
        for move in moves:
            identities = permute(identities, move)
        for sample, initial in step["sample_to_initial_facelet"].items():
            position = config["view_contract"]["sample_to_current_facelet"][sample]
            assert cube[FaceletIndex.parse(position)] == original[FaceletIndex.parse(initial)]
            assert identities[FaceletIndex.parse(position).value] == FaceletIndex.parse(initial).value
            seen.add(initial)
    restore = MoveSequence(tuple(LogicalMove(
        move["face"], move["quarter_turns"]) for move in config["restore_moves"]))
    assert len(seen) == 48
    assert cube.apply(restore) == original
    assert str(restore) == str(listing.inverse())


def test_offsets_are_separate_and_unknown_values_stay_unknown():
    cube = Cube.solved()
    algorithm = MoveSequence.parse("R L U2 R' L' U R L U2 R' L' U")
    assert cube.apply(algorithm) == cube
    assert LogicalFaceOffsets.zero().after(algorithm).values == (2, 0, 0, 0, 0, 0)
    partial = LogicalFaceOffsets.from_mapping({"R": 1, "F": 2, "L": 3, "B": 0})
    assert partial.after(algorithm)[Face.U] is None
    assert partial.after(algorithm)[Face.D] is None
    assert LogicalFaceOffsets.unknown().after(algorithm) == LogicalFaceOffsets.unknown()


def test_every_four_side_release_has_independently_verified_identity():
    planner = GripperAlignmentPlanner()
    cube = Cube.solved().apply(MoveSequence.parse("F' U2 B L D R2"))
    cases = {}
    for values in product(range(4), repeat=4):
        offsets = LogicalFaceOffsets.from_mapping(dict(zip(SIDE_FACES, values)))
        moves = planner.plan(cube, offsets)
        stickers, delta = replay(str(moves))
        assert stickers == tuple(range(54))
        assert offsets.after(moves).sides_aligned
        assert offsets.after(moves)[Face.U] is None
        assert offsets.after(moves)[Face.D] is None
        assert cube.apply(moves) == cube
        cases[values] = delta
    # Same side plan must work for every possible actual U/D angle, including
    # those whose references are unavailable to the planner.
    for values in product(range(4), repeat=6):
        sides = tuple(values[FACES.index(face)] for face in SIDE_FACES)
        final = tuple((a + b) % 4 for a, b in zip(values, cases[sides]))
        assert all(final[FACES.index(face)] == 0 for face in SIDE_FACES)


def test_exact_alignment_reachability_and_stickers_for_all_4096_offsets():
    planner = GripperAlignmentPlanner()
    for values in product(range(4), repeat=6):
        current = LogicalFaceOffsets(values)
        if sum(values) % 2:
            with pytest.raises(UnreachableAlignment):
                planner.plan_exact(Cube.solved(), current, LogicalFaceOffsets.zero())
        else:
            moves = planner.plan_exact(Cube.solved(), current, LogicalFaceOffsets.zero())
            stickers, delta = replay(str(moves))
            assert stickers == tuple(range(54))
            assert all((a + b) % 4 == 0 for a, b in zip(values, delta))


def test_exact_nonzero_targets_and_allowed_target_selection():
    planner = GripperAlignmentPlanner()
    current = LogicalFaceOffsets((1, 0, 0, 0, 0, 0))
    target = LogicalFaceOffsets((0, 1, 0, 0, 0, 0))
    moves = planner.plan_exact(Cube.solved(), current, target)
    assert current.after(moves) == target
    assert replay(str(moves))[0] == tuple(range(54))
    selected = planner.plan_to_any(Cube.solved(), current, (LogicalFaceOffsets.zero(), target, current))
    assert len(selected) == 0
    with pytest.raises(UnreachableAlignment):
        planner.plan_to_any(Cube.solved(), current, ())


def test_missing_side_registration_is_rejected_but_ud_is_free():
    planner = GripperAlignmentPlanner()
    for missing in SIDE_FACES:
        offsets = LogicalFaceOffsets.from_mapping({face: 0 for face in SIDE_FACES if face != missing})
        with pytest.raises(UnknownFaceOffset):
            planner.plan(Cube.solved(), offsets)
    for up, down in product((None, 0, 1, 2, 3), repeat=2):
        assert len(planner.plan(Cube.solved(), LogicalFaceOffsets((up, 0, 0, down, 0, 0)))) == 0


@pytest.mark.parametrize("values", ((0,) * 5, (0,) * 7, (True, 0, 0, 0, 0, 0),
                                    (4, 0, 0, 0, 0, 0), (0.0,) * 6))
def test_invalid_offset_values_rejected(values):
    with pytest.raises(ValueError):
        LogicalFaceOffsets(values)
