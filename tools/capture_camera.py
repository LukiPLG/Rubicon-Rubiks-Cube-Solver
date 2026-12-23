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
                        help="also save a brightness-normalized diagnostic JPEG beside the raw capture")
    parser.add_argument("--target-brightness", type=int, default=128,
                        help="target median luma for normalization, 1–254 (default 128)")
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error("output already exists")
    if not 1 <= args.target_brightness <= 254:
        parser.error("target brightness must be between 1 and 254")
    normalized = args.output.with_name(args.output.stem + ".normalized.jpg")
    if args.normalize_brightness:
        if normalized.exists() or normalized == args.output:
            parser.error("normalized output already exists")
        try:
            from PIL import Image
            from RPI.vision.brightness import normalize_brightness
        except ImportError:
            parser.error("Pillow is required for brightness normalization")
    try:
        port = args.port if args.port is not None else camera_port(args.config)
        result = capture_once(port, timeout=args.timeout)
        with args.output.open("xb") as output:
            output.write(result.jpeg)
        if args.normalize_brightness:
            with Image.open(io.BytesIO(result.jpeg)) as image:
                adjusted = normalize_brightness(image, args.target_brightness)
            with normalized.open("xb") as output:
                adjusted.save(output, format="JPEG", quality=95)
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"Camera capture failed: {exc}\n")
    print(json.dumps({
        "image": str(args.output),
        "bytes": len(result.jpeg),
        "protocol": result.protocol,
        "freshness": result.freshness,
        **({"normalized_image": str(normalized)} if args.normalize_brightness else {}),
    }, indent=2))


if __name__ == "__main__":
    main()
