# Engine constants, section 11

One of the sixteen sections of [`../ENGINE_CONSTANTS.md`](../ENGINE_CONSTANTS.md), which says which
image an address belongs to and what the evidence tags mean. § numbers are its section numbers;
document names such as `re/placement.md` are relative to `docs/`.

## 11. Combat, damage and AI

Reports: `re/wp3_combat.md`, `re/wp4_ai.md`. Consumer docs: COMBAT_META.md
(`wlib/combat_meta.py`), LEVEL_META.md (`wlib/level_meta.py`). Read from code unless noted;
constants from the executable's bytes.

### Combat

- **Where a counter happens** [code]: the button reaches `CharacterRootLogic.command_counter_attack` 0x68664c, which
  calls `TestForCounterAttack` 0x68d36a; that method returns 1 only after it has fired COUNTER_ATTACK (12) into the
  animation controller, so its true return is the one point every performed counter passes (players and AI alike;
  `_echaracterroot.m_eplayerctrl` tells them apart). `AchievementCtrl` / `AchievementPart2Ctrl.
  command_counter_attack_by_signed_in_player` (hash 0x11b982ae) is never sent: the hash occurs only at its two
  registrations (0x5a10ed, 0x5a1caf).

- **Combo speed-up is by animation type**, not by button: LIGHTATTACK 0.15 s, HEAVYATTACK
  0.2 s, any other type none, so Enemy01 / EnemyBig attacks (NOTSET) never speed up. It needs
  more than one item in the combo list and, for an AI, a running combo or `_tforcespeedup`.
  The lead is divided by the clip's own duration (`start_animation_state` 0x688961, 0x689834
  / 0x689883).
- `INITIAL_ATTACK` is fired by `ExecuteAttack` 0x68b351 when a fresh string starts and the
  current state is not an attack state.
- A kick's damage is the button's base damage: `AddAttackToCombo` 0x68bca8 sets the base
  damage first and only then turns the item into KICK for a prone target.
- Damage modifier inputs: EnemyDef reads `_ndamagemodifier` (0 = the CharacterDef default);
  PartnerDef / AiDef read `m_ndamagemodifier`; without a behaviour handler the modifier is
  1.0 (`CharacterRoot.command_get_damage_modifier` 0x6931a4). All three getters (0x71f0cf,
  0x597273, 0x8841f3) return their own member when it is not 0 and the CharacterDef default
  otherwise. `UnderbossDef` +0x148 is `_ndamagemodifier` (+0x144 `_tmodifydamagemodifier`);
  0x8841f3 returns it when non-zero, else `CharacterDef.command_get_default_damage_modifier`
  0x666cf1. Shipped Underboss: own 0.0.
- Underboss floor: `UnderbossPhase1.StateActive` sends `set_lower_bound` (0x8932d1) with the
  phase threshold on every entry; max health is the `CharacterDef` value, because only
  `CharacterDef` registers into `g_echaracterdeflist` (0x666db8).
- "Big" = animation class model type 4 or 5 (`command_is_big` 0x68f192): EnemyBig only in
  Part 2, whiff distance 2.2 m.
- The counter margin is clip time: `(p1 - p) * D` with D the clip duration; a state with slot
  speed s leaves 0.13 / s seconds of real time.
- Derived: the engine takes the longest string equal to the tail of the presses, so
  sub-strings fire inside longer ones.
- Data: the `phase_2` / `phase_3` Twilight Lady definitions name no override database
  although their combo lists point into "Twilight Lady Combos". Part 2 PC: 336 attack states
  (Enemy01 52, Enemy04 49, EnemyBig 58, NiteOwl 83, Rorschach 94); 413 pair triggers (counter
  257, finisher 118, enemy counter 22, throw 10, bull rush 6). 12 combo databases,
  `throw_damage` 10 in "Enemy Combos", 15 elsewhere.
- `ElectricArmor.AreaDamage` 0x72769f: `t = max(0, (10.0 − d) / 10.0)`, d between the two
  `m_echaractervisual` positions, 10.0 a code constant (f32 0x9eb1d8; `m_nelectrifyrange` is
  not read here; its only reader, 0x6a71b6 in
  `CharacterRootLogic.command_animation_event_received` (event ELECTRIFY_ARMOR), stores it in
  a local that is not read afterwards, so the property — 4.0 in all six sets — has no
  effect); no further factor (it is the constant 1.0); a pose by distance and side: d >
  `m_nelectryfypushbackrange` → LIGHT (front 5 / 2, behind 24 / 23); d >
  `m_nelectryfyfallrange` → HEAVY (front 8 / 11, behind 26 / 25); else KNOCKDOWN (front 17 /
  14, behind 28 / 27); the first id is drawn when rand < 0.5; behind = the attacker's position
  has z < 0 in the victim root's frame; victims: other faction only, a playable victim not
  while its state is DODGE, a non-playable one only within ± 2.2 m of height; push 13.0 × t
  along the direction for 0.3 s.
- `command_electric_armor_hit` 0x71ea63 (PS3 twin 0x8ea0f8): true only in `StateActive` with
  charge power (+0x128) > 0 and takes 1 / `m_nelectrifycharges` off (charge += −1.0 /
  charges, floor 0, effect id 1).
- Sweep check point (`StateActivePlayPos` 0x698fe1): P = visual world position + (visual
  position − last recorded model position, refreshed after the check when it moved > 0.01 m)
  + conj(Q)·(sin r, 0, cos r)·Q × dist; Q = the visual's world orientation; r = angle[i−1] +
  pct × right slice (clockwise) or angle[i−1] − pct × (2π − right slice)
  (counter-clockwise); right slice(a, b) = a − b, plus 2π if negative, taken as (angle[i],
  angle[i−1]); dist = (1 − pct) × len[i−1] + pct × len[i]; pct = (counter − playpos[i−1]) /
  (playpos[i] − playpos[i−1]). Counter-clockwise when rightSlice(impact, begin) >
  rightSlice(end, begin) (`DetermindTravDir` 0x69b2be); the property `m_tcounterclockwise` is
  not read. One check per 0.05 play position (f32 0x9ebc04, `begin_sweep_attack` 0x698a43);
  hit within 0.8 m (f64 0x9ea130) of the travelled segment
  (`DoEnemyCheckAgainstTravelLine` 0x69a57d); `m_nchecksprsec` is never read.
- Bull rush (animation and state data measured on PC Part 2): animation event 15 CHARGE sends
  `CharacterPhysics.command_state_charge`; the state ends in free fall as soon as the current
  state's special handling is not BULL_MOVE. Animation value 9 DISTANCE_TO_END_POS = 3D
  distance root to lock target, 0 without a target, 10.0 while the target blocks or is
  electrified (`SendBullRushDataToAnimationCtrl` 0x696d2d); Rorschach starts the impact pair
  on [0.05, 1.0); EnemyBig 'Freight Train' leaves to CombatGroup below 2.0 or at animation
  end. Secondary victims: every target-list entry that is not a placeholder, the lock target
  or the animation partner, within capsule radius + 1.0 (3D), in front (dot(face heading,
  horizontal direction) > 0), with victim state `m_tstunlockstate` == 0 (set on the
  hit-reaction, Ragdoll-Hit, AttackBlocked and ThrownInAir states: 100 states on PC Part 2);
  damage `m_nbullrushsecondarydamage` with no global / uber / modifier factor, stun
  `m_nbullrushsecondarystun`; pose 11 or 8 (rand < 0.5 first) when |local x| ≥ 0.2 or the
  victim is big, else 17 or 14, then DirectionManipulateDamage; push, when animation speed >
  2.0: 0.3 s at 4.0 m/s along normalise(sign(local x), local y, local z) in the attacker's
  frame (diagonal to sideways, on the victim's side); in low violence a prone victim is
  skipped. A blocking or electrified playable lock target nearer than 1.1 m gets
  `hit_soon`(pose 2) and `give_block_damage`; the attacker is forced to animation 9 and fires
  actions 14 and 30.
- Faction filter: target lists come from `AIBrainNode.GetVisibleAIEnemies` 0x484235 (sweeps:
  Perception's known-enemy list, fed by `GetSeenAIEnemies` 0x48460d): another active agent
  whose faction is not NEUTRALFACTION (2) and differs from the caller's, and that passes the
  sight test; a character set as `Perception.m_forceperceptedcharacter` is added without a
  faction test; that member is written only by `Enemy.StateActive` 0x724071 (store at
  0x725078): on acquiring a target, each other living member of the enemy's group whose
  known-enemy list is empty receives the enemy's own target if the enemy can see it;
  `Perception.AddNewKnownEnemies` 0x7dcc88 uses it once and clears it.
- Not established: ragdoll contact force magnitudes and contact counts (so the health a
  throw really removes). Twilight Lady's punish and back-flip routines are read (COMBAT_META.md,
  `rules.twilight_lady_punish`, `rules.twilight_lady_back_flip`). Underboss: whether
  the registered defaults 3 / 2 are live (the shipped fragment stores neither property); its
  movement, flee and flamethrower volume rules are in COMBAT_META.md and `rules.underboss`.

### Damage

- **Throw.** `m_ndefaultdamagethrow` (hash 0xba104039) has no reader. Throw states carry no
  IMPACT or KILL_ANIMATION_PARTNER. Release (`CharacterTransferToRagdollControl` 0x5b16ed):
  9.0 m/s (f32 0xa45bec), 5.0 m/s for a big victim (f32 0x9e97fc). Data: 10 throw pairs (8 at
  9.0 m/s, 2 at 5.0 m/s).
- **Ragdoll contact damage** (`ModelCollisionContactAdded` 0x69d00a, 0x69d37c–0x69d4e8): x
  and z of the force × 0.2 (f64 0x9e97e8), length capped at 4000 (f32 0xa5ee58, f64
  0xa5ee60), damage = body mass × length × 7e-5 (f64 0xa5ee50); 100000 when the body is more
  than 3.0 m (f64 0x9e8670) below its partner's visual. Gates: force above
  `m_nragdollimpactforcethresholdforsound` (300), mean speed above 2.0 (f32 0x9e663c), not
  the own body, not a placeholder's (0x69d18c). Delivered when the sum exceeds 1.0
  (`StateRagdollDriven` 0x69ed7c → `give_ragdoll_damage_increment` 0x6914f2), × 0.3 (f32
  0x9e650c) for a player-controlled victim. Cap per contact = mass × 0.28.
- **Bystanders** (`DetermineDamageReaction` 0x6a18d1): damage × 0.0 (f64 0xc3cc18, `fmul` at
  0x6a193d), stun 3.0 s (f32 0x9e6910), pose one of 5 / 2 / 11 / 8. Above
  `m_nragdollimpactragdolltrigger` (6000) the bystander is ragdolled.
  `m_nragdollimpactignoretrigger` has no reader in script; `m_nragdollimpactforcefromcollider` is read only by
  `StateRagdollDriven` (velocity transfer, §10 "Velocities at the start of ragdoll control"). `_naddeddamage` decays by 20/s (f64 0x9e5c68; PS3 0x794a08–0x794a3c, PC 0x69f728)
  and is never read.
- **Hit formula** (`SetCloseCombatDamageToTarget` 0x6ae57f): the × 0.2 for electric armour
  applies to the base term only and not for an Underboss attacker; the charge bonus carries
  no modifier; the base is set in `InitializeNextAttack` 0x68bf6f; the size pose rule tests
  the attacker's main target; a blocked hit still costs weapon durability. The IMPACT_EFFECTS
  `m_ttruth1` call is `CharacterRootLogic.SetCloseCombatDamageToTarget(victim,
  m_ecuranimstate, m_nvalue)`.
- **Receiving** (`give_damage` 0x691b10, `DecreaseHealth` 0x695632): × 0.2 for an Underboss
  victim from a non-player character; paired-move filter; `max(1/uber, 0.7)` (threshold f64
  0xa3aff8, value f32 0x9e60d4) on a playable victim; floors (Underboss, AI partner 1.0,
  `m_nminhealth`). Death branch 0x695e83–0x696132: game event 201 for everyone; two
  versus-only outcomes keyed on `AIBrainNode.agentFaction` == 1.
- **Hit reaction** (`give_damage` 0x691b10) [code]: unless the hit killed (the commands +0x260
  result), the pose goes to the animation ctrl as `SetAnimationEnum(4 DAMAGE_POSE)`,
  `FireAnimationAction(14 ONE_FRAME_ACTION)` and `FireAnimationAction(2 HITTAKEN)`. It is skipped
  when the logic's current anim state (`[m_elogic+0x1c]` members +0x9c `m_ispecialhandling`) is 13
  IMMUNE_TO_BREAK_ATTACK. Before that, when logic members +0x34 is set and
  `AnimationLib.GetAnimationPlayPos` (0x5ae294) lies in (0.5, 0.8), the pose is cleared to 0.
  Neither `BehaviorHandler.command_hit_by` 0x618bca nor `Enemy.command_hit_by` 0x722bbb reads the
  pose: the class's state graph picks the reaction (`trans to HitTakenGroup` on ACTION HITTAKEN in
  the current state, then the DAMAGE_POSE criteria of the knockdown states) [data: pc_p2
  `AnimationClassEnemy04` / `Enemy01`].
- **Area attacks**: FLASH_GRENADE radius 3.0, (11.0 − distance) (f64 0xa5e9b0; PS3 store
  0x7aea90–0x7aea9c, PC 0x6a6c27) × modifier × global × uber for a playable target, else 0,
  stun 3.0 s. DISCHARGE_ARMOR base = attacker health + 10.0 (f64 0x9e5c60), or 0.4 (f64
  0x9eb790) × victim max health when playable. ELECTRIFY_ARMOR deals no damage itself;
  `ElectricArmor.AreaDamage` 0x72769f does.
- **Twilight Lady reaction** (0x7220c7): 0.22 (f64 0xa69770), 5.0 s (f64 0x9e70a0), 0.25 (f32
  0x9e6914), 1.5 (f32 0x9e5ff0).
- **`g_nglobaldamagefactor`**: default "1.000000" at 0x7f1ce6; no writer in script or native
  code; absent from the extracted fragments.
- Data: 9 of 31 AI definitions store a damage modifier of 0 and resolve to 1.0 or 1.5.

### Enemy AI, spawning, groups

- **AI pause** (`BehaviorHandler.command_set_pause(truth)` 0x618f33) [code]: first
  `BuildBehaviorMessageList` 0x615451 refills `_behaviorentitylist` (members +0x20) unless its
  first entry is already `_eactiverootbehavior` (members +0x0C): it is that root behaviour followed
  by every `Node` below it, depth first (`AILib.RecursivePushBackOfType(root, "Node", list, 0)`).
  Then every entry gets the property `enabled` (hash 0x2708acba) = `!tPause`. There is no separate
  pause flag: an enemy is paused when its active root behaviour has `enabled` = 0 (Node +0x54).
  Among the `Behavior*` classes nothing else writes `enabled` (lifted scripts; native writers not
  excluded). Senders of `set_pause`: `TriggerActionCharacterForceMove`,
  `KynapseStaticPathObjSceneClimbUp`, `WaypointCompleteAutoTest`, and `BehaviorHandler` itself
  (`StateBrainLessAutoTarget` pauses on entry and un-pauses in its exit block).

- **`Enemy.Evaluate` 0x72587d, order**: health <= 0 → INACTIVE; breadcrumb mode (AGGRESSIVE
  only, timer set and older than 2.0 s); forced state; target and step-back timer or
  behaviour running → STEP_BACK; **PASSIVE: outside its turf → RETURN_TO_COMBAT_ZONE,
  otherwise IDLING, and evaluation ends there** (0x726214 → 0x7264a2 → 0x726fc3) — no chase,
  no attack; AGGRESSIVE: the chase / attack / hang-back rules; any other state-of-mind value →
  IDLING.
- **PASSIVE → AGGRESSIVE** only by `Enemy.command_react_to_attack`,
  `CharacterRoot.command_give_damage` when the inflictor path runs (0x691b10),
  `command_give_ragdoll_damage_increment` (0x6914f2), being the attack target in
  `FireAttackBasedOnAttackID` 0x68d870, or the trigger action SET_AI_STATE.
  `command_set_aggressive` 0x693236 only sets a flag; `CharacterRoot.SetAggressive` 0x677f3f
  then sets the whole group. SET_AI_STATE counts: 105 / 79 / 43 (Bordello / NightClub /
  StreetsOfRiot). The action lists the CharacterRoots under `m_etarget1` (0x855ecb, 0x59d5db)
  and writes `m_iinteger1` (0x852a28).
- **Orchestrator grant**: per hero and frame one waiting attacker when the hero has fewer
  than the allowed current attacks and the last attack and grant are older than the attack
  frequency; no grant while the hero's animation is immune (current attacks are then broken
  off); dead waiting entries are erased. Base values in the staged levels: engagement 8.0,
  clamp 5, cooldown 2.0, max 3, frequency 0.2, idle 0.1. Presets: TRIG 0x851fba →
  `CombatOrchestratorParameters.command_trig` 0x6d9128 → `command_set_parameters`;
  `m_toninitialize` self-triggers at 0x6d910d.
- **Constants**: evaluation interval 0.0625 + rand × 0.1 s; melee max 4.5; remember time
  1.0 s (default; that it is live is inferred); step-back times 0.5 at init, 1.0 after first
  use or `command_force_step_back`; target scoring perpendicular factor 3.0, co-op factor
  1.2, near threshold 1.2 m (it serves attack-target selection in the animation-event
  handler). `FindClosestTargetWithTacticalOptions` 0x59d1ad is partner AI only (callers:
  `AttackKillTargetPartner`, `CrowdControlPartner`); it compares a squared distance with
  `m_nvisualrange`, so with the PartnerDef value 50 (all 13 PC Part 2 definitions; measured)
  it reaches √50 = 7.07 m. Part 1 has two PartnerDefs, 50 and 80 (√80 = 8.94 m; measured on
  the PC Part 1 export; the rule itself is read on the Part 2 exe only).
- **Weapons**: §8. `DO_BLOCK_FLASH` (event 84) is fired by Nite Owl's block clips only; no
  enemy counter is touched.
- **CharacterGroup**: zone = `m_ezonetrigger`, else first child with physics type 2
  (0x668a0e); return position = return point or first member, +0.5 y (double at 0x9e5dc8),
  only with members (0x668a99).
- No `CharacterSpawner` is placed in any Part 2 level.

### Partner AI (COMBAT_META.md, `combat.rules.partner_ai`)

- **`Partner.Evaluate` 0x7dba9f**: forced state; step back (timer or child running) →
  STEP_BACK; then only when the state of mind is AGGRESSIVE: in combat and `CombatPartner`
  preconditions → COMBAT, else human alive → FOLLOW_PARTNER; everything else (including
  PASSIVE) → IDELING. States 2, 5, 6, 7 only by forced state.
- **Run-time overrides of the definition** (`Partner.StateActive` 0x7daa2e): MEGA_KILL when,
  in combat, the human is beyond the brain's visibility distance (`m_nvisualrange`) and the
  trace between the two crosses the AI mesh: attack interval max 0.5 / min 0, damage modifier
  10. LOW_HEALTH when own health is below the low-health point outside PvP: the low-health
  attack interval, react probability 1.0. Restored when the condition ends or combat ends.
- **`CombatPartner.BehaviorSwitch` 0x6ed5d1**: `m_nkillvscrowdcontrol` 1 → crowd control, 0 →
  attack-kill, else p = that value ± 0.1 per rule (own attackers > 3 +, human's > 3 −, more
  than half of the human's known enemies attacking and stunned or prone −, human health < 50
  +, human unattacked +, self unattacked −, total > 10 +, total < 4 −); crowd control when
  rand <= p; re-drawn every `m_ncombatanalyzerbehaviorchangetime`. `CombatHelpPartner`
  replaces both while the human is below his low-health point, unless
  `m_tdisallowhelppartnerstate`.
- **Reaction to an attack** (0x6ebac7): p = `m_ncrowdcontrolprobofreactatt` × 1.2 (attacker's
  state is a paired-move master) × 0.4 (Twilight Lady) × 1.3 or 0.7 (own stun-lock state; 0.7
  when the attack is unblockable); then one draw r against counter (attacker in front, not
  low health), dodge, block, with r reduced by each rejected probability and floored at 0.01;
  a block of a paired attack only half the time; the chosen action is re-issued every frame
  for 0.3 s.
- **Partner's-target rule** (0x6eb7c7): the AI hero leaves the human's own target alone while
  the human is within 2.5 m of it, unless that enemy is outside the human's melee range or in
  melee behind him; Twilight Lady is exempt.
- **Specials**: Rorschach step-around window 5.0 s, bull rush when 1 −
  `m_nprobablityrorschachcharge` < own attackers × `m_ncrowdcontrolnumofenemymodifier` + rand;
  Nite Owl electrify when the third-nearest known enemy is within 3.0 m (attack-kill) or the
  second-nearest within 4.0 m (crowd control), stun grenade likewise at 4.0 m; Nite Owl throws
  a target with health > 80 while the armour charge is > 0.05. Combo timeout passed to
  `command_perform_combo`: items × 5.0 (crowd control), items × 0.5 (help).
- **Follow** (`FollowPartner.StateActive` 0x73e357): side point at
  `m_nfollowpartnermovedistancebetweentargetandpartner` (2.0 in data) on the side the AI hero
  is on, ahead by max(1.5, human speed); a wall hit pulls it to half the human capsule width
  + 0.01 short of the hit; in a corridor (both sides blocked at 2.0, tested every 3.0 s) the
  point goes 2.0 in front of the human if the AI hero is in front, else 2.0 behind. Stop
  inside 1.0; match speed inside 3.0 with 0.6 + 0.4 × (v − vmin)/(vmax − vmin), vmax/vmin
  4.83/3.32 (Rorschach human) or 4.77/2.67 (Nite Owl human), 0.4 when the human walks; forced
  stop when the human stands (speed < 0.1) within 4.0 m. Only while stuck (goal unreachable or
  no AI velocity): re-plan kick every 5.0 s, and if the human stays more than 20 m away for
  5.0 s, waypoint following until his breadcrumb is reachable (re-tested every 2.0 s).
- **`UberRageBehavior`** 0x879d9b: while `m_ninrageuberdamagefactor` <= 1.0 it raises
  `m_nrage` to at least 1.0 and sends `command_attack_uber_rage` every frame.
- **Defects in the shipped code**: `CrowdControlPartner.TakeCareOfOwnCrowd` passes a null
  target to `ThrowTarget` (0x6f2428), so its 'throw my stunned target' branch never fires
  (throws still come from `AnalyseSituation`). `AttackKillTargetPartner` passes its target,
  not itself, as the behaviour argument of `command_issue_normal_attack` (0x603129): the
  attack is registered with the target's `CharacterRoot` as the behaviour (0x603129 →
  0x6eb1c2 → 0x6252e3 → 0x6e620c). `CombatOrchestrator.command_attack_animation_stated`
  0x6e6495 sends `command_attack_animation_stated` to that root, which has no such command,
  so the behaviour's handler 0x601088 does not run; `command_release_attackers` 0x6e388e sends
  `command_break_off_attack` to the target's own root (0x691013: animation 9 with 0.3 s when
  the state is an attack state, its special handling is not 13 and, for type 25, the state id
  is not 13–18) instead of the partner's behaviour.
- **AI partner test** (`CharacterRoot.IsAIPartner` 0x678254): `CharacterDef.m_iplayablecharacter`
  != −1, `m_eplayerctrl` == null, and the brain's `AIBrainNode.agentFaction` (entity +0x8c)
  != 1 (ENEMYFACTION). `DecreaseHealth` 0x695632 uses it: an AI partner whose health would
  reach 0 is set to 1.0 (0x695875). `command_deactivate_player_ctrl` 0x7f51f3 (sent by
  `PlayerManager.command_reset` 0x7f9c64 on SCENE_DEACTIVATING) does not clear the root's
  `m_eplayerctrl`.
- **`BehaviorWaypointMove.StateActive`** 0x6289b4, per frame (not observed in game): (1)
  `m_tpauseleaderorder` set: if the breadcrumb timer is −1 or the breadcrumb is 0.5 m or
  more away, clear the flag; otherwise call `StateUseTrigger(root, breadcrumb position)`.
  (2) Current animation absolute: wait 1.0 s. (3) Breadcrumb timer −1 or not older than
  2.0 s: ask `WaypointController.command_get_next_waypoint_advanced(root, false)`; otherwise
  nothing this frame; no waypoint: stop. (4) Flying waypoint: Nite Owl (type 1) within 50 m
  calls `StateUseTrigger`; if that returns false, or for anyone else, the target becomes the
  waypoint's previous one (`m_epreviouswaypoint`, else `m_epreviousall`). (5) Agent type 1,
  go to the waypoint; moved less than 0.1 m for 5.0 s sets `_tforcewanderagent`. (6) AI
  velocity below 0.1 or that flag: stop; if the kick timer ran out (first 0.5 s after entry,
  then every 5.0 s), switch to agent type 3 for one frame and re-plan; otherwise, only when
  the root's `m_nmovespeed` (+0x54) is not above 0 and it stands within 1.0 m of the waypoint:
  with a `PlayerCtrl`, `StateUseTrigger` and on false `StateForceMove` 0x62aef5 (walk straight
  for 2.0 s); without a `PlayerCtrl` the branch only sets `_nfailtimer` = now + 5.0. (7)
  Moving: within 1.0 m, stop, and after standing 1.0 s call `StateUseTrigger` (the timer
  counts only while `m_nmovespeed` is 0 and is reset to −1 otherwise); otherwise run, walk
  inside 3.0 m. `StateUseTrigger` 0x629b68 calls `AILib.StopMove` first, then returns false
  when the root's `m_eplayerctrl` (+0x88) is null (0x629c52); an AI partner has none, so it
  never uses a trigger from here (inferred from two read facts).
  `combat.rules.partner_ai.waypoint_move` holds the constants.

### AIBrainNode and the Kynapse bridge

**Entity-info pool (Kynapse `EntityInfoManager`).** Each level's `.aipathdata` sets fixed profile pools: `AICharacterProfile` MaxCount **34**, `AIVisibleObjectProfile` 20, `AIFakeTargetProfile` 100, `AIVehicleProfile` 20, world `MaxEntity` 1000; the same in all five PC Part 2 levels [data]. `FUN_00928430` builds the pools (`FUN_00927e10`, `FUN_009239c0(MaxCount)`); `FUN_00928000` returns an empty handle when a pool is full, with no message [code]. Every character with an active AI brain, the two heroes included, holds an `AICharacterProfile` entry; an enemy that gets none is never seen by Perception (`AddNewKnownEnemies` 0x7dcc88 from `AIBrainNode.GetSeenAIEnemies`), has no target, and `Enemy.Evaluate` 0x72587d returns IDLING [code]. The entry is released by `CharacterAIBrain.command_deactivate` (0x0d645e53, handler 0x64915c -> `AIBrainNode::Deactivate` 0x4859b0 -> 0x484b8f, world remove of the brain entity +0x58), which `DeleteCharacterRootFragment` 0x67625b sends to `m_eaibrain` (CharacterRoot members+0x0c) at the end of `StateDead` 0x6bb12a or in `DeleteSubSystems` 0x696e73 [code]. Full write-up: `reviews\re_audit_kept_bodies_and_mod_paths\REPORT.md` in the project folder.


`AIBrainNode` constructor 0x486099 (constants from exe bytes) against the three
`CharacterRootTemplate_*` fragments (measured, PC Part 2 and PC Part 1, identical in both
parts):

| Property (offset) | Constructor | Templates |
|---|---|---|
| `agentType` (0x88) | 0 | 0 |
| `agentFaction` (0x8c) | 1 | 1 in all three |
| `maxSpeed` (0x90) | 5.0 | 5.0 |
| `followDist` (0x98) | 2.5 | 2.5 |
| `followAngle` (0xa0) | 180.0 | 180.0 |
| `subGoalMinDist` (0xcc) | 0.5 | 0.5 |
| `endGoalMinDist` / `endGoalMaxDist` (0xd0 / 0xd4) | 0.5 / 2.5 | same |
| `pathSearchRadius` (0xd8) | 50.0 | 50.0 |
| `dynamicAvoidanceType` (0xe0) | 0 | 0 |
| biped look-ahead distance / width (0xe4 / 0xe8) | 8.0 / 4.0 | same |
| biped passing distance (0xec) | **0.5** | **0.1** |
| biped max degrees per second / update period (0xf0 / 0xf4) | 360.0 / 0.1 | same |
| vehicle five (0xf8..0x108) | 10.0, 0.4, 0.5, −1.0, 10.0 | same (dead) |
| `eyePos` (0x10c) | (0,0,0) | **(0,1,0)** |
| `headDir` (0x11c) | (0,0,1) | **(0,0,0)** |
| `maxVisibilityHalfAngleDeg` (0x12c) | **70.0** | **90.0** |
| `maxVisibilityDistance` (0x130) | **50.0** | **30.0** |
| `isReferencePoint` (0x134) | **true** | Enemy **false**; both heroes true |
| `referenceRadius` (0x138) | 40.0 | 40.0 |

`subGoalSlowDownDist`, `endGoalSlowDownDist` and `maxDeltaAnglePerFrame` are dummies (getter
0x481155 returns 1.0, setter is the stub 0x48d55e) and are not serialised.
`pathFindingConstraint` is stored at +0xdc but a loaded value is discarded (0x48272c,
0x484cba).

What each entity sends to Kynapse every world update (`KynapseBaseEntity` 0x48a6a4,
`KynapseNPCEntity` 0x48ae80):

| Kynapse target | Source | Rule |
|---|---|---|
| position (entity +0x34) | `physicsVolume` world position (+0x88..) | x negated |
| speed (+0x58) | position delta / frame dt | values below 1e-5 are stored as 0 |
| orientation (+0x40 / +0x4c) | volume orientation applied to (0,0,1) | only updated when speed ≥ 1e-5 |
| `CEntityWidth` (+0x70) | volume +0xe8 − +0xd8 | x extent; only values ≥ 0 are written (0x489306) |
| `CEntityLength` (+0x74) | volume +0xf0 − +0xe0 | z extent |
| `CEntityMaxSpeed` (+0x9c) | `maxSpeed` | |
| `CEntityEyePosition` (+0xa0) | `eyePos` | x negated |
| `CEntityHeadDirection` (+0xa4) | `headDir` | x negated |
| `CEntityVisualAcuteness` (+0xa8) | `maxVisibilityHalfAngleDeg`, `maxVisibilityDistance` | angle clamped to 0..180 |
| `CEntityTeamSide` (+0xac) | `agentFaction` | 0 → 0, 1 → 1, 2 → −1 |
| path finder goal distances (0x94b7b0) | `endGoalMinDist`, `endGoalMaxDist` | min defaults to 0.5 m if negative; max to min + 0.5 m if below min |
| `CDetectPathNodeReached_Distance2D5` distance | `subGoalMinDist` | overrides definition `MaxDist = 1.0` (0x489c1b) |
| path finder +0x30 | `pathSearchRadius` (the call at 0x48af9e reads brain +0xd8) | overrides definition `FlatDataModeSearchRadius = 100.0` (0x4898f6) |
| `CGoto_GapDynamicAvoidance_v2` | biped look-ahead distance and width × 0.5, passing distance, max degrees per second, update period | 0x489a37–0x489af7 |

The overrides go to path finder 1 only (entity +0xd0); path finder 2, used for
`IsPosReachable`, keeps the definition values (0x48c491, 0x48af5b–0x48afad). No height
attribute is written for characters.

- **Occlusion** (callback 0x48b44e): an unsorted PhysX ray-all (0x503244) from A to B,
  filtered by `AIWorldNode.collisionMask` (+0x70) and `nodeCollisionMask` (+0x78). Only hit
  record 0 is tested: blocked when its node is a `CollisionNode` with `physicsType == 1`; a
  first record whose node is not a `CollisionNode` is "not blocked". Kynapse reads true as
  "blocked" (read from code): `Kaim::CVisibilityEntityInfo` slot 13, 0x943be0, loads the
  callback from `[0xd88e5c]` (0x943dd1), calls it (0x943df4) and stores
  `visible = (result == 0)` (`cmp al,bl; sete dl; mov [eax],dl`, 0x943e00–0x943e0c); a null
  callback gives visible.
  `[0xd88e5c]` is the bridge's slot +0x30: 0x9255e0 copies it to slot +0x24 of the block that
  0x923890 copies to 0xd88e38 (the +0x30 → +0x24 mapping is from the decompiler's local
  layout of 0x9255e0, not from disassembly).
- **First hit** (callback 0x48b56c): the nearest hit of any physics type (0x50a384), returned
  with x negated.
- **Faction filter** (0x484235 / 0x48460d enemies, 0x484421 / 0x4847e9 allies): enemy = the
  target's faction is not 2 and differs from mine; ally = not 2 and equal to mine.
- **Freshness** of a perception value: fresher than 300 ms: used; 300 ms to 1 s: cached
  value returned; older or never computed: recomputed synchronously (0x48a1b7, 0x935ab4).
  `ValidTime`, `UnsafeTime` and `Tpf` of the definition are milliseconds (0x935ab4, 0x935b11,
  0x925260, 0x92a8f2). Defaults without the keys: 0.2 s / 1.0 s (0x935710, f32 at 0x9ebc18).
  A background pass (0x944530, task `CEntityInfoManager::Update`, `Tpf` 1.0 ms, `MaxCall` 1
  in all 33 nav files) recomputes entries older than `ValidTime`. `CSightEntityInfo` 0x9460a0
  queries Visibility with compute mode 0 (0x946349): with a visibility entry older than
  `UnsafeTime` the Sight computation fails and the Sight entry keeps its value and stamp
  (0x944090). Sight cache internals: parser 0x935a60 (`ValidTime` × 0.001 → +0x3c,
  `UnsafeTime` × 0.001 → +0x40, `ImmediateMode` → byte +0x44; 0x9e76c8 = 0.001), clamp
  0x935c90 (`owner+0x98 − owner+0x94`, meaning not established), callers 0x48b8f3 / 0x48b891
  (1, 2) and 0x9460a0 (1, 0) at 0x946349–0x94635f.
- `includeInAIVisibilityCache` filters `CollisionNode` `Get*AIObjects` (0x4a2b9f); in
  0x49ca65 the entity type is always `DynamicObstacle` and only kinematic or dynamic nodes
  get one.
- Bridge init numbers 500 / 8 / 10 (0x48ee9f): the Kynapse capacities for entities (0x48eea5 →
  0x9239c0), worlds (0x48eeac → 0x923b70) and allocators (0x48eedd → 0x947380 → 0x946eb0);
  library defaults 1000 and 1 (0x92548a, 0x925491).

### Navigation data (NAV_DATA.md, `wlib/nav_data.py`)

- `.aipathdata` "KS BIG FILE" 0x48b3c0, 0x489e00, 0x488dab, 0x488e6e. `.hpd` header 0x90b310
  (version constant 1.3 @0x9e60c0), cell addressing 0x916040 / 0x90a3a0, cell data
  `CConcreteSlot` 0x9172c0, border vertices 0x909ea0, path objects 0x92dfa0 / 0x92d280, AI
  mesh `CAiMesh` 0x918940 with the grid 0x91b0d0, the inside test 0x91b470 (crossing parity)
  with 0x91c300 (altitude), inner walls 0x91b970, one-way zones 0x91b5f0.
- Kynapse space is engine space with x negated (bridge 0x48110f). The `.hpd` is
  little-endian on every platform; the swap routines 0x90b190, 0x90b240, 0x9172c0 are
  identities in the PC build and the files of PC, X360 and PS3 are byte-identical.
- The `.hpd` files are plain NAZ entries (`files/data/levels/.../gameplay/`), not outside the
  archive; only Part 1 PC ships them loose.
- The mesh is a 6 x 6 grid of 20 m squares per streaming cell; a square holds floors (an
  altitude range plus boundary segments), not triangles and not a height field. Data sits
  about 1 m above the ground (median 1.025 m above character pivots).
- **Path objects match level nodes by id**: the id is the 1-based index into the serialised
  `aiStaticPathObjectNodes` list of the level's `AIWorldNode` (lookup 0x4837d5, X360
  0x829f8260; registered 0x484ffb, setter 0x483844), written when the path data was
  generated. Bordello / NightClub / StreetsOfRiot: 127 of 128 by id (126 within 0.00002 m,
  NightClub id 16 at 0.1558 m); Bordello entry 45 is null (tag 1 at 0x2026 of
  `gameplay.fragment`) and is unbound in the game; the position join gives it a node at
  0.1196 m. By position 128 of 128 (131 of 131 with Tutorial and PlayerVsPlayer). The list is
  in tree order in Bordello only.
- Path-object `flags`: bit 0 run-time entry, bits 1–2 = 2 per-entity pass bits, bit 3 starts
  passable (0x92d380, 0x92dfa0); the mesh-link floats are a direction gate (0x9104d8); mesh
  +0x30 is a generation value the runtime does not read.
- Nav cell stamp 0x28 / 0x2c: one stamp per file in all 11 distinct files (120 cells); the
  loader writes 0xBAFFE000 for 1.0 files (0x90b310, 0x90b660); no reader found.
- Not established: abstract cells, lattice addressing and version 1.0 (code only, no file),
  why the graphs have many components.
