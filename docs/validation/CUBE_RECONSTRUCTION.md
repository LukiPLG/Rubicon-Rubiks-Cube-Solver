# Cube reconstruction and color calibration

The scan command plans scan followed by attended restoration. The bundled scan
plan is simulation-only; the new restoration path requires review and physical
commissioning before use. The camera reports freshness as `UNVERIFIED`; for this
bounded experiment the operator has requested that freshness be assumed, and
the result records that assumption. Neither an operator prompt nor a delay
proves freshness or physical movement.

The [default bottom-view plan](../../config/scan/d-bottom-d9-hidden.simulated.json)
assumes D1, D2, D3, D4, D6, D7 and D8 are readable, together with F7 and L9
at the D/F/L corner. D9 and the center D5 are excluded. In simulation it covers
all 48 movable stickers using 20 scan turns and 21 captures. Its inverse
restoration listing has 20 turns. The route
is not proven optimal. The previous D/F/L and U/F/R plans describe other views.
The new visibility mask and route have not been independently verified on hardware.
Sticker colors at a corner do not establish the six fixed center colors, which
are required to translate observed colors to logical faces. Do not assume the
three photographed stickers are centers. Determine the full color-to-center
mapping independently and register the camera's actual visible facelet positions.

## Calibrate from saved images

Install the existing vision extra in the intended environment:

```sh
python3 -m pip install -e '.[vision]'
```

The existing [regions.json](../../config/vision/regions.json) and
[colors.json](../../config/vision/colors.json) belong to the previous view.
The new camera position needs fresh measurements. Start from the separate
[regions template](../../config/vision/regions.d-bottom-d9-hidden.template.json)
and [colors template](../../config/vision/colors.d-bottom-d9-hidden.template.json).
Their `null` entries are placeholders, not measurements. Copy them to new
files and fill them without overwriting the old calibration.

Each box is `[left, top, right, bottom]`, where x increases to the right,
y increases downward, and right and bottom are excluded. See the assumed
positions with:

```sh
python3 tools/calibrate_colors.py diagram
```

To draw the configured boxes on a saved image, run:

```sh
python3 tools/draw_regions.py frame.jpg --regions new-regions.json --output regions-overlay.png
```

The output includes numbered boxes and a legend with the region names and
coordinates. Use `--regions other.json` for another configuration and
`--scale 2` to change the image enlargement. The output must be a new PNG.
Inspecting the drawing helps locate boxes but does not establish physical
facelet identity or visibility through the scan.

For a saved image in which you know the color at a configured position, measure
its average RGB value:

```sh
python3 tools/calibrate_colors.py sample frame.jpg --region D1 --regions new-regions.json
```

The command prints a JSON RGB triple, such as `[120, 35, 40]`. Copy the printed
value into the corresponding color under `facelet_references.D1` in
`new-colors.json`. The example numbers are
illustrative. No color name is inferred by this measurement. Repeat with saved,
known-color images for the references you need. You may initially copy a color's
reference to other positions, then refine it with measurements at each position.
Use `--regions other.json` to select a different region file.

Replace the `null` values for all configured colors and positions, and set
`max_distance` and `min_margin` in the color file. Its `image_size` must match
the captured images. The default 320×240 value reflects the camera sketch.
The classifier uses one hue–saturation distance. It converts each RGB value to
HSV and maps hue and saturation onto a two-dimensional color wheel. The value
channel does not contribute to distance. The nearest reference is accepted
when its distance is within `max_distance` and its lead over the second
nearest meets `min_margin`. Otherwise it returns `UNKNOWN`.

The color file must identify the metric as `"distance_metric": "hsv_hs_v1"`.
Distances range from 0 to 510 and are not comparable to the old RGB distances.
The existing numeric thresholds in the default file are retained as
unverified experimental values, not calibrated for this metric. Use labeled
images not used to select the references to establish suitable thresholds.
Hue and saturation can still change with colored lighting or clipping, and
the camera's image must remain usable. A distance is not a probability.

To inspect the classifier on a saved image without motion:

```sh
python3 tools/detect_colors.py frame.jpg --regions new-regions.json --colors new-colors.json
```

Add `-v` to see each reference RGB value and its ranked hue–saturation
distance, the sample HSV and vector, threshold checks, and pixel saturation
statistics. Use `--region D8` to display just that region. Pixel fractions
are diagnostics and do not change the classification decision.

The detector reads `config/vision/regions.json` and
`config/vision/colors.json` by default. Use `--regions` and `--colors` to select
other files. Check each reported color and `mean_rgb` against the known sticker.
The saved image should use the camera position, exposure, white balance and
lighting intended for the scan. Verify regions and recalibrate when those
conditions or the cube change.

The scan reads its registered center colors from
[centers.template.json](../../config/vision/centers.template.json) by default.
Verify that all six values match the cube's fixed centers in the robot frame.
Use `--centers other.json` for another registration.

The scan retains per-sample observations and reports six readable 3×3 face grids
when reconstruction succeeds. The solver converts these grids into a 54-character
URFDLB string. Missing or conflicting observations
prevent a complete result. The result describes the initial configuration
predicted by the plan. Its `result.json` uses the same scan-result structure as
the [manual scan template](../../config/manual-scan.template.json), with
`source: camera` rather than `source: manual`. Older camera results without a
source field are treated as camera results by `tools/solve.py`; legacy flat
facelet strings remain supported. The six center labels are inserted from the
registered face convention, not measured by the camera.

A new capture output file prevents accidental reuse of an old file. The camera
firmware may still return a buffered frame exposed before the request, so file
creation or deletion does not establish exposure freshness. Keep distinct raw
files and first-failure evidence; verify an acquisition barrier and settling
with physical measurements before claiming that frames are fresh.

## Preview the proposed command order

```sh
python3 tools/scan_cube.py --preview --safe
```

This prints commands only; it does not open devices or execute anything. The
actual scan reuses the same transmitter and camera APIs under one shared bench
lock, rather than launching these separate commands. `--safe` prints each
intended logical move. Independent operator checks after every move and image
are required in either mode.

## Attended experimental scan

Use the attended safe-mode procedure after establishing physical preconditions.
The scan permits a simulation plan and draft vision profile for an attended
test. It checks the actuator profile, requires an interactive operator, checks
each physical turn and capture, and stops on uncertainty. A run does not by
itself qualify a plan or profile.

```sh
python3 tools/scan_cube.py --safe
```

The script selects and prints a unique `scan-run-*` evidence directory in the
current directory. Use `--output-dir`, `--regions`, `--colors`, `--centers`,
or `-v` to override defaults when needed. `--safe` previously selected a
preview; it now requests execution. Use `--preview --safe` for preview only.

Before authorizing, establish the starting pose, clearance and local stop.
Review the listed scan scope and inspect each turn and required image. Stop if
the physical result or visibility is uncertain. Captures and the first failure
remain in the output directory. Restoration is attempted only after the scan
and independent scan-end verification both succeed.

At the initial, scan-end and restored checkpoints, the operator confirms the
required physical state is known and consistent with the expected state. The
initial check occurs before opening serial. If a required condition is hidden or
uncertain, stop and review it. Operator observations are logged separately from
camera evidence and do not by themselves establish hardware validation.

After the exact plan and camera profile have been commissioned and their
qualification records reflect that evidence, run:

```sh
python3 tools/scan_cube.py --safe -v --plan commissioned-plan.json \
  --colors commissioned-colors.json --regions commissioned-regions.json \
  --output-dir /path/to/new-scan-directory --settle-seconds 0
```

The scan requires a commissioned actuator profile, registered center colors,
matching region names, an operator terminal, a qualified local
stop/inhibit procedure, a known starting pose and a reviewed scenario. It opens
serial devices only after the operator accepts the preflight.

The default camera port is read from
[camera.rubik-rpi.json](../../config/camera.rubik-rpi.json), and the motor
controller port from [motor.rubik-rpi.json](../../config/motor.rubik-rpi.json).
Use `--camera-port` or `--motor-port` to override either for a run.

If the color profile is marked `BENCH_VERIFIED`, its `verified_regions_sha256` must
match the SHA-256 hash of the independently verified regions file. Record that
hash when the geometry is commissioned. A change to the regions file requires
revalidation. Draft profiles are accepted for attended tests and remain unverified.

After physical verification, calculate the hash with
`shasum -a 256 config/vision/regions.json` and record it as
`verified_regions_sha256` in the verified color profile.
Record `verified_distance_metric` as `hsv_hs_v1` only after verifying the
color metric and its thresholds on the actual setup.

`-v` / `--verbose` prints one line of scanned region colors per capture to
stderr, for example `Step 02: D1=red D2=white`. The final reconstruction is
printed on stdout. Detailed classification evidence remains in the event log.
Use `tools/detect_colors.py IMAGE --region D3 -v` for targeted diagnostics.
`--safe` prints the intended logical move. Independent operator checks remain
required after each turn and image in either mode.

Region names identify positions in the camera view. The scan maps each
observation back to its initial sticker identity before comparing colors.
For example, after the first F turn, camera region D3 maps to initial R1,
and L9 maps to initial D3. A changed color at camera D3 is expected; a
disagreement between observations of the same initial sticker stops the scan.

`--settle-seconds` is an optional post-move delay, in seconds; zero is the
default. The scan records the camera's `UNVERIFIED` freshness and the explicit
experimental assumption. A delay is not a freshness proof. The result remains
`HARDWARE_PENDING`, and cannot be used as evidence of a hardware-qualified
scan. The operator must independently inspect each physical turn and each image
and its sample regions. Declining a check, an unknown color, conflicting
observations, or an I/O failure stops the sequence; there is no automatic retry
or recovery restoration after a failure. Original images and a flushed event log
remain in the new output directory. The proposed success path executes the
prevalidated restoration moves one at a time and requires an operator final
state check before writing `result.json`. The result remains physically
unvalidated until independently checked; this path has only been tested offline.
