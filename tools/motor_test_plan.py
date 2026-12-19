#!/usr/bin/env python3
"""Print historical test commands as an offline plan. No device I/O."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from RPI.communication.motor_test_plan import one_motor, single_motor_suite


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--motor", type=int, choices=range(1, 7))
    group.add_argument("--all", action="store_true")
    args = parser.parse_args()
    commands = one_motor(args.motor) if args.motor else single_motor_suite()
    print(json.dumps({"executed": False, "physical_qualification": "NONE",
                      "commands": [{"motor": m, "angle_degrees": a} for m, a in commands]}, indent=2))


if __name__ == "__main__":
    main()
