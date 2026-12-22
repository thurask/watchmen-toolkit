# Engine constants, section 16

One of the sixteen sections of [`../ENGINE_CONSTANTS.md`](../ENGINE_CONSTANTS.md), which says which
image an address belongs to and what the evidence tags mean. § numbers are its section numbers;
document names such as `re/placement.md` are relative to `docs/`.

## 16. Scene graph, levels and triggers

Read from code unless marked; constants from exe bytes.

### Scene graph

- World transform 0x48d789: local quaternion (0x422a16), local position in row 3, times the
  parent matrix when the pointer at pivot +0x40 is non-null; no scale term and no
  `parentLink` test. `parentLink` is tested at 0x4932b6–0x4932e1 (`cmp [scene+0x2d4],0; sete`
  makes the flag 1 in PLAY; a child with `[child+0xcc] != 0` is skipped only then); setter
  vfunc 35 0x48f3cb stores 0 for a value above 1. Attach 0x495bf6 walks +0x48 until the cast
  to `PivotNode` succeeds; 0x48f31f leaves the pivot parent null when the parent is the scene
  singleton. Sibling insert 0x48f556.
- Transform::SetWorldPos 0x47e785 (this = the pivot, entity + 0x58) [measured]: with a parent
  (pivot +0x40 non-null) the world position goes through 0x47d839 (times the inverse of the
  parent matrix, 0x4210e7) first; 0x47da30 then, when the value differs (0x47b374) or bit 5 of
  the owner's +0x12c is set, copies 16 bytes to the local row at pivot +0x4c (entity +0xa4 ..
  +0xb0) and, unless bit 7 of the flags is set, calls vfunc +0x90 of the owner at pivot +0x44
  with the flags (0x10 from SetWorldPos). Whether that
  call recomputes the world matrices (own and children) at once or marks them dirty is not
  established.
- Enabled 0x48e51d (bit 0 of +0x40, recursive); visible 0x48e028 (byte +0x55 AND the node
  behind the handle at +0x3c); 0x492b67 sets the handle to the nearest ancestor of class
  `PVSRootNode`; `Node::SetVisible` 0x48f69a only stores the byte and calls vfunc 27 (a bare
  `ret`, 0x48d561, for `Node` and `PivotNode`; `SubPivot` overrides it, 0x4996f1). During
  fragment instancing the load flag `[0xe15124]+0x31` is 1 (0x5473ee) and vfunc 14 skips the
  handle update; vfunc 29 sets it instead (0x49413d, 0x495bbe); when that runs after a load
  was not traced.
- SubPivot 0x4a5907 (find or create one per part i ≥ 1 by name, `pivotID` = i, rest pose
  unless byte +0x128; skipped when the ModelRes has `hasAnimation`, +0xe8: a model with an `.animation` of its own); `Model` vfunc 37
  0x49faaf draws a part only when its SubPivot passes 0x48dffd and 0x48e028.
- BaseModel constructor 0x4a8f99: `opacity` 1.0, `terrainAOGradient` 1.0, `geometryLodFactor`
  1.0, `geometryLodOverride` −1, `useConstantAO` false. LOD 0x49d00f (called from 0x573625,
  0x573d5d, 0x57435f): the override when +0x1c8 is not −1, else `geometryLodFactor` ×
  (distance − radius term) × scale into the threshold search 0x53a317. `Character` vfunc 37
  0x4ca09f needs `hasSkeleton` on the first ModelRes and waits until every listed ModelRes
  is loaded (0x4bea65).
- `CollisionNode` constructor 0x4a8944 (+0x14c = 1, +0x148 = 0, +0x189 = 0; book 0xa2f164
  `/pivotbooks/default.pb`); `SetPivotSheetID` 0x4a4c44; mask getter 0x48e154.
- Culling: `CullingBox.initialize_local` 0x70d525 writes `m_ecullinggroup` (hash 0x5f62b696,
  0x704f9b); `Culling` 0x70e0a4 runs only when the controller is enabled, from
  `command_viewport_render_begin` 0x70dba6, sent by `StateMain` 0x705138 each frame in game
  modes 1 and 4 (viewport 0) and 2 (viewport 1); hide / show 0x7052b9, 0x7054b8 (§13).
  Measured: 233 boxes on PC Part 2, every one a direct child of a `CullingGroup`.

### Track / TrackPoint, GeometryEffect, Wind, DecalManager (no instance in the level data)

- Track constructor 0x4b2ad4: `frameRate` (+0x198) 1.0; seven flags at +0x18c..+0x192 = 1,
  0, 1, 1, 1, 1, 0; the byte at +0x192 gives direction +1 when it is 0. Which property name
  has which offset is not established; neither are the segment formulas. No `Track` /
  `TrackPoint` in level scope (measured).
- GeometryEffect constructor 0x4be7f2: life 2.0 (0x9e663c), radius 5.0 (0x9e97fc), threshold
  0.02 (0x9e6170); flags 0, 0, 0, then 1 at +0x204, then 0. Update, matrix and draw: not
  established. No instance in level scope (measured).
- Wind constructor 0x49a53d: 1.0, 0.5, 0.5, 180.0 (0x9eb980), 0.5. The address of the
  singleton 0xe146bc occurs three times in the image, once in the constructor (0x49a5c3) and
  twice at 0x498461 / 0x498469 (measured by byte scan; that function was not opened). A
  reader that reaches a Wind node by reference or type query is not excluded. The update
  formulas are not established. No instance in the data.
- DecalManager constructor 0x4be917: 5 at +0x60, 2 at +0x64. No `DecalManager` or
  `GFXDecalEffectType` in level scope of either game; `GfxBlender` has 34 instances in Part
  1 (measured). Their function bodies are not established.

### Trigger, use-trigger, waypoint and level-flow classes

- Default exposure rule 0x5aa639: true iff the property name is `name`, `id`, `typename`,
  `script` or `enabled`. `TriggerActionGeneral` 0x85e3e8 and `TriggerActionParticle`
  0x86038f apply it to every property except `m_iactiontype` and `_bfireaction`;
  `TriggerUseFragment` 0x873568 sets enabled = (propertyinstance +0x10 != 0) instead (what
  +0x10 holds is not established). The per-type tables are `wlib/filter_exposed.json`.
- General run time 0x85f77b: types 10 and 11 dispatch to handler slots +0x64 and +0x68, both
  the empty 0x48d561; 12 jumps to the return; 17 and 18 write member +0x20 of the target,
  `TriggerUseFragment.m_tisfrozen`.
- Activator test 0x862e84 (types 0..6; 2 and 3 read the faction from the CharacterDef or the
  OnOffEnemies member; 6 compares the character type with 0x19). Volume entry 0x87b77a: the
  node "floor" is found on the trigger's parent; test floor y < character y − 0.2 (double
  0x9e97e8). Use 0x87d044: no distance, facing or button test; state 37 PullLever (types 5,
  9), 65 PullSwitch (10), 51 Lift (8), 44 SlideDoor (13, 14), 62 SqueezeUnder (1); type 0
  sends `command_fire_start_action` and `LockpickCtrl.command_activate_lockpick` and enters
  StateTrigger (68). Combat rule 0x695030: |enemy y − own y| < 2.0 (0x9e663c). Firing order
  0x880105, 0x879c07. Measured: 277 use triggers in PC Part 2 (types 3 ×91, 15 ×78, 13 ×31,
  14 ×31, 2 ×15, 10 ×10, 12 ×6, 0 ×3, 1 ×4, 8 ×4, 9 ×4); `m_tautoactivateplayer` false on
  all.
- Waypoints: `WayPointInit` 0x8b1062, `SetNextExclusiveCharacter` 0x8aa4e5,
  `command_delete_self` 0x8b2f41, `command_get_follow` 0x8b2f6c, selection 0x8b012b (nearest
  15, first 5 visible, 5 forward steps), `CanSee` 0x8b0988 (mask 0x200, offset (0, 1, 0) at
  0x9e807c), `IterateForward` 0x8b0da1, activation 0x8b3091 (a node already active stops the
  walk; a stopper node is set active and stops the propagation). Whether
  `StateInitAutoStart` 0x8aa1fb (state 17) runs is not established: no lifted class refers
  to it.
- `TriggerOscillateBox` 0x874b7a (disassembly 0x874cc7–0x874e0d): pow(2.0, −falloff·t) with
  base 2.0 at 0x9e663c; 2π as the double at 0xa0f220; gate 0.001 (0xaad40c); half angle
  +angle·0.5 (0x9e5dc8); first product with (0, 0, s, c) about Z using the X parameter set,
  second with (s, 0, 0, c) about X using the Z set, on the orientation read back from entity
  +0xb8. Impact 0x871b96: s = min(1, |contact force| / 10000) (double 0x9eb358); d = unit
  horizontal direction from the hitting actor to the node; `_nimpactforce` = −s·(d · node X
  axis), `_nimpactforcez` = −s·(d · node Z axis) (axes 0x9e806c, 0x9e808c); only an actor
  with a character root counts and one in the quarantine list is ignored.
  `command_reset_oscillation` 0x8718e6. `TriggerFireBarrelEffect` 0x874795: about X, then
  about Z with half angle −(`_vdirection.x`·angle)/2 (0x874a87); that the first factor is
  `_vdirection.z` is inferred. `PivotController` 0x7e70f8: type 1 adds
  `_vorientationoffset` and uses the up vector at 0x9e807c; the rest is not established.
- Conditions: Logical 0x86de58 (ANY count ≥ 1, ALL count = list length, SOME count =
  `m_icount` exactly; SOME occurs 17 times on PC); True 0x86f83e (repeats only when
  reactivatable and the parent has no property "m_tReactivatable"; with a delay ≤ 0 it sends
  `command_reset_trigger` without waiting); Visibility 0x873e94 (tests 1, 2, 6; 1.0 at
  0xc3cc48, 2.0 at 0xc3cc78, ray mask 4, 5.0 at 0x9e70a0); Character 0x8525fd (× 100, double
  0x9e5bd0).
- Stream blocks: `StreamBlockTrigger` 0x841c78 / 0x841d9d; `StreamBlockTriggerOneShot`
  0x847c78 (`cmp [edi+8],0; jne exit; mov [edi+8],1` at 0x847cb8: once; 20.0 s limit at
  0x9e66ac); `IsPlayableCharacter` 0x83a88c.
