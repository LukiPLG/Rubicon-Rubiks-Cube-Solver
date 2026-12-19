#!/usr/bin/env python3
"""Capture one unverified diagnostic JPEG from the legacy ESP32 camera."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from RPI.vision.bench_camera import DEFAULT_CONFIG, camera_port, capture_once


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", help="override the camera port in config/camera.rubik-rpi.json")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="camera configuration file")
    parser.add_argument("--output", type=Path, required=True, help="new JPEG file path")
    parser.add_argument("--timeout", type=float, default=15, help="serial timeout in seconds")
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error("output already exists")
    try:
        port = args.port if args.port is not None else camera_port(args.config)
        result = capture_once(port, timeout=args.timeout)
        with args.output.open("xb") as output:
            output.write(result.jpeg)
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"Camera capture failed: {exc}\n")
    print(json.dumps({
        "image": str(args.output),
        "bytes": len(result.jpeg),
        "protocol": result.protocol,
        "freshness": result.freshness,
    }, indent=2))


if __name__ == "__main__":
    main()
