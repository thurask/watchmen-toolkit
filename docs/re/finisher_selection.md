# Finisher selection: state groups, `master_of` and the victim state

How a hero's finishing move is chosen, how the victim's state follows from the master's
`master_of`, where the criteria that gate it sit in memory, and when they load. Written for the
question whether Enemy04 (Bordello dominatrices) can be given the unarmed Enemy01 finishers.
Addresses are `KapowMultiDEDRM.exe`. Tags: **[code]** read from the decompilation, **[data]**
measured on the Part 2 PC files (`exports_v1.7.0\pc_p2`), **[inferred]** with the reason, **not
established**.

## 1. Choice inside a state group with sub-groups

`AnimationStateGroup.command_get_valid_state` 0x5f076f (command #6, hash 0x499d201a) [code]:

- Child count = (list header & 0xffffff) / stride of the group's member list (members +0x10).
- Start index 0, or `rand_integer(count)` when the group's "Choose Random State" member (+0x0c)
  is non-zero. The scan is cyclic and ends after one full cycle.
- A child already in the ignore list (`eStateIgnoreList`) is skipped; every child examined is
  appended to it. A child must be enabled (entity +0x54 and +0x40 bit 0).
- A child whose class id is 7 (state group) is tested with `StateGroupCriteriaMet` 0x5c6002 and,
  if that passes, asked for its own valid state through the same command. **The first non-null
  answer is returned at once** (0x5f09b7). A state child passes `StateCriteriaMet` and is returned.
- So a group with sub-groups never pools the states of several passing sub-groups: the first
  sub-group in scan order whose criteria pass and which has a passing member decides. The random
  flag of the outer group only changes where the scan starts.

Both heroes enter finishers only through transitions whose target is the group
`OneFrameActionGroup` (Rorschach 98, Nite Owl 97 transitions) or
`OneFrameActionGroup/FinishingMovesGroup` (Rorschach 1, Nite Owl 12); none targets a sub-group or
a finisher state [data]. Either way the choice is `get_valid_state(FinishingMovesGroup)`, reached
directly or as a child of `OneFrameActionGroup`.

`FinishingMovesGroup` (a FragmentNode loading `RorschachFinishingMoves.fragment` /
`NiteOwlFinishingMoves.fragment`) has "Choose Random State" off; its sub-groups
`FinishingMovesEnemy01and03`, `FinishingMovesEnemy02`, `FinishingMovesEnemy04` have sibling orders
3, 4, 5 and each has it on [data]. That the runtime member list follows sibling order is the
toolkit interpreter's rule (`wlib/anim_state_machine.py`), validated end to end on Enemy01 and
Rorschach [inferred from that validation].

Consequence: against an opponent that passes two sub-groups' criteria, only the first one in
order is ever used [code + data].

## 2. From the master's `master_of` to the victim's state

- The master's new state with `Master of` set sends `goto_slave_mode` to the partner
  (`AnimationCtrlWM.SetupNewPage` 0x5b9afb–0x5b9b54; ANIMATION_META.md).
- `CharacterRoot.command_goto_slave_mode` 0x693b2e (hash 0xa3a6f711, arg `iAnimState`) [code]:
  reads the partner animation class's list of lists at class members +0x2c
  (`m_markedstategroups`) at index `iAnimState`. If that list is empty it falls back to the
  controller's own `goto_slave_mode` (`get_state_entity` by id, 0x855582d4). Otherwise it asks
  each entry in turn for `get_valid_state` (with the controller and a fresh ignore list) and sends
  the first non-null state to the controller (command 0x58, hash 0x4b150a3d). No answer: no slave
  state is entered.
- `AnimationClassWM.command_add_Marked_state_group` 0x59fbd5 fills that list: a group is filed
  under its own id (group members +0x1c) [code].
- Enemy04 files `FinishingGroup_Victim_01 .. _12` under the ids the hero finishers use; inside each
  victim group the two states differ only by `OPPONENT_MODEL_TYPE = RORSCHACH / NITE_OWL` [data].
  The id-to-victim map pairs[] uses is the same lookup: 8 → Victim_01 (A), 33 → B, 34 → C,
  35 → D, 36 → E, 37 → F, 38 → G, 56 → H, 79 → I, 80 → J, 82 → 1H, 83 → 2H [data; lookup code].
  Hence an Enemy01 finisher played against Enemy04 lands on the victim state of the same letter for
  A–E, and Rorschach's Enemy01 weapon finishers (37, 56) land on F and H [data].

## 3. Criteria in memory and when they load

- `AnimationLib.AnimationCriteriaMet` 0x5c5781 [code]: a criterion entity's members hold kind
  (+0x10), NOT (+0x0c), interval min / max / type (+0x1c / +0x20 / +0x18). ENUM (kind 2): the
  variable at +0x28, the value compared at **+0x2c** (`get value == [members+0x2c]`). ANY_OF (11) /
  ALL_OF (12): children read from the entity's property slot 1 (a list of criterion entities).
- `OPPONENT_MODEL_TYPE` values: 3 ENEMY_01, 6 ENEMY_03, 7 ENEMY_04 [data: engine_enums]. No Part 2
  animation class has model type ENEMY_03 (classes Enemy01 3, Enemy04 7, EnemyBig 4, NiteOwl 2,
  Rorschach 1) [data]. Whether a level overrides a character's model type: not established.
- So the in-memory value an "ENEMY_03 → ENEMY_04" patch would change is one dword, 6 → 7, at
  members +0x2c of the ENUM child of the ANY_OF criterion owned by each hero's
  `FinishingMovesEnemy01and03` [code + data]. The outer group's random flag is the dword at group
  members +0x0c [code].
- The hero classes are in `GameEssentials/CharacterAnimation.fragment` under the root
  `SceneScope(FragmentNode)` `GameEssentials`, activated once per session at scene start
  (ENGINE_CONSTANTS.md §5, "The animation type (+0x15c) is recomputed at load"); their finisher groups come from
  the nested fragments named above. The Enemy04 class (with its victim states) is level-placed:
  Bordello's `SceneScope(LoadBlock)`, loaded per level (ENGINE_CONSTANTS.md, LEVEL_META.md) [data +
  code as cited there]. A hero-side patch is made once per session and lives until exit
  [inferred: the root scope is not reloaded on level change; not measured].

## 4. Nite Owl's Enemy04 G and J

The slots of `Finish_move_G` and `Finish_move_J` in `NiteOwlFinishingMoves.fragment` are captioned
`{NTO_COM_ATT_finish_EN1_B.animation}` / `{NTO_COM_ATT_finish_EN1_E.animation}`, but their
`targetAnimation` is `/Animation/NTO/COM/ATT/NTO_COM_ATT_finish_EN4_G.animation` /
`..._EN4_J.animation` (slots 217b3448, 217d89f9) [data]. `targetAnimation` is the AnimSlot's
resource property (`AnimSlot__RegisterMembers` 0x595318: get / set `AnimSlot::Get/SetTargetAnimName`,
`control=resource|type=*.animation`); the caption is the node's name [code]. So the game plays
EN4_G (3.97 s) and EN4_J (4.70 s), which match the victims' G and J exactly [data + code]; there is
nothing to fix in the game. The caption names another clip than `targetAnimation` on 40 slots of the
Part 2 fragments and 29 of Part 1, the same on the three platforms [data]; the toolkit takes
`targetAnimation` (`anim_state_machine.slot_clip`; ANIMATION_META.md "The clip of a slot").

## 5. Not established

- The parameters of `rand_integer` beyond "0 .. count-1" (the draw is uniform by the toolkit's
  reading of 0x47b025; not re-read here).
- Whether `GameEssentials` fragments are already resident when the add-on initialises.
