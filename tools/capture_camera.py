#!/usr/bin/env python3
"""Capture one unverified diagnostic JPEG from the legacy ESP32 camera."""
import argparse
import io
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
    parser.add_argument("--normalize-brightness", action="store_true",
                        help="write the brightness-normalized image to --output")
    parser.add_argument("--target-brightness", type=int, default=128,
                        help="target median luma for normalization, 1–254 (default 128)")
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error("output already exists")
    if not 1 <= args.target_brightness <= 254:
        parser.error("target brightness must be between 1 and 254")
    if args.normalize_brightness:
        try:
            from PIL import Image
            from RPI.vision.brightness import normalize_brightness
        except ImportError:
            parser.error("Pillow is required for brightness normalization")
    try:
        port = args.port if args.port is not None else camera_port(args.config)
        result = capture_once(port, timeout=args.timeout)
        data = result.jpeg
        if args.normalize_brightness:
            with Image.open(io.BytesIO(result.jpeg)) as image:
                adjusted = normalize_brightness(image, args.target_brightness)
            buffer = io.BytesIO()
            adjusted.save(buffer, format="JPEG", quality=95)
            data = buffer.getvalue()
        with args.output.open("xb") as output:
            output.write(data)
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"Camera capture failed: {exc}\n")
    print(json.dumps({
        "image": str(args.output),
        "bytes": len(data),
        "protocol": result.protocol,
        "freshness": result.freshness,
        **({"brightness_normalized": True} if args.normalize_brightness else {}),
    }, indent=2))


if __name__ == "__main__":
    main()
