# Engine constants, section 5

One of the sixteen sections of [`../ENGINE_CONSTANTS.md`](../ENGINE_CONSTANTS.md), which says which
image an address belongs to and what the evidence tags mean. § numbers are its section numbers;
document names such as `re/placement.md` are relative to `docs/`.

## 5. Animation state machine (AnimationCtrlWM / AnimationStateGroupWM)

The graph is data in `AnimationClass*.fragment` (AnimationStateGroupWM nodes with
m_ianimationcriteria / value / action, m_neaseinduration, m_nweight, m_etostate ...); the
executable interprets it. Fragment JSON `nodes_full` props carry the m_* names and values
(`kapow_fragment` resolves them); schemas, defaults and UI captions of
AnimationState / StateGroup / Slot / Transition are in `reg_dump.json`. The interpreter needs
no exe access.

### Classes, method table and handlers [code]

Animation-system script class id 0x15; method table registered @0x5e58a2+:

    AnimationCriteriaMet=0x5c5781  TransitionMet=0x5c5ea4  StateGroupCriteriaMet=0x5c6002
    GetValidStateGroupTransition=0x5c6140  StateCriteriaMet=0x5c647c
    GetAnimationValue=0x5ae18f  GetHeldAnimationValue=0x5ae1c5  SetAnimationValue=0x5aa701
    FireAnimationAction=0x5aa83f  UnfireAnimationAction=0x5aa86b  IsAnimationActionPending=0x5aa7f7
    GetAnimationPlayPos=0x5ae294  SetAnimationPlayPos=0x5ae2e1

Class registrations: AnimationStateGroupWM ctor 0x605148 (handlers: command_get_valid_state
0x5f076f = group cmd #6, hash 0x499d201a; command_add_criteria 0x5f9c49;
command_add_transition 0x5f0741), AnimationCriteria(WM) ctor 0x5d2b00s, AnimationTransitionWM
ctor 0x60d4a0s, AnimationStateWM registered at 0x605ce3 and ~0x60b1xx, blend-node classes
0x5a6f00s / 0x5a7900s. Transition property registrations: m_neaseinduration at 0x60b325 /
0x60d5b6 / 0x60dd42, m_etostate at 0x60d56e / 0x60dcfa; the five hidden transition props
(0x381c10c0, 0x1d3171a6, 0x52340773, 0x5234171b, 0xdfc5d866) register at 0x60d759-0x60d7bd
with empty default, null caption, type 3.

AnimationCtrlWM script methods (all in `reg_dump.json`): StateMain 0x5b417b, Update 0x5b4613,
EvaluateTransitions 0x5cbbc2 (2577-byte body, `part_0021.c`:19256/19263), TransitToState
0x5b4a31 (`part_0021.c`:11791), SetupNewPage 0x5b7788, UpdatePageBlendsFaster 0x5b4bd6,
SetAllSlotBlends 0x5b4ef7, UpdatePagePlayPos 0x5b56a9, TransitionPlayPos 0x5ac1aa,
SynchronizePages 0x5ac387, CheckPlayPosEvents 0x5b51f3, DeleteOldPages 0x5b9e4c,
DeleteOneOldPage 0x5ac8a6, ClearAnimationPosEvents, CalculateVelocity, AllowOverlayTransitions
0x5aa33d. Command hashes: cmd6 0x499d201a = command_get_valid_state, cmd9 0x7c02ebf4 =
command_get_valid_transition, cmd8 0x4fdde9d3 = command_Group_criteria_met (0x5f781a), cmd11
0x3c01572e = command_get_fallback_state. Related: command_add_state 0x5a03a8 (class),
command_add_layer 0x5f773f, AnimationTransition.initialize_external 0x5f9b13, UpdateSuperSync
0x5fa582 (from Init 0x5fa96c), command_evaluate_blends 0x59e905, blend Init 0x59f8b0, mixer
0x596532, ForceToState 0x5b4933, goto_slave_mode 0x5b32a2, command_get_list_of_top_level_anims
0x5b112c.

### Record offsets (`re/pages.md`, `re/sync.md`) [code]

Record offsets are 4 x registration index.

    AnimationState   +0x04 m_ecriterialist      +0x08 m_eanimstategroup (owner)
                     +0x14 m_toverridestate (overlay stack)
                     +0x18 m_tiswalkcycle ("Sync Playpos")   +0x1c absolute
                     +0x20 / +0x24 defines movement / rotation
                     +0x28 m_tdisallowoverridelayers  +0x2c m_tallowmultipleinstances
                     +0x30 m_imasterof          +0x34 m_tislooping
                     +0x38 m_nstartplaypos      +0x3c m_neaseinduration
                     +0x40 m_tusesoftblend      +0x44 / +0x48 curve hardness / offset
                     +0x4c m_efallbackstate     +0x50 m_nforcestaytime
                     +0x54 m_tholdblendvalues   +0x58 m_tnotransitiontests
                     +0x5c m_tforcemovementcalc +0x6c m_etransitionlist
                     +0x70 m_elayerlistlist (indexed by layer)  +0x74 m_eeventlist
                     +0x78 m_estoredtransitstate  +0x80 m_eplayposmapper
                     +0x8c _etestedstates       +0x9c m_ispecialhandling   +0x15c animation type
    Transition       +0x04 m_ecriterialist  +0x08 m_etostate  +0x0c m_tfallback
                     +0x10 m_toverrideeasein  +0x14 m_neaseinduration
                     +0x18 m_toverrideplaypos +0x1c m_nplaypos  +0x20 m_tsupersyncpos
                     +0x24.. 8 x (local, remote) markers, default -1.0
                     +0x64 / +0x68 sorted local / remote lists (built at init)
                     +0x6c / +0x70 m_nsupersyncmin / max   +0x74 m_eeventlist
    Event            +0x00 m_ieventtype  +0x04 m_nplaypos  +0x08 m_ianimationevent
                     +0x0c m_tforceupdateblends  +0x24 m_nvalue
    Criterion        +0x08 m_ttestonentryonly  +0x14 m_ianimationvalue
                     +0x28 m_ianimationenum  +0x2c m_ianimationenumvalue
                     [crit+0x10]+0x18 testtype, +0x1c min, +0x20 max (strings in the fragment)
    Page             +0x08 blend (linear)  +0x0c ease  +0x10 playpos
                     +0x14 rate (playpos / s)  +0x18 sync  +0x1c state
                     +0x30 looping  +0x34 time played  +0x38 playpos at last event check
    Page list        +0x14 force-stay timer  +0x18 end-of-animation flag
    Controller       +0x2c m_tforceupdate  +0x60 _eslaveof  +0x74 dt  +0x10c speed slider
                     +0xf8 / +0x158 / +0x15c overlay gate flags

State +0x9c and +0x15c are inferred by counting properties in registration order; the rest are
read against their uses.

**Forcing a state** [code]: `command_force_anim_always(integer, blend, startPlayPos)` (0x1fb9a3bd, 0x5b31ef) looks the id
up with `AnimationClass.command_get_state_entity(integer)` and calls `ForceToState`, so it can only reach the one state
an id resolves to (most shipped states have id 0). `command_force_animstate_always(entity, blend, startPlayPos)`
(0x64c3f1c7, 0x5b3259) calls `ForceToState` with the state entity itself; both need `m_eanimationclass` set. A state
entity is found by name (Entity +0x20) in the controller's animation class tree.

**From the controller to the playing clip's name** [code: `command_get_main_state_main_blendsource` 0x5b0bc8,
`AnimBlendSource::GetAnimSlot` 0x514e59, `AnimSlot::GetTargetAnimName` 0x4b5585]: AnimationCtrlWM members +0x0c bank
list → element 0 → its data +0 = page list → last page (element n−1, n = count / slots of `list(pagestruct)`) → page data
+0 = layer list → element 0 → layer data +4 = blend-source list → element 0 = the main `AnimBlendSource`; +0x68 =
its `AnimSlot`; slot +0x58 = the `Animation` asset; asset +0x40 = the clip name (char*). Each "element" is list
object → +0 storage → +4 data → slot; struct elements are instance pointers whose +4 is the field block.

**The animation type (+0x15c) is recomputed at load** [code + data]: `AnimationStateWM.initialize_external`
0x5f0e63 writes it (with +0x144 / +0x148) from the state's criteria, and every shipped state receives
`initialize_external`: `SceneScope.StateActivate` 0x813bf5 calls `ProjectLib.InitializeHierarchy(self)`, whose
`RecursiveInitializeExternal` 0x7fe85c sends it to the node and every descendant (Node +0x4c / +0x50, no
condition). The enemy classes sit under their level's `SceneScope(LoadBlock)` (9 of 9 level-placed
AnimationClass fragments, measured on the level files); the player classes are in
`GameEssentials/CharacterAnimation.fragment` under `GameEssentials`, the root `SceneScope(FragmentNode)` of
`WatchMenPart2.scene`, which `SceneScope.start` 0x813b0b sends to `StateActivate` (`docs/re/wp5_runtime.md` §5.3).
The stored file values are stale editor output; the toolkit's recomputation is what the game uses. Group record: +0x0c "Choose Random State", +0x14 transitions, +0x18
default state. 0x761caa4e is m_estoredtransitstate (+0x78); "Fallback state" prop 0x377d69a
(UI). The +0x54 / +0x40-bit0 tests in TransitionMet and command_get_valid_state are entity
fields (enabled), not record offsets.

**Two upper-damage-pose tests** [code, compare constants read from the exe bytes]: `initialize_external` 0x5f0e63
sets the state's `m_tupperattack` for damage poses {1, 2, 3, 7, 8, 9, 13, 14, 15, 19, 21, 23, 25, 27};
`ProjectAnimationLib.IsUpperDamagePose` 0x7f077c (called by `CharacterEffectDef.command_play_damage_effect`) returns
true for the same set plus pose 20. Both are right for their own use: `anim_state_machine.UPPER_DAMAGE_POSES` follows
0x5f0e63, `combat_meta.POSE_UPPER` and `fx_meta.UPPER_POSES` follow 0x7f077c.

The transition's hidden props 0x381c10c0 / 0x1d3171a6 / 0x52340773 / 0x5234171b are
m_nsupersynclocal / m_nsupersyncremote (the sorted marker lists) and m_nsupersyncmin /
m_nsupersyncmax, rebuilt at init by UpdateSuperSync 0x5fa582 and therefore never stored;
0xdfc5d866 is m_eeventlist. Across all 2459 shipped {trans to *} nodes none of the five is
present (all default).

### Owners and criteria [impl]

Owner searches walk up the logical parents and look only at nodes that have
m_iAnimationSystemType; folders and plain nodes have none.

    state      -> first STATE_GROUP (m_eanimstategroup) and the CLASS   AddToClass 0x5ed37a
    group      -> first typed ancestor if it is a group                 AddToParentGroup
    transition -> first typed ancestor if it is a state or group        AddToClosestState
    criterion  -> the first typed ancestor; an owner transition (+0x34) or state
                  (+0x38) ends the walk, state groups are collected in +0x3c
                                                    FindClosestRelevantParent 0x5aaf49

Class command_add_state 0x5a03a8: override states (or their outermost group) form the overlay
candidate list; states with m_istateid form the slave-state table. The class root owns no
transitions.

StateGroupCriteriaMet 0x5c6002 = owner chain AND own list; StateCriteriaMet 0x5c647c = own
list only; command_Group_criteria_met 0x5f781a = owner chain. Each criterion is evaluated by
its class method [criteria class rec + 0xc]+0x24 through the thunk 0x479874.

### AnimationCriteriaMet (0x5c5781) [code]

- Numeric compare via MathLib.InsideInterval 0x77aa25 (x, min, max, type): 0 = min <= x <
  max (INTERVAL), 1 = x < max (LESS_THAN; min is not read), 2 = x >= min
  (GREATER_THAN_OR_EQUAL). min / max are strings in the fragment (they may be ANIMATION_VALUE
  refs, not just literals).
- Entry-only (criterion +0x08, m_ttestonentryonly): met without testing (the early-return
  path @0x5c58a3) when the top page's state is the owner state or inside the owner group,
  unless the state's +0x68 is set (set only around the normal-pass get_valid_transition in
  EvaluateTransitions).
- PLAY_TIME (4): value = current slot record +0x34 (seconds played).
- PLAY_POS (5) / OVERLAY_PLAY_POS (7): value = slot record +0x10 (normalized 0..1);
  REVERSE_* (6/8): 1.0 − playpos. Overlay variants read the overlay slot (record picked via
  [state+0x10]+0xc chain with slot index from the 0xe16fd8 global). Criteria 7 / 8 occur
  nowhere in the shipped fragments (all-data scan).
- EVENT (3): resolves the event id, checks the fired-event list (>= 0 index -> met).
- ENUM (2): reads only m_ianimationenum (rec+0x28) and m_ianimationenumvalue (rec+0x2c);
  m_ianimationvalue (rec+0x14) is read only by a VALUE criterion.
- ANY_OF (11) / ALL_OF (12): recurse over child criteria (OR / AND).
- The NOT property inverts the result.

### State selection and transitions [code]

- **command_get_valid_state 0x5f076f**: a cyclic scan over the group's children that starts
  at index 0 (0x5f0792), or at a uniformly random index (`rand_integer` 0x47b025) when the
  group has "Choose Random State" (group +0x0c; 0x5f07bb-0x5f07d7); nothing is remembered
  between calls. Members already in the tested list of the running transition evaluation
  (`_etestedstates`, state +0x8c) are skipped, and each member examined is appended to it.
  Child count = (hdr & 0xffffff) / stride. Per child: classid via 0x4f99c3(node, 0, &out); 7 =
  state group, else state. A state child must be enabled (entity fields) and pass
  StateGroupCriteriaMet 0x5c6002; a group child passes StateGroupCriteriaMet and then recurses
  through its own command #6. Returns 0 if a full cycle finds nothing. A self-pick is rejected
  in EvaluateTransitions (0x5cbbc2).
- **GetValidStateGroupTransition 0x5c6140** (method-table entry): transitions list: state
  IsKindOf([0xe16844] = AnimationState) -> [rec+0x6c]; group IsKindOf([0xe16f28] =
  AnimationStateGroup) -> [rec+0x14] (typed index checks vtbl+0x60 types 7/9). For each T:
  (1) T rec+0xc (m_tfallback) is compared with the pass flag: the normal pass takes only
  non-fallback transitions, the fallback pass (0x5f7873) only fallback ones; each target is
  tried once per evaluation. (2) TransitionMet (method idx 8 = 0x5c5ea4) with (args+8,
  args+0xc, T). (3) target = [T rec+8]; a group target needs StateGroupCriteriaMet +
  command_get_valid_state on it to yield a state; a state target is gated by the transition's
  criteria, the target state's own criteria (appended to the transition's list by
  AnimationTransition.initialize_external 0x5f9b13) and StateGroupCriteriaMet of its owner
  chain. The winner is stored in m_estoredtransitstate (hash 0x761caa4e, via prop-set
  0x5107b2) and T is returned. The fallback pass runs when the state's or its owners' criteria
  fail; then m_efallbackstate (+0x4c), the class's m_edefaultanimstate, the class's
  m_esafetyfallbackanimstate.
- **TransitionMet FUN_005c5ea4**: gates on the target state being enabled (entity fields),
  then, with "Sync PlayPos?" set, the transition is met only while m_nsupersyncmin <= top
  page playpos <= m_nsupersyncmax ([edi+0x6c] / [edi+0x70] against [state+0x10]), then
  evaluates the criteria list; returns 1 only if all pass.
- **Sync markers** (`re/sync.md`): UpdateSuperSync 0x5fa582: with "Sync PlayPos?" set,
  markers are taken in order until the first local < 0 (remote is not tested), bubble-sorted
  by local (0x5ed5a2); m_nsupersyncmin / max = first / last local. Start position,
  TransitionPlayPos 0x5ac1aa: override -> m_nplaypos; no sync -> -1 (no opinion); else i =
  first index with local >= p: i == 0 -> remote 0; i == n -> remote n-1; else
  MapIntervalToInterval 0x77a579 (p, local i-1, local i, remote i-1, remote i). No implicit
  (0,0) / (1,1). It is a one-shot start position, not a time warp; the curve belongs to the
  target state; a transition can only override the duration. Transition editor props:
  to-state (entityref), fallback, Override Ease In? + Ease In Duration (0..2s, default 0),
  Override Start PlayPos? + Start PlayPos, Sync PlayPos?, 8 marker pairs (default -1).
- **Priority of the start position**: transition override > sync markers > walk-cycle
  carry-over > the state's m_nstartplaypos; then, if the target is already on the stack and
  is a walk cycle, that page's position.
- **TransitToState 0x5b4a31** (FUN_005b4a31) args = {state, ease, playpos}: ease < 0 = the
  state's own m_neaseinduration (+0x3c), playpos < 0 = the state's m_nstartplaypos (+0x38). If the
  outgoing and the target state are both walk cycles and no position was passed, the
  outgoing play position is kept and the page is flagged sync. It passes {state, playpos,
  sync, ease, pagelist} to SetupNewPage (via the class method [class rec+0xfc]+0x24).

### Pages (`re/pages.md`) [code]

SetupNewPage 0x5b7788 args = {state, playpos, sync, ease, pagelist}:

- nothing happens if the top page already plays the state and "Allow more than once" is off
  (0x5b780a);
- an override state goes on the overlay list, and is not created if the body top state
  disallows override layers;
- page list +0x14 = the state's m_nforcestaytime (0x5b7d49);
- re-entry (0x5b7da0-0x5b82dd): a page lower in the stack that plays the same state is
  removed, the pages above are renormalised, the new page starts at the old page's share
  and, for a walk cycle, at its play position;
- ease rule (0x5b83f8-0x5b8593): instant if the state's own ease-in <= 0 (a transition's
  override is then ignored), if it is the first page of the body list, or if the passed ease
  is exactly 0; else the passed value if > 0, else the state's;
- one blend node per inner list of m_elayerlistlist, picked with a Mersenne-Twister rand % n
  (FUN_0047aa2e); command_add_layer 0x5f773f files each blend node under its m_ilayerindex
  (impl);
- allocates and zeroes the page struct (rep stosd), pushes it (0x50030f); ENTER_STATE /
  LEAVE_STATE events are sent here;
- a new state with a non-zero `Master of` and a partner triggers the dual-animation handshake
  (§6);
- no page-count cap (no count test in `DeleteOldPages` 0x5b9e4c or `DeleteOneOldPage`
  0x5ac8a6). `DeleteOldPages` always deletes index 0: once per page below the highest page
  with blend ≥ 1; and a page with blend < 0 at index k removes pages 0..k−1 and then itself.

StateMain 0x5b417b calls Update(0, pagelist[0]) then Update(1, pagelist[ovidx]) — body pass
and overlay pass run the same code. Update 0x5b4613 order, per stack: speed ->
EvaluateTransitions (on the last frame's playpos) -> force-stay timer -> UpdatePageBlendsFaster
per page (FUN_0059397a(slot, w); slots > #9 maskable by the [rec+0x18] bitmask when
[rec+0x14] is set) ->
DeleteOldPages -> SynchronizePages -> ClearAnimationPosEvents -> UpdatePagePlayPos per page ->
CalculateVelocity.

Advance (UpdatePagePlayPos 0x5b56a9): page +0x14 is a rate, rebuilt every frame from the
first layer's slots (§4 "Playback rate"); playpos += min(rate, 6.6) x dt (double at
0xa45e90); when playpos > 1.0 (strict) a non-looping page clamps to 1.0, a looping one
subtracts 1.0 until <= 1.0. blend += dt / ease AFTER the frame's weights were applied, so a
new page has weight b(0) in its first frame. Overlay pages fade out by dt / ease when finished
or disallowed and are removed below 0 (floor -0.01). SynchronizePages 0x5ac387: a run of pages
with the sync flag shares one rate, 1 / sum(w / rate). UpdatePagePlayPos also stores
GamePivot-local velocity and minus the twist rate, and implements the slave lock (§6).

Blend curve (UpdatePageBlendsFaster 0x5b4bd6; `MathLib.PowerSmooth` FUN_0077ab7b + powf
0x423c2b), applied only if the state has m_tusesoftblend and AnimationData "Force Linear
Transitions" is off; otherwise linear:

    t = clamp(t, 0, 1)
    v = powf(t, curve_offset)            # m_ncurveoffset (default 1.0)
    if v <= 0.5:  b = powf(2*v,   hardness) * 0.5
    else:         b = 1 - powf(2 - 2*v, hardness) * 0.5
    # hardness = m_ncurvehardness (default 1.0); defaults => identity (linear)

powf = CRT pow with float32 truncation (fstp dword). Normalized page time via FUN_0077a4d8 =
clamped inverse-lerp (x-a)/(b-a). Checks: identity at defaults; hardness=2, t=.25 -> .125.

"No Transition Tests" (0x5cbbc2): evaluated only when play position >= 1 or
ctrl.m_tforceupdate (+0x2c) is set; the engine sets that flag when a page is added or
blending, and it can be set from outside (impl); `FireAnimationAction` 0x5aa83f sets it, so a
silent face gets it every frame.

Force-stay (0x5cbbc2, Update): a wanted transition is deferred while page list +0x14 > 0; the
timer is loaded by SetupNewPage from the entered state's m_nforcestaytime and counted down
only on ticks where a transition is wanted. m_nforcestaytime is 0.0 in every shipped state,
so the engine never defers.

A class starts in its `m_edefaultanimstate`; when that is a group the controller asks the
group for a valid state (`AnimationCtrlWM` start -> `command_get_valid_state` 0x5f076f, a
random member).

### EvaluateTransitions 0x5cbbc2 and overlay pages [code]

Signature (ctx, args{out, flag, pagelist}); called from Update 0x5b4613 (table offset 0xac).

- pagelist EMPTY + flag=1: overlay entry. Gate AllowOverlayTransitions (0x5aa33d: !ctrl[0xf8]
  && ctrl[0x158] && (ctrl[0x15c] || classrec[0x70])), then scan the class's override list
  (command_add_state 0x5a03a8: each override state, or the outermost state group that owns
  it; the folder name plays no part): classid 7 (group) -> StateGroupCriteriaMet +
  command_get_valid_state -> SetupNewPage (scan continues); state -> StateCriteriaMet
  0x5c647c -> SetupNewPage (scan breaks).
- pagelist non-empty: top-page transition evaluation. Wait-for-anim-end gate ([top rec+0x58]
  && playpos < 1 -> out = 0), get_valid_transition; defer (out = 1) while the force-stay
  timer [listrec+0x14] > 0; execute = TransitionPlayPos [0xa8] + TransitToState [0xb0] +
  per-slot SendAnimationEvent [0xe0]; no-T path: Group_criteria_met / StateCriteriaMet ->
  stay, else retry with arg 1 (the fallback pass), else command_get_fallback_state.

Overlay data: only EN1 / EN4 ship an override state (HeadTurn: additive look-at,
MOTION_LAYER_1 3-slot vertical blend on value 18 over [-0.785, 0.785]; ACTION_LAYER_1/2
left / right on value 17 over 0..±1.575 via m_ilayerweightctrlparam). Ctrl-param 0 = NONE (UI
'blend on NONE'). Override states are additive overlays carried by the AnimLayer machinery.

### Blend nodes [code + data]

Blend-tree props (0x5a6f00s / 0x5a7900s registrations): Force Playpos=1.0, Parent blend pos,
Child value (ANIMATION_VALUE), Polar compensation?, mode MANUAL:0 / VELOCITY:1 / DIRECTION:2,
Blend interval start / end (strings), Weight (m_nweight hash 0xc058b077, default 1.0),
m_npriority (0x0b3a7ea0), m_tlayeradditive.

- Controlled blend: blend-position split (m_iblendctrlparam over the blend interval, slots at
  m_nparentblendposition, linear between neighbours); layer weight drive
  (m_ilayerweightctrlparam -> inv_lerp_clamped 0..intervalend).
- **Uncontrolled blend = first child only.** `command_evaluate_blends` 0x59e905 with
  `m_iblendctrlparam == 0` writes the blend properties on `m_echildlist[0]` only; the list is
  in sibling order (`Init` 0x59f8b0, insert 0x48f556); `SetAllSlotBlends` 0x5b4ef7 sets other
  slots to 0; a new source starts at 0 (0x594b36); the mixer 0x596532 skips a source below
  1e-5 (0xa40400). `m_nweight` (0xc058b077) and `m_npriority` (0x0b3a7ea0) have no reader.
  Data: 1,660 blends and 1,899 slots, every `m_nweight` 1.0. The Attack state of a face
  class plays its first slot alone.

### Events (`re/events.md`) [code]

- Sender CheckPlayPosEvents 0x5b51f3. PLAY_POS: fires once per pass when m_nplaypos <= play
  position and not yet fired (0x5b55c4, `test ah,0x41 / jp`) — a latch; an event skipped by
  a wrap is marked pending and fires on the next check. The (previous, current] window is
  used only under the AnimationData debug play-position override (0x5b5399).
  TOTAL_PLAY_TIME: m_nplaypos is SECONDS, fires once when <= time played on the page
  (0x5b52c1). ENTER_STATE is sent by SetupNewPage, LEAVE_STATE by SetupNewPage /
  UpdatePagePlayPos.
- A PLAY_POS event with m_nplaypos <= the page's start position is created already fired
  (0x5b8f16).
- Delivery SendAnimationEvent 0x5ac4ef -> hash 0xf7c3b75f command_animation_event_received.
  Receivers: CharacterRootLogic 0x6a525e (37,665 bytes, four compare chains),
  CharacterCameraStateManager 0x64b304 (id 18 only), TriggerCharacter 0x87d421 / 0x87e574
  (ids 78, 79, 8).
- Ids with no receiver in the exe: 0, 1, 2, 3, 14, 43, 44, 50, 51, 90. Case map for every
  id: `re/events.md`, `re/events_table.json`, `wlib/engine_enums.json` (event_semantics).
  The character-side cases (19, 20, 23, 28, 38, 45, 70, footsteps, IMPACT, DIE, CHARGE ...)
  are listed with their topics in §6, §7 and §11.

### Toolkit: `wlib/anim_state_machine.py`

Engine-faithful interpreter over extractor fragment JSONs. `load_tree()` rebuilds the node
tree from `nodes_full` (logicalParent / siblingOrder; class from the preamble instance
strings — `j['nodes']` type list is misaligned, use `instances[0] str_<id>`), splices nested
StateGroup fragments via assetName. `get_valid_state` (0x5f076f: from index 0, or a random
index), `get_valid_transition` (0x5c6140 order incl. group-target recursion + fallback),
`transit` (0x5b4a31 ease-in / playpos overrides + supersync marker remap), `tick` (two stacks
`pages` / `opages`, body pass then overlay pass, evaluate before playpos advance,
advance / loop, ancestor-chain transition tests, one-frame event clear, overlay entry per
0x5cbbc2, DeleteOldPages occlusion), `slot_weights` (page cross-fade stack, engine-exact
blend curve, blend-position split and layer-weight drive), `overlay_weights()`. CLI: `--list`,
simulation trace, `--value idx=float`. Validated on Enemy01 + Rorschach classes end to end;
HeadTurn deadzone gating, look up / down interpolation and left / right additive weights
(|v| / 1.575) verified. Transitions belong to their owning state (that is the "from"). No
page cap, no from-filter, sync-marker gate implemented.

Caveats: `anim_meta._main_clip` names the LAST non-arm-layer slot of a multi-slot blend as a
state's main clip, while the engine plays the first child of an uncontrolled blend (EnemyBig
`HeavyMiddleBack`, the two `AnimsToAdd` states); a state's `clips[].weight` is the stored
`m_nweight`. `clips[].loop` is set by any looping state that plays the clip on a non-arm
layer (`EN4_COM_MOV_run_cycle` and `EN2_COM_MOV_strafe_left` are blend members of looping
states: Enemy04 `Run`; EnemyBig `StrafeLeft` / `StrafeRight`).

Capture validation (bounded): nightclub dancers are CharacterSimple entities with raw
AnimSlots — they do not run the state machine; the player (rsh) capture is the vehicle. rsh
clip identification (parent-relative rotation NN against all 293 baked clips, bind-bone order
offset 0): blended frames dominate (median d~2: multi-page + layers without the input
stream); clean single-clip windows lock in tight (special_stomp d=0.05, kick 0.16, walk 0.26).
A full environment-driven replay needs the input stream, which is not derivable from a
capture; graph consistency of observed clip sequences is the remaining cheap check.

### Ruled out

- There is no transition from-filter: transition record +0x0c is m_tfallback, and the five
  hidden props are the run-time marker cache / event list.
- command_get_valid_state is not a round robin that remembers an index between calls.
- State record +0x38 is m_nstartplaypos, not the ease-in; the ease-in is +0x3c; +0x4c is the
  fallback state, +0x78 the stored transit state.
- Slot weight is not m_nweight × page blend: m_nweight has no reader.
- The page-list timer +0x14 is a force-stay timer, not a top-page ease window; the engine
  never defers a transition in shipped data.
- Not every state entry pushes a page (same-state and re-entry rules above); the page stack
  has no cap of 8.
- "member2" of a state group record (+0x08) is the owning group, not a single criterion.
- Playpos advance is not `m_nspeed × dt + offset` per slot; the page rate is rebuilt every
  frame from the first layer.
