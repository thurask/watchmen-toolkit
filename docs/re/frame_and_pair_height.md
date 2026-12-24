# Frame handedness on the six sets, and the partner's height in a pair

Two questions, both answered from the executables and checked against the exported files.

- **A.** Is the engine's space left-handed on every platform and in both parts, so that the
  toolkit's true-handed output (x = −engine x) is right for all six sets?
- **B.** At which height does the engine put the partner of a paired animation, and how far is
  that from "each character keeps the height of its own `GamePivot` track"?

Tags: **[code ADDR]** read from the executable at that address; **[measured]** counted on
files, with the counts; **[inferred]** with the reason; **[not established]**.

Programs read (Ghidra project `kapow_dedrm`, and the image files directly):

| Short name | Image | Addresses look like |
|---|---|---|
| PC 2 | `KapowMultiDEDRM.exe` | 0x42bb74 |
| PC 1 | `KapowMulti.exe.unpacked.exe` (Part 1) | 0x42a9c3 |
| X360 2 | `default.pe` of the Part 2 XEX, base 0x82000000 | 0x82a654e0 |
| PS3 2 | `p2.elf` | 0xc5468 |
| PS3 1 | `p1\kapowmulti.elf` | 0xc5468 |
| X360 1 | no unpacked image of the Part 1 XEX exists | – |

How twins were matched. PC 1 against PC 2: the two functions disassemble to the same
instruction list once absolute addresses are masked ("identical" below, with the instruction
count). PS3 1 against PS3 2: the same 32-bit words once branch targets and TOC displacements
are masked ("word-identical", with the word count). Xbox 360 and PS3 against PC: by reading
the decompiled function.

## A. Handedness

### A.1 What fixes it on PC Part 2

Before this note the frame rested on the output: text on props reads the right way round in
the true-handed files, the true-handed files are the exact reflection of the mirrored ones,
and the cull state seen in a capture agrees with the measured winding
(`ENGINE_CONSTANTS.md`, "Tangent frame, culling and winding"). The projection had not been
traced. It is now:

| What | Where (PC 2) | What it does |
|---|---|---|
| Projection | `FUN_0042bb74(fovDeg, near, far, aspect, out)` | t = tan(fov × two constants at 0xc79a48 and 0x9e5dc8; on PS3 the same expression carries π/180 and 0.5). out[0] = 1/(t·aspect), out[5] = 1/t, out[10] = far/(far − near), **out[11] = 1.0** (0x42bc0b), out[14] = −near·far/(far − near) (0x42bc1e), every other element 0. Row vectors, clip w = +view z, depth 0..1: the left-handed Direct3D form. **[code]** |
| View | render-view setup `FUN_00560cba` | copies the camera node's world matrix (node +0x58, 0x560d1e) and inverts it as a rigid transform: `FUN_004210e7` → `FUN_00420f81` transposes the 3×3 and writes −t·Rᵀ. No axis changes sign. Projection built at 0x560da2 from the camera's fov (+0x134) and far clip (+0x13c); view·projection is formed right after. **[code]** |
| Node matrix | `FUN_0048d789`, `FUN_00422a16` | world matrix = matrix of the local quaternion, position in row 3, times the parent. The quaternion matrix has m01 = 2(xy − zw), m10 = 2(xy + zw), m02 = 2(xz + yw), m20 = 2(xz − yw), m12 = 2(yz − xw), m21 = 2(yz + xw); used with row vectors that is v′ = conj(q)·v·q. Built from a unit quaternion, so its determinant is +1: no node, bone or camera can mirror. **[code]** |
| Cull default | state constructor `FUN_00429236` (immediate at 0x42930b) | low byte of state +0xb8 = 0x2f: cull field (bits 4–7) = 2, colour mask 0xf. **[code]** |
| Cull flush | `GfxDx9` vfunc 11, 0x45914a–0x459163 | `SetRenderState(D3DRS_CULLMODE = 0x16, field)` with the field unchanged, so 1 / 2 / 3 are D3DCULL_NONE / CW / CCW. **[code]** |
| Two-sided | `REDeferredMain2` vfunc 12 `FUN_00571d5d` | sheet +0xa4 set → 1 (none), else the default. **[code]** |
| Mirrored pass | "Reflection" pass `FUN_0056cd1f`, 0x56cdad | sets the cull field to 3 (CCW), the opposite of the default, because its view is a reflection (next row). **[code]** |
| Mirrored pass's view | `FUN_0056f503` (the caller of the pass, call at 0x56fa51), 0x56f7a2–0x56f812; `FUN_0055f743` | `FUN_0055f743` builds the mirror camera's world matrix from the camera matrix (+0x58..+0x88) and the plane (point → pass +0x198, unit normal → pass +0x1a8): position P′ = P − 2·dist(P)·n (2.0 at 0xc3cc78); the points P + up-row and P + forward-row (unit vectors 0x9e807c = (0, 1, 0), 0x9e808c = (0, 0, 1)) are reflected the same way and P′ subtracted, giving u′ and f′, both normalised; row 0 = normalize(f′ × u′); rows = (f′ × u′, u′, f′, P′). The camera's own right row is u × f, and for a reflection M, M u × M f = −M (u × f), so f′ × u′ = M·right: the three rows are the reflected camera axes and the 3×3 has determinant −1. The pass's view (+0x1b8) is the rigid inverse (`FUN_004210e7`, call at 0x56f7e6) of that matrix, a transpose, so it is a reflection too. The second output (pass +0x1f8) is a copy of the projection at `[0xe165ac] +0x140` reworked for the plane; not read further. **[code]** for the construction, **[inferred]** from the cross-product identity for the determinant |
| Axis flip on load | – | none found in the view and projection path. In the 161 functions Ghidra names as members of the animation-data, model and vertex-buffer classes (`AnimTrack*` 24, `CompactSkeletalAnimData` 7, `InterleavedSkeletalAnimData` 5, `AnimationData*` 8, `Model` 14, `ModelRes` 42, `MeshData` 4, `VertexBuffer` / `VertexBuffer_Dx9` 21, the rest effects and collision data) there is no `fchs` and no sign-bit `xor` apart from one in a particle affector (0x54cd66) **[measured]**. That is a scan, not a read: a negation written as a subtraction from zero or a multiply by −1, or sitting in an unnamed helper, would not show **[not established as a proof]**; A.3 shows the files need none. The quaternion-to-matrix code inlined in `CharacterController::Move` 0x5027b5 has the same elements as `FUN_00422a16` (m01 = 2(xy − zw)). The one known x negation in the engine is the bridge to Kynapse, a right-handed library (0x48110f, `NAV_DATA.md`). |

What follows **[inferred from the rows above and Direct3D's clip space, x right and y up]**:
the camera looks along its own +Z with +X to the right and +Y up, and nothing between a
vertex and the screen reflects. (right, up, forward) = (+X, +Y, +Z) is a left-handed triad.
The default cull removes triangles that are clockwise on screen, so the visible side is the
counter-clockwise one; a triangle seen counter-clockwise through this projection has its
right-handed cross product pointing away from the viewer, which is the "clockwise against the
normal" of the stored data (99.85 % of triangles, measured). Projection, cull and data agree.

### A.2 The same code in the other programs

| What | PC 1 | X360 2 | PS3 2 | PS3 1 |
|---|---|---|---|---|
| Projection | 0x42a9c3, identical (80 instructions) | `FUN_82a654e0`: same five elements, [11] = 1.0 | `FUN_000c5468`: same five values, placed by the permute masks at 0x1482460–0x148249f (lanes 0, 1, 2, 3): row 2 = (0, 0, far/(far − near), 1.0), row 3 lane 2 = −near·far/(far − near) | 0xc5468, word-identical (81 words); the same 64 mask bytes are in its data |
| Rigid inverse | 0x41d319, identical (147) | `FUN_82a80120`: transpose, −t·Rᵀ | `FUN_000a1d48`: vector form of the same. The permute masks at 0x14812a0 / b0 / c0 build rows (r0.x, r1.x, r2.x), (r0.y, r1.y, r2.y), (r0.z, r1.z, r2.z), the transpose; the translation has its sign bit flipped and is multiplied through them; lane 3 of row 3 is taken from the constant 1.0 (select mask 0x14812d0, value 0x14812e0) | 0xa1d48, word-identical (46) |
| View setup | 0x55f4a4: 356 instructions, 8 differ, all of them a field offset 4 lower (node matrix +0x54, fov +0x130, far +0x138) | `FUN_8232d728`: inverse of node +0x60 (call at 0x8232d848), projection written inline with [0x47] = 1.0 | inside `FUN_004223e0`: inverse of node +0x60 (0x4228a8), then the projection (0x42293c) | not matched by address |
| Quaternion matrix, node matrix | 0x41f60a: the same nine elements; the code differs only around the square-root guard; `FUN_004897a1` identical (252) | not located (vector code) | not located (vector code) | not located |
| Cull default | 0x42609d, identical (70); field 2 | `FUN_82a72bb0`: top byte 0xf2, field 2 | `FUN_000adf90`: top byte 0xf1, field 1 | 0xadf90, word-identical (117) |
| Cull flush | 0x45441d, same bytes as PC 2's 0x45914a | flush `FUN_82a32ae8` (live state +0xf0 against applied +0x1b8): the field goes unchanged to `FUN_82596548(device, field)` (0x82a3349c), which writes it into the low 3 bits of device +0x2948 and sets a dirty bit | `FUN_001533f0` and the flush `FUN_00158fc8`: field 2 → culling off; otherwise culling on and `cull face = 0x404 + field` | both word-identical (45, 283) |
| Mirrored pass | 0x5626cd: sets 3 before the "Reflection" marker, as PC 2 | `FUN_828c3a68` sets the field to 1 | `FUN_00437f08` clears the field to 0 ("counter-clock-wise") before the "Reflection" marker | not looked for |

**[code]** throughout; "not located" and "not looked for" are **[not established]**.

**PC Part 1** is the PC Part 2 code.

**Xbox 360 Part 2.** View and projection are the PC ones. The cull field is not PC's enum:
it is the low three bits of the device's rasteriser mode word, written as they are (table
above). Three values occur: 2 by default, 1 in the mirrored pass, 0 in a full-screen helper
(`FUN_82a322b0`, call at 0x82a32408). **[code]** Read as that word's bits (bit 0 cull front
faces, bit 1 cull back faces, bit 2 the front-face sense; the hardware's layout, not in this
executable) the default culls back faces with counter-clockwise front, which is PC's "cull
clockwise", the mirrored pass culls the other side with the same sense bit, and 0 culls
nothing. **[inferred]** for the bit meanings; that default and mirrored pass are the two
one-sided values and the full-screen helper uses the third fits no other reading. On all
three platforms the mirrored pass uses the opposite of the default: PC 2 → 3, Xbox 360
2 → 1, PS3 1 → 0.

**PS3 (both parts).** View and projection are the PC ones, depth range included. The
differences are in the layer under them, and each is compensated:

- The cull field is an enum of its own, named by the state dump in the executable: 0
  "counter-clock-wise", 1 "clock-wise", 2 "none" (strings at 0x14821d8, 0x14821f0,
  0x1482200, printed by `FUN_000b8a08`). The default 1 is the same choice as PC's
  D3DCULL_CW. **[code]**
- Front face is set once, to 0x901 (counter-clockwise), in the device set-up `FUN_0016d230`
  (`li r4, 0x901` at 0x16d47c, the call at 0x16d480); the cull face is 0x404 + field, so
  "clock-wise" culls 0x405 (back) and "counter-clock-wise" 0x404 (front). **[code]**
- The viewport is set with an explicit scale and offset (`FUN_00153578`, call at 0x153754):
  scale = (w × 0.5, **−h × 0.5**, 1.0), offset = (x + w × 0.5, y + h × 0.5, 0), depth 0..1.
  The height is negated at 0x1536a4; 0.5, 1.0 and 0.0 are read through the TOC. The negative
  y scale maps clip +y to the low rows, which is what Direct3D's viewport does by itself.
  **[code]**
- In Part 1 the viewport function and the device set-up are word-identical to Part 2's (197
  words, and the first 395 of `FUN_0016d230`, with the same `li r4, 0x901`). **[code]**
- That row 0 is the top of the picture, and that the hardware judges winding in the sense of
  the picture as displayed, are properties of the PS3 graphics library and not in this
  executable. **[inferred]**: with the same data and the same default ("cull clockwise") as
  PC, the opposite sense would draw every one-sided mesh inside out, and a bottom-up raster
  would draw the game upside down.

### A.3 The files

One sign and one skinned character per set, read from the raw model and stream files of the
current export with the toolkit's header-driven decoder, positions and normals as stored
(part space), triangles in file order. "Against the normal" = the right-handed cross product
of a triangle points away from the sum of its three vertex normals. **[measured]**

| Asset | Vertices | Triangles | Against the normal | pc_p1 | ps3_p1 | ps3_p2 | x360_p1 | x360_p2 |
|---|---|---|---|---|---|---|---|---|
| `fire_extinguisher_sign_01.model` (format 5) | 4 | 2 | 2 | same | same | same | same | same |
| `dock_signs_notrespassing_01.model` (format 5) | 24 | 12 | 12 | same | same | same | same | same |
| `rorschach.model` (format 6, 11 buffers) | 5,281 | 6,868 | 6,866 | same | same | same | same | same |

"same" = the same counts as pc_p2, the index lists equal to pc_p2's, and the positions equal:
largest difference 0 on the signs in all five sets and on the character in pc_p1, 0.00049 m
on the character in the four console sets (their positions are half floats). With x negated
the largest difference would be 0.203 m, 0.807 m and 1.276 m. So the six sets hold one and
the same geometry in the same space with the same winding; none is stored mirrored.

### A.4 Verdict per set

| Set | The true-handed marking | Rests on | Would settle what is left |
|---|---|---|---|
| pc_p2 | **CONFIRMED** from code | A.1 | – |
| pc_p1 | **CONFIRMED** from code | identical functions, A.2; identical files, A.3 | – |
| x360_p2 | **CONFIRMED** from code for view, projection and cull; the meaning of the three cull bits is the hardware's, inferred | A.2, A.3 | the console's register reference, or one screenshot of a wall sign |
| ps3_p2 | **CONFIRMED** from code for view, projection, cull and viewport; the last step (raster origin, sense of winding) is inferred | A.2, A.3 | the library's reference for the viewport and front face, or one PS3 screenshot of a wall sign |
| ps3_p1 | as ps3_p2 | the same functions at the same addresses, word-identical; A.3 | as ps3_p2 |
| x360_p1 | **not established from code**; inferred right | A.3 (its files are the other five sets' files), and both other platforms run the same code in Part 1 as in Part 2 | unpacking the Part 1 XEX to an image and repeating the word comparison against `default.pe` |

Nothing found says the marking is wrong on any set. Not compared on any console set: a
picture of the running game.

## B. The partner's height

### B.1 Which node, which height

- The partner's start is `M · (I0 − Δ)` with M the world matrix of the **master's
  CharacterVisual node**, all three components (`placement.md` §4). **[code 0x6b92c1–0x6b9305]**
- Where that node is, `CharacterVisual.UpdateAnimPoseAndCloth` 0x6b015d **[code]**:
  - master, normal physics: position = **capsule node position** + the visual offset
    (CharacterVisual +0x80) × (1 − w) + velocity × the physics time not yet simulated + up ×
    `m_nheightoffset` (CharacterDef +0x68, read at 0x6b070e and 0x6b03e2) × a ramp that
    rises to 1. w = timer (+0x90) / blend-in time (+0x8c), clamped to 1, the timer advancing
    by the frame time (0x6b01c3–0x6b0208): the offset left by the last absolute animation
    fades out linearly over the blend-in time.
  - a character in absolute mode (capsule data +4 == 3, tested at 0x6b0220): position = the
    capsule's absolute target (capsule data +0x7c, 0x6b0250) + the same fading offset, and
    the target's orientation. No `m_nheightoffset` term.
- `m_nheightoffset` is 0.0 in all 14 character definitions of PC Part 2. **[measured]**
- The capsule node's origin is the middle of the capsule: teleport puts the capsule at the
  given point + (0, height × 0.5, 0) (`placement.md` §2), and the capsule is 0.8 wide and 2.0
  high in all three root templates (`wp2_physics.md`). So on a floor the node is 1.0 m up,
  for every character. **[code + measured, from those notes]**
- So "the master node's height" is the **middle of the master's capsule**, which PhysX
  keeps on the ground: the capsule is a dynamic rigid body, radius 0.4 and 2.0 m end to end,
  under the scene's gravity (`controller_and_ragdoll_switch.md` A.5). It is not the clip's
  pivot track and nothing snaps it; on level ground it is 1.0 m, the height the `GamePivot`
  track is keyed at, less the depth a resting contact keeps.
- That depth: 0 right after a teleport (the capsule's bottom is put on the given point,
  **[code]**), and between 0 and one skin width, 0.025 m, once the capsule has settled
  **[inferred from the uninflated shape and the SDK's description of skin width; the contact
  code was not read]**. So the centre rests at 0.975 to 1.0 m and the feet meet the floor to
  within that depth. No −3.0 m/s sink and no sweep that stops a skin width short apply: those
  belong to the `NxController` path, which no shipped character takes
  (`controller_and_ragdoll_switch.md` A.4).
- The velocity term is the dynamic capsule's own linear velocity (`RigidBody` slot 33
  0x4f40e5), which `DccUpdate` clamps to ± 7 m/s horizontally and −8 .. +2 m/s vertically.

### B.2 What happens to the partner's height afterwards

- `command_absolute_update` 0x67f7b0 **[code]**: target = start node position + the start
  node's rotation applied to the partner's own track-0 displacement, in three dimensions;
  blended from the entry pose while the blend timer runs (gate +0xb8 at 0x67fdb3); handed to
  the capsule as it is (the class handler pushed at 0x67ffa7). Nothing in it tests the
  ground, clamps y or adds a height. Only in capsule states 4 and 0x28 does its last block
  (0x67ffdb–0x68000a) compare heights, and only to report a distance to the animation value.
- The wall correction of `DccJoint` moves the target in x and z (`ANIMATION_META.md`).
- At release the capsule returns to normal physics from where it is; the difference between
  the drawn node and the capsule goes into the visual offset and fades as above.
- The engine never reads the height a `GamePivot` track is keyed at, only its change since
  the first key (`get_slave_pos_offset`, the per-tick velocity). **[code, `placement.md` §3]**

### B.3 The residual, every pair of PC Part 2

Relative to the master, the engine has the partner's node at
`I0.y − (GP_m(t).y − GP_m(0).y) + (GP_p(t).y − GP_p(0).y)`; "keep your own height" has it at
`GP_p(t).y − GP_m(t).y`. The difference does not depend on t:

```
engine − own height = I0.y + GP_m(0).y − GP_p(0).y
I0 = the master clip's interact key 0, or (0.11, 0.04, 1.12) when that is exactly zero
```

Computed from the raw clips of the export for all 413 pairs of `anim_meta.json` (240
primary). **[measured]**

| | All 413 | Primary 240 |
|---|---|---|
| exactly 0 | 401 | 234 |
| not 0 (all of them above 1 cm) | 12 | 6 |
| largest | 0.042 m | 0.042 m |

| Master clip | Partner clip(s) | engine − own height | Why |
|---|---|---|---|
| `RSH_COM_ATT_finish_EN2_B` | `EN2_COM_DMG_finish_RSH_B` (primary), `EN1_…` (2 rows), `EN4_…` | −0.042 m | the marker is keyed 4.2 cm below the pivot |
| `RSH_COM_ATT_finish_EN1_A` | `EN1_COM_DMG_finish_RSH_A` (2 rows, primary), `EN4_…` (primary), `EN2_…` | +0.040 m | no marker: the default offset has y = 0.04 |
| `EN1_COM_ATT_counter_NTO_B` | `NTO_COM_DMG_counter_EN1_B` (primary) | +0.040 m | the same default |
| `RSH_COM_WPN_1H_counter_EN4` (primary), `…_EN1`, `…_EN2` | `EN4_COM_DMG_counter_RSH_1H` | +0.019 m | the partner clip is keyed at 0.981, which the engine does not read |

Inputs behind it: the master's first key is at 1.0 on all 413 rows, the partner's at 1.0 on
410 and 0.981 on 3; `I0.y` is 0 on 404, 0.04 on 5 (the default, taken because the first key is
exactly zero; the toolkit's `placement.source` agrees on every row) and −0.042 on 4. No
`GamePivot` track of any pair clip changes height (largest change 0.0 on masters and on
partners), so the two terms in t are zero and the master's vertical root motion is not a
question for these clips.

**Is it fully explained?** From the files and the code, yes: three causes, 12 rows, nothing
else. What the files cannot show, and no capture has: the fading visual offset and the
velocity term of the master's node at the moment of placement, uneven ground (the partner is
put at the master's capsule height and keeps that height until release), and whether the
1.9 cm and 4 cm are visible in the game. **[not established]**

### B.4 For a consumer

Put the partner's `GamePivot` at the master's pivot height + (`I0.y` + `GP_m(0).y` −
`GP_p(0).y`), then add the partner track's own change in y. On 401 of 413 pairs that is
"keep your own height"; on the 12 rows above it differs by 1.9 to 4.2 cm. `anim_meta.json`
carries the term in brackets as `pairs[].placement.partner_height_offset_m`.

The other sets, by the same computation on the raw clips **[measured]**: Part 2 on Xbox 360 and
PS3 has the 413 pairs and the 12 rows of PC. Part 1 has 237 pairs (134 primary) on each platform:
0 on 229, and 8 rows with the masters of the first three lines above, 5 of them primary (`RSH_COM_ATT_finish_EN2_B`
−0.042 on 3; `RSH_COM_ATT_finish_EN1_A` +0.040 on 3; `EN1_COM_ATT_counter_NTO_B` +0.040 on 2).
No `GamePivot` track of a pair clip changes height in any set.

## Not established

- The Xbox 360 Part 1 executable (no image).
- Xbox 360: the quaternion-to-matrix code. Four routes have failed: its element pattern;
  the writers of node +0x60; the `PivotNode` function table (on PC the node update
  `FUN_0048d789` has one caller, `PivotNode` slot 36, but the Xbox 360 image holds no RTTI
  type names, so the table cannot be found by name); and the callers of the rigid inverse
  `FUN_82a80120` (37 functions; what they call besides it is led by two 224-byte vector
  helpers `FUN_82591018` ×14 and `FUN_825910f8` ×6, none of them a node update). Untested
  lead: `FUN_82a7e9b8` (888 bytes, four of those callers), in the same library as the
  inverse. Also open: the bit meanings of the rasteriser mode word.
- PS3: the quaternion-to-matrix code. The same four routes: the first two as before; no
  type-info name `9PivotNode` in the image; and the 120 callers of the rigid inverse
  `FUN_000a1d48` share `FUN_000a0ff0` (1,768 bytes, 21 of them, through the wrapper
  `FUN_000a16e0` 37), which is the opposite conversion, matrix to quaternion (it branches on
  the trace m00 + m11 + m22 and on the largest diagonal element) **[code]**. Untested lead:
  the functions between 0xa16e0 and 0xa1d48, the same library. Also open: the library's
  raster origin and winding sense.
- A reflection in a vertex shader. The PC shaders transform by world·view·projection
  (`wp1_renderer.md`); the console shader binaries were not read.
- Model and animation loaders: the scan of A.1 found no negation in the named class
  functions; they were not read line by line.
- The mirrored pass on the consoles: its view matrix was read on PC Part 2 only.
- The size of the fading visual offset of the master node during a pair, and the depth a
  resting capsule keeps in the floor in the game (0 to 0.025 m by the code, B.1).
