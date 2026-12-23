import json
from pathlib import Path
import unittest

from RPI.domain.cube import Cube
from RPI.domain.face import FaceletIndex
from RPI.domain.moves import LogicalMove, MoveSequence
from RPI.scan.reconstruct import reconstruct

ROOT = Path(__file__).resolve().parents[2]
PLAN = json.loads((ROOT / 'config/scan/ufr-corner.simulated.json').read_text())
COLORS = dict(zip('URFDLB', ('white', 'red', 'green', 'yellow', 'orange', 'blue')))


def samples(cube):
    state = cube
    result = []
    for step in PLAN['steps']:
        for move in step['moves_before_capture']:
            state = state.turn(LogicalMove(**move))
        result.append({sample: {'color': COLORS[state[FaceletIndex.parse(pos)].value]}
                       for sample, pos in PLAN['view_contract']['sample_to_current_facelet'].items()})
    return result


class ScanTest(unittest.TestCase):
    def test_scrambled_cube_reconstruction(self):
        cube = Cube.solved().apply(MoveSequence.parse("R U2 F' L D B2"))
        result = reconstruct(PLAN, samples(cube), COLORS)
        self.assertEqual(result['status'], 'COMPLETE_UNVERIFIED')
        self.assertEqual(result['facelets'], cube.to_facelets())
        self.assertEqual(result['legality_issues'], [])

    def test_conflict_blocks_reconstruction(self):
        observed = samples(Cube.solved())
        observed[1]['R4']['color'] = 'blue'  # same initial R4 as the first frame
        result = reconstruct(PLAN, observed, COLORS)
        self.assertEqual(result['status'], 'INCOMPLETE')
        self.assertIn('R4', result['problems'])
        self.assertIsNone(result['facelets'])

    def test_wrong_mapping_rejected(self):
        plan = json.loads(json.dumps(PLAN))
        plan['steps'][1]['sample_to_initial_facelet']['U6'] = 'U6'
        with self.assertRaises(ValueError):
            reconstruct(plan, samples(Cube.solved()), COLORS)

    def test_missing_observations_rejected(self):
        with self.assertRaises(ValueError):
            reconstruct(PLAN, samples(Cube.solved())[:-1], COLORS)


if __name__ == '__main__':
    unittest.main()
