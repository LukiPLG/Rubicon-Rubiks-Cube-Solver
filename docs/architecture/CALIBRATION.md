# Calibration points and architectural risk

This assessment extends the [class and communication proposal](README.md).
It assumes six face-turn motors, one fixed camera, and grippers covering the
centers. It is based on the source and proposed architecture, not measurements
of the assembled robot. Risk ratings describe the **consequence of a failed
assumption**, not a measured probability of failure.

Critical means the sensing/motion approach may be infeasible or its core state
assumption may fail. High means a failure crosses module boundaries or can
require a new component/recovery path. Medium means the current architecture
usually contains the fix through configuration, procedure or optional fallback.

The largest architectural uncertainties are complete visual coverage, reliable
physical turns, and recovering a known state after interruption. Resolve these
before investing in a fast scan listing or pair-motor optimization.

The [placement guide](PLACEMENT.md) specifies the owner and enforcement boundary
for each point. The [scan experiment](SCAN_COVERAGE.md) now supplies conditional
coverage evidence; actual camera and gripper visibility remain unmeasured.

The [current Pi calibration boundary](RPI_CALIBRATION.md) refines the original
proposal: scan generation is offline, runtime scanning uses fixed configuration,
and motor bindings are injected only into the command transmitter.

## Risk overview

| Calibration point | Architectural risk | What failure could change |
| --- | --- | --- |
| Camera visibility and scan coverage | Critical | Camera/gripper placement, scan planning, possibly additional views |
| Motor scale, coupling and repeatability | Critical | Per-motor profiles, feedback, mechanical coupling, recovery model |
| Gripper reference pose and changing occlusion | High | Startup registration/homing and pose-aware visibility |
| Motor-to-face, direction and image coordinate conventions | High | Cross-module correctness; usually configuration and independent checks |
| Hidden-center color scheme and mounting | Medium | Assembly registration and startup procedure |
| Camera geometry and sticker sampling | High | Fixed image regions versus registration for each image |
| Color classification and lighting | Medium; High if colors remain inseparable | Lighting/settings, rejection policy, observation fusion |
| Settling and actual frame freshness | High | Capture contract and sequencing, not just a delay |
| Opposite-pair motion | Medium while optional | Disable optimization; High if mandatory for clearance/performance |
| UART timing, resets and profile compatibility | High for correctness; Low for baud-rate tuning | Execution state, handshake, timeout and recovery rules |

## 1. Motor identity, opposite pairs and clockwise direction

**Register:** which physical face M1–M6 drives, the pins per motor, physical
opposite pairs, and which signed API angle produces clockwise rotation when
looking directly at that face from outside. Mark a fixed robot frame, including
U and F axes. Face labels can be assigned independently of colors initially.

**Procedure and acceptance:** identify motors separately using a marked reference
cube or fixture. Record the physical results of +90 and -90 for every motor
against an independent reference. Require a bijective motor-to-face map and
three opposite pairs using each motor once. Check observed sticker displacement
on a known asymmetric pattern. Verify single turns: a wrong direction can still
pass a move/inverse test. Establish uncalibrated settings on a suitable fixture
before automatic sequences on the loaded assembly.

**Architecture:** A private `MotorBinding` in `CommandTransmitter` owns face-to-motor mapping; Arduino owns wiring
and permitted physical pairs. Document one direction conversion. The Pi's
`clockwiseAngleSign` must account for the configured `reverseDirection` without
duplicating the inversion. Check the effective configuration identity at startup.

**Risk: High, usually configuration-contained.** A mismatch corrupts scan tracking
and execution. A legal reconstructed cube does not establish that motor and
camera reference frames agree. Repeat after rewiring, reversal changes or motor
remounting; invalidate dependent command plans and scan certificates.

## 2. Pulses, actual face angle and repeatability

**Measure:** driver microstep settings; pulses per face revolution including
gearing; coupling behavior; loaded timing/ramp limits; and achieved angles for
+90, -90 and both half-turn directions. Verify that the gripper turns the intended
layer and other grippers do not prevent it. Shaft rotation alone does not prove
a cube-layer turn.

The current code uses shared `STEPS = 400`, pulse width, setup time and ramp
for all motors, with no feedback. See
[`MotorDriver.cpp`](../../Assets/Kod/Arduino_Motor_Test/MotorDriver.cpp).
This gives 100 commanded pulses per quarter turn, but is a software assumption
until matched to the drivers and coupling.

**Procedure and acceptance:** derive acceptable angular error from the mechanism's
clearances. Measure loaded single turns, repeated same-direction turns,
reversals, and long mixed sequences followed by their inverse, under intended
operating conditions including warm operation. Record run length, conditions,
errors and tolerance. No universal numeric tolerance is justified by this repo.
A successful function return or restored final color pattern cannot prove that
every intermediate turn was correct.

**Architecture:** add Arduino-owned `MotorCalibration[6]` containing validated
`pulsesPerFaceRevolution`, reversal, pulse/setup timings and motion profiles.
Keep a shared profile only if measurements support it. With integer pulse
counting, each quarter turn needs an exact integer pulse count. Profile changes
must update maximum command-duration bounds used by the Pi.

**Risk: Critical.** Scan observations depend on all earlier turns matching the
predicted permutation. If open-loop reliability is inadequate, tuning may not
suffice: coupling, sensors or execution feedback must change. Separate
`PREDICTED`, `OBSERVED` and `UNKNOWN` physical-state trust. DONE means pulse
completion. Re-observation or sensing establishes physical agreement only to
the extent actually measured.

Recheck after microstep, gearing, coupling or speed changes and maintenance.
A configuration checksum cannot read a physical DIP switch; measurement is
still necessary.

## 3. Hidden centers, color scheme and mounting

**Register:** the six color classes, their mapping to logical faces, cube color
scheme and mounting orientation. Centers need not be imaged, but the solver
still needs the six reference labels.

**Procedure and acceptance:** register a known solved cube/fixture before
scrambling or replacing its center caps. Establish full orientation including
handedness, and verify an asymmetric known pattern after documented turns.
Use actual stickers rather than an assumed standard scheme. Establish a mounting
procedure that works when the cube is inserted scrambled.

**Architecture:** `AssemblyRegistration.colorToFace` supplies the reference labels;
`FaceInterpreter` reports measured colors. Retain color evidence before converting
to solver labels. Separate assembly registration from statistical color learning.

**Risk: Medium with repeatable mounting.** Usually an assembly record suffices.
Supporting arbitrary remounting without registration adds automatic orientation
identification as a new feature. Re-register after reorienting the cube or changing
its color scheme.

## 4. Gripper reference pose, clearance and occlusion

**Register/measure:** each gripper's zero pose, angular symmetry, startup pose,
motion clearance, and image regions blocked at each capture pose. Quarter-turn
offsets describe settled poses; clearance checks must cover the full motion.

**Procedure and acceptance:** document known startup poses and inspect every pose
and intervening motion used in scanning. Determine whether image visibility
changes as the grippers rotate. Check pose retention after enable/disable and
manual handling. Do not assume pose survives a reset or interrupted turn.

**Architecture:** `GripperPose` needs per-motor known/unknown status. Prefer a
conservative sample mask clear in every capture pose if it still provides full
coverage. Otherwise add `VisibilityModel.visibleSamples(gripperPose)` and make
the offline generator simulate both sticker permutations and gripper poses. A single
unconditional image-region list cannot represent moving occlusion.

**Risk: High.** Manual registration can simplify the first version. Autonomous
recovery may require homing/index sensing. An unknown fractional shaft angle
cannot be represented by guessing an offset in `0..3`. Recheck after gripper
geometry or mounting changes. Returning a coupled gripper to zero also turns
the cube and must be accounted for.

## 5. Image geometry and coordinate conventions

**Register/measure:** camera pose, resolution, relevant distortion, image
rotation/mirroring, and sampling polygons for usable current sticker positions.
Allow margins from borders, gaps and grippers. A single image can sample
positions on several faces.

**Procedure and acceptance:** use a labelled asymmetric fixture or known pattern
to verify pixel-to-facelet assignments independently. Check regions at expected
alignment extremes and gripper poses. Reject regions that cross sticker borders
or are sometimes hidden. Verify camera settings after restart.

**Architecture:** `CameraCalibration` binds image settings and geometry to
`currentFaceletIndex`. Observations retain sample location and quality evidence.
If cube/camera movement defeats fixed regions, add `ImageRegistrar` or
`StickerLocator` before classification. More tolerant color thresholds do not
correct sampling the wrong sticker.

**Risk: High.** Geometry errors can yield confidently wrong colors. Recalibrate
after camera, lens/focus, resolution or mounting-position changes. Invalidate
dependent visibility proofs and scan plans, not just image-region coordinates.

## 6. Scan coverage and restoration

**Establish:** which initial sticker identities can be seen using the allowed
turns and reliable, potentially pose-dependent samples. This is a feasibility
check before optimizing a turn sequence.

There are 24 corner stickers and 24 edge stickers. Face turns cannot exchange
an edge piece with a corner piece. A camera mask containing only corner positions
therefore cannot read edge stickers, regardless of scan length. This follows
from the separate edge/corner representation in Kociemba's
[cubie model](https://www.kociemba.org/math/cubielevel.htm).

**Procedure and acceptance:** simulate exact facelet permutations, capture
boundaries and gripper poses. Produce a certificate identifying, for each of the
48 initial stickers, its capture step and image sample. Require 24/24 edge and
24/24 corner stickers. Verify that undoing the completed scan moves gives the
identity permutation. Then check the listing using a known asymmetric/labelled
physical reference. Simulation cannot validate a wrong visibility mask or slip.

Use evidence independent of the permutation code: a wrong move table and its
own inverse can agree while disagreeing with the cube. Repeated observations
help, but color counts and cubie legality do not prove accurate reconstruction.

**Architecture:** `ScanConfiguration` carries logical dependencies and a coverage
certificate. The offline generator compiles sample-to-initial routes; runtime
`ScanAssembler` retains conflicting/rejected evidence. The executor records
completed logical moves for restoration. Scan length adds motion, capture time
and opportunities for drift.

**Risk: Critical.** If either sticker type remains inaccessible under allowed
motions, software cannot recover that missing information. Change visibility,
grippers, allowed capture poses or camera views. Repeat coverage validation
after geometry, move conventions or allowed-motion changes. Optimizations must
preserve capture boundaries.

## 7. Color discrimination and lighting

**Measure:** all six colors under actual exposure, gain, white balance, lighting,
angles, shadows and reflections. Covered centers cannot serve as per-frame color
references; calibrate with exposed stickers or a separate target.

**Procedure and acceptance:** evaluate held-out labelled samples from different
captures/positions, including the most confused pair. Record a confusion matrix,
wrong accepted samples and rejected samples. Set thresholds against an explicit
scan-error budget. A distance score named confidence is not automatically a
probability. Determine whether fixed camera settings and lighting are required.

**Architecture:** separate `PhotometricCalibration` from geometry. Retain
per-color scores/evidence, allow `UNKNOWN`, and combine repeated views without
silently overwriting disagreements. `CubeValidator` is an additional check,
not permission to force uncertain samples into the nearest legal cube.

**Risk: Medium; High if colors remain inseparable with available optics/lighting.**
Improve acquisition before adding classifier complexity. Recheck after changes
to lighting, camera settings, sticker material or cube. Color-only recalibration
need not invalidate geometric coverage if the usable mask stays unchanged.

## 8. Mechanical settling, exposure and freshness

**Measure:** residual motion after the last pulse by move class, time until
geometry/classification stabilizes, exposure/readout latency and frame buffering.
Separate motor execution time, mechanical settling and image acquisition.

**Procedure and acceptance:** compare images at increasing delays after quarter
and half turns and any enabled pairs. Use an independently observable scene
change to verify accepted frames were exposed after the requested idle barrier.
Exercise repeated captures and delayed/dropped responses. An echoed request ID
proves response association, not when photons were acquired.

Espressif documents continuous acquisition and queued frames with multiple
buffers. A new GET, `no-store`, or immediate `esp_camera_fb_get()` therefore
does not by itself establish post-move freshness. See the
[official driver documentation](https://github.com/espressif/esp32-camera) and
[buffer-mode definitions](https://github.com/espressif/esp32-camera/blob/master/driver/include/esp_camera.h).

**Architecture:** on request receipt the ESP establishes a local capture barrier
and obtains a frame whose exposure starts after it, using a verified driver
acquisition/buffer policy. If timestamps cannot establish exposure start, use a
measured, bounded acquisition procedure; do not claim a guarantee before it is
validated. Keep motors idle. Report capture-policy identity and freshness status
as well as request ID. This requires no synchronization between device clocks.

**Risk: High.** A sharp stale image assigned to a new permutation can corrupt the
scan. An arbitrary longer delay may conceal the issue without enforcing
freshness. Recheck after driver/settings, buffer-count, frame-rate, motion-profile
or settling-policy changes.

## 9. Opposite-pair motion

**Measure:** permitted physical pairs and angle combinations, loaded timing,
clearance and repeatability. Logical independence of opposite turns does not
establish mechanical independence or adequate power during concurrency.

**Procedure and acceptance:** check both signs and mixed quarter/half turns,
including which motor performs the half turn. Use single-move accuracy,
restoration and settling criteria. The current pair implementation shares a
tick ramp, so single-motor validation alone does not validate the pair schedule.

**Architecture:** enable only measured combinations through `PairCapability`.
If pulse counts/timings vary per motor, review the coordinated scheduler against
both profiles. Keep single-motor fallback and regenerate duration bounds and
scan timing after grouping commands.

**Risk: Medium while optional.** Disable until validated. High if pair motion is
mandatory for timing or clearance. Recheck after motion, power or mechanical
changes.

## 10. UART timing, resets and recovery

**Measure:** maximum command duration for active profiles, serial framing/baud,
response latency under intended load and actual MCU reset behavior. The current
blocking driver cannot serve STATUS during motion.

**Procedure and acceptance:** exercise lost ACK/DONE, duplicates, corrupt frames,
disconnects and reset partway through a turn. Verify deduplication in a live
session and that missing replies never produce uncorrelated movements. Set
completion timeouts above a conservative execution bound plus communication
margin; a typical measured run does not establish the maximum.

**Architecture:** distinguish protocol synchronization from physical agreement.
After uncertain motion, mark cube and affected gripper pose unknown, cancel
dependent plans and recover. A new HELLO restores communication, not pose.
Define a supported recovery: manual alignment/registration and rescan, or
validated sensing/homing. Homing a coupled shaft affects cube state and clearance.

Extend READY or add a correlated INFO reply with protocol version, firmware/build
identity, effective motor-profile identity and enabled pair capabilities. The Pi
checks these against plan dependencies. A session can bind this information;
individual small movement messages need not repeat it.

**Risk: High for recovery semantics.** Timeout values are ordinary tuning;
recovering an unknown physical angle may require hardware or a manual procedure.
Recheck duration after motion-profile changes and resets after controller/firmware
changes.

## Calibration records and ownership

Use versioned immutable records. These refine the original design and are not
implemented classes yet.

| Record | Owner and principal fields |
| --- | --- |
| `AssemblyRegistration` | Pi: cube/mount ID, axes and color-to-face reference; no motor binding |
| `MotorBinding` | Pi transmitter only: logical face-to-motor assignment, API signs, effective hardware compatibility |
| `MotorCalibration` | Arduino effective configuration, mirrored only inside the Pi transmitter: per-motor conversion, reversal, timings, motion profile IDs |
| `PoseRegistration` | Private transmitter/motion adapter: physical references and known/unknown status; logical cube state stays separate |
| `GeometricCalibration` | Pi: settings identity, transforms, sampling regions, facelet indices, alignment tolerances |
| `VisibilityModel` | Offline qualification and configured camera samples: valid samples by capture pose or common mask; allowed-motion/clearance constraints |
| `PhotometricCalibration` | Pi: lighting/settings identity, color model, quality thresholds, validation evidence |
| `CapturePolicy` | ESP/Pi: acquisition/buffer policy, freshness guarantee, frame settings, settling by motion class |
| `PairCapability` | Arduino, mirrored inside Pi transmitter: pairs, angle/profile combinations, validated duration bounds |
| `CalibrationBundle` | Pi: compatible record IDs/hashes, firmware/move-model dependencies, evidence, validation status |
| `CoverageCertificate` | Pi: exact listing, 48-sticker witness map, restoration result, dependencies |

Add `CalibrationRegistry` to load a compatible bundle and check dependencies
before planning, execution or interpretation. Measured records include units,
setup/conditions, tolerance, evidence, date and version. `DRAFT` versus
`BENCH_VERIFIED` records actual evidence; loading a profile does not verify it.

Pin active operations to a bundle. Apply changes while idle, cancel dependent
plans/observations and rerun affected checks. Invalidation follows dependencies:
new lighting need not invalidate motor calibration; changed camera pose
invalidates geometry and coverage; uncertain motion invalidates physical-state
prediction even when calibration files have not changed.

## Recommended order for reducing uncertainty

1. **Prove turns and register the frame:** loaded single-face accuracy, known
   startup poses and an independently verified motor map.
2. **Prove observability:** usable image mask, moving-gripper occlusion, complete
   edge/corner coverage and restoration. Resolve mechanical/view changes first.
3. **Prove geometry and timing:** labelled samples, settling and actual
   post-request exposure freshness.
4. **Validate reconstruction:** held-out color samples, known physical references
   and repeated end-to-end scans.
5. **Demonstrate interruption recovery:** establish supported recovery from
   uncertain motion before unattended scanning/solving.
6. **Optimize:** enable pairs and reduce delays only after revalidating affected
   motion/capture assumptions.

No physical calibration was performed for this assessment. Critical risks remain
open until the assembled robot supplies the evidence above.
