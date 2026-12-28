import json
from pathlib import Path
import unittest
import tempfile

from RPI.domain.cube import Cube
from RPI.domain.face import FaceletIndex
from RPI.domain.moves import LogicalMove, MoveSequence
from RPI.scan.reconstruct import reconstruct
from RPI.scan.facelet_format import facelet_string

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
        self.assertEqual(result['source'], 'camera')
        self.assertEqual(facelet_string(result['facelets']), cube.to_facelets())
        self.assertEqual({face: rows[1][1] for face, rows in result['facelets'].items()},
                         {face: face for face in 'URFDLB'})
        self.assertEqual(result['legality_issues'], [])
        manual_example = json.loads((ROOT / 'config/manual-scan.example.json').read_text())
        self.assertEqual(set(result), set(manual_example))

    def test_readable_camera_result_loads_in_solver(self):
        from tools.solve import load_scan
        cube = Cube.solved().apply(MoveSequence.parse("R U2 F'"))
        result = reconstruct(PLAN, samples(cube), COLORS)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'result.json'
            path.write_text(json.dumps(result, indent=2))
            loaded, source = load_scan(path)
        self.assertEqual(loaded, cube)
        self.assertEqual(source, 'camera-initial-state')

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
