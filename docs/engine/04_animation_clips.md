# Engine constants, section 4

One of the sixteen sections of [`../ENGINE_CONSTANTS.md`](../ENGINE_CONSTANTS.md), which says which
image an address belongs to and what the evidence tags mean. § numbers are its section numbers;
document names such as `re/placement.md` are relative to `docs/`.

## 4. Animation clips

### `.animation` header [measured: 1185/1185 files, zero mismatches]

    [f32 keyRate][f32 duration][u32 0][u32 keyCount][u32 frameRateScale]
    [u32 0][u8 1][u32 nameCount][names][tracks t in {0,1,2,3}][u8 0 terminator]

| Offset | Field | Meaning |
|---|---|---|
| 0 | f32 keyRate | keys per second == (keyCount−1)/duration exactly, 1185/1185 |
| 4 | f32 duration | true clip duration in seconds |
| 8 | u32 | 0 on all files |
| 12 | u32 keyCount | keys per track (t1/t2 tracks) |
| 16 | u32 frameRateScale | 1 = FULL, 2 = HALF, 3 = THIRD of the 30fps engine rate |

Decomp anchor: `Animation::SetFrameRateScaling` / property `frameRateScale`, editor dropdown
`items=FULL:1,HALF:2,THIRD:3` (`part_0019.c`, kernel/assets/animation/animation.cpp). Scale
histogram over the 1185-file corpus: FULL 71, HALF 354, THIRD 760 (49 FULL over the 1163 clips
of the character set). keyRate = 30/scale nominally (THIRD ≈ 10Hz, HALF ≈ 15Hz, FULL = 30Hz); the
stored keyRate varies slightly per clip because it is (nk−1)/dur. The name list starts at
byte 29 in all 6,912 clip files of Parts 1 and 2 on all platforms; `bake_v4.NAME_SCAN_START`
= 20 (the scan starts behind the five-word header). Leftover: 1 byte (the morph-block flag, 0; see "Reader" below) on every
file. Type-3 tracks: pos is f32x3 + 4 PAD bytes (0 in 10705/11125; 17 junk values repeated
across files = baker uninitialised memory, not data).

Reader [code]: `Animation` vfunc 24 0x5434af reads keyRate → +0x9c, duration → +0xa0, @8 → +0xa4, keyCount → +0xa8,
frameRateScale → +0x98; then 0x540fba reads @20 as an **event count** followed by 12-byte records `[u32][f32][u32]`
(0 in every file). A `u8` flag then creates `CompactSkeletalAnimData` (0x592d62; vtable 0xa406e0), whose reader 0x593fc3
reads the name list (`AnimData` base) and per track a `u8` type; factory 0x592e87:

| Type | Class | Reader | Payload |
|---|---|---|---|
| 0 | `AnimTrackTransFP` | 0x591698 | `u16 n`, constant rotation f32×4, `n` × int16×3 positions |
| 1 | `AnimTrackRotFP` | 0x591534 | `u16 n`, constant position f32×3, `n` × int16×4 rotations |
| 2 | `AnimTrackRotTransFP` | 0x591839 | `u16 n`, `n` × int16×7 |
| 3 | `AnimTrackConstPose` | 0x5918ce | 32 raw bytes, copied whole by its sampler 0x591899 |

The type-3 pad bytes are the fourth component of the pose's 16-byte position vector: read and copied with the pose,
not interpreted by the track. The last `u8` (the "terminator") is a second flag: 1 would create a `MorphAnimData`
block (0x58fac4; reader 0x58f3e9: name list, then f32 × channels × keyCount); every shipped clip has 0.

Console copies are big-endian; the PS3 and X360 copies of `EN4_EXP_MOV_dance_cage_small_C`
bake bit-identical to the PC cache (measured).

### Sampler [code]

Clip time → key (0x591975): t = clamp(time, 0, duration); f = (keyCount−1) × t / duration;
floor / ceil; lerp for positions, sign-corrected nlerp for quaternions. One index pair for all
tracks. keyRate and frameRateScale are not read by the sampler.

### Playback rate [code]

The page rate (SetAllSlotBlends 0x5b4ef7, 0x5b5175-0x5b51d0), over the slots of the page's
first populated layer:

    page.rate += ctrl.speed x slot.speed x slot.weight / clip.duration
    ctrl.speed = class m_nspeedfactor x GetGameSpecificSpeedFactor() x ctrl m_nspeedfactor

GetGameSpecificSpeedFactor 0x5ab837 = the controller's +0x10c slider times a game-mode
factor. No term depends on the character's velocity; no lifted script writes
`m_nspeedfactor` at run time. slot.speed is the slot's `speedFactor` property: +0x64 on an
AnimSlot (getter 0x4b30b1), +0x84 on an AnimBlendSource (impl), +0x134 on a
`PropertySequenceNode`. 707 of 1,290 states run at a speed other than 1; 214 of the 240
primary pair masters at 1.1. The slot `speedFactor` of the walk / run slots is 0.93 – 1.25
(anim_meta `speeds`, measured on Part 2 PC / Xbox 360 and Part 1 PC). A layer has two
parallel lists: the speed is read from `eAnimSlotList[i]`; weight (+0x80) and duration come
from `eBlendSourceList[i]`. A source's own `speedFactor` (+0x84) is 1.0 from its constructor
(0x594ba7) and is not copied from the slot (`SetAnimSlot` 0x593ac3 copies only the clip
name); the source's own update forms `slot × source` at 0x596346. Not read: who fills
`eAnimSlotList`.

Measured: at the header rate the `game_pivot` root speeds are walk 1.07–1.47 m/s, run
3.63–5.21 m/s (Part 2 PC / Xbox 360, Part 1 PC). `RSH_COM_MOV_run_cycle` is 1.333 s long.
Inferred: a captured "strut" of 1.43-1.63 s is a VELOCITY-blend page of the walk and run
clips (rate = Σ speed × weight / duration), not one clip sped up. On a capture window locked
to a single clip (`special_stomp`) the play position advances 0.3696 clip-frames per capture
frame with a sub-frame, linear residual: no hidden speed multiplier at the palette level.

Dance clips play at the header rate: `dance_cage_small_C` is 882 keys / 88s authored.

### Toolkit: baking

- `fps = (frames-1)/duration` (== keyRate × upsample); `bake_v4.fps_for()` is the one formula
  everywhere; bake_v4 returns true seconds. The `_bake` npz stores an explicit `fps` field;
  every clip is written at its header rate. `BASE_FPS` is in `engine_schema`.
- FACE clips (static poses, nk=2, header dur 30s) are exported at fps=2 (1 s hold)
  instead of 30 s strips — a deliberate deviation for Blender ergonomics.
- Derivatives for physics are taken on the original clip grid and then resampled; upsampling
  first turns linear-interpolation knots into acceleration impulses (20 m/s^2 spikes at idle).
- `_lerp_err` applied to stored palettes measures halving the stored rate again; only
  bake-time numbers are valid (36-51deg on a stored 1x cache is not a failure).

Ruled out:

- hdr[0] (keyRate) is not the duration. A pipeline that read it as the duration and divided
  by 3 was close only for THIRD clips (760 of 1163) and wrong by 1.5× for HALF and 3× for
  FULL clips.
- There are no per-clip speed multipliers (turn_180 / turn_90 / turn_settle / step_forward /
  step_back / run_start / run_stop, walk_cycle 2.3, run_cycle 2.6, dance 9.15 / 9.33): the
  rate formula has no velocity term and the captures match the header rate. With such
  multipliers `RSH_COM_MOV_run_cycle` was written 0.513 s long with 12 m/s of root motion.
- `nanimspeed` and `.sequence`-driven playback do not set the dance rate.

### Track types and constant positions [code]

`anim vtable+0x18` (0x593034) is true only for track types 0 and 2. For types 1 and 3,
FUN_00594cac (0x594d38-0x594d49) adds `pose.local[bone].pos` to the track's constant
position. The pose added there is a pooled rest pose (0x4bef74), reset each evaluation by
0x593685: the skeleton's reference locals (`char+0x36c`) with the position of every
parent-less bone zeroed. It is passed down unchanged and never written (results go to another
object, 0x596636). The reference comes from the model node records with node 0 dropped
(0x545019), so `Bip`, `GamePivot` and `interact` are roots; non-root reference positions are
multiplied by scale entry (parent − 1) of the character list at +0x360, default 1 (0x4c2fcd,
0x4bf188). Hence: root, type 1/3 → the constant; non-root, type 1/3 → constant + rest local
position; bone without a track → rest pose, so an untracked root is at 0 (0x5951c2).

Data: the constant `Bip` y of a prone pose clip equals the first keyed `Bip` y of its
continuation clip to 1 mm on twelve pairs checked (EN2 prone_back_pose -0.843 /
prone_back_start -0.843; RSH prone_back_Pose -0.867 / prone_back -0.866; ...), so a root's
constant is absolute, as the code says (its rest position is zeroed; the bind offset rsh
-0.073, nto +0.060, large +0.094 is not added).

Scope: 577 of 64,567 type-1/3 tracks have a non-zero constant; 435 are GamePivot / interact
(rest local 0, no effect); 23 `Bip`, 2 `Attach RHand`, the rest prop bones.
`EN1_COM_DMG_WPN_1H_disarm_RSH .animation` (file name contains a space) is one of the two
`Attach RHand` tracks (type 3, constant (−0.0744, −0.0625, −0.0032)),
`RSH_COM_WPN_2H_heavy_EN2` the other (type 3, (−0.0723, 0.0057, −0.0244)); by the code the
engine places the bone at rest + constant. In 308 Bordello clips the only zero-constant
type-3 `Bip` tracks are the 24 face clips. No capture covers either case: what the game shows
on these tracks is not established.

Toolkit: `bake_v4.py` follows the engine rule (pose rule 2; `bake_v4.POSE_RULE` is 3, which
adds the twist pass and exact track names): a type-1/3 constant on a non-root bone is added
to the rest local position, and a root with a zero constant or without a track is at 0.
Measured on the six sets of the six-set export (every clip baked on every body bind it is
exported with, 1,773 bakes per Part 2 set and 1,469 per Part 1 set; old rule against new,
largest joint displacement):

| Clip | Binds | What moves | By |
|---|---|---|---|
| `EN1_COM_DMG_WPN_1H_disarm_RSH` | medium, small, large | `Attach RHand` alone | 6.9–11.0 cm (Part 2), 7.7 cm (Part 1) |
| `RSH_COM_WPN_2H_heavy_EN2` | rsh | `Attach RHand` alone | 7.8 cm |
| `EN1_` / `EN2_` / `EN4_` / `RSH_COM_WPN_1H_right_arm_layer`, `RSH_COM_WPN_1H_idle_drop` (no `Bip` track) | large, rsh, bs2, female | the whole body, to `Bip` at 0 | 9.4 / 7.3 / 2.2 cm (the bind's `Bip` offset) |

9 of 1,773 bakes change on PC Part 2, 11 on PS3 and X360 Part 2, 8 of 1,469 on each Part 1
set. The two extra console bakes are `EN4_EXP_MOV_dance_cage_small_C` on `bs2` and `female`
(2.2 cm): a track-name scan that started before the header misread the big-endian copy as one
unknown track (a still pose of 768 frames; PC has 1,763 moving frames), which
`NAME_SCAN_START` = 20 prevents. On `medium`, `small`, `gimp` and `nto` nothing but the two
`Attach RHand` tracks can change (their `Bip` binds at 0, or every clip tracks it). The
arm-layer clips are overlays the game never plays alone. Face clips are baked on a head
model's own node list, whose roots are not the character's (`bake(root_rest="bind")`): 172 /
138 face bakes per set, none changes. The per-bone scale list (+0x360) is not read by the
toolkit; whether a shipped character carries one is not established. Cached bakes carry the
rule number and a cache of another rule is baked again.

### Bone name lookup and track binding [code + measured]

Character bone lookup chain: GetBoneIndex MSG handler 0x4bca76 -> FUN_004ba320 (char+0x190
skeleton container) -> FUN_004b6eb7 -> hash table at container+0xc0 (hash FUN_0042c126 =
h*2+c over bytes, compare FUN_00443545 = exact strcmp, case-sensitive, no prefix stripping).
The engine cannot match 'Bip01'->'Bip' or 'Interact'->'interact'. Clip tracks bind by name
through a global channel table (0xe157e0; search 0x53c0dc, exact compare 0x539eaf,
find-or-add 0x5429e4; skeleton map 0x53e3df; source map 0x594dde; an unmatched track is
skipped, 0x594cac). FUN_005936e2's short table at [*obj]+0x10 = 16-bit parent indices
(rest-world composer), not a name remap.

Consequences: Part 2 medium's `Bip02 *UpArmTwist` bones get no track (measured on 2,714
matched capture frames: rest local plus twist pass, median 0.16° / 0.03°, max 0.87°), and the
gimp's `Attach RHand` stays at rest in `EN2_COM_MOV_run_start_right_foot`, whose track is
`Bip01 Attach RHand` (2 matched frames: 0.26° against 91.28°). Part 1 binds the same way
(read from code, PC Part 1: GetBoneIndex 0x4b9754 → hash 0x42783a, exact compare 0x427a18;
channel table search 0x5339d3, compare 0x531a35, find-or-add 0x539506, skeleton map 0x5356dc
equal to Part 2; source map 0x58abd0 equal but for field offsets; the Animation reader 0x539fd1
renames no track), so in its 983 clips that name the track `Bip01 Attach RHand` an
`Attach RHand` bone gets no track there either (inferred from the code; no Part 1 capture). Medium models name palettes 'RUpArmTwist...'
against the bind's 'Bip02 RUpArmTwist...'; large models 'Bip01 Attach RHand' against 'Attach
RHand'.

Toolkit: `bake` matches track names exactly and places the twist bones with the twist pass;
the character export and `watchmen bake` use exact matching in both parts (measured on the
Part 1 exports against the prefix lookup: `Attach RHand` on every skeleton and the medium
skeleton's `Bip02 L/RUpArmTwist(1)` lose the track it gave them, the twist bones then placed by
the twist pass). The prefix-insensitive lookup (`'BipNN '`-prefix-insensitive, exact match wins)
is kept as `track_names="prefix"` for the head-model bakes, whose bind is the head model's own.
Mesh palette matching (`char_lib.load_parts`) is
prefix-insensitive with exact match winning; a dropped mid-list palette name shifts every
later skin index and is a red flag — only leading mesh-object names (before 'Bip') and a
trailing 'Interact' may drop. On medium with prefix matching the twist locals span 71.45deg /
16.06deg, equal to large / small (71deg range; 0.03deg when the tracks do not bind).

### Twist bones: per-frame alignment (0x5958f5, pairs 0x545019) [code + measured]

Measured on captured palettes (five skeletons; Bordello and NightClub traces): the X axes of
the four pairs agree within 1.1° in every captured palette (p99 at most 0.30°). The baker
with the pass is closer on 729 of 729 matched samples that the pass moves by more than 0.5°
(female 321, gimp 14, rsh 300, nto 94), and on 5,436 of 5,436 on medium with exact track
names; largest worsening 0.20°. `bake_v4.bake` applies it by default.

- **Call site.** The model pose update 0x4beeef calls the pass unconditionally at 0x4bf138,
  after the layer mix and 0x4b9c83 and before the vfunc at +0xb4.
- **Pairs** (0x545019, 0x545140–0x5451fd): T is a bone whose name contains "Twist" (string
  0xa3689c) and whose parent's name does not; S is the first k from 0 with `parent[k] == parent[T]`
  and k ≠ T. The parent table is filled in the same loop, so only entries k < T are defined: the
  partner is a lower-index sibling (measured: true in all 24 exported skeleton files of the six
  sets). Pairs: `ForeTwist` → `Forearm` and `UpArmTwist` → `UpperArm`, four per skeleton; each T has
  one child (`…Twist1`), which follows it.
- **Operands.** 0x594392 returns the model-space transform (quaternion at +0x10). a = row 0
  of R(q_T), b = row 0 of R(q_S): the two X axes.
- **Arc** (0x41f896): axis a×b normalised; θ = asin(|a×b| / (|a||b|)), replaced by π − θ
  when a·b < 0 (π at 0x9e5dd0); quaternion (n·sin(−θ/2), cos(−θ/2)) with 0.5 at 0x9e5dc8;
  the identity when |a×b| ≤ 1e-5 (0x9e802c).
- **Composition.** new = q_T ⊗ arc as a Hamilton product (0x595a85 onward): in the engine's
  convention T first, then the arc in model space, so T's X axis lands on S's X axis. The
  position is kept (0x595891 stores the result) and 0x595704 marks T's descendants for
  recomputation from their locals.
- **Gate.** 0x41fb55 converts each quaternion to Euler angles; the pass is skipped only when
  the two first components are exactly equal as floats. `apply_twist_align` does not model
  this gate (it skips on |a×b| ≤ 1e-5 only).

### Layers and the layer mix [code]

- `SetupNewPage` 0x5b7788 creates one `AnimLayer` per page (kernel/animation/animlayer.cpp:
  additive flag, ease in/out, weight, ANIMATION_LAYER enum). For each inner list of the
  state's layer list (the list index is blend +4, `m_ilayerindex`) it picks one blend node at
  random and makes a child `AnimLayer` with one `AnimBlendSource` per slot.
- A blend whose +0x20 is set gets `AnimLayer::SetIsAdditive(1)` (0x4e3663); blend +0x20 =
  `m_tlayeradditive` (9th registered property, 0x5a6f87; inferred from the registration
  order). When no blend of the page had it clear, the page layer is marked additive and the
  children are unmarked.
- The model pose update 0x4beeef starts from the rest pose (0x593685) and walks the layers
  (0x59668e, recursive; `+0x7c || +0x7d` is passed down to the child's +0x7d).
- A source under an additive layer subtracts the clip's first key: each track pose is
  composed with the inverse of the pose sampled at time 0 (0x594cac, inverse 0x591b74,
  compose 0x591e91).
- Mix 0x596636: a layer with +0x7c set and +0x7d clear adds a weighted delta. The delta
  rotation goes to axis-angle, an angle above π is reduced by the value at 0xc8e03c, the
  angle and the delta position are multiplied by the bone weight, then composed onto the
  pose (0x592a2f; π at 0x9e5dd0, 0.5 at 0x9e5dc8). The value at 0xc8e03c is 2π (bytes
  `db 0f c9 40`).
- Otherwise the layer blends per bone by weight (0x592c8d, a per-bone call of 0x4b26ef). The
  bone weight is the sum of the weights of the sources that have a track for that bone
  (0x594cac), so a partial-body clip leaves untracked bones to the layers below.
- An additive blend with "Force Playpos=1.0" always samples the last key (`UpdatePagePlayPos`
  0x5b61b9).
- The twist pass runs after all layers (0x4bf138).
- Measured (PC, raw class nodes): 256 Part 2 and 250 Part 1 states have two or more layer
  indices; 9 clips per part are never in a base layer. The table is in ANIMATION_META.md,
  "Layers". The baker bakes single clips; layer and additive mixing is not baked.
- Toolkit `GRIP 1H` / `GRIP 2H`: 2-frame partial animations per character GLB (channels only
  on the R-Hand subtree, +L for 2H; source = frame 0 of the family's WPN_xH_idle_stand,
  fallback idle_fidget / any WPN clip), NLA-layered over a body clip like FACE poses;
  `variant_glb.write_glb` accepts 4-tuple manifest entries (name, pal, fps, bone_indices)
  for partial animations.
