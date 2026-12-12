"""Independent published numeric turns; never imports the production move model."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TURNS = json.loads((ROOT / "tests/scan_coverage/kociemba_reference.json").read_text())["quarter_turns"]


def replay(algorithm, initial=tuple(range(54))):
    state = tuple(initial)
    offsets = [0] * 6
    for token in algorithm.split():
        turns = {"": 1, "2": 2, "'": 3}[token[1:]]
        offsets["URFDLB".index(token[0])] += turns
        for _ in range(turns):
            dest = [None] * 54
            for source, target in enumerate(TURNS[token[0]]):
                dest[target] = state[source]
            state = tuple(dest)
    return state, tuple(n % 4 for n in offsets)
