# Engine constants, section 12

One of the sixteen sections of [`../ENGINE_CONSTANTS.md`](../ENGINE_CONSTANTS.md), which says which
image an address belongs to and what the evidence tags mean. § numbers are its section numbers;
document names such as `re/placement.md` are relative to `docs/`.

## 12. Cameras, effects and particles

Report: `re/wp7_fx_camera_hud.md`. Consumer docs: FX_META.md (`wlib/fx_meta.py`),
PARTICLE_FORMAT.md (`wlib/particle_asset.py`). Read from code; constants from the
executable's bytes at the stated width; not checked in the running game.

### Finisher camera cuts

- **Cut placement** (`CameraCombatSpecialCuts.SetValidStartPos` 0x6341f7): angle term
  `((A + 180) / 360) * 2 pi - pi` (doubles 180 @0x9eaaf8, 360 @0xa00180, pi @0x9e5dd0) = A in
  radians, added to `MathLib.ToHeading(d)` 0x7800c0 = atan2(x, z); `ToDirection` 0x780210 =
  (sin h, 0, cos h). `angle != 0`: d = normalize_xz(target - actor), base = actor root; with
  `tLookAtAttackTarget` d is negated (-1 @0x9e8468) and base = target root; position = base +
  dir * distance + (0, 1, 0) * height. `angle = 0`: the perpendicular of the pair line at its
  midpoint (0.5 @0x9e5dc8), on the side of the current camera, the other side if the sweep
  (width = height = 0.2 @0x9ebc18) fails. `tKeepPreviousPosition`: the previous cut's target
  position, or the character camera's when there is none.
- **Where a cut's slow motion comes from** [code]: `CharacterRootLogic.command_animation_event_received`
  0x6a525e, branch event 59 (CAMERA_CUT), builds the `combatcutdata` from the event node's members and sends it with
  `CameraCtrl.command_set_combat_cut_data` (0xbd64ac28) → `CameraCombatSpecialCuts.command_set_cut_data` 0x6325c5.
  Mapping (cut field ← `AnimationEventWM` member): +0x00 ← `m_nvalue`, +0x04 ← `m_ttruth1`, +0x08 ← `m_ivalue00`,
  +0x0c ← `m_nvalue09`, +0x10 ← `m_nvalue02`, +0x14 ← `m_nvalue05`, +0x18 ← `m_nvalue10`, +0x1c ← `m_nvalue03`,
  **+0x20 `nTimeMultiplier` ← `m_nvalue04`** (members +0x30), +0x24 ← `m_ttruth2`, +0x28..+0x30 ← `m_nvalue06..08`. The cut
  state calls `WorldLib.SetTimeMultiplier(nTimeMultiplier)` (`StateTransition` 0x63312e; transitions 2 / 3 blend toward it); leaving the
  cut camera sets 1.0. So writing `m_nvalue04` = 1.0 on the CAMERA_CUT event nodes before a cut removes its slow
  motion and keeps the shot; the kill slow motion of `give_damage` (`_nslomotimemultiplier`) is separate.
- Look-at: `GetLookAtPosition` 0x634125; bone 18 = root + (0, look-at height, 0), else the
  bone's controlled world position. Bone type -> joint name: `CharacterVisual.SetupBoneMap`
  0x67a31e (§2). Hold update 0x633011: position fixed, aim recomputed; `UpdateWorldPos`
  0x633f28 has no caller (PC, X360, PS3), so the position is fixed for the shot; up = +Y
  (0x626a15). `WorldLib.SetTimeMultiplier` in `StateTransition` 0x63312e and at the end of
  the transition; `Reset` 0x62695d restores it.
- Blend 0x63312e / 0x6337aa: n += dt / T, HalfBell 0x779d40 = 0.5·(1 − cos πn)·sin(πn/2). The
  clock is the script `timepassed` global 0xe14304 (the game step; §3). The camera entity's
  own flag only decides whether its script runs while the game step is 0. Dropped when the
  horizontal view directions differ by more than 90° (0x634f62); 0.3 push-in sweep
  (0x9e650c). Return 0.9 s (0x9e5ecc) when the state is left without event 61. Co-op fov
  `ncoopfov` 75.
- Event cases: 61 0x6aa036 (`m_nvalue` blend back, `m_ttruth1`), 59 0x6aa7e4 (13 slots), 56
  0x6aae6f (also `m_ttruth3` + `_etarget01`: fire that effect at the point). The shake is
  `sin(time_factor × t) × (T − t)/T` in real seconds; events 29 / 30 / 31 / 60 / 69 fire
  effect ids 8 / none (the armour fires 0) / none / 12, 13 / 1, 10 (`fx.event_effects`).
- Data: 259 CAMERA_CUT events; cuts on 122 of 413 pairs (789 cuts, counting the 16 on four
  slave states `Countered_by_BS2_cattleprod_A|B`; at most 10 per pair); 175 side shots, 55
  kept positions, 29 angled; `look_at_height` is 0 on every shipped cut. 650 events carry
  stale slots of the node they were copied from. The table's `play_time_s` accounts for start
  position, slot speed and trigger kind.
- Not established: that a character's root is at floor level (inferred).

### Damage effects

- **TASER, not SHARP, fires the extra effect** (id 1 `ELECTRIC_ARMOR_DISCHARGE`, then the
  STEEL slot); SHARP selects the single `sharpweapon` slot
  (`CharacterEffectDef.command_play_damage_effect` 0x6673d0). No Part 2 weapon node has
  effect type TASER (15 WOOD, 4 STEEL, 2 SHARP). `g_efaketwilightladyweapon` is null in
  shipped data (§8).
- `FXGfxEffectCtrl`: `initialize_external` 0x73ccb6 hands the node to the PlayerCtrl of
  playable character `_iplayerctrl` (data: 0 on "RS GFX", 1 on "NO GFX"; 2 = both).
  `grademeta` exports `_iplayerctrl` and `m_tinitialgfxnode` as stored.
- Target highlight is dead code (`EffectsLib.Highlight` 0x714cc1 has no caller; both defs have
  bloom 0 and self-illumination 0).

### Gameplay cameras (FX_META.md "Gameplay cameras", `fx.camera.gameplay`)

- **Fight-camera (pad) distance** [code]: `CharacterCamera.InitializeCameraProperties` 0x655e27 (called only from
  `initialize_local` 0x64bead and the editor's `FilterExposedProperties`) fills `_cameraproperties` (members +0xfc,
  `list(cameramodeproperties)`): element 0 = exploration (uses `_ninitialblendintimeexploration`), element 1 = combat.
  `StateActiveCombat` 0x64c330 copies element 1 into its frame locals on entry (`StructType_Copy`), so the combat
  distances are that copy's `nMaxDist` +0x10, `nMinDist` +0x14, `nCollisionMinDist` +0x18 (struct field slots, 4 B
  each, at instance+4); a write to element 1 applies from the next combat entry. Exploration distance comes from the
  state manager's database items instead.
- **Movement basis** [code]: `PlayerCtrl.GetMoveStickWorld` 0x7f22e7 turns the stick into world space with the z axis
  of `PlayerCtrl._ecameractrl` (members +0x38, the CameraCtrl camera node) via `ConvertDirectionToWorldSpace`,
  flattened to the ground plane, stored in `_voldcamdirplane` (+0x90). While `_tcamchanged` (+0x8c, set by
  `command_activate_set_pos_camera` 0x7f420a) is set and the stick is held, the stored direction is reused; releasing
  the stick clears it. So movement follows whatever orientation that camera node has when the player update runs.
- **Frame order of input, character and camera** [code]: `PlayerCtrl` registers its task for manual resume at
  order 4 (`initialize_external` 0x7f4795), characters at 5 (0x6b3164), and `CameraCtrl.StateActive` 0x637f66 turns
  its own auto-resume off (`SetRunScript(false)`). The camera task is resumed only by the character it belongs to:
  `CharacterVisual.UpdateCameraCtrl` 0x67a127 resumes `PlayerCtrl.command_get_camera` (= `_ecameractrl`), called at
  the end of `UpdateAnimPoseAndCloth` 0x6b015d (sent from `CharacterRoot.StateActive` 0x6b367a after the animation
  update and after it resumes the capsule task, 0x6b9000) and from `StateRagdollDriven` 0x69ed7c. So one frame runs
  `PlayerCtrl.StateActiveDefault` 0x7f5365 (`GetMoveStickWorld`) → character update (animation, capsule, pose) →
  camera update. The stick is turned into world space with the camera orientation of the previous frame (one frame of
  lag); the camera of a frame is placed after the character has moved in it.

- `MathLib.PowerSmooth(v, power, initPower)` 0x77ab7b: `v = clamp(v, 0, 1); m = v^initPower;
  m > 0.5 ? 1 − 0.5·(2 − 2m)^power : 0.5·(2m)^power` (`fx_meta.power_smooth`; the same
  function is the page blend curve, §5). `SymmetricHalfBell` 0x597620: `0.5·(1 − cos(π·
  clamp(n, 0, 1)))` (`fx_meta.symmetric_halfbell`).
- Combat camera (`StateActiveCombat` 0x64c330, update 0x64cee1):

  | Value | Address | Type |
  |---|---|---|
  | 0.01 | 0x9e5fac | float |
  | −0.01 | 0x9fd4cc | float |
  | 0.1 / −0.1 | 0x9e9628 / 0xa22e58 | double |
  | 1.2 | 0xa46b8c | float |
  | 0.3 | 0xa00178 | double |
  | 1e-5 | 0xa54aa8 (float), 0x9fff88 (double) | — |
  | 1.5 | 0x9e5ff0 | float |
  | 0.5 | 0x9e5dc8 | double |
  | 0.8 | 0x9ea130 | double |
  | 0.3 / −0.3 | 0x9e650c / 0xa403f0 | float |
  | 0.2 | 0x9e97e8 (double), 0x9ebc18 (float) | — |
  | 0.25 | 0x9eb370 | double |
  | 1.5 | 0x9e8320 | double |
  | 1.9 | 0xa55538 | float |
  | 8.0 | 0xa06f18 | double |
  | 0.7 | 0x9e60d4 | float |
  | 0.02 | 0xa403d8 (double), 0x9e6170 (float) | — |
  | 7.0 | 0xa55530 | double |
  | 0.1 | 0x9e664c | float |
  | 3.0 | 0x9e8670 | double |
  | 5.0 | 0x9e97fc | float |
  | 2.0 | 0x9e663c | float |
  | −1.0 | 0x9e6a8c | float |
  | 0.033333 | 0xa55528 | float |
  | −0.0 | 0xa3eba4 | float |
  | −0.999 (`ProjectVector`) | 0xa75788 | double |

- Exploration camera (update 0x651b3d): fall-in speed gate 1.0 (`fld1` at 0x644609), step
  0.01 s (0x9e8460, double), stick thresholds 0.1 and 0.6 (0x9ea12c), convolution snap 0.001
  (0xaad40c), offset-X check factor 1.1 (0xa3f068).
- PvP camera (`CameraPlayerVsPlayer.UpdateCamera` 0x64748c): 0.5 (0x9e5dc8, double), margin
  and lower clamp 2.0 (0xc3cc78 double, 0x9e663c float), upper clamp 999.0 (0xa55430 double,
  0xa55428 float), −1.0 (0x9e8468, double); `hfov = radians(_nfov) · w / h` (0x643ec9);
  registered defaults fov 50, look-at height 1.4, pitch 0.45, smoothing 0.08 (0x658bce);
  `_nsmoothing` has no reader.
- Camera node (0x4a796c, 0x4a1eeb, 0x49e49c, 0x49e500): fov default 70.0 (0x9e6e50), clamp
  1..179 (0xc3cc48, 0xa00a98); near 0.05 with floor 0.05; far 1000, kept ≥ near + 1; viewport
  640 × 480. Only `fovVertical` is registered (string 0xa030a0). Setters: `SetFOVVertical`
  0x4a1eeb, `SetNearClip` 0x49e49c; the transform is set through `SetWorldPos` 0x47e785 and
  `SetWorldOrient` 0x483468 (this = entity + 0x58).
- `BoneAttacher` (vtable 0xa4061c): +0x134 the bone index (7 = Head), +0x58 the world matrix, row 3
  the position. Nite Owl has no head attacher; idle, a head is 1.576 m above the pivot (both from
  the running game).
- **Which FOV is on screen** [code, lifted scripts]: the node default 70 holds only until the first
  `CameraCtrl.StateActive` frame, which copies the active camera's `cameradata.nFov` through
  `SetFOVVertical` (clamp 1..179). `CharacterCamera` exploration (update 0x651b3d, the only mode with
  mouse look) blends to the state manager's `nVerticalFOV` (DEFAULT 45, COMBAT 60, ...); combat
  (0x64cee1, pad only) uses `_ndefaultfov` (55 single, 70 / 65 co-op) × the recoil / look-at FOV
  factor. The 45° vertical FOV of the apitrace frames is the DEFAULT exploration state.
- Camera tour: `TriggerActionCamera.initialize_local` 0x84b30f — action 0 needs a sequence
  child (first match, 0x849e59), actions 1 and 2 need an ancestor tour (0x84e905), action 3
  enters StateIdle directly. StateIdle 0x84bde2 starts the tour with a goto request
  (0x47a513), so the stack is `_root` > StateTour; a re-fire during the tour reaches the root
  handler 0x84b299, which in scene 30 (Tutorial) ends and restarts the tour and otherwise
  runs the base handler 0x84aea3, which fires the direct children. StateTour 0x84bed0: enable
  the sequence children, `SetRelPlayPos(0)`, Play, `command_set_camera`; the end test is
  relative position ≥ 0.99 (double at 0xa000b0); at the end the children are disabled, Stop,
  `SetRelPlayPos(1.0)`. Inferred: an action whose `_ndelay` is at or above about 0.99 ×
  duration gets its fire call only after it was disabled.

### Particles (PARTICLE_FORMAT.md, `wlib/particle_asset.py`)

- Loader `ParticleSystemAsset::vfunc_24` 0x55d3ed, writer 0x558a29, object readers 0x511f96 /
  0x511eb5, record application 0x510e5f (stops at the first record whose object id differs),
  record writer 0x5015d7.
- The emission axis is **+Y** (0x5560c1, constant 0x9e807c); `startTime` / `endTime` are
  compared with `fmod(clock, duration)` in **seconds** (0x55a722); the record's first dword is
  interpreted (object id); `particleOrientation` is at type +0xb0; `ProximityNoise` derives
  from `ParticleAffector`; `simulationMode` 2 is offered by the editor but rejected by the
  setter (0x55733e).
- `VarianceInitializer` 0x54964e; `GeometryCollisionAffector` 0x54bfab; the alignment ->
  vertex-shader mapping 0x583a62 (3 = RESTRAINCAM with 0.01 x stretchFactor, 4 =
  RESTRAINVELOCITY); the ring pool (0x55e17b / 0x55e07b: a full pool drops, capacity - 1
  usable); emitter auto-delete (emitter +0x14 = 4th argument of `CreateEmitter` 0x55d059,
  sweep 0x55c16c). RNG 0x54833c: `s = s * 0x19660d + 0x3c6ef35f`.
- Blend states by `blendMode` (0x5892c1): Normal srcAlpha / invSrcAlpha, Additive srcAlpha /
  one, Subtract srcAlpha / one subtract, Multiply dstColor / zero, Custom = `srcBlend` /
  `dstBlend` / `blendOp`. No shipped type is Custom, so the 9 non-default factor pairs are
  never applied.
- Mesh particle surfaces (`MeshParticleData`): §15 "Node collision volumes and the third list".
- Data: Part 1 uses `SurfaceSpawner`, `TerrainSurfaceSpawner` and `EventGeneratorAffector`;
  Part 2 does not. The Part 1 PC / X360 files have records without a type hash (read from
  data only).
