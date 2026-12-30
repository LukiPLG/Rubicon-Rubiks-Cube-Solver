# Camera development and diagnostics

## Components

| Entry point | Purpose |
| --- | --- |
| `tools/capture_camera.py` | One attended USB JPEG capture on the Pi |
| `tools/detect_colors.py` | Analyze a saved image using a named region profile |
| `RPI.vision.esp32_usb.capture` | Request a JPEG on a caller-owned serial connection |
| `RPI.vision.bench_camera.capture_once` | Acquire the cooperative bench lock and open/close the camera |
| `RPI.vision.colors.classify` | Classify regions in a Pillow image |

The legacy [ESP32 sketch](../../Assets/Kod/Obs%C5%82uga%20kamery/ESP32Camera/ESP32Camera.ino)
responds to `CAPTURE` with `IMG <length>` and JPEG bytes. The older Flask demo
in the same asset directory opens a hard-coded port at startup and has its own
protocol implementation. Avoid running it alongside these tools.

## Exposure and color tuning

The sketch's `CAMERA_*` constants are starting values, not a calibrated profile.
It reapplies fixed exposure, gain and a white-balance preset after every sensor
initialization; automatic exposure, secondary exposure control and automatic
gain are disabled. The fixed preset prevents automatic white-balance changes on
supported sensors. The sensor driver can clamp values, and numeric exposure and
gain units depend on the sensor, so evaluate actual images rather than assuming
the constants imply a particular shutter time or brightness. A rejected setting
causes `CAPTURE_ERROR` instead of returning an image with unknown settings.

Keep illumination, camera and cube geometry fixed. Under the attended review
procedure below, capture several raw images of the same stationary scene over
time, including white and colored stickers. Reduce `CAMERA_EXPOSURE` if whites
clip; increase it if images are too dark, then adjust `CAMERA_GAIN` if needed.
Select the fixed white-balance preset that best matches the lighting. Rebuild
after edits and compare the unnormalized images, including highlight clipping and
color consistency. Capture fresh labeled examples and recalibrate the color
profile after changing settings or lighting. These settings cannot prevent
overexposure from changing illumination or establish image freshness.

## Build and flash

Install `arduino-cli` and the Espressif `esp32:esp32` Arduino board package on
the host where the camera is connected. The script defaults to the XIAO ESP32S3
board, OPI PSRAM and hardware USB CDC; `--fqbn` overrides the board and options
if the installed package or hardware differs. Build without accessing hardware:

```sh
tools/flash-esp32-camera.sh --compile-only
```

Flashing resets the ESP32. First resolve the existing camera review below and
complete the workflow preflight, confirm the verified camera port and local
motion exclusion, and coordinate camera access. Then run on the bench host:

```sh
tools/flash-esp32-camera.sh --port /dev/serial/by-id/VERIFIED_CAMERA_ID
```

The script compiles into a temporary directory, then obtains the same host-local
cooperative bench lock used by the camera and motor tools for the upload. The
lock does not protect against nonparticipating programs or inhibit motion. It
does not identify the device or resolve an open review.

## Offline analysis

From the repository root, install the optional dependencies in a virtual environment.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[vision]'
```

To exercise the synthetic example, generate its matching 2×1 image
outside the repository.

```sh
.venv/bin/python -c 'from PIL import Image; im = Image.new("RGB", (2, 1)); im.putdata([(255,0,0),(0,0,255)]); im.save("/tmp/vision-example.png")'
.venv/bin/python tools/detect_colors.py /tmp/vision-example.png config/vision/example.simulated.json
```

The JSON output includes profile identity, image dimensions, per-region RGB means, nearest
distance and separation margin. `UNKNOWN` means the thresholds rejected a sample.
Profiles specify image dimensions, named RGB references, pixel boxes
`[left, top, right, bottom]` with exclusive right/bottom bounds, and measured
distance and margin limits. Real calibration needs labelled held-out images under
the actual lighting and camera settings. The example is synthetic.

## Attended camera capture

The [operator workflow](WORKFLOW.md) and [open camera review](../../validation/runs/20261212-esp32-first-frame/record.md)
apply before device access. The previous transfer timed out and exposure freshness
remains unverified. Establish local motion exclusion, exclusive ownership and
operator authorization for a bounded camera-only diagnostic first. Opening USB
serial may reset the ESP32. Verify the device identity locally. The cooperative
lock only coordinates participating processes and does not inhibit motors.

The default serial path comes from [camera.rubik-rpi.json](../../config/camera.rubik-rpi.json).
It records the last observed `/dev/ttyACM0` on Rubicon. Linux device numbering
can change after reconnecting. Verify the camera identity before use and update
the configuration to a stable `/dev/serial/by-id/...` path when available.
The configuration is uncommissioned.

```sh
.venv/bin/python tools/capture_camera.py --help
.venv/bin/python tools/capture_camera.py \
  --output /tmp/camera-check.jpg
```

Use `--port /dev/serial/by-id/VERIFIED_CAMERA_ID` for a temporary override or
`--config PATH` to select another version 1 camera configuration.

The command requests one image, emits JSON metadata and closes the port. It
refuses an existing output file. On a transfer failure, stop and preserve the
error for review. Avoid automatic retries. `--timeout` controls individual serial
operations. Every capture has `UNVERIFIED` freshness. A valid JPEG envelope cannot
establish optical freshness or physical pose. Preserve the image and metadata in
the actual run record when collecting evidence.

## Python usage

```python
from PIL import Image
from RPI.vision.colors import classify
import json

with open("measured-profile.json") as profile_file:
    profile = json.load(profile_file)
with Image.open("saved-frame.jpg") as image:
    observations = classify(image, profile)
```

For an authorized attended capture, `RPI.vision.bench_camera.capture_once()`
returns a `Capture` with `jpeg`, `protocol` and `freshness`. Applications that
can pass a port to override the repository configuration. Applications that
already own a timeout-configured serial connection can call
`RPI.vision.esp32_usb.capture(connection)`. The caller owns exclusion and must
discard the connection after any transfer error. Neither interface establishes
an exposure barrier or maps colors to logical faces.

## Offline checks

```sh
.venv/bin/python -m unittest discover -s tests/vision -v
```

These checks use fake serial ports and synthetic images. Physical qualification
remains `REVIEW_REQUIRED` for the recorded camera issue. Scan integration needs
measured geometry, color validation and independently verified post-request
freshness under the [calibration regime](../architecture/CALIBRATION.md).
