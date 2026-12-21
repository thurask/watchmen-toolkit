# Finisher opportunity: where an add-on can change when finishers happen

The prompt itself (trigger, icon, button roll, completion, kill) is described in
[wp3_combat.md §3.2](wp3_combat.md); which move plays is in
[finisher_selection.md](finisher_selection.md). This note lists the engine points an add-on (or a
data build) can use to change how often a finisher happens, with what each one touches. Addresses
are `KapowMultiDEDRM.exe`. Tags: **[code]** read from the decompilation, **[data]** measured on
the Part 2 PC files, **[inferred]** with the reason, **not established**.

## 1. Two paths into a finisher

Both paths end in `CharacterRootLogic.command_force_finishing_move` 0x6866f9 (command #8, hash
0xaecd2f13, no arguments) on the hero's logic entity (CharacterRoot members +0x144 `m_elogic`)
[code]:

- If the logic's `_tstatedisallowattack` (+0x60) is 0: `m_eattacktarget` (root +0x70) =
  `m_enextattacktarget` (+0x74). The animation controller's partner (ctrl members +0x04) becomes that
  target, `command_update_animdata_partner_model` (0xb9da89df) goes to the root, animation action
  14 is fired on the hero's controller, and the logic method at commands +0x108 runs with the target.
  The finisher state machine then picks the move (finisher_selection.md §1).
- **Prompt path**, from `PlayerCtrl.CheckFinishMove` 0x7eff13 [code]: the target is alive, has no
  property 0xa7bea2cd (slave mode) set, and `target.m_ifinishoffbutton` (+0x14c) == the pressed
  button. Then the root's +0x74 = target, 0xaecd2f13 is sent to the root's +0x144, and
  `m_ilastbuttonpressed` (PlayerCtrl +0x2c) is set to -1. Nothing else happens first: no forced
  idle, no health change.
- **Versus path**, from `CharacterRoot.DecreaseHealth` 0x695632 (scene 40 only, a playable victim
  with more than 0.5 health, the hit from an attack state) [code]:
  1. The victim's health is set to 0.5.
  2. `command_force_anim_always` (0x1fb9a3bd; args int 9 COMBAT_IDLE, 0.0, -1.0) goes to the attacker's
     property slot 1 (CharacterRoot members +0x04, the animation controller) and to the victim's controller.
  3. `AnimationLib.UnfireAnimationAction(victim ctrl, 2 HITTAKEN)` runs. That is command 0xd, hash 0x6f3b12ae,
     arg = the action, on the controller (0x5aa86b).
  4. The attacker's +0x74 = victim, and 0xaecd2f13 goes to the attacker's +0x144.

  It runs only when the attacker's current anim state (logic +0x1c `m_ecuranimstate`) has a non-zero
  members +0xa0, `AnimationStateWM.m_tisattackstate` [code: member layout].

The Watchmen Menu's "Killing blows become finishers" option replays the versus sequence for a hero's
lethal hit on an ordinary enemy (mod_repo `src/hooks_enemy.cpp`, `kf_*`).

## 2. Opportunity controls

### 2.1 Critical health and prompt time (more or longer prompts)

`DecreaseHealth` reads the victim's definition (CharacterRoot +0x14 `m_echaracterdef`) members
**+0x44** (critical health) and **+0x48** (prompt time, seconds) [code]:

- **Class check**: none. The same offsets are used for `AiDef` and `CharacterDef` definitions, unlike
  max health, which is +0x2c on an AiDef and +0x30 on a CharacterDef (`UpdateAnimationValues`
  0x69620b).
- **"Already critical"**: the victim counts as already critical when `health < def+0x44` or
  `now < def+0x48 + m_nstartcriticaltime` (root +0x1c0).
- **Arming**: after the subtraction, a prompt is armed when all of these hold:
  - `health < def+0x44` and health > 0;
  - `m_nstartcriticaltime < 0`;
  - the victim was not already critical;
  - the inflictor has a PlayerCtrl (+0x88).

  The button roll is the one in wp3 §3.2.
- **Shared values**: the definition entities are shared by every character of that type in the level
  [inferred: one definition per CharacterDef entity in the level data, referenced from each root]. So
  writing +0x44 on one enemy's definition changes the threshold for all enemies of that type.
- **Writes and undo**: the values are plain floats, written once and put back on untick or unload.
  Nothing else caches them [code: the only reads are in `DecreaseHealth` and `UpdateHealth`; that
  list was not searched exhaustively, so: not established].
- **Prompt length**: the prompt is shown while `health < critical && now < start + def+0x48`
  (wp3 §3.2). A longer prompt time lengthens the window. A higher critical health opens it earlier.
  A critical health of 0 (Thug Fast, Twilight Lady, heroes) means never.

### 2.2 Any attack button completes the prompt

`CheckFinishMove` is reached from `PlayerCtrl.StateActiveDefault` through the method table (method
#56, commands +0xe0). It is called before the button's own action for buttons 0x15, 0x16, 0x17,
0x19, 0x1b and 0x1c [code]. The button compare is [code]:

```
007eff67  8B 91 4C 01 00 00   mov edx,[ecx+0x14c]     ; target.m_ifinishoffbutton
007eff6d  3B 57 04            cmp edx,[edi+4]         ; == iButton ?
007eff70  75 39               jnz 0x7effab            ; no: the wrong-button path
```

Replacing the 5 bytes at 0x7eff6d with `85 D2 78 3A 90` (`test edx,edx; js 0x7effab; nop`) makes
any of those buttons complete a live prompt (button >= 0). With no prompt (-1) the jump goes to the
wrong-button path, which returns 0 at once because button <= -1 [code: 0x7effab–0x7effae].

- **Wrong-button cancel**: the cancel (0.7 s after the start, wrong button → prompt reset) can then
  no longer happen while a prompt is live.
- **Dodge or block on a prompt**: a press that would have been a dodge or block on a prompted enemy
  becomes a finisher [inferred from the call order: CheckFinishMove consumes the press first].
- **Byte status**: `3B 57 04 75 39` in the dedrm file. Retail's `.text` is encrypted on disk by the
  SteamStub wrapper, so its file bytes at this address are not code. The dedrm `.text` CRC32
  (0x401000, 0x5e340b bytes) computed from the file is 0xdc316ec5, the value the add-on's exe probe
  measured on retail after the wrapper: retail runs the same 5 bytes [measured through the CRC].

### 2.3 A "finish the nearest enemy" command

Use the prompt path's two steps from the add-on's post-update phase: write the hero root's +0x74,
then send 0xaecd2f13 to the root's +0x144. Prepare it the way the versus path does: health 0.5 on the
victim, COMBAT_IDLE on both characters, HITTAKEN unfired.

- **Victim requirements**:
  - the victim must be within the finisher states' reach, ATTACK_MOVE_DIST 0.1–1.6 m (2.0 m for big
    enemies) [data: wp3 FINISH row];
  - it must not be ragdolled or have its head below -0.18 m, otherwise `FinishOrStompEnemy` 0x677c93
    plays a stomp [code];
  - its animation class must file victim groups for the hero's finisher ids (finisher_selection.md §2).
- **Without the 0.5 health**: the finisher state criteria do not test health (§3), so the victim
  need not be critical; 0.5 only decides the kill at the end of the move.
- **Range check**: the distance check in ATTACK_MOVE_DIST comes from the value the root sends to its
  controller (`command_send_attack_dist_to_animation_ctrl` 0x6939a9 → method commands +0x274, not
  decompiled). The add-on measures the horizontal pivot distance (entity +0x88) instead [inferred
  equivalent].

### 2.4 Odds among a group's finishers (data side)

`get_valid_state` on a group with "Choose Random State" on starts the cyclic scan at
`rand_integer(count)` and returns the first passing child (finisher_selection.md §1) [code]:

- **Odds of a passing child**: (1 + the number of failing children right before it in cyclic
  order) / count.
- **Raising one move's odds**: add copies of that state (same clip, new ids, consecutive sibling
  orders) to the sub-group. Each copy is another start position that lands on it. For example,
  `FinishingMovesEnemy04` with 12 passing states and three extra copies of A gives A 4/15 instead
  of 1/12 [inferred from the scan rule].
- **Placing a move after failing children**: placing a move right after children that fail (for
  example the other hero's states, which fail on `OPPONENT_MODEL_TYPE`) gives it their share too.
- **Builder**: this is a builder change in `mod/finishers_en4/build_fin.py` (more clones,
  `siblingOrder` placement). No engine change is involved.
- **Hero-side random flag**: the hero-side group is loaded once per session from the common block
  (finisher_selection.md §3), so the odds are fixed for the session.

## 3. Not established

- **Fail case**: with no passing finisher state, `command_force_finishing_move` has already set the
  hero's `m_eattacktarget` (+0x70) and the animation ctrl's partner (+0x04) to the victim, sent
  `command_update_animdata_partner_model`, fired ONE_FRAME_ACTION and run the logic method at
  commands +0x108 [code]. What that method leaves behind is not established. The observable result
  is that no pair starts and the hero stays in COMBAT_IDLE [inferred].
- **Range value**: method commands +0x274 behind `command_send_attack_dist_to_animation_ctrl` was not
  decompiled.

Settled: the finisher states do not test the victim's health. No `HEALTH` value criterion
(ANIMATION_VALUE 5) appears in `RorschachFinishingMoves`, `NiteOwlFinishingMoves`,
`AnimationClassEnemy04` or `AnimationClassEnemy01` [data: pc_p2]. A "finish the nearest enemy"
command does not need a critical victim; health 0.5 only decides the kill at the end.
