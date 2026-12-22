# The character controller's vertical motion, and the last kinematic move before a ragdoll switch

Two reads of the PhysX side, each joined to the game code that drives it.

- **A.** `NxCharacter.dll` 2.8.1.6: what `NxController::move` does with a vertical
  displacement, and what that means for the height of a character's capsule.
- **B.** `PhysXCore.dll` 2.8.1.6: which kinematic move a body's velocity comes from when the
  game switches it to dynamic (ragdoll), and whether 2.8.1.58 does the same.

**Which characters part A is about.** A.1 to A.3 describe `Physics::CharacterController`, the
game's wrapper of an `NxController`, which a capsule node has only when its `physicsType` is 4
(CHARACTER_CONTROLLER). No shipped capsule of PC Part 2 has that type: the characters'
"MovementPhysics" capsule is a dynamic `RigidBody` moved by the DCC code (A.4, A.5). A.1 to A.3
stand as a read of code the shipped characters do not run **[inferred, A.4]**.

Tags: **[code ADDR]** read from the program at that address; **[measured]** counted, with the
counts; **[inferred]** with the reason; **[not established]**.

Programs (Ghidra project `kapow_dedrm`, addressed by project path):

| Short name | Program | Addresses look like |
|---|---|---|
| game | `/KapowMultiDEDRM_work` | 0x67d52c |
| NxC | `/physx/2.8.1.6/NxCharacter.dll` | 0x10005060 |
| Px6 | `/PhysXCore.dll` (2.8.1.6) | 0x10034c10 |
| Px58 | `/physx/2.8.1.58/PhysXCore.dll` | 0x100335b0 |

The functions named below carry the same names and a plate note in the three PhysX
programs; the tables are in `ghidra_kapow_out\physx_names\`.

## A. The character controller

### A.1 Entry points

`CapsuleController` vftable 0x10014354, `CharacterControllerManager` vftable 0x10014494
(RTTI names). **[code NxC]** unless tagged.

| Slot | Function | What it is | Game caller |
|---|---|---|---|
| manager 2 | 0x100084b0 `createController` | descriptor type 1 → `CapsuleController` constructor 0x10001f60 (size 0x188) | 0x4fdfb3 (`Physics::CharacterController` slot 18), `+0x8` |
| manager 3 | 0x10008260 `releaseController` | removes and deletes | 0x4f3b08 (slot 26, node disabled), `+0xc` |
| 1 | 0x10005cc0 `move` | builds the swept capsule, calls `Controller::move` 0x10005700 | 0x5027b5, `+0x4` |
| 2 | 0x100012a0 `setPosition` → 0x10008700 | writes all three position copies, moves the kinematic actor | 0x5027b5 (put back), 0x502bfe (teleport mode), `+0x8` |
| 3, 4 | 0x10001b40 `getPosition` / `getFilteredPosition` | both return object +0x148, the exposed position | 0x5027b5, 0x502bfe, `+0xc` |
| 5 | 0x100012c0 `getDebugPosition` | returns object +0x118, the live position (name by header order) | – |
| 6 | 0x100012b0 `getActor` | object +0x110, the kinematic actor | 0x4fdfb3, 0x4f3c37, `+0x18` |
| 7 | 0x10001440 `setStepOffset` | writes object +0x24 | 0x4fe2cb |

- Exports: `NxCreateControllerManager` 0x10008380, `NxReleaseControllerManager` 0x10008100.
- The exposed position (+0x148) is written only by the constructor and `setPosition` inside
  the DLL. The game never asks the manager to refresh it; after every `move` it copies the six
  dwords of the filtered position (object +0x130) over it by hand and then calls
  `getPosition` **[code game 0x5027b5: the `rep`-style loop of 6 after the `+0x4` call]**.
  With sharpness 1.0 the filter is off (`Controller::move` filters only when
  |sharpness| < 1), so the game reads the true position.
- Report callback: the descriptor's callback (+0x38) is kept at controller +0x28; the sweep
  pass calls 0x10005de0 for a shape hit and 0x10005d90 for another controller when the pass
  is one that reports (flag +0xdc of the sweep state, set for the side and down passes).
  The game implements `onShapeHit` only (`ControllerCallback` 0x50bb4e, `wp2_physics.md`
  D.1). The two callers were read; the bodies of 0x10005d90 / 0x10005de0 were not
  **[not established]**.
- Descriptor, as the constructors read it (`Controller` 0x10008590, capsule 0x10001f60):
  position +0x10 (three doubles), up direction +0x28, slope limit +0x2c, skin width +0x30,
  step offset +0x34, callback +0x38, interaction flag +0x3c, user data +0x40, radius +0x48,
  height +0x4c, climbing mode +0x50. Slope handling is on when the slope limit is not 0. The
  actor the controller creates is kinematic (body flags 0x980) with a capsule of 0.8 × radius
  and 0.8 × height (0.8 at 0x100142a4); the sweeps use the full radius and height.

### A.2 What `move` does with a vertical displacement

**Gravity is the game's.** Nothing in `Controller::move` 0x10005700 or the three-pass
function 0x10005060 adds to the displacement or keeps a velocity. The game adds a constant
sink speed: `command_attempt_move` 0x67d52c computes `_ngravityvel = −(rate × 0.05)`
(0xa00168; −3.0 m/s at 60 Hz) and calls the move with
`((v.x, v.y + _ngravityvel, v.z)) × dt` **[code game 0x67d52c]**.

**The three passes** (0x10005060) **[code NxC]**:

1. The displacement is split on the up axis (+0xd0 of the sweep state): the positive up part
   goes into an up vector, the negative part into a down vector, the rest is the side vector.
2. Step offset (+0xc4): added to the up vector only when the side vector is not zero, and
   set to 0 for this move when the displacement's up part is positive (0x10005072–0x100050c6).
   The same amount is taken off the down vector before the down pass.
3. Up pass (skipped in walk mode), side pass, down pass, each a call of the sweep pass
   0x10004ab0 (calls at 0x100052e7, 0x10005399, 0x1000545d). The down pass runs one iteration
   (`push 1` at 0x10005406 / 0x1000541a).
4. Sweep pass: the sweep is `length + skin width` long (+0xc0, 0x10004c6c); on a hit the
   capsule advances `hit distance − skin width` when that is positive (0x10004daa), then the
   rest of the motion is turned along the hit plane. So the capsule stops one skin width
   (0.025) short of what it hits.
5. Slope: after the down pass, when slope handling is on (+0xda), the down pass touched a
   triangle (+0xdb) and the displacement's up part is negative, the triangle's normal is
   formed; `0 < normal.up < slope limit` (+0xbc; the game passes the cosine of the angle)
   sets the non-walkable flag +0xd8 (0x10005472–0x100055c9). `Controller::move` then puts the
   saved position back and runs the three passes again in walk mode (+0x101 of the
   controller; calls at 0x10005a15 and 0x10005a78): no up pass, hit normals lose their up
   component, and a recovery sweep straight down follows.

**How the capsule is kept on the ground.** Only by the down pass: every game move carries
the −3.0 m/s sink (5 cm per 60 Hz frame), the sweep finds the floor and stops a skin width
above it. There is no snap, no ground query outside the sweep and no fall acceleration:
over a drop the capsule sinks at 3 m/s plus whatever the animation's velocity adds.

**Does a clip's vertical root motion reach the capsule?** Normal physics (the capsule in
`StateOnGround`): yes, as a velocity, through four steps that keep all three components.

| Step | Where | What |
|---|---|---|
| page velocity | `UpdatePagePlayPos` 0x5b56a9, store at 0x5b76ae–0x5b76c3 | the `GamePivot` position change per unit time, turned by the conjugate of the pivot's orientation, summed over the sources with their weights; x, y and z are stored; only for a state with "Anim defines movement" (state +0x20) |
| world velocity | `CharacterVisual.command_get_world_vel` 0x69fcad | `AnimationCtrl.command_get_velocity` 0x5b3015 (the page's vector) turned into world space by the visual node (a heading rotation about Y, `ANIMATION_META.md`) |
| move velocity | `CharacterRoot.StateActive`, 0x6b7c3f–0x6b7cc2 | world velocity + `_vdccmove` (root +0x180), component by component, into state local +0x1e0; the auto-align and push-back blocks add to it (0x6b8e1f, 0x6b8e69, 0x6b8efe) |
| send | `StateActive` 0x6b977a–0x6b97b1 | `command_attempt_move(local +0x1e0, frame dt)` to `[self +0x28]`, the capsule (`ecx` read in the disassembly) |

**[code game]** for each row. What the controller makes of the y part:

- Downward: it lengthens the down sweep. On a floor nothing changes (the sweep stops at the
  floor); over falling ground the capsule follows it faster.
- Upward: the up part of the displacement is `(v.y − 3.0) × dt`. Root motion rising slower
  than 3 m/s only shortens the sink and the capsule stays on the floor. Rising faster, the
  remainder moves the capsule up through the up pass (with the step offset off for that
  move), and it sinks back at 3 m/s once the clip stops rising.

Absolute mode (the capsule in `StateAbsoluteAnimation`, a pair's partner or a scripted
interaction): the vertical motion reaches the capsule in full and unswept.
`ForceSetWorldPosOrient` 0x6a5070 sets the controller's teleport flag
(`CharacterController::SetIsInTeleportMode(1)`), and with the flag set the node-moved hook
(`Physics::CharacterController` slot 28, 0x502bfe) calls `setPosition` with the node's
position instead of a swept `move` **[code game]**. No gravity term, no ground test
(`frame_and_pair_height.md` B.2 found none on the script side either).

**Slope limit and step limit [code game].** The constructor 0x4f60f1 sets the slope-limit
field (+0xa0) to 45.0° and the step limit (+0xa4) to 0.5. `CharacterController::SetSlopeLimit`
0x4fe288 (clamp to 0..90°, then slot 18 creates the controller again) is referenced only by its
registration (0x50ef9f), and the property hashes SLOPELIMIT 0x1E4AFF78 and STEPLIMIT
0xC6FEA83B have no byte match in the executable **[measured]**, so slot 18 passes
cos(45° × 0.0174533) = 0.7071. `SetStepLimit` 0x4fe2cb has one caller,
`command_activate_collision` 0x67cc00, which passes `m_ninitsteplimit` (0.3 in the three root
templates) on the branch where `DccTest` is false (A.4).

**The sweep under a pass [code NxC].** 0x10003e80 walks the cached touched geometry and calls a
pair function from the table 0x10018178 (index geometry type + swept-volume type × 6), keeping
the nearest hit. For a capsule against triangles that is 0x10003d20, which hands the triangle
list, the capsule's centre, its radius (volume +0x28, the full controller radius) and its
height (+0x2c) to the utility-library object ([0x10019660], vtable +0x120). So the hit distance
is measured with the full radius. The sweep arithmetic is in that library, in `PhysXCore.dll`,
and was not read: what a down sweep returns for a capsule that starts touching or inside the
floor is **[not established]** (route taken: down from the sweep pass, which ends at that
interface; the library side was left because the path is not used, A.4). The touched-geometry
update 0x10004740 and the iteration count of the up and side passes (a register argument)
were not read either.

### A.3 What this would mean for a controller capsule's height

Everything in this section is for a capsule of physics type 4. The capsule the game uses, and
its rest height, are in A.5.

- **A controller capsule would rest 1.05 m above a floor it sank onto [inferred].** Reason:
  slot 18 creates the controller with radius width/2 + 0.025 = 0.425 and height 1.2
  (`wp2_physics.md` C), so the swept capsule is 1.025 m from centre to bottom, and the down
  pass stops a further skin width (0.025) above the floor (A.2 item 4). A teleport would put
  the centre at the given point + 1.0, 2.5 cm inside the floor for the swept capsule; what
  the down sweep does then is not established (A.2).
- **Uneven ground.** The master's capsule follows the ground only through the down sweep,
  at no more than 3 m/s plus its animation's own downward speed. Walking down a slope steeper
  than that rate against its horizontal speed, the capsule is above the ground by the
  shortfall, and the partner, placed from the master's node, is that much high too. Up a
  slope or a step the side pass and the step offset carry it; the height is then the
  ground's + the rest height above.
- **The velocity term.** `UpdateAnimPoseAndCloth` 0x6b015d adds `velocity × physics time not
  yet simulated`. The velocity is the linear velocity of the controller's actor
  (`Physics::CharacterController` slot 31, 0x4f3c37: `getActor()` then NxActor +0xe8,
  `getLinearVelocity`) **[code game]**. That actor is kinematic, so its velocity is the one
  PhysX derived from the last executed move target, `Δx / (n·h)`, or zero when the simulate
  had no target (part B). It has all three components. Standing on a floor the controller
  does not move the actor (`Controller::move` calls the actor only when the position changed,
  0x10005700), so the term is zero; while the capsule moves it is at most one physics step of
  that motion (h = 1/60 s): 2.5 cm at 1.5 m/s, 5 cm when sinking at 3 m/s **[inferred from
  the two code facts]**.
- **Vertical root motion of a master.** A master is in normal physics (`placement.md` §2),
  so an upward `GamePivot` track would lift its capsule only above 3 m/s, and a downward one
  not at all on a floor. No pair clip of PC Part 2 changes the pivot's height
  (`frame_and_pair_height.md` B.3, measured), so the case does not occur in shipped pairs.
- **The partner.** Its target reaches its capsule by `setPosition` (A.2), so it takes the
  height `M · (I0 − Δ)` exactly, with no sink and no skin gap of its own, until release;
  from release on its own down sweep applies.

### A.4 The controller's actor stays kinematic, and the characters do not have one

- **Created kinematic [code NxC 0x10001f60].** The `NxBodyDesc` starts at ESP+0xf4 (the
  pointer stored in the actor descriptor at 0x10002300; its first words are the identity
  `massLocalPose`). 0x980 is written to ESP+0x160, descriptor +0x6c, the `flags` field, and 4
  to +0x78, `solverIterationCount`. The game writes the same field itself: `RigidBody` slot 18
  0x506b75 uses 0x900 for a dynamic body and 0x980 for a kinematic one, so bit 0x80 is the
  kinematic flag **[code game]**.
- **Not changed inside the DLL [measured].** Of the 25,701 instructions of `NxCharacter.dll`
  none reads a function pointer at +0x164 or +0x168 (`raiseBodyFlag` / `clearBodyFlag`,
  NpActor slots 89 / 90). The calls the DLL makes on its actor are +0x38
  (`moveGlobalPosition`, in `move` and `setPosition`), +0x50 (`getShapes`, for `setRadius`
  0x10001c50 and `setHeight` 0x10001c90, both × 0.8), +0x64 / +0x68 with argument 1
  (0x100087f0, an actor flag) and the scene's release in the destructor.
- **Not changed by the game [code game].** On the actor from `getActor` (+0x18) the game
  calls +0x54, +0x4c, +0x50 and the shapes' +0x8 (slots 18 0x4fdfb3 and 23 0x4f3c8b), +0x4c /
  +0x50 and the shapes' +0x8c / +0xc (slots 20 0x4f3b86 and 24 0x4f6160), +0xec (slot 30
  0x4f3be3) and +0xe8 (slot 31 0x4f3c37). Outside the renderer's device calls the program has
  two call sites of +0x164 / +0x168, both in `RigidBody` slot 12 0x4fe5ed (0x4fe690,
  0x4fe698) **[measured: 1,962,165 instructions scanned for the call direct and through a
  register]**. That function is in the `RigidBody` (0xa246a4) and `Trigger` (0xa29a6c)
  vtables only and works on the actor at +0xc8; slot 12 of `Physics::CharacterController`
  (0xa2369c) is 0x576745, `ret 8`. `StateRagdoll` 0x68012e only disables the capsule node,
  which releases the controller (slot 26 0x4f3b08).
- **`RigidBody::SetMass` 0x4fe514 is not virtual.** It stores the mass at +0xa0 and, when
  +0xc8 and the movement type +0x40 are not 0, calls NxActor +0xb4. On a controller object
  +0xa0 is the slope limit and +0xc8 is past the object (0xb0 bytes, 0x4fde98; a `RigidBody`
  is 0xd8, 0x502d3d). No path does that: `DccJoint` 0x6a3d71 and `CleanUp_eDccJoint` 0x676db9
  run only behind `DccTest`, and `command_activate_collision` 0x67cc00 calls `SetMass(50.0)`
  when `DccTest` is true and `SetStepLimit(m_ninitsteplimit)` when it is false
  (0x67cdaf–0x67cdfb). **[code game]**
- **`DccTest` 0x676da0 is `physicsType != 4`** (`cmp [capsule + 0x14c], 4` / `setnz`; enum
  string 0xa29f14 "NOCOLLISION:0,RIGIDBODY:1,TRIGGER:2,CHARACTER_CONTROLLER:4"). Every `Dcc`
  method starts with it: `DccAttemptMove` 0x680471, `DccTeleportMode` 0x680544,
  `DccSetWorldposAndOrient` 0x6b2a29 and `DccUpdate` 0x680654 (through `DccTeleportMode`)
  return false at once for a controller capsule. **[code game]**
- **No shipped capsule has physics type 4.** The PC Part 2 export holds 7,375 `physicsType`
  records in 775 JSON files (fragments, level design, levels): 5,468 are 1, 892 are 2, 1,015
  are 0, none is 4. "MovementPhysics" is `physicsType` 1, `movementType` 2, with a
  `RigidBody` actor (mass 100, 4 solver iterations, angular damping 1.0, linear 0) in the
  three root templates. **[measured]** Nothing in the executable makes it 4: the PHYSICSTYPE
  property hash 0xCBF912FC has no byte match, no instruction stores the constant 4 to a
  node's +0x14c, and none of the 25 call sites of `CollisionNode::SetPhysicsType` 0x4a4db4 is
  on a character's capsule (editor panels, zones, fire volumes, triggers, the waypoint
  controller, a detached weapon, and the visual `Character` node with 1) **[measured for the
  first two, code for the call sites]**.
- **So the characters run the DCC path and have no `NxController` [inferred from the data
  and the code above; not checked in the running game].** One read of a live character's
  capsule node +0x14c, or of the type of the first body of its physics object, settles it.
- One measurement points the other way and is not explained: the navigation meshes lie a
  median 1.025 m above the character placements (`NAV_DATA.md`, "Heights"), the
  centre-to-bottom distance of the controller's swept capsule (0.425 + 0.6), not the 1.0 m
  of the rigid capsule. The generator is not in this build, so this says something about how
  the data was made, not which body the shipped game creates **[not established]**.

For two kinematic actors, the case the question was asked for **[code Px6]**:
`NpScene::createJoint` 0x10158f00 refuses only when neither actor of the descriptor has a body
("at least one of the two actors must be dynamic"), and a kinematic actor has one, so the
joint is created. A linear row's effective mass is `1 / Σ(J·M⁻¹·Jᵀ)` over the two bodies and
is set to 0 when the sum is 0 (0x10227640, the `if (sum != 0)` before the reciprocal), so with
both inverse masses and inertias 0 (`Body::setKinematic`, `physx_d6.md` §3) every impulse of
the row is 0. `NpActor::setMass` 0x10126f30 → `Body::setMass` 0x10032f00 stores the mass and
sends it to the solver body only while the kinematic bit is clear. Such a joint and such
masses would move nothing.

### A.5 The capsule the game uses

A DCC capsule is a dynamic rigid body. **[code game]** unless tagged.

- **Body.** `RigidBody` slot 18 0x506b75 creates the actor with body flags 0x900 (movement
  type 2) or 0x980 (type 1), then `updateMassFromShapes(0, mass)` (+0xcc), the dampings and
  the maximum angular velocity. `command_activate_collision` sets the mass to 50.0.
- **Shape.** 0x4f469e gives the `NxCapsuleShape` radius = width × 0.5 (+0xa0) and height =
  height − width (+0xa8), with no skin added (boxes and spheres get + 0.025 there). With
  width 0.8 and height 2.0 that is radius 0.4 and 2.0 m end to end. The node origin is the
  middle of the capsule (`CollisionCapsule` slot 3 0x522164: bounds ± width/2, ± height/2).
- **Moving.** `command_attempt_move` 0x67d52c calls `DccAttemptMove`, which adds
  `velocity × dt` to `_vdccmove` and `dt` to `_ndcctime` and returns true; the
  `NxController::move` branch of A.2 with its −3.0 m/s sink runs only when it returns false.
  `DccUpdate`, called by every capsule state each frame, then does this on a frame with a
  physics step:
  1. `DccTeleportMode(0)`: the body's movement type back to 2 when it is not 2;
  2. `DccJoint` (`placement.md` §1.4);
  3. reads the body's linear velocity (`RigidBody` slot 33 0x4f40e5 → NxActor +0xe8), clamps
     it and writes it back (property 0xf0e91184): y to −8.0 from below and 2.0 (0x9e663c)
     from above, x and z to ± 7.0 (± 11.0 while `_tcharge`); not while `_tgrapplinghook`;
  4. casts a sorted ray down (mask 0x20) for the ground normal (`m_vstoredgroundnormal`) and
     the slope test against `m_nwallslideangle`;
  5. forms the wanted velocity `_vdccmove / _ndcctime`, lays it on the ground plane, clamps
     it the same way and applies the difference to the body's momentum through
     `RigidBody::ApplyImpulse` when ground was found **[decompile level: 0x6814c8–0x681d11
     was followed by its calls and stores, not operation by operation]**;
  6. switches the "DCC joint slope" on while the capsule is nearly at rest on a slope, and
     clears `_vdccmove` and `_ndcctime`.
  Gravity is the scene's; contacts and joints are PhysX's.
- **Teleport.** `DccSetWorldposAndOrient` → `DccTeleportMode(1)` (movement type 1,
  kinematic), then the node's world position and orientation; with `tKillSpeed` the node is
  disabled and enabled around the move, which releases the actor and creates it again
  (`RigidBody` slot 26 → 21 0x4f465d, slot 25 0x4f4005 → 18). `command_teleport` 0x6b0b7f
  passes `tKillSpeed` 1, the absolute update (`ForceSetWorldPosOrient` 0x6a5070) passes 0.
  Only when it returns false do those callers use `SetIsInTeleportMode`. The next `DccUpdate`
  makes the body dynamic again. A slave in a pair gets no absolute update of its own
  (`placement.md` §1.4): its capsule stays dynamic and the joint carries it.
- **Kinematic and back.** `RigidBody` slot 12 0x4fe5ed: `wakeUp(0.4)`, then
  `clearBodyFlag(0x80)` when the old type was 1, else `raiseBodyFlag(0x80)`.
- **The velocity term** of `UpdateAnimPoseAndCloth` 0x6b015d is this body's linear velocity
  (slot 33), the real velocity of a dynamic capsule.

**Rest height** (the centre of the capsule above the floor; `frame_and_pair_height.md` B.1):

| Capsule | Centre above the floor | Tag |
|---|---|---|
| teleported | 1.0 m at the teleport: the given point + (0, height × 0.5, 0), so the bottom of the 2.0 m capsule is on the point | [code: `placement.md` §2 and the shape above] |
| walked or fell onto the floor | 1.0 m less the depth PhysX lets a resting contact keep: 0.975 to 1.0 m if that is one skin width | [inferred: the shape is not inflated, and the SDK lets shapes interpenetrate by the skin width (`PhysXDocumentation.pdf`, "Skin Width"), 0.025 here; the contact code was not read, and whether two shapes' widths add is not established] |
| "sank" | does not occur: the −3.0 m/s sink is on the controller branch | [code] |

A teleported capsule is dynamic again at its next `DccUpdate` and settles to the same depth.
Feet: the visual node is the capsule node + the fading offset + `m_nheightoffset` (0.0 in all
14 definitions), and the clips' `GamePivot` is keyed 1.0 above the feet
(`frame_and_pair_height.md` B.1, B.3), so by the code the feet meet the floor after a teleport
and are at most the contact depth below it at rest **[inferred]**. The 1.05 m of A.3 does not
apply. **[not established]** in the game: one read of a standing character's capsule y on a
floor of known height gives the depth.

### A.6 Can the DCC joint or the 5.0 / 50.0 masses move a capsule (TODO mod 3)

**Yes [code, with the measured data of A.4].** Both capsules of a bound pair are dynamic
bodies, 50.0 (the master) and 5.0 (the partner). The joint's three locked linear rows and one
locked angular row (`placement.md` §1.6) are solved with finite effective mass, force limits
FLT_MAX, and the lighter partner takes about 10/11 of a linear correction **[inferred from
the row formula of `physx_d6.md` §2.2, angular terms left out]**. This is what places a
slave: it has no absolute update of its own, and the master's `DccJoint` rewrites the joint's
child-space anchor to the slave's target every tick.

What in the code that was read could launch a character:

- **An anchor that jumps.** A locked row has `rhs = −error / dt` and bias 0.7, so one step
  gives the 5.0 capsule up to about `0.7 × error / dt`: 21 m/s for 0.5 m at 60 Hz
  **[inferred from `physx_d6.md` §2.2–2.3]**. The anchor moves when the master's capsule is
  teleported or created again, or when the partner's predicted target changes abruptly.
- **The clamp only runs with the state task.** Step 3 of `DccUpdate` bounds a capsule to
  ± 7 m/s and −8 .. +2 m/s once per frame that has a physics step. Between two such frames
  PhysX integrates whatever the solver produced, and a capsule whose script does not run is
  not clamped at all. `_tgrapplinghook` switches the clamp off.
- **Kinematic to dynamic.** A body keeps the velocity of its last executed kinematic move
  when the flag is cleared (B.2). An absolute update without `tKillSpeed` followed by
  `DccTeleportMode(0)` is that sequence; whether the target is executed depends on which of
  the two runs later in the frame, which was not traced **[not established]**.
- **A partner left at 5.0.** When a master dies bound, `StateRagdoll` disables its capsule
  (the actor and the `NxJoint` are released) and `CleanUp_eDccJoint` never runs
  (`ENGINE_CONSTANTS.md`, "DCC joint"): the partner stays a 5.0 kg dynamic capsule among the
  ragdoll bodies of the master, a tenth of the mass contacts are tuned for.

What would settle it: per frame around a launch, for both capsules, the body's movement type
(+0x40), mass (+0xa0) and linear velocity (NxActor +0xe8 through body +0xc8), with
`_edccother` and the capsule state; the first frame whose velocity is outside the clamp names
the mechanism.

## B. The last kinematic move before a ragdoll switch

### B.1 The game's order in one update

| Step | Where | What |
|---|---|---|
| 1 | scene update `SceneNode` slot 39, 0x496294 → 0x495fec | a first list of updatables runs (list at 0xe14454), then **0x50305c joins both scenes' simulate jobs** (0x4fecc6 for scene 0 and 1: wait for the job 0x50a068, clear the "simulating" flag at system +0xb0 + scene, read the active transforms and push them to the nodes of dynamic bodies 0x4f77d0), then a second list (0xe14448) |
| 2 | 0x495e41, called after 0x495fec | the script update (0x4f9baa per entity). The animation pose is evaluated by 0x4beeef (callers: the `Character` node's slots 29 0x4c30c9 and 17, and the registered member `UpdateAnimation` 0x4c0126), the kinematic bodies are sent to their bones (`RigidBody` slot 28, 0x50bd0f → `moveGlobalPose`, NxActor +0x34), and a ragdoll switch happens here too (`CharacterRootLogic.command_start_animation_state` 0x688961 → `AnimationCtrl.CharacterRagdollAnimTransferControl` 0x5b9c8f → `CharacterTransferToRagdollControl` 0x5ad022 → movement type 2 → `RigidBody` slot 12, 0x4fe5ed: `wakeUp(0.4)`, `clearBodyFlag(NX_BF_KINEMATIC)`) |
| 3 | render: the visibility passes 0x56c4ee / 0x574cdb / 0x574e20 end with 0x567c04 | when the play mode is not 1: 0x4f4ddc for scene 1, then scene 0. Each posts a job when the frame has n ≥ 1 steps (system +0xe4 from 0x4f4d20) and sets the "simulating" flag. The job (0x479429) calls `simulate(min(n·h, cap))` (NxScene +0x230) and straight after it `fetchResults(NX_RIGID_BODY_FINISHED, block = true)` (+0x238). Scene 1 (cloth) is joined at once; scene 0 runs on through the render and is joined at step 1 of the next update |

**[code game]** for every row. What follows from it:

- Slot 28 and slot 12 of one update both come before that update's `simulate`; `simulate`
  and `fetchResults` are one uninterrupted pair inside the job.
- Slot 28 tests the "simulating" flag first and only logs ("Tried to update rigid body actor
  position while the actor's scene (%d) was simulating") when it is set (0x50bd0f, first
  branch). The flag is cleared only at the join. So the game cannot set a kinematic target
  between `simulate` and `fetchResults`; the step-1 list that runs before the join is the
  only code that could try, and it would be refused. Slot 12 has no such test.
- The order of slot 28 and slot 12 inside the switch frame is **[not established]**. Two
  routes failed: the direct references (the transfer handlers and `UpdateAnimation` are
  referenced only from registration tables, and 0x4beeef from a vtable slot); and the chain
  of invokers, which ends at a command sent from script on one side
  (`command_start_animation_state`) and at a native node slot on the other (`Character` slot
  29), whose calling pass was not identified. B.2 shows the order does not change the
  answer.

### B.2 PhysXCore 2.8.1.6

- `NpActor::moveGlobalPose` 0x10129560 (slot 13): tries the scene's write lock (0x10178d10,
  which fails only when another thread holds it); on failure it reports "WriteLock is still
  acquired. Procedure call skipped to avoid a deadlock!" and returns (`jz` at 0x10129570 to
  0x10129801); the target is not stored. With the lock it requires the kinematic flag
  (Body +0x78), turns the matrix into a quaternion and stores position and orientation in
  the body's target record (Body +0xb4 → 0x10033430: record at +0x298, flags 1 and 2).
  **[code Px6]** The lock it tries is `[actor + 0xc]`. `simulate` takes the scene's lock
  `[scene + 0x10]` with the blocking form 0x10178ce0 in its kick-off 0x10157720 (0x1015774a,
  on the calling thread) and releases it before returning (0x10157a4f); the SDK-wide lock
  before it is skipped when scene flag 0x40 is set, which the game's flags 0x58 include.
  `fetchResults` 0x10164090 calls neither form itself. Whether the step's own tasks hold it,
  and whether `[actor + 0xc]` is the scene's object, is **[not established]**: the direct
  calls of `simulate`, its kick-off and `fetchResults` were read, and the 75 other callers of
  the blocking form were listed but not sorted by thread. The game never calls in that
  interval (B.1).
- The target is consumed by the next `simulate`, once: 0x10034c10 gives the body
  `v = Δx / (n·h)` and ω from the rotation (nothing below 1e-6 in |w − 1|), kept for all n
  substeps; a simulate with no pending target zeroes both (`wp2_physics.md` B.3,
  `physx_d6.md` §3). **[code Px6, from those notes; the function carries their plate note]**
- `NpActor::clearBodyFlag` 0x1012b950 (slot 90) with bit 0x80 → `Body::setKinematic(false)`
  0x10037f30: frees the target record (+0x298) and writes no velocity. **[code Px6]**

**Which move's velocity the body keeps.** The one executed by the last `simulate` before the
switch update: the target set in the script update of the last frame that had a physics step
(n ≥ 1), measured from where the body then was, divided by n·h. The switch update's own
animation frame adds nothing: a target it sets before the flag is cleared is freed
unexecuted, and after the clear slot 28 takes its dynamic branch: `NpActor::setGlobalPose`
0x10128990 → `Body` +0x14 0x100363f0 writes position and orientation, and 0x10035c30 forms
the centre-of-mass pose from them; no velocity field is written, so the body keeps its
velocity **[code Px6; 0x100329b0, which 0x10035c30 ends with, was not read]**. Two edge cases follow from the same code: above the physics rate a
frame can have n = 0, and then the kept move is older by that frame; and when the last
`simulate` before the switch had no pending target, the body starts at rest. **[inferred
from B.1 and the three code facts above]** This agrees with the capture count in
`wp2_physics.md` B.3 (start speeds correlate with the last animated frame in 7 of 12
switches) without explaining the other 5 **[not established]**.

### B.3 The same functions in 2.8.1.58

Method of `ghidra_kapow_out\physx_2.8.1.58\FINDINGS.md`, "Function by function": the
`NpActor` functions by their slot in the RTTI-found table (0x102fe154), the internal ones as
the 2.8.1.58 function with the closest set of field offsets among those of similar length,
then instruction, FP and call counts and the float constants read. **[measured]**

| What | 2.8.1.6 | 2.8.1.58 | Instructions | FP instructions | Calls | Float constants |
|---|---|---|---|---|---|---|
| `NpActor::moveGlobalPose` (slot 13) | 0x10129560 | 0x10129570 | by slot | | | |
| `NpActor::clearBodyFlag` (slot 90) | 0x1012b950 | 0x10127a80 | by slot | | | |
| kinematic velocity, once per simulate | 0x10034c10 | 0x100335b0 | 585 / 589 | 503 / 504 | 5 / 5 | the same: −1, 0.5 ×3, 1e-6, 2 ×2, π |
| `setKinematic` | 0x10037f30 | 0x10036710 | 209 / 211 | 38 / 38 | 20 / 21 | the same two |
| target store | 0x10033430 | 0x10031ed0 | 37 / 39 | 14 / 14 | 2 / 2 | none |
| `setFlags` (active list) | 0x10033600 | 0x100320a0 | 154 / 157 | 15 / 15 | 11 / 11 | the same one |

The runner-up for each internal function shares under half as many offsets (0.54 against
0.42 for the kinematic step; 0.63 / 0.33, 0.67 / 0.20, 0.63 / 0.22 for the others). No
constant or count points at changed behaviour; the texts were not compared line by line, and
the two `NpActor` functions were not read in 2.8.1.58 **[inferred unchanged]**.
