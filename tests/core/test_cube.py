from dataclasses import FrozenInstanceError
import random

import pytest

from RPI.domain import (CUBE_CONVENTION, Cube, CubeState, CubeValidator, Face,
                        FaceletIndex, FACES, LogicalMove, MovePlanner, MoveSequence)
from RPI.domain.permutations import IDENTITY, permute, permutation_for
from reference import replay


def test_canonical_frame_and_facelet_coordinates():
    assert CUBE_CONVENTION == "URFDLB-v1"
    assert CubeState is Cube
    assert Cube.solved().to_facelets() == "UUUUUUUUURRRRRRRRRFFFFFFFFFDDDDDDDDDLLLLLLLLLBBBBBBBBB"
    for i in range(54):
        index = FaceletIndex(i)
        assert FaceletIndex.parse(str(index)) == index
        assert FaceletIndex.at(index.face, index.row, index.column) == index
        assert index.is_center == (i % 9 == 4)
        assert Cube.solved()[index] == index.face
    assert Face.U.opposite == Face.D
    assert Face.R.opposite == Face.L
    assert Face.F.opposite == Face.B
    assert Face.U.normal == (0, 1, 0)
    assert Face.R.normal == (1, 0, 0)
    assert Face.F.normal == (0, 0, 1)
    assert Face.U.down == (0, 0, 1)
    assert Face.B.right == (-1, 0, 0)
    assert Face.R.right == (0, 0, -1)


@pytest.mark.parametrize("face", FACES)
@pytest.mark.parametrize("turns", (1, 2, 3))
def test_each_turn_matches_independent_sticker_ids(face, turns):
    move = LogicalMove(face, turns)
    expected, _ = replay(str(move))
    assert permute(IDENTITY, move) == expected
    assert sorted(expected) == list(range(54))
    assert all(expected[i] == i for i in range(4, 54, 9))
    assert Cube.solved().turn(move).to_facelets() == "".join(replay(str(move), Cube.solved().to_facelets())[0])


def test_long_sequence_and_inverse_agree_with_reference():
    rng = random.Random(97)
    sequence = MoveSequence(tuple(LogicalMove(rng.choice(FACES), rng.randint(1, 3)) for _ in range(300)))
    expected, _ = replay(str(sequence), Cube.solved().labels)
    initial = Cube.solved()
    result = sequence.transform(initial)
    assert result.labels == expected
    assert result.revision == 300
    assert initial.revision == 0 and initial.is_solved
    assert result.apply(sequence.inverse()) == initial
    assert result.apply(sequence.inverse()).revision == 600
    permutation = permutation_for(sequence)
    identities, _ = replay(str(sequence))
    for source, dest in enumerate(permutation):
        assert identities[dest] == source


@pytest.mark.parametrize("face", FACES)
def test_four_turns_restore_labels_but_advance_revision(face):
    initial = Cube.solved()
    result = initial.apply(MoveSequence((LogicalMove(face),) * 4))
    assert result == initial
    assert result.revision == 4


def test_immutable_value_objects_and_no_aliases():
    labels = list(Cube.solved().labels)
    cube = Cube(labels)
    labels[0] = Face.B
    assert cube.is_solved
    moves = [LogicalMove(Face.U)]
    sequence = MoveSequence(moves)
    moves.clear()
    assert len(sequence) == 1
    with pytest.raises(FrozenInstanceError):
        cube.revision = 10
    with pytest.raises(FrozenInstanceError):
        sequence.moves = ()


def test_notation_composition_and_simplification():
    sequence = MoveSequence.parse(" R R U U' R2 F F F  B2 B2 ")
    simplified = sequence.simplified()
    assert str(simplified) == "F'"
    assert Cube.solved().apply(sequence) == Cube.solved().apply(simplified)
    assert replay(str(sequence))[1] == replay(str(simplified))[1]
    assert sequence.quarter_turn_metric == 13
    assert not len(MoveSequence.parse(""))
    assert str(MoveSequence.parse("R").then(MoveSequence.parse("U2"))) == "R U2"
    assert str(MoveSequence.parse("U R2 F'").inverse()) == "F R2 U'"


@pytest.mark.parametrize("token", ("u", "U3", "U2'", "Rw", "M", "x", "U R", "", "R’", None, 1))
def test_invalid_notation_rejected(token):
    with pytest.raises((TypeError, ValueError)):
        LogicalMove.parse(token)


@pytest.mark.parametrize("value", (True, -1, 54, 1.0, "U1"))
def test_invalid_indices_rejected(value):
    with pytest.raises(ValueError):
        FaceletIndex(value)


@pytest.mark.parametrize("turns", (0, 4, -1, True, 1.0, None))
def test_invalid_turns_rejected(turns):
    with pytest.raises(ValueError):
        LogicalMove(Face.U, turns)


def test_invalid_cube_shape_and_api_inputs_rejected():
    for text in ("", "U" * 53, "U" * 55, "X" * 54):
        with pytest.raises(ValueError):
            Cube.from_facelets(text)
    for revision in (-1, True, 1.0):
        with pytest.raises(ValueError):
            Cube(Cube.solved().labels, revision)
    with pytest.raises(TypeError):
        Cube.solved().apply("U")
    with pytest.raises(TypeError):
        MoveSequence(("U",))
    with pytest.raises(TypeError):
        MovePlanner()
    assert CubeValidator().validate(Cube.solved()).valid
