import random

import pytest

from RPI.domain import Cube, CubeValidator, FACES, FaceletIndex, InvalidCubeError, LogicalMove


def changed(updates):
    labels = list(Cube.solved().labels)
    for label, value in updates.items():
        labels[FaceletIndex.parse(label).value] = value
    return Cube(labels)


@pytest.mark.parametrize("cube,code", [
    (changed({"U5": "R", "R5": "U"}), "CENTER_MISMATCH"),
    (changed({"U1": "R"}), "COLOR_COUNT"),
    (changed({"U6": "R", "R2": "U"}), "EDGE_FLIP"),
    (changed({"U9": "F", "R1": "U", "F3": "R"}), "CORNER_TWIST"),
    (changed({"R1": "F", "F3": "R"}), "INVALID_CORNER"),
    (changed({"U6": "U", "R2": "F", "U8": "U", "F2": "R"}), "PERMUTATION_PARITY"),
    (changed({"R2": "F", "F8": "R"}), "DUPLICATE_EDGE"),
    (changed({"U9": "U", "R1": "B", "F3": "R", "D7": "D", "B9": "L", "L7": "F"}), "DUPLICATE_CORNER"),
    (changed({"U6": "F", "F2": "U"}), "INVALID_EDGE"),
])
def test_illegal_states_are_rejected_with_reason(cube, code):
    result = CubeValidator().validate(cube)
    assert not result.valid
    assert code in {issue.code for issue in result.issues}
    with pytest.raises(InvalidCubeError) as raised:
        result.require_valid()
    assert raised.value.result == result


def test_legal_turns_preserve_cubie_constraints():
    cube = Cube.solved()
    rng = random.Random(528)
    validator = CubeValidator()
    for _ in range(500):
        cube = cube.turn(LogicalMove(rng.choice(FACES), rng.randint(1, 3)))
        assert validator.validate(cube).valid


def test_compensated_corner_twists_and_edge_flips_are_legal():
    cube = changed({"U9": "F", "R1": "U", "F3": "R",
                    "U7": "F", "F1": "L", "L3": "U",
                    "U6": "R", "R2": "U", "U8": "F", "F2": "U"})
    assert CubeValidator().validate(cube).valid
