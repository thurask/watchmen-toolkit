# Engine constants, section 10

One of the sixteen sections of [`../ENGINE_CONSTANTS.md`](../ENGINE_CONSTANTS.md), which says which
image an address belongs to and what the evidence tags mean. § numbers are its section numbers;
document names such as `re/placement.md` are relative to `docs/`.

## 10. Ragdoll, character controller, PhysX scenes

### PhysX scenes [code]

Two PhysX scenes (`PhysicsSystem` ctor 0x50d1e1): scene 0 holds the world, the character
capsules, ragdolls, triggers and jiggle boxes; scene 1 the cloth and its kinematic collision
bodies, without contact reports. A node's two collision-volume lists (§15) are the ragdoll
shapes (scene 0) and the cloth-collision shapes (scene 1). Scene start / fetch order per
frame: §3. The physics module sets only `NX_SKIN_WIDTH` (0x50d51f).

### Ragdoll [code + data]

The rig is data in the model file (`ModelRes::Read` 0x547006 → 0x51e1ad), not code:
`CharacterRagdollSetup` is an editor tool whose tables are the authoring defaults. A
`Character` instantiates the articulated body of model slot 0 only (vtable slot 41, 0x4bee1e →
0x51d5ad). 17 bodies, 16 PhysX 2.8.1 D6 joints, linear motion locked, swing / twist limits
mostly soft. Shapes are created 0.025 larger with a skin width of 0.025. While animated the
bodies are kinematic in collision group 4 (enemies), 8 (Rorschach) or 9 (Nite Owl); going
limp they become dynamic in place, solver iterations are raised from 4 to 10, and the script
sets velocities from the hit; a bone with a body takes the body's transform, every other bone
rides its nearest ancestor with a body. The gameplay capsule is a separate `NxController`.
Ragdoll is run-time PhysX and not part of clip playback. Toolkit: `wlib/ragdoll_rig.py`,
`docs/RAGDOLL_RIG.md`; rigs of all 13 models in `docs/re/wp2_ragdoll_rigs.json`.

Get-up (`CharacterVisual.command_update_ragdoll` 0x6bc3e2):

- **Animation value 6** (`CHARACTER_PELVIS_ROTATION`): `qpelvisbasis` = quaternion of rows
  (down, left, out); Q = basis ⊗ pelvis world orientation; A = rot(up, Q); B = horizontal A
  normalised (zero if vertical); D = B × up; E = rot(right, Q); value = 57.29578 × ATan2(E·up,
  E·D), where ATan2 0x5aa394 uses sign = −1 for nY ≤ 0. Edge cases: nY = 0 with nX < 0 gives
  −180; a vertical body with nY ≤ 0 gives −90. (`anim_meta.pelvis_rotation`; the four ragdoll
  values are described in `conventions.ragdoll_values` of `anim_meta.json`.)
- **Expand volume**: start when pelvis speed < 0.85; grow over 0.35 s (÷ timescale); overlap
  time accumulates and above 0.1 s restarts growth with timescale × 4 and counter + 1; free
  when fully grown for more than 0.15 s; the free flag is cleared every frame.
- **Enemy veto**: no get-up within 1.5 m horizontal of either playable character.
- **Kill rule**: counter ≥ 3, or death timer > 3.0, or fail-safe timer > 15.0 →
  `command_give_ragdoll_damage_increment(100000)`.
- Constant addresses: 0xa3d8b8, 0x9f8148, 0x9e664c, 0x9e5a40, 0xa11984, 0x9e5ff0, 0x9e6910,
  0x9eba80.
- Data: `m_tuseexpandvolumeforgetup` is never overridden (906 pc_p2, 758 pc_p1, 906 x360_p2
  fragments).

Ragdoll release and contact damage: §11 "Damage".

`CharacterRoot.StateDead` 0x6bb12a, every frame until it leaves its loop [code]: sets the
animation ctrl's `m_tforceupdate` (+0x2c) to 1, sends `CharacterVisual.command_update_animation`
0x5e44d69b (0x6bb7bc; it drives the addon bones, §9), and counts `ncountdown` (3.0) down while the
ragdoll mean speed is below 0.1, `binstadeath` is set or the body is not above the kill node
(y ≥ −100 when there is none), resetting it to 3.0 otherwise; `nubercountdown` (30.0) always
counts down. The loop ends when either reaches 0 or `m_tisplaceholder` is set (0x6bb54d). With
placeholder 0 the exit deletes the character fragment (method #162 at 0x6bbb54), unregisters from
the LOD controller, disables the children and freezes the head; with placeholder set it waits
without deleting.

Back to animation [code]: the get-up hand-over is `CharacterRoot.command_animation_driven_set_transform`
0x1a8cf123 (0x693871, `_root` state; args ground position, orientation). It places the root, sends
`command_reset_physics_state` 0xce2f241a to the capsule and, when the root is not a placeholder,
`CharacterVisual.command_state_animation_driven` 0x0f9b2d1d, and clears `_tragdolldriven`. The
visual's `command_pre_transfer_to_animation_control` 0x76d38e91 and
`command_start_transfer_to_animation_control` 0xfa65766a (both in StateRagdollDriven #38) come
first, from `AnimationCtrlWM` methods #73 / #74. StateDead sends none of these; whether a dead
body's disabled capsule takes the reset is not established.

Velocities at the start of ragdoll control (`CharacterVisual.StateRagdollDriven` 0x69ed7c entry, in order;
read from code):

- The bodies keep the velocity they already have; the entry reads it (`characterlib.GetRagdollMeanVelocity`)
  and does not reset it. It is the velocity PhysX gave the body for the last move it executed while kinematic
  (`v = Δx/(n·h)`, 0x10034c10; zero after a simulate with no target); neither `setKinematic(false)` nor the
  awake-body path of the readback writes it (`docs/RAGDOLL_RIG.md` "While the game runs"). Which game update's
  move that is: not established.
- `m_nnormragdollspeed` (CharacterVisual +0x58) > 0 and mean speed > 0.5 (f32 0x9e6174): every bone velocity is
  scaled so the mean speed equals it (`ScaleRagdollBoneVelocities`). `command_give_damage` 0x691b10 sets it to 3.5
  (f32 0xa554f0) in its killing branch; the entry resets it to −1.0 (f32 0x9e6a8c) at the end.
- `m_vragdollvelincrease` (+0x4c) is added to every bone (`AddRagdollBoneVelocities` 0x67a035), then zeroed; no
  script writer found.
- `m_vragdollcolliderimpulsevelocity` (+0x28) × `m_nragdollimpactforcefromcollider` → `SetRagdollMeanImpuls`; no
  script writer of +0x28 found.
- `m_vragdollcollidervelocity` (+0x34) × `m_nragdollimpactforcefromcollider` → `SetRagdollMeanVelocity`. Written
  by `ModelCollisionContactAdded` when a body's accumulated impact force passes `m_nragdollimpactragdolltrigger`:
  the colliding ragdoll's mean velocity. `m_nragdollimpactforcefromcollider` (CharacterVisualDef +0x10, caption
  "Transfer Force Scale") has registered default 1.2 (0x676a41); the shipped `CharacterVisual.fragment` stores
  1.2 as well (measured, pc_p2 extract).
- `m_vragdollcolliderangularvelocity` (+0x40) → `SetRagdollAngularVelocity` on ragdoll bone enum 32; only ever
  zeroed in script.
- The pelvis body's velocity with y = 0 is kept as `vinitragdollpelvisvelocity`.

### Character controller [code; `NxCharacter.dll` 2.8.1.6]

- Controller descriptor (0x4fdfb3): up Y; slope limit 45° always (constructor 0x4f60f1;
  `SetSlopeLimit` 0x4fe288 has no caller, no fragment property in 906 + 758 + 906 files),
  descriptor slope = cos 45° = 0.7071; skin width 0.025 (0x4fe1a4); step offset 0.5 at
  construction, then `m_ninitsteplimit` at `command_activate_collision` (call at 0x67cdfb):
  class default 0.1, 0.3 in the three `CharacterRootTemplate_*` fragments (all six sets; PC
  Part 1, PC Part 2 and Xbox 360 Part 2 checked); radius width/2 + 0.025 = 0.425, height 1.2,
  constrained climbing, interaction flag 2. Wall-stop and wall-slide angle 46°
  (`m_nangleforwallcontrol`, no override).
- **What the capsule's move collides with** [code]: `CharacterPhysics.command_attempt_move` passes
  `m_icollisionmask` (members +0x08, the pivot-sheet mask from the collision node, `command_activate_collision`
  0x67cc00) and `m_icharactercollisiongroupmask` (+0x0c) to `CharacterController.move`. `StateOnGround` 0x67d2a5 sets
  +0x0c on every entry to 2^0 + 2^1 + 2^2 + 2^5 = 39 (WORLD, ACTIVE_ / INACTIVE_CHAR_PHYSICS, DYNAMIC_WORLD; exponents
  from `fldz`, `fld1`, 2.0, 5.0 @0x9e97fc); `StateCharge` 0x67d89e sets its own. `command_activate_collision` also
  fixes +0x15c world group 1, +0x160 dynamic world 32, +0x164 ragdoll feedback 8, +0x168 object feedback 32 (2^0,
  2^5, 2^3, 2^5). A dead body is in a unique dynamic ragdoll group 24–27 (`StateRagdollDriven`), outside 39, so the
  capsule passes through it. Adding bits 24–27 (0x0F000000) to +0x0c after each `StateOnGround` entry is the
  narrowest switch: camera and AI casts use their own masks (inferred that `NxController::move` filters shapes by
  this mask alone, as in the PhysX 2.8 SDK).
- NxCharacter 2.8.1.6: proxy capsule 0.8 × size, kinematic; 10 sweep iterations; step offset
  only with sideways motion; sharpness < 0 = test move, sharpness 1 = no smoothing;
  `getPosition` is the exposed position, which the game refreshes itself at 0x502977. The
  game overwrites the proxy's 'CCTS' tag (0x4fe256); a controller still never hits its own
  proxy because the capsule sweep (PhysXCore 0x100ec7f0) reports nothing when it starts
  inside the other capsule.
- Environment cloth: radius 1.5, multiplier 2.0 (Part 2 `GameEssentials`), impulse = (1 −
  d/r) · multiplier · capsule linear velocity (0x667aca).
- Cloth world fixes: 0x507dd0 calls cloth vtable +0x74 with the vertex and then 0x4b96bc
  (0x507e42, 0x507e47) for an attachment value of −1; 0x4b96a8 loads `*(*(cloth+0xa4))` and
  jumps to 0x4b6e9f = `cmp dword [(x+0x24 & ~3) + 0x28], 6`; 0x4b96bc also needs byte cloth
  +0x118. `Physics::Cloth` vfunc 30 0x4f7572 stores the mesh item's +0x34 object at +0xa4;
  creation gate 0x50c95f. Xbox 360 Part 2: 0x8294fc30, test 0x822e33c8.
