# Engine constants, section 9

One of the sixteen sections of [`../ENGINE_CONSTANTS.md`](../ENGINE_CONSTANTS.md), which says which
image an address belongs to and what the evidence tags mean. § numbers are its section numbers;
document names such as `re/placement.md` are relative to `docs/`.

## 9. Jiggle (CharacterAddonCtrl + PhysX NxD6Joint)

Reports: `re/jiggle.md`, `re/physx_d6.md` (+ `.json`). The simulation is PhysX 2.8.1
(PhysXLoader.dll, virtual dispatch — hence no import-level evidence); the game only configures
an NxD6Joint and clamps the result. Game addresses: setup 0x6574cd, joint 0x648858 (spring
consumption 0x648b27-0x648cd1), update 0x6563a0; the game wraps PhysX in
kernel/collision/physx/physx_{physicssystem,rigidbody}.cpp (PhysXBlockCloth allocators), and
ships the PhysX 2.8.1 installer under prerequisites/.

### File constants [code + data]

PhysicsWorld (script class "PhysicsSimulation" / "PhysicsWorld", id 0xfb): the ctor 0x7eba0e
registers 16 float props in order (defaults at 0x7ebb10..); values live in a block at
[[[0xe171f8]+0x10]]+0x10 + slot*4 (0xe171f8 = script-class instance global). Consumption is by
direct slot read; each hash appears exactly once in the exe (its registration).

| Slot | Property | Hash | Registered default | `GameEssentials.fragment` value |
|---|---|---|---|---|
| 7 | m_nbreastspringconstant (k) | 0x868ac175 | 1000 | 200 |
| 8 | m_nbreastspringdamping (d) | 0x35ae65e1 | 0.5 | 0.8 |
| 9 | m_nbreastdistancelimit | 0x0daaedf3 | 0.08 | 0.08 |
| 10 / 11 / 12 | belly k / d / limit | 0x05da2a7e / 0x92c25d0c / 0xaac6d51e | 1000 / 0.5 / 0.1 | 70 / 0.8 / 0.1 |
| 13 / 14 / 15 | hair k / d / limit | 0xd0d08f4d / 0xbfbeb999 / 0x87ba318b | 1000 / 0.5 / 0.3 | 100 / 0.8 / 0.3 |

The same node sets gravity = (0, -14.82, 0), physicsIntegrationRateInHz = 60,
maxPhysicsIntegrationTimesteps = 3. All file-side. Gravity [code]: the PhysicsSystem ctor FUN_0050d1e1
initialises (0, -9.82, 0) at +0x08 (f32 @0xa26418, only code ref 0x50d214); the `gravity` property's setter
`PhysicsWorld::SetGravity` 0x517ab4 (registered in `PhysicsWorld__RegisterMembers`, refs 0x51c601 / 0x51c614)
stores node +0x58 and tail-jumps to PhysicsSystem 0x4f4faf, which copies the vector to +0x08 and passes it to
virtual +0x14 of both scene pointers (+0x30 world / ragdolls / jiggle, +0x34 cloth); that slot being
`NxScene::setGravity` is inferred.
`GameEssentials` is the root scope of the scene, so every level simulates with (0, -14.82, 0); the ragdoll
sidecar carries it as `common.scene.gravity` and the ctor value as `gravity_default`.

### Addon setup (FUN_006574cd = 0x6574cd) [code]

- Addons, bound by name string: Spine2 -> BreastL, Spine2 -> BreastR, Spine -> JiggleBelly,
  Head -> Hair. An addon is built only for a bone the skeleton has.
- Per addon two `MockupBox`es: the ANCHOR, 0.1 m (three size props set to f32 0.1 @0x9e664c),
  kinematic, moved to the PARENT bone every frame; the BODY, 0.8 m (f32 @0xa06d84), mass 0.1
  (RigidBody::SetMass = FUN_004fe514 = 0x4fe514, stores [body+0xa0], virtual +0xb4: the argument if
  above a threshold, else 0.1), dynamic, placed on the child bone. movementtype = 1, enabled,
  collision-grouped. The `EmbeddedJointNode` is a child of the anchor box. Box prop hashes
  0x33aba79c / 0x7801dabd / 0xdaec7a56 (sizes), 0x61f13948 / 0x2708acba (generic node bools, set 1
  after config); the MockupBox class is not in reg_dump (kernel registration path), created by name
  via 0x47bc97.
- RigidBody ctor 0x4fe311: 4 solver iterations, linear damping 0, angular damping 1.0. The
  game calls `setMaxAngularVelocity(200)` on its bodies (0x5072a4).
- The per-type distance limit (slots 9 / 12 / 15) is copied to [joint+0xc] at 0x657c93: addon
  idx 0/1 -> slot 9 (breast), 2 -> slot 12 (belly), 3 -> slot 15 (hair).
- Joint (0x648858, 0x648b27-0x648cd1): k / d are selected per addon type (breast slots
  0x1c / 0x20 = 7 / 8, belly 0x28 / 0x2c, hair 0x34 / 0x38 in the ×4 block) and applied to
  the D6Joint at [body+0x138]:

      SetYMotionType(0=Locked) 0x517982, SetZMotionType(0=Locked) 0x517994
      Swing1LimitSpring  = k    (0x5194ed -> [d6+0x100])
      Swing2LimitSpring  = k    (0x5195b0 -> [d6+0x120])
      Swing1LimitDamping = d    (0x519516 -> [d6+0x108])
      Swing2LimitDamping = d    (0x5195d9 -> [d6+0x128])
      Swing1LimitValue   = 45.0 (0x51947c <- const @0x9fffa8)
      Swing2LimitValue   = 0.0  (0x51953f)

  Setter -> name proof: D6Joint property registration records at 0x520xxx pair "D6Joint::Set<Prop>"
  debug strings with the setter functions (c7 45 e0 imm32). Motion enum Locked 0, Limited 1, Free 2
  (== NxD6JointMotion). X / Y / Z translation and twist (X) are locked; Swing1 (Y) and Swing2 (Z)
  are Limited with spring k and damping d verbatim, restitution 0, limit values 45deg / 0 deg
  (Swing1 45 deg, Swing2 0deg). Nothing on the path scales k or d; only the limit angles are
  converted (× 0.0174533). The joint frame is the anchor box's frame = the parent bone frame; the
  pivot is the parent bone origin, the lever the parent -> bone offset (0.132 m for the breasts).
- The joint has no drive: the descriptor fill 0x5146ec writes `driveType` 0 for x, y, z,
  swing, twist and slerp (0x51478e–0x5147c7) and skips the motor block when joint+0x3c = 0
  (0x514b4e). `useAccelerationSpring` 0, `solverExtrapolationFactor` 1.0, `maxForce` /
  `maxTorque` FLT_MAX (0x5148bc–0x5148dc). Hair (Head → Hair) is configured by the same calls
  with its own constants.
- `NxJointDesc.actor[0]` is the dynamic 0.8 m box (addon record[1]) and stays body 0 down to
  `PxsD6Joint` +4; the anchor (record[0]) is body 1 (game 0x648944 / 0x648968,
  0x4a8e1a–0x4a8edc, 0x5141ee; DLL 0x10146e20, 0x100a19c0, 0x10081ad0, 0x102271e0,
  0x10227db0). The anchor's atom has inverse mass 0, inverse inertia 0, damping 0 / 0 and no
  velocity limit: `Body::setKinematic` 0x10037f30, called from `loadFromDesc` 0x10037900.
  `setMass`, `setLinearDamping` and `setAngularDamping` (0x10032f00, 0x10033150, 0x100331b0)
  do not reach the atom while the body is kinematic. Atom +0xa1 is the sleep flag (property
  7), not a kinematic flag. (That record[1] is the dynamic box and record[0] the anchor is the
  record table of `re/jiggle.md`, not re-read at the creation site.)

### Update per frame (FUN_006563a0 = 0x6563a0) [code]

Three phases: 0x6563a0-0x6567bc show / hide (walks the child boxes, sets visibility by node
type — typechecks 0x4985f1 / 0x4cda0a / 0x4f51d0, setters 0x51ac25 setVisible / 0x512aaa /
0x51544f; boxes hidden unless [world+0x6c] in {0, 2}); 0x6567c0-0x656865 fetch the character
root / fallback bone (0x493a64, [0xe14324]+0x2a4); 0x65686a-0x6574ae per-box dynamics
writeback (per record ebx: limit [ebx+4], delta [ebx+0x60], length [+0x6c], t [+0x70],
current quaternion [ebx+0x18], anchor quaternion [ebx+0x50]; box world pos [box+0xa4], quat
[box+0xb8]; the "Invalid Sqrt argument" guards normalise the delta):

- anchor box -> parent bone world pose; p, q = body pose in the anchor's frame;
- ApplyForce(−m × gravity) (0x656fb4-0x65707c): the game cancels gravity on the jiggle body
  every frame;
- p0, q0 = the bone's animated local pose; d = p − p0; if |d| > limit: t = limit / |d|, p =
  p0 + d t, q = slerp(q0, q, t) (FUN_0041fd54: dot, shortest-path flip, sin weights);
  SetBoneLocal(bone, p, q). Local position AND rotation are replaced, with no gain. The clamp
  is on the bone-origin displacement in metres: 0.08 / 0.10 / 0.30 m (breast / belly / hair).
- The body pose read in a frame is the previous physics result: one frame of latency (order
  in 0x6563a0; measured on the captures). The latency is the game's, not PhysX's: the game
  moves the anchor and reads the body in the same update, before the step.
- Sender: only the end of `CharacterVisual.command_update_animation` 0x69b988 (hash 0xfa9b7db4);
  `command_update_animation_fast` 0x69b87d does not send it. The function computes whether the
  character is in the game camera's frustum (or that of `[0xe14324]+0x2a4`) but never tests the
  result: no compare reads it [code].

Step: h = 1 / physicsIntegrationRateInHz, up to maxPhysicsIntegrationTimesteps per frame
(file values: 60 Hz, 3)
(`setTiming(1/rate, maxSteps, NX_TIMESTEP_FIXED)`, FUN_004f4d20 = 0x4f4d20); the game calls simulate
only when `floor(accumulated / h) > 0` (0x4f4ddc). Above 60 fps some frames therefore take no
physics step, and the step that follows carries two anti-gravity forces. The SDK defaults are
maxTimestep 1/60, maxIter 8 (PhysXDocumentation.pdf, 554 pp.); the game sets rate 60 and
maxIter 3.

### What PhysX does with the joint (`re/physx_d6.md`) [code, `PhysXCore.dll`]

Path: `NpD6Joint::loadFromDesc` 0x10135430 → `D6Joint` prepare 0x100804c0 (a limited axis
becomes locked only when limit value AND spring are 0, so swing2 stays limited) → low-level
descriptor 0x10081ad0 → `PxsD6Joint`, whose constraint setup 0x10227db0 the island solve
0x10201330 calls once per substep.

Rows for this configuration, in buffer order:

- twist locked: axis from 0x10226e60, rhs = −2·qx / dt, bilateral.
- cone limit (0x1022bcf1–0x1022be9b). Two limited swing axes are one elliptic cone. With y,
  z, w the swing quaternion: `fy = y²/(y²+z²)`, `fz = z²/(y²+z²)`, `limit = L1·L2 / (L1·fz +
  L2·fy)` with `L = tan(limit angle / 4)`, error `e = sqrt(y²+z²)/(w + 1) = tan(swing/4)`.
  The row is emitted when `limit − 0.025005 < e` (f32 @0x102a0f84), rhs = (limit − e)/dt,
  impulse ≥ 0 only. With L2 = 0 the limit is 0 whenever z ≠ 0 and 0/0 = NaN (no row) when z
  = 0, and quaternion components below 1e-4 (f32 @0x1028089c) are set to 0 first. So the one
  row pulls the whole swing, both axes, toward zero whenever the swing-2 component is at
  least 1e-4 (0.0115°), and a pure swing-1 deviation gets no row.
- three locked linear rows on the parent→bone lever (0x10227640): along the anchor
  separation and two perpendiculars (0x10227010) once |d|² > 1.19e-7 (f32 @0x1028058c), else
  along the joint axes; rhs = −(n·d)/dt.

Row coefficients (0x10227a70 angular, 0x102068b0 soft):

    m     = 1 / (a · I⁻¹ · a)        the body's world inverse inertia about its centre
    B     = m · 0.7                  f32 @0x1029e1b8
    soft, spring ≠ 0:  dd = max(d, 1e-5)
    gamma = 1 / (dt · (dd + k·dt))   erp = k·dt / (dd + k·dt)
    f     = 1 / (m·gamma + 1)        c = m / (1/gamma + m)
    B    *= erp · f                  m *= f

`c` is the decay coefficient of the improved spring solver (`NX_IMPROVED_SPRING_SOLVER`, SDK
parameter 98, default 1.0 at 0x100ac8d0; the game's physics module sets only `NX_SKIN_WIDTH`,
0x50d51f). Spring and damping are force quantities: the softness is scaled by the row's
effective mass, which is the cube's inertia about its centre, 0.1 · 0.8² / 6 = 0.010667
kg·m². At dt = 1/60: breast gamma 14.52, erp 0.806; belly gamma 30.51, erp 0.593. Joint
springs are implicitly integrated within the solver (PhysX doc, Solver Accuracy Tips).

Solver: 4 iterations over all rows in buffer order (0x1022c8d0 core, 0x1022ce80 angular,
0x1022ccb0 linear; the count is the body's `solverIterationCount`, set to 4 by the game). The
velocities are then saved as the "motion velocity" (0x10206570), and a conclude pass
(0x1022d500 / 0x1022d450) sets rhs = 0 on bilateral rows and max(rhs, 0) on limit rows,
scales `c` by lambda_v / lambda, and solves each block once more. The pose is integrated with
the motion velocity, i.e. the pre-conclude one (0x102008a0); the body keeps the post-conclude
velocity.

Body and scene:

- per substep: `v += a·dt`, angular damping `ω *= 1 − c·dt` with c = 1.0, clamp |ω| ≤ 200
  rad/s (0x101ffb50; the SDK default NX_MAX_ANGULAR_VELOCITY 7 rad/s does not apply).
- kinematic anchor: `moveGlobalPose` stores a target (0x10033430); on the first substep it
  becomes a constant velocity held for all n substeps of the simulate (0x10034c10). If |w −
  1| ≤ 1e-6 (f32 @0x102a1990) the angular velocity is 0: an anchor rotation below 0.16° per
  frame is not executed until it accumulates. That the anchor enters the solver with zero
  inverse mass is inferred.
- forces: the accumulator is used as acceleration in every substep and cleared on the last
  one of a simulate (0x10035330), so the per-frame anti-gravity force cancels gravity in
  every substep.
- The game-side wrapper FUN_0095abb0 / 0x95ac50 reads [d6+0x100] / [+0x120] / [+0x108] /
  [+0x128] and the dt at [slot+0x58] into the accumulators [+0x19c] / [+0x1a0] / [+0x1a4]
  with a 1.5 constant @0x9e8320; what that 1.5 belongs to is not established (the row
  arithmetic above is the DLL's).

Net effect: the swing relaxes toward zero at about `0.175·k / (d + k·dt)` — 8.47 s⁻¹ breasts
(k 200), 6.23 s⁻¹ belly (k 70), 7.09 s⁻¹ hair (k 100), all with d 0.8 — while the swing
direction can orbit, damped only by the body's angular damping. It is close to a first-order
relaxation, not a second-order oscillator with the file's k and d. No (K, D) pair of a linear
model reproduces it: the row is one-sided and acts at position level, so a fitted pair
depends on the excitation. Fitting the linear pivot model to the reference integrator's own
output gives a flat valley around K 900, D 25–30 for the breasts. `K = k/I` (about 16,000) is
wrong by the factor tan(θ/4) ≈ θ/4, the 0.7 and the implicit softening.

### Capture facts [measured]

Captures: `dominatrix_capture/ALL_deduped_palettes.npy` (14587×48×3×4) is the fight capture
(dominatrix tracks, 5,730 frames); `gimp_captured_palettes_t2.npy` (gimp, 1,621 frames,
single-track, slot order = bind order, zero offset; its two streams are two characters, each
sampled every frame). The fight tracks are interleaved (lag-6 anchor autocorrelation); a
greedy nearest-neighbour anchor tracker (<0.06m/frame, gap<=12) gives 26 tracks of >= 150
samples and 46 uniform segments (stream gap 3..9). The baked clips have zero authored breast
animation, so the captured deviation (bind cancels: dev = angle(P_breast · P_parent^T)) is
pure engine jiggle.

- 5.9 % of the breast frames and 7.7 % of the belly frames have a bit-identical jiggle
  palette while the parent moves: frames without a physics step. The capture therefore
  averaged about 64–65 fps with uneven frame times; on the other 92–94 % of frames there was
  one physics step per captured frame.
- read-back lag, scanned in captured frames: minimum at 1.00 frame for both groups (twist
  residual 0.46 deg breasts / 0.22 deg belly; lever rigid to 3.3 mm / 0.83 mm against the
  parent origin of the previous frame). Taken relative to the previous frame's parent pose, X
  is the locked twist axis (twist 0.45 deg rms) and the two swing axes respond alike.
- no gravity term in the captured response (the per-frame anti-gravity force); capture
  maxima of the bone-origin displacement: 0.0800 m (breast).
- one-step map on non-frozen frames, `φ⁺ = c1·φ + c2·δ + c3·w + c4·a`, c1 / c2 / c3: belly
  captured 0.899 / −0.778 / 0.798, solver with the file's k = 70: 0.890 / −0.775 / 0.800 (k =
  200 would give c1 = 0.817); BreastL captured 0.809 / −0.673 / 0.680, solver 0.805 / −0.702
  / 0.721. Radial relaxation per step on quiet frames: belly −0.055 captured, −0.060 solver;
  breast −0.129 both. The file constants are confirmed for both groups.
- scanning k in the reference integrator (BreastL, one step per frame): 20 → 9.0° rms, 70 →
  4.7°, 120 → 3.4°, 200 → 3.02°, 400 → 3.11°. The file value is the optimum.
- belly: with the capture's own step pattern the reference integrator reaches 1.34° rms on
  frames 60 onward (fitted pivot model 1.30°); started from the captured state, 2.05° on
  frames 8 onward with a mean-magnitude ratio of 1.00. The same two corrections take the
  breasts to 2.26° / 2.21° rms and a ratio of 1.01 / 1.00 (fitted pivot 3.15° / 2.73°, 1.34 /
  1.23). Segments of 100–272 frames begin in mid-motion.
- nightclub dancers do not jiggle (breast palette == Spine2 palette); they are
  CharacterSimple entities. Captured belly deviation: 0.88deg overall, 0.31 low-motion, 1.18
  high-motion; idle breast deviation about 1.4deg.

### Which characters get the addon controller [measured]

PC, PS3 and X360 Part 2; no Part 1 PC fragment has one (`grep -c CharacterAddonCtrl` on every
`CharacterVisual/*.fragment`):

| Fragment | pc_p2 | ps3_p2 | x360_p2 | pc_p1 |
|---|---|---|---|---|
| `Bs2CharVisual` | yes | yes | yes | (absent) |
| `En4CharVisual` | yes | yes | yes | (absent) |
| `GoonCharVisual` | yes | yes | yes | no |
| `PrisonerBigCharVisual` | yes | yes | yes | no |
| `En3`, `NiteOwn`, `PrisonerFast`, `Rorschach` | no | no | no | no |
| `UnderbossCharVisual` | (absent) | (absent) | (absent) | no |

The controller is a node authored in the data; an addon is built only for a bone the
skeleton has (`BreastL`, `BreastR`, `JiggleBelly`, `Hair`; read from code). Not checked:
ps3_p1, x360_p1.

### Toolkit: `wlib/jiggle_d6.py`

`jiggle_d6.apply_jiggle(P, fps, bind, model='solver'|'pivot'|'pinned', mode=..., props=,
extract_root=, latency=None, warmup=None)`. It reads the
PhysicsWorld props from `GameEssentials.fragment.json` and the geometry from the bind npz.
`jiggle_d6.DEFAULT_MODEL` = `'solver'`; `pinned` and `pivot` are opt-in (`--jiggle-model pivot`,
`--jiggle-model pinned`).
`variant_glb.py --jiggle` uses jiggle_d6. `jiggle_d6.jiggle_bones(names)` lists the bones a
model moves; `characters` keeps no jiggled-palette memo for a skeleton where it is empty.

- **solver** (`jiggle_d6.SoftLimitJoint`): steps the PhysX soft-limit row with the file
  constants only (`k`, `d`, `limit` per group, `rate_hz`); its one mode is `'file'`
  (`SOLVER_MODE`), any other raises `ValueError`. The clip is played at one physics step per
  1/rate_hz s: step j drives the anchor to the parent pose at t = j/rate_hz, interpolated
  between clip frames with Catmull-Rom and exact on a frame; the state after step j is shown
  at j/rate_hz + latency (default one step); each clip frame takes the body pose interpolated
  between the two physics states around it, in its own parent frame, then the metre clamp.
  `warmup=n` plays the clip n times as a loop first. The model runs in float64 with the DLL's
  thresholds as constants. Cache tag `solver-file-<hash>`; `MODEL_REVISION["solver"]` is 2
  and the four bake constants are in the cache tag. Not modelled: frames with 0, 2 or 3
  physics steps and the doubled anti-gravity force after a zero-step frame, which belong to a
  play session, not to a clip.
- **pivot** (mode `'capture'`): the engine geometry (pivot = parent bone origin, lever =
  parent -> bone offset, clamp on the bone-origin displacement in metres) with linear swing
  constants fitted on the captures under a 55 fps time base — breast K about 570 s^-2, D
  about 37.5 s^-1; belly K about 308, D about 19.2; parent angular-acceleration coupling
  0.84-0.92; linear coupling consistent with m / I of the 0.8 m cube; no gravity term. These
  are the model's built-in constants, not engine facts.
- **pinned** (modes `'engine'` | `'ratio'` | `'absolute'`): the older model — x'' = −K x − D x'
  + r × f − alpha_parent (rotation vector in the parent frame) with r = tb, the bone's
  position from the model origin (0.346 m for the breasts), simulated at 60Hz, engine radial
  clamp. Its r × f coupling is a serviceable proxy on isolated clips; on gimp clips it
  overshoots the captured belly deviation about 2.5-3x (absolute error ~1.5-2.7deg).
- Jiggled palettes are cached per model in `_bake/<key>_j_<model>-<mode>-<hash>/`; inside
  that folder a solver bake of a clip the game loops is `<clip>.loop.npz`, any other bake
  `<clip>.npz` (`jiggle_d6.cache_file`, cache key version 2); a memo older than its raw bake
  is baked again.

How `_apply_jiggle_solver` bakes a clip (toolkit rules, chosen and measured; none of this is
read from the game):

- Looping clip (the game's `loop` flag, `clips[name]["loop"]` of the animation metadata; 156
  of 1,159 clips): laps are played from rest until the body state at the lap boundary
  repeats (`SOLVER_LOOP_TOL` 2e-5 on position, quaternion and per-step velocity) or 12 s of
  laps have gone by (`SOLVER_LOOP_SETTLE`), at least 2 laps, at most 40. One more lap is
  recorded and whatever end / start mismatch is left is spread over it, so the lap closes
  exactly. A fixed lap count does not work: walks and idles repeat after 1–2 laps,
  `EN4_COM_ATT_dash_cycle` needs about 20 (13 s), and `EN2_COM_MOV_run_cycle` never becomes
  exactly periodic. Laps used on 18 staged looping clips: 2–14; correction spread over the
  lap: 0.000–0.37°. A lap is F − 1 frames when the last frame repeats frame 0 in the parent
  pose (nearly every looping clip), else F frames.
- Clip that does not loop: the parent is taken to have moved at the velocity of the clip's
  first frame interval for 0.25 s (`SOLVER_LEAD_IN`) before frame 0. A clip that starts
  still therefore still starts at rest. On windows cut out of the two captures the frame-0
  error falls from 4.38° / 4.00° / 2.12° (BreastL / BreastR / JiggleBelly, at rest) to 3.44°
  / 2.90° / 1.83°; frames 1–30 are within ±4 %. Whole-capture error, frames 60 onward,
  against the at-rest solver: 2.31° → 2.24°, 2.36° → 2.40°, 1.64° → 1.63°.
- Fewer than 4 frames: returned unchanged.

Measured wrap discontinuity (jiggle bone relative to its parent, last frame against frame 0),
18 staged looping clips: `pinned` 1.42–4.85°; `solver` 0.00–0.03° on the 14 clips whose
parent pose closes and 0.18–0.75° on the 4 where it does not (the animation's own mismatch).
On the full export (all looping jiggle channels): Gimp skeleton, 35 channels, median 2.61° →
0.03°, maximum 7.02° → 0.50°; female skeletons, 94 channels, median 1.71° → 0.03°, maximum
5.63° → 3.72°, where the 3.72° is `EN4_COM_MOV_strafe_right_long`, whose `Spine2` itself
differs by 3.72° between its last and first frame.

Scoreboard (at-rest start, one physics step per captured frame, rotation error rms, BreastL /
BreastR / JiggleBelly; breast tracks 23 and 39 excluded):

    frames 8..     pinned 5.38 / 4.93 / 4.25°   pivot (capture) 3.15 / 2.73 / 1.99°   solver 3.02 / 2.70 / 2.35°
    frames 60..    pinned 4.75 / 4.61 / 3.63°   pivot (capture) 2.32 / 2.38 / 1.30°   solver 2.31 / 2.36 / 1.64°

Bone-origin error rms, frames 8..: pinned 15.8 / 15.1 / 5.6 mm, pivot 6.2 / 5.6 / 3.6 mm,
solver 6.0 / 5.6 / 4.2 mm. On the breasts the file-only solver equals the capture-fitted pivot
model; on the belly it is behind it in this like-for-like run and level with it once the
capture's step pattern is used (1.34° against 1.30°). Under the 55 fps time base and all
tracks, pinned -> pivot (BreastL / BreastR / JiggleBelly): rotation error rms 5.90 / 5.64 /
4.09 deg -> 4.29 / 4.13 / 1.96; origin error 16.4 / 15.8 / 5.6 mm -> 8.0 / 7.7 / 3.5; fitted
gain 0.34 / 0.35 / 0.16 -> 0.98 / 0.96 / 0.87; mean-magnitude ratio 1.05 / 1.02 / 0.52 -> 1.57
/ 1.47 / 1.58 (the ratio of about 1.5 is the effect of the zero-step frames and of segments
that start in mid-motion, see "Capture facts").

### Not established

- Whether the 0.8 m jiggle box collides with anything (the script sets no collision group on
  the boxes; `MockupBox` is a `CollisionNode` and does not go through the per-instance group
  counter 0x51d5ad; the resulting group is not established; the captures do not need it).
- Hair: no capture, and no staged bind has a `Hair` bone (synthetic test only).
- Why the swing orbit dies somewhat faster than the model's on a few violent capture events.
- That the high-level `D6Joint` functions (0x10082550, 0x100868c0) do not also act
  (inferred, supported by the agreement above).
- What the game played before a clip (the body never resets between states, so every start
  is an assumption); the game's own steady state on a looping clip (no capture of one in
  isolation exists); the large swing on dash cycles (`EN4_COM_ATT_dash_cycle` 10.7–11.9° mean
  against 5.6–5.9° with `pinned`; the parent turns at 200–390 °/s; no capture to check it
  against).

### Ruled out

- m_n*springdamping 0.8 is not a damping ratio (d = 2ζ√k ≈ 20.9) and not an absolute
  torque-domain NxSpringDesc damper; the values go into the NxJointLimitSoftDesc of the two
  swing limits, where they are force quantities scaled by the row's effective mass.
- The solver does not apply force = −k·x − d·v, nor a torque law
  `tau = spring*err + damping*vel`, nor the softening `solver_soften` k_eff = k / (1 + d·dts +
  k·dts²), d_eff = d / (same) at any dts (1/120 or 1/60).
- There is no planar wedge with one free swing axis (swing1 free to 45°, swing2 spring-
  restored): with a 0° semi-axis the elliptic cone has radius 0 and its one soft row restores
  the whole swing. An anisotropic mode with a free axis is an inverted pendulum that drifts to
  the clamp (~10deg) under gravity in a model that drives it with gravity.
- Gravity does not drive the pendulum (the game cancels it every frame); there is no static
  gravity sag (an idle sag of 1.6-1.7deg is a model artefact); the captured mean deviation is
  zero.
- The capture did not run at 30fps or at 55 fps (55Hz); the K / D pairs derived with those rates —
  k 166-170 / d 17.9-19.4 (30 fps), K 570 / D 37.5 and belly 308 / 19.2 (55 fps), per-axis
  K~6 / D~40 (parent X) and K~146.5 / D~10.7 (parent Z) — are not engine facts.
- The simulated body is not the 0.1 m box (that is the kinematic anchor); the lever is not
  tb (0.346 m) and the clamp is not on the angle.
- The physics step is 1/60 s, not the frame tick, and not two substeps of 1/120 s.
- The `.model` node aux records are collision volumes (§15), not jiggle joint frames; the
  joint is created at run time in the parent bone's frame; the swing axes are the parent
  bone's Y and Z, not the capsule quaternions.
- The "x1.7 dynamic amplitude gap" of the pinned model against a capture-fit AR(2) with gain
  1.4 was a comparison against the fit, not against the capture; the game-side writeback has
  no gain.
