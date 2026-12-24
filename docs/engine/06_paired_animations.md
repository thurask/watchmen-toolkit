# Engine constants, section 6

One of the sixteen sections of [`../ENGINE_CONSTANTS.md`](../ENGINE_CONSTANTS.md), which says which
image an address belongs to and what the evidence tags mean. § numbers are its section numbers;
document names such as `re/placement.md` are relative to `docs/`.

## 6. Paired animations: master and slave (`re/placement.md`, `re/events.md`)

Consumer-facing rule: `docs/ANIMATION_META.md`. Engine quaternion convention in this code:
products are "child * parent" (Hamilton), vector rotation is conj(q)·v·q.

### Handshake [code]

- Trigger: `AnimationCtrlWM.SetupNewPage` 0x5b9afb–0x5b9b54. A new state with a non-zero
  `Master of` (+0x30) and a partner sends `request_me_as_dual_animation_partner` (0xb47fc836)
  and `goto_slave_mode` (0xa3a6f711, args MasterOf id) to the partner's CharacterRoot.
  `CharacterRoot.command_goto_slave_mode` 0x693b2e picks the slave state with
  `AnimationStateGroupWM.command_get_valid_state` (0x499d201a) and sends
  `command_goto_slave_mode_state` (0x4b150a3d).
- Slave lock (impl): goto_slave_mode 0x5b32a2 -> ForceToState 0x5b4933 with ease -1 ->
  SetupNewPage, whose tail passes page +0x0c to the absolute-mode message. goto_slave_mode
  stores the master's first animation source in the partner controller's _eslaveof (+0x60).
  UpdatePagePlayPos 0x5b5756-0x5b57d0: body stack, top page, _eslaveof set -> page.playpos =
  the source's position (time / duration, 0x591920); cleared when that is >= 1. The pair is
  locked in play position and runs at the master's rate. On 145 of 240 primary pairs the two
  states have different slot speeds (master 1.1, partner 1.0).

### Placement [code]

- The placement block (`CharacterRoot.StateActive` 0x6b367a, block 0x6b9035–0x6b94e9) runs
  EVERY tick, behind three tests: own capsule is_absolute_mode, own controller
  is_in_slave_mode (controller +0x60 != 0), partner (controller +4) != 0.
- `start_pos = M · (I0 − Δ)`, `start_orient = r * Q_M`: M / Q_M are the world transform of
  the master's CharacterVisual node (CharacterRoot data +0x24; +0x28 is the capsule); I0 =
  `get_interact_initial_pos` (0xa591eb43), Δ = `get_slave_pos_offset` (0x90349206, 0x5af879,
  uses track index 0 literally at 0x5af938) = track0(t) − track0(0); r = (0, sin c, 0, cos c),
  c = −π/2 from the float at 0x9e8440; the product is r (x) Q_M in Hamilton terms. I0 == 0 →
  (0.11, 0.04, 1.12) from 0xa5f02c / 0x9e616c / 0xa5f028. Written to capsule +0x10
  `m_vWorldStartPos` and +0x28 `m_qWorldStartOrient`.
- anchor_pos(t) = M(t) · (I0 − (GP_m(t) − GP_m(0))): the subtraction cancels the master's own
  translation, not a turn of its node.
- Capsule property offsets (hash-matched): +0x10 m_vWorldStartPos, +0x1c m_vWorldEndPos,
  +0x28 m_qWorldStartOrient, +0x38 m_qWorldEndOrient, +0x4c m_vAbsInteractPos, +0x58
  m_qAbsInteractOrient. Clip data: +0x48 = GamePivot track index, +0x4c = interact track
  index. Capsule +0x7c..+0x84 = the partner's target; +0xb8 = the mode flag.
- The start frame the capsule uses is a PivotNode "worldstartnode" created at state init
  (`StateAbsoluteAnimation` 0x6a1e1d, which also stores −GP(0)). It is refreshed from the
  properties +0x10 / +0x28 only by command_update_world_data 0x6b201d, which runs only while
  capsule +0xb8 != 0.
- Writers of capsule +0xb8: `command_goto_animation_mode` 0x67bd36 (= args 4, which
  command_goto_phys_absolute_mode 0x68a79f sets to 1 iff the state's special handling is 0;
  in the flag-1 branch with capsule +0x48 == 0 the stored start is kept);
  StateAbsoluteAnimation one tick after init (= 0 if the state has Master of); the
  ABSOLUTE_GOTO_TARGET_POS event (28, 0x6a9dca: capsule data +0xb8 = 1, nothing else).
- The master: no shipped master state is an absolute animation (data), so SetupNewPage sends
  it to normal physics mode. It gets no start frame and is never snapped.
- The partner: enters absolute mode at its own current pose (flag 0); the block's output is
  ignored until the event sets the flag; then `CollisionCapsuleNode.command_absolute_update`
  0x67f7b0 blends from the ENTRY pose (captured at state init) to the anchored track: pos =
  start + R(start_orient)·(GP(t) + loopOffset − GP(0)); orient = q_GP(t) * start_orient;
  timer -= clamp(dt, 0, 0.1); w = timer / blend. The blend time is the partner state's own
  ease-in. A slave's visible node holds its entry pose until +0xb8 is set (0x67f727, `DccUpdate`
  0x680654).
- Once the flag is set the master's capsule drives the partner: DccUpdate 0x680654 ->
  DccJoint 0x6a3d71 sends absolute_update(apply = 0) to the partner's capsule, sweeps to its
  predicted position, and drives an EmbeddedJointNode ("DualAnimationJoint") there; level
  geometry moves both.
- m_vAbsInteractPos / Orient are written by scripted interactions (command_play_specific_anim
  0x6af969, TriggerCharacter.StatePullSwitch 0x896bb0), not by combat.
- `command_get_slave_alignment` 0x5b0ddf is a stub (identity quaternion);
  `get_slave_pos_at_time` 0x5b0698 is called by hash 0xe873fd55 from the auto-align step of
  StateActive.
- The pair ends by the partner's LEAVE_ABSOLUTE_MODE event (19, 0x6ac8de: goto_phys_normal_mode
  (capsule -> StateOnGround, position kept), leave_slave_mode on both sides, break_joint), by
  the partner's watchdog in StateActive (partner null or dead, or the master has left the
  paired state), or by the master changing state (SetupNewPage, DualAnimBroken 0x675f4f).
  Position is kept; there is no snap. KILL_ANIMATION_PARTNER (20, 0x6ac5f6): give_damage of
  100000 to the victim and the partner link cleared; no transform is written. No event case
  writes a partner's position or orientation. LOOK_AT_TARGET (45, 0x6a86ae) is a camera event
  (command_lookat_target_timed); no character field is written.
- No mirroring and no per-character scale anywhere in these functions. Pairs do not loop
  (data).
- **Master node = GamePivot frame.** `UpdateAnimPoseAndCloth` 0x6b015d sets the node
  orientation to (0, sin(−h/2), 0, cos(−h/2)), h = `m_nfaceheading` (0.5 at 0x9e5dc8);
  `UpdatePagePlayPos` 0x5b56a9 stores GamePivot-local velocity and minus the twist rate. The
  anchored partner is rigid in that frame and swings with a turning master: the anchor swings
  on 39 of 240 primary pairs (14 master clips; over all 413 candidates 60 pairs and 22 master
  clips). Not established: whether the visual node and the capsule share an origin.
- **Body = GamePivot(t) + R(q_GamePivot(t)) · joint.** Data: `interact` is world-fixed to 1
  cm on 67 of 72 turning clips with conj(q)·v·q, on 0 without.
- The quaternion tolerance at 0xd91bf8 = 0.0 (inferred: byte scan: 11 references, all `fld`
  (`d9 05`); the four neighbouring globals are addressed absolute-only; the image has no
  relocation directory; the address lies in the zero-filled tail of `.data` (the file-backed
  part ends at 0xd90000), and no instruction stores to it directly; no instruction hands out an
  address within 0x10 below it either (immediate scan of 0xd91a00–0xd91e00: the nearest is 0xd91be8,
  the 8-byte QueryPerformanceFrequency result of 0x425885, then 0xd91c1c); not read in a debugger).
  The Ghidra reference database agrees: 11 references, all reads, none a write, none to the three
  bytes either side (measured; the readers are listed in `re/placement.md` §9).
- **Height** (`re/frame_and_pair_height.md` B). The master node of the rule is the
  CharacterVisual node; in normal physics `UpdateAnimPoseAndCloth` 0x6b015d puts it at the
  capsule node's position + the visual offset (CharacterVisual +0x80) × (1 − timer +0x90 /
  blend-in time +0x8c) + velocity × the physics time not yet simulated + up ×
  CharacterDef.`m_nheightoffset` (+0x68, read at 0x6b070e; 0.0 in all 14 PC Part 2
  definitions) × a ramp. In absolute mode (capsule data +4 == 3, 0x6b0220) it is the capsule's
  absolute target (+0x7c) + the fading offset. The capsule node is the middle of the capsule
  (0.8 × 2.0 for every character), so the master node is 1.0 m above its floor and follows the
  ground through the controller. `command_absolute_update` 0x67f7b0 hands the 3-D target to
  the capsule (handler pushed at 0x67ffa7) with no ground test and no height term. Against
  "each keeps the height of its own GamePivot track" the engine's partner is higher by
  I0.y + GP_m(0).y − GP_p(0).y: measured on the 413 PC Part 2 pairs, 0 on 401, −0.042 on 4
  (`RSH_COM_ATT_finish_EN2_B`), +0.040 on 5 (default offset: `RSH_COM_ATT_finish_EN1_A`,
  `EN1_COM_ATT_counter_NTO_B`), +0.019 on 3 (partner `EN4_COM_DMG_counter_RSH_1H` keyed at
  0.981); 6 of the 12 are primary; no pair clip's GamePivot changes height.
  Exported as `pairs[].placement.partner_height_offset_m`.

### DCC joint [code; constants from exe bytes]

`DccJoint` 0x6a3d71 rewrites the partner's target (capsule +0x7c..+0x84) while the partner's
capsule is in absolute mode: it sends `absolute_update(dt, apply = 0)` and reads the predicted
position; a closest-hit capsule sweep (partner's `width`, mask 0x20) from the master to that
target gives `target = master + (target − master) × fraction`; with no sweep hit a sorted ray
(mask 0x20) over `distance + width × 0.5` gives `target = master + dir × (|hit − master| −
width × 0.5)`; `delta = new − old`, its component into the hit normal removed when
`delta · n < 0`, and `(delta.x, 0, delta.z)` is added to the master's `_vdccmove`.

| Object | Settings |
|---|---|
| "DCC joint" (`EmbeddedJointNode`, D6), created once | collision off, not breakable, motors off, projection off; swing1, X, Y, Z = 0; swing2, twist = 2 (0 locked / 1 limited / 2 free, `re/physx_d6.md`) |
| "DCC joint slope" | breakable, max force 15.0 (0x9f8090); X, Z = 0; Y, swing1, swing2, twist = 2 |
| On binding a partner | partner capsule body mass 5.0 (0x9e97fc), own 50.0 (0x9e602c); child = own capsule, parent = partner capsule (child / parent assignment inferred from lifter names) |
| Partner absolute, each tick | joint disabled; child-space position = partner target in the master's frame; orientations set; swing1/X/Y/Z = 0; enabled |
| Partner not absolute | swing1/X/Y/Z = 2 |

Setter → object field → `NxD6JointDesc` field, with the call addresses, is in `re/placement.md`
§1.6. No limit, spring, damping or drive value is written for either joint. As solver rows
(`re/physx_d6.md`) the bound joint is three locked linear rows and one locked angular row with
force limits FLT_MAX. Both capsules are dynamic `RigidBody` actors (next table), so the rows
move them, the 5.0 partner about ten times as far as the 50.0 master (inferred from the row
formula). An `NxController`, whose actor `NxCharacter.dll` creates kinematic (body flags 0x980,
0x10001f60) and nothing clears, belongs to a capsule of physics type 4 only, and no shipped
capsule has that type (`re/controller_and_ragdoll_switch.md` A.4).

**The capsule body and the `DccUpdate` clamps** [code; constants from exe bytes; data measured].

| What | Value |
|---|---|
| "MovementPhysics" capsule in the three root templates | `physicsType` 1 (RIGIDBODY), `movementType` 2 (DYNAMIC), width 0.8, height 2.0, actor `RigidBody` mass 100 (set to 50.0 by `command_activate_collision` 0x67cc00) |
| `physicsType` records of the PC Part 2 export | 7,375: 5,468 × 1, 892 × 2, 1,015 × 0, none 4 |
| `DccTest` 0x676da0 | capsule node +0x14c != 4; false ends every `Dcc` method at once |
| PhysX shape of a capsule node (0x4f469e) | radius = width × 0.5, height = height − width, no skin added; boxes and spheres + 0.025 |
| Body flags at creation (`RigidBody` slot 18 0x506b75) | 0x900 dynamic, 0x980 kinematic |
| Linear velocity clamp, once per `DccUpdate` with a physics step (0x680948–0x680981 and after) | y: below −8.0 (f64 0xa5e9a8) → −8.0 (0xa5e9a0); above 2.0 (f64 0xc3cc78) → 2.0 (0x9e663c). x, z: ± 7.0 (0xa5e9d0 / 0xa5e9c8, 0xa55530 / 0x9ea74c); while `_tcharge` ± 11.0 (0xa5e9c0 / 0xa5e9b8, 0xa5e9b0 / 0x9ebf0c). Not applied while `_tgrapplinghook` |
| `DccUpdate` clamp, ray and impulse run | only when `physicsTimePassed` (0x47b24c, system +0xec) > 0: in the updates that follow a simulate |
| `_edccother` height rule (0x680b12–0x680cf9) | of the two capsules, the one more than 0.05 (f64 0xa00168) above the other gets the y of its body velocity set to 0 |
| Ground ray (0x680cf9–0x681006) | straight down from centre − width (0.8) to centre − (width + 0.4) (f64 0x9eb790); report filter 0x20, groups dynamic world + world. Stored normal: first hit with normal.y > 0.1 (f64 0x9e9628). Ground: normal · up > cos(`m_nwallslideangle`), 46.0° from the class default of `m_nangleforwallcontrol` |
| Wanted velocity | `W = _vdccmove / _ndcctime` (0 when `_ndcctime` is 0); `L` = `W` in capsule space; `V = L.x·R + L.y·N + L.z·In` with `N` the ground normal, `F` the capsule's forward, `R = normalize(N × F)`, `In = normalize(R × N)`; then clamped like the body velocity |
| Impulse (0x681831–0x681ad5), ground found only | `J = m·V − A`. `A = m·v` (`v` = the clamped body velocity), or `0.1·m·v + 0.9·_vdcclastmomentum` (f64 0x9e9628, 0xa299a0) when `|m·V| ≥ 0.1` and `m_tdynamiccollision`. Afterwards `_vdcclastmomentum = m·V`. `m` = first body +0xa0. Sent through `RigidBody::ApplyImpulse` 0x4f4544 → NxActor +0x120 (mode 1, wake-up), bodies of movement type 2 only |
| `m_tdynamiccollision` (capsule member +0xac) | set only by `DynamicObjectFeedBack` 0x6825ff (a dynamic "Model" body heavier than 5.0 ahead of the capsule), which only the `StateOnGround` `command_attempt_move` 0x67d52c calls, and only for `m_icharactertype` 0 or 1 (Rorschach, Nite Owl); that handler clears it first on every call. `RagdollFeedBack` 0x6823dc has no caller. `Body::addForce` mode 1 (PhysXCore 0x100339b0) adds impulse × inverse mass to the velocity at once |
| "DCC joint slope" switch (0x681ad5–0x681d76), ground found only | on: wanted speed < 0.1 and body speed < 0.7 (f32 0x9e60d4). Off: wanted speed ≥ 0.1, or body speed > 0.8 (f64 0x9ea130) while on, or the root's `AnimationCtrl` in slave mode |
| Capsule task | out of the script run list (`SetRunScript(self, 0)`, 0x67ced8); resumed by the root's `StateActive` at 0x6b9000, before the `attempt_move` send at 0x6b97b1 |
| `DccTeleportMode` 0x680544 | on: body `MOVEMENTTYPE` (0x61f13948) → 1; off: → 2. `DccUpdate` calls it with off every frame; `DccSetWorldposAndOrient` 0x6b2a29 with on |
| `tKillSpeed` of `DccSetWorldposAndOrient` | 1 from `command_teleport` 0x6b0b7f, 0 from the absolute update 0x6a5070; 1 disables and enables the node around the move |
| `NxController` defaults (type 4 only) | slope limit 45.0° → cos = 0.7071, step limit 0.5 (constructor 0x4f60f1); `SetSlopeLimit` 0x4fe288 has no caller; step limit `m_ninitsteplimit` from `command_activate_collision` |

The `DccUpdate` steps operation by operation are in `re/controller_and_ragdoll_switch.md` A.5, and what
they allow for a launch in A.6: `_vdcclastmomentum` is a momentum and is not reset when a capsule's mass
changes, and a capsule in absolute mode that is not a slave is kinematic at every simulate.

**When the joint binds and what releases it** (read from code unless tagged).

- Every capsule state (`StateOnGround` 31, `StateCharge` 40, `StateGrapplingHook` 44,
  `StateAbsoluteAnimation` 48, `StateRagdoll` 63, `StateInitFreeFall` 69; the class has no
  others) calls `DccUpdate` 0x680654 each frame. It returns early when `DccTest` 0x676da0 is
  false, which is when the capsule's `physicsType` (+0x14c) is 4, CHARACTER_CONTROLLER (enum
  string 0xa29f14); the characters' capsule is type 1, so it runs for them.
- `DccUpdate` calls `DccJoint(partner capsule)` when all hold: the character's current
  animation state has `m_imasterof` != 0; its `m_eanimationpartner` is set, is not a
  placeholder (`m_tisplaceholder` +0x198) and is not itself; the partner capsule's
  `m_icharacterphysicstate` (+0x04) == 3 (written only by `StateAbsoluteAnimation`); the
  partner's `CharacterVisual.m_tisragdollinworld` (+0x14) == 0; the partner capsule's
  `m_tallowchangeworldpos` (+0xb8) != 0. Otherwise it calls `DccJoint(null)`, which runs
  `CleanUp_eDccJoint` 0x676db9 when a partner is bound. The joint lives on the master's capsule.
- Release paths: (1) the master's own `DccUpdate` once the condition fails; (2) the partner's
  LEAVE_ABSOLUTE_MODE event (19; the case at 0x6ac8de in
  `CharacterRootLogic.command_animation_event_received` 0x6a525e) sends `break_joint`
  (CharacterPhysics command #9, hash 0xc40d9345) to the master's capsule, but only while the
  partner's `m_eanimationpartner` is set; (3) `CharacterRoot.command_ragdoll_driven` 0x6937d1
  sends `break_joint` to its own partner's capsule, so it reaches the joint only when the
  character that ragdolls is the slave; (4) `CharacterPhysics.command_character_placeholding_out`
  0x67cbce compares `_edccother` (a capsule) with the root that sent game event 0xcf, so it
  never matches (inferred: `_edccother` is only ever assigned a partner's
  `m_echaracterphysics`). `DualAnimBroken` 0x675f4f sends only `leave_slave_mode`, which
  clears the partner's `_eslaveof` (0x5b3310).
- The slave's own case 19 sends `goto_phys_normal_mode` 0x2b604830 to its logic before the
  partner test (0x6ac8e4), so the slave leaves state 3 on that event even when the master is
  gone; the masses and `_edccother` are reset only by `CleanUp_eDccJoint`.
  `CharacterPhysics.command_break_joint` 0xc40d9345 (0x67b342) is registered in the capsule's
  `_root` state and only invokes `CleanUp_eDccJoint` (commands +0x38), so it can be sent to a
  dead master's capsule from outside.
- `CleanUp_eDccJoint` 0x676db9: if the joined capsule is still absolute (state 3) it gets
  `goto_phys_normal_mode`; child and parent are cleared, the joint disabled, both capsule masses reset to 50.0
  (0x9e602c); if the master's own body is a ragdoll in the world (`m_tisragdollinworld`), its ragdoll mean velocity
  is set to the partner's animation velocity in world space. So while a joint is not released the partner capsule
  keeps mass 5.0 against the master's 50.0.
- Offsets for a live check (member block = entity +0x10): `CharacterPhysics` `m_icharacterphysicstate` +0x04,
  `_edccjoint` +0x190, `_edccother` +0x198 (a capsule entity); joint and capsule enabled = Node +0x54;
  `CharacterRoot` `m_nhealth` +0x64, `m_echaracterphysics` +0x28. A master that died bound shows as a capsule
  with `_edccother` set, its own Node +0x54 at 0 and its root's health ≤ 0; the joint node keeps its own
  +0x54 at 1 but has no PhysX joint (next bullet).
- `StateRagdoll` 0x68012e disables its own capsule (`Node.enabled` = 0, `Node__SetEnabledScript`
  0x48f65c) when the root's `m_nhealth` (+0x64) <= 0, before its first `DccUpdate`. What that does
  in PhysX (read from code):
  - The capsule (`CollisionNode` slot 26 0x49cb58 → 0x519f9b) disables every body of its physics
    object (`node+0x154`, list +0x3c, the list `DccJoint` sets the mass on). For the capsule's
    `RigidBody` that is slot 26 0x4f4977 → slot 21 0x4f465d: the scene's virtual +0x20 releases
    the `NxActor` and +0xc8 is cleared. A disabled capsule has no PhysX actor. Re-enabling (slot
    25 0x4f4005) creates a new actor at the node's pose through slot 18 0x506b75;
    `DccSetWorldposAndOrient` uses this disable/enable pair to drop the speed (`tKillSpeed`).
    (A `Physics::CharacterController`, physics type 4, does the same with its `NxController`:
    slots 26 0x4f3b08, 25 0x4f3af9, 18 0x4fdfb3.)
  - The "DCC joint" `EmbeddedJointNode` is created with `CreateNode(type, capsule)` (0x47bc97 → Node
    slot 14 0x4945fd sets the logical parent), so the enable push-down 0x48f613 → 0x48e51d reaches
    it. Its slot 26 0x4aab56 (while the physics system runs) → 0x4a8dd5 sets the D6Joint's +0x55 to 0
    and rebuilds it (0x5146ec → 0x5141ee), which releases the `NxJoint` (scene virtual +0x28) and
    creates none while +0x55 is 0. The joint therefore does not hold the slave in PhysX.
  - What stays stuck is script state: `CleanUp_eDccJoint` never runs for the dead master (path 1 is
    lost; inferred: a disabled node's state task does not run, as with the AI pause), so the slave
    capsule keeps mass 5.0, `_edccother` stays set, and the slave stays in `StateAbsoluteAnimation`
    (state 3) until its own event 19. Not established: whether that is the void launch (mod TODO 4).
- Data (measured, pc_p2 `anim_meta.json`, 240 primary pairs): 158 hero → NPC, 64 hero → hero,
  18 NPC → hero. All 18 NPC masters are COUNTERATTACK states (Enemy01 4, Enemy04 10,
  EnemyBig 4); each hero victim state has a LEAVE_ABSOLUTE_MODE release at play position
  0.45–0.79 (1.6–6.7 s). The risky case is an enemy that counters a hero and is killed during
  the counter.

### Heading constants of `StateActive` [code; constants from exe bytes]

Speed cap 13.0 (0xa5f048) for 0.2 s after `_nfastrotatetime`; 20.0 (0x9e66ac) on reverse
direction or STEP_AROUND; factor by state type — DODGE: NPC with lock 2.0 until play position
0.7, player 0 then 0.4 after 0.4; BULL_MOVE player 1.5 then 0 after 0.25 s; BLOCK NPC 1.0;
NPC ramp rate 5.0, floor 0.2, threshold 0.5 rad. The ignore flag is set when the state's
`m_tignorefaceheading` is set and |move heading − saved face heading| is at or above state
+0xa8, or by `m_tforceignorefaceheading`. `LinearDampSignedAngle` (0x791500): d = pref − cur
wrapped to ±π (0x77a414); `cur` when pref equals cur, `pref` when |d| < step, else cur ± step
by the sign of d. NPC (`m_eplayerctrl` null): the preferred heading is smoothed as
heading(lerp(dir(last), dir(pref), min(1, 10·dt))), 20·dt while attacking (0x9e5c60,
0x9e5c68). If |pref − face| > 0.5 the ramp rises by 5·dt to 1 and the face heading takes the
linear damp with step max speed × dt × factor × ramp; otherwise the ramp falls by 5·dt to 0.2
and face = heading(lerp(dir(face), dir(pref), min(1, 5·dt))), 15·dt while attacking (0x9e70a0,
0x9e5bb0). The ramp rate is state +0x54, loaded with 5.0 (0x9e97fc). A player has ramp 1 and
always takes the linear damp. Not read: the rotation-window block.

### Event cases 23, 38, 70 and the footstep block [code; constants from exe bytes]

- 23 CLEAR_DEADZONE (0x6ae002): in an attack state with an effect attacher and a valid
  `m_iboneid`, the attacher is moved to that bone, enabled, and its child emitter started.
  `_nissuedattackdeadzonetime` = game time − 0.8 (0x9ea130) when the state is an attack state
  and the root has no attack target, otherwise −2.0 (0x9e60cc). The combo list is trimmed
  (`command_trim_combo_list(list, player control == null)`), the AI combo manager is told,
  `_thascleanedcombolist` = 1, `_ecurrentcombostring` =
  `command_get_longest_valid_combo(...)`, and `SessionLogCtrl.command_log_combo_updated` is
  sent.
- 38 THROW_BRANCH_POINT (0x6a91c0): returns if `m_neletrifiedchargespower` ≠ 0. With an
  animation partner whose state has special handling BLOCK (8):
  `FireAnimationAction(own controller, 0x1e)`, `root.command_hit_soon(partner, 2, zero)`,
  `partner.command_hit_soon(root, 3, zero)`. Then always `ClearAttackData`.
- 70 THROW_MODE_STORE_TARGET (0x6a9349): exclusion list = [logic +0x18, the animation
  partner]. Player: h = player control +0x1c; when both `UnderbossLib` platform globals are
  set, the dot of the throw direction with the direction to the platform exceeds 0.5 and the
  distance is under 12.0, the platform is the target; otherwise
  `CharacterAIBrain.command_get_target(wrap(h + π), degtorad × 60, 10.0, 0, exclusions)`. NPC:
  the same call with the heading of the visual's −in vector. A target becomes
  `root.m_eoverrideheadingentity`; without one the entity is 0 and `m_voverrideheadingpos` is
  a point 10 m out (root + direction(wrap(h + π)) × 10 for a player, the visual's −in vector ×
  10 for an NPC). The platform direction is horizontal; for a player without a target the
  fall-back point uses the camera's forward vector when `PlayerCtrl.m_nmoveintensity` < 0.1
  (0x9e9628).
- Footsteps, events 6 / 40 / 76 / 77: bone id `command_get_boneID(0x11)` for event 40, else
  `(0xb)`; no ragdoll actor on the foot, no sound. A ray from root + up × 0.5 to root − up ×
  0.5 (masks 0x1020 and −1); a hit whose owner's collision mask has bit 0x1000 goes to list
  A; otherwise a hit whose shape +0x14c is not 2 goes to list B and ends the walk; a hit with
  neither is skipped (the mask is not reset when the owner is not a rigid body, AI world
  node, geometry affector or pivot sheet). Effect package: from B[0] by model, else by
  texture, else 6; when A is non-empty and the A–B depth is non-zero, from A[0] by model, else
  0x47. The sound comes from `CollisionEffectCtrl.command_get_sound_in_package_based_on_enum`
  and is played by `SoundEffectType.command_apply_effect` or `EffectCtrl.command_fire_effect`.
  Sound enum by `_icharactertype` and event:

  | Character type | 76 | 77 | 6 / 40 |
  |---|---|---|---|
  | 0 | 0x41 | 0x3e | 0x35 |
  | 1 | 0x42 | 0x3f | 0x36 |
  | 0x1c, 0x21, 0x23 | 0x5c | 0x5d | 0x5b |
  | other | 0x40 | 0x3d | 0x21 |
