# Hand-entered scan and attended solution

The [manual scan template](../../config/manual-scan.template.json) and
`tools/solve.py` let you record a cube and calculate a solution without
the camera. Use `--preview` to plan without opening hardware. Without
`--preview`, the script requests an attended solve; `--safe` adds the per-turn
operator inspection procedure after the hardware preconditions are met.
The earlier motor concerns are resolved in the scope of the operator's reported
checks; see the [motor review](MOTOR_IDENTIFICATION.md). The
[hardware workflow](WORKFLOW.md) still applies: establish the current bench
state and the commissioned scenario before opening serial or moving.

## Identify the fixed frame

Use the robot's registered frame, not an arbitrary frame: U is up, D down,
F front, B back, R right and L left. Record the actual center color of each
face on paper. Use the **face letter of that color's center** for every sticker
of that color. For example, if the U center is white, every white sticker is U;
if the R center is blue, every blue sticker is R. Do not assume a standard
color scheme. A red sticker is not necessarily R.

Keep the reference frame fixed while recording. Each face has three rows, read
left to right as seen looking straight at that face. Orient the rows like this:

| Face being recorded | Edge at top of page | Edge at right of page |
| --- | --- | --- |
| U | B | R |
| R | U | B |
| F | U | R |
| D | F | R |
| L | U | F |
| B | U | L |

For example, the top row of U borders B, and the top row of B borders U.
If the cube must be taken out or handled to see a face, follow the lab's local
handling procedure; handling can invalidate the registered pose and gripper
state. Re-establish those separately before any proposed robot action. If you
cannot safely see a sticker, leave it unknown and do not guess.

## Diagram: which sticker goes where

This is the cube unfolded into a net. Keep **U at the top and F at the front**
of the robot's fixed frame. Imagine unfolding the faces outward without turning
any layer. Each cell below contains one row of three *positions* on a face.
For example, `F1` is the top-left position of the F face and `F5` is its
center. These position names are diagram labels, not values to type into JSON.

| Left face (L) | Front face (F) | Right face (R) | Back face (B) |
| --- | --- | --- | --- |
| | **U1 · U2 · U3** | | |
| | **U4 · U5 · U6** | | |
| | **U7 · U8 · U9** | | |
| **L1 · L2 · L3** | **F1 · F2 · F3** | **R1 · R2 · R3** | **B1 · B2 · B3** |
| **L4 · L5 · L6** | **F4 · F5 · F6** | **R4 · R5 · R6** | **B4 · B5 · B6** |
| **L7 · L8 · L9** | **F7 · F8 · F9** | **R7 · R8 · R9** | **B7 · B8 · B9** |
| | **D1 · D2 · D3** | | |
| | **D4 · D5 · D6** | | |
| | **D7 · D8 · D9** | | |

The diagram puts U above F and D below F. For U, its top edge borders B; for D,
its top edge borders F. For B, look straight at the back: its right edge borders
L. These orientations are important even if a face is difficult to see.

Each JSON face has three strings. The first is positions 1–3, the second is
positions 4–6, and the third is positions 7–9. Within each string, characters
go left to right. In the [example scan](../../config/manual-scan.example.json),
the U face is `"U": ["DRL", "UUB", "FBR"]`:

| JSON entry | Diagram positions | Example sticker labels |
| --- | --- | --- |
| `facelets.U[0]` | U1, U2, U3 | D, R, L |
| `facelets.U[1]` | U4, U5, U6 | U, U, B |
| `facelets.U[2]` | U7, U8, U9 | F, B, R |

Here `U1` names a location; the `D` in that location means the sticker has the
color of the D center. The same row and character mapping applies to all faces.

## Fill and check

Copy the template into a separate file, preserving it for later:

```sh
cp config/manual-scan.template.json my-cube.json
```

The `facelets` field contains six faces. Each face has three quoted rows, read
top to bottom; each row contains three labels read left to right. Replace each
`?` with the U/R/F/D/L/B label for that sticker's center color. For example,
a solved U face is `"U": ["UUU", "UUU", "UUU"]`.

| JSON field | Meaning | What to enter |
| --- | --- | --- |
| `source` | How the state was recorded | Leave `"manual"` for a hand-entered scan. |
| `status` | Whether the entry is complete | Change `"INCOMPLETE"` to `"COMPLETE_UNVERIFIED"` after checking every sticker. |
| `facelets` | Sticker color labels at the diagram positions | Fill the six face grids; retain the center letters. |
| `problems` | Problems reported by reconstruction | Leave `{}` in the manual template. |
| `evidence` | Camera observations, if any | Leave `{}` for a manual entry; it does not certify the scan. |
| `freshness` | Whether camera freshness is established | Leave `"UNVERIFIED"` for the manual template. |

Some completed scan files also include `legality_issues`, containing any
problems reported by the cube validator; it is not something you need to fill in.

After all 54 stickers are recorded and checked, change `status` from
`INCOMPLETE` to `COMPLETE_UNVERIFIED`. Keep `source` as `manual` for a state
you recorded by hand. Each label must occur nine times and the centers must
match their faces. The script still checks legality independently; the status
does not certify your observations.
See the [completed scrambled example](../../config/manual-scan.example.json)
for the format; it is an example, not your cube's state.

Each center is the middle character of its face's middle row. The template
already contains U, R, F, D, L and B in those positions. They are face labels,
not literal color names: for example, `R` means the color of your R center,
whatever that color is. The camera scan also inserts these six labels rather
than measuring them. It relies on the registered face-to-color mapping in
`config/vision/centers.template.json` (or the file passed with `--centers`),
so verify that mapping against the actual cube and its orientation.

On the Pi, from the project directory and in its Python environment:

```sh
python3 -m pip install -e '.[solver]'
python3 tools/solve.py my-cube.json --preview
```

The script checks counts, centers, cubie membership, orientation and parity,
then uses the project's Kociemba adapter and replays its answer in the cube
model. A legal entry can still be a misread of the real cube; independently
compare it with the physical cube. If it reports an error, review the entries
and face orientations rather than inventing a correction.

The solution uses outside-looking-in notation: `R` is a clockwise quarter
turn, `R'` counterclockwise, and `R2` a half turn. The normal scan's `result.json`
can also be passed to this command for **offline planning** if its status is
`COMPLETE_UNVERIFIED`. Both use the same scan-result object and six-grid
`facelets` field; the solver converts it to a 54-character Kociemba string.
Previous scan files with a flat string remain readable. The `source` field distinguishes manually recorded states
from camera reconstructions. The normal scan reconstructs the **pre-scan** cube.
The new scan-and-restore path requires attended physical-state verification and
has not yet been validated on hardware; older scans did not restore. The solver
rejects `--safe` execution with a normal scan result. Register and check the present
cube separately in manual format before a physical solve.

## Attended execution

Before opening serial, review the actual scan, move sequence and commissioning
scope, establish bench ownership, current cube/gripper pose, local stop and
clearance, and arrange fresh pre/post and intermediate observations. Opening
serial may reset the controller. A new execution workflow outside commissioned
coverage requires operator review of its concrete plan under
[the hardware workflow](WORKFLOW.md). The present solve path is
`HARDWARE_PENDING`: its software checks do not qualify physical execution.

After the review and preconditions have been satisfied, an attended operator
can run the new path from an interactive terminal:

```sh
python3 tools/solve.py my-cube.json --safe
```

The script selects and prints a unique `solve-run-*` directory; an explicitly
supplied `--output-dir` must not already exist. Use `--preview` to plan without
opening hardware. With `--safe`, after every completed pulse command, including the last,
the operator must inspect the expected layer result and type `yes` to continue.
The displayed facelets are predictions, not physical measurements. Any other
response, EOF, lost completion or exception stops the sequence; do not retry,
restore or continue while physical state is uncertain. Use the existing local
stop/inhibit procedure where appropriate and follow the review workflow.

The event log in the output directory records the input, source and configuration
hashes, the move sequence, individual requests, pulse completions and operator
acceptances. The serial layer separately retains raw traces under
`~/.local/state/rubicon/`. Preserve fresh images and measurements with the run
record separately; neither the log nor `yes` proves physical agreement. The
script does not automatically release grippers or restore the cube, so establish
a separately reviewed release plan rather than assuming release is safe.
