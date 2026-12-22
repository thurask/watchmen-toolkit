# Engine constants, section 2

One of the sixteen sections of [`../ENGINE_CONSTANTS.md`](../ENGINE_CONSTANTS.md), which says which
image an address belongs to and what the evidence tags mean. § numbers are its section numbers;
document names such as `re/placement.md` are relative to `docs/`.

## 2. Name hash, registration and enums

### Name hash (`re/names.md`)

- FUN_00423ce8: bit-CRC32, poly 0x04C11DB7, over every byte `& 0xDF` (`and cl,0xdf`
  @0x423cf7). FUN_00423d30 is the same, stopped at ':'. The fold is not upper(): '0'..'9' ->
  0x10..0x19, '(' -> 0x08, ')' -> 0x09, ',' -> 0x0C, ':' -> 0x1A, space -> 0x00. Letters and
  '_' fold as upper-casing does, so a letters-only name (`m_nbreastspringconstant`,
  `m_neaseinduration` = 0xc457385c, `m_nstartplaypos` = 0x125d3ff7) hashes like
  kapow_hash(UPPER(name)); a name with a digit or punctuation does not.
- FUN_00423d7c / FUN_00423ca1 hash raw bytes with a length and no fold (block-version
  checksum, music cue points, the subtitle key hash), not names.
- `FUN_00423c5b` (X360 `0x82a75de8`) is a different function, a rotate-by-9 XOR hash over
  (buffer, length) with two callers. On the consoles `slw` yields 0 for a shift count of 32 or
  more where x86 masks the count, so its value differs from PC for any string of four or more
  bytes (inferred from the instructions, not run).
- Console twins (X360 Part 2 / PS3 Part 2, read from the images): name hash `0x82a75d08` /
  `0xaaf50`; stopped at `:` `0x82a75c88` / `0xaafc8`; raw buffer `0x82a75d80` / `0xaaec0`;
  stateful update `0x82a75bf0` / `0xab070`; state reset `0x82a75c68` / `0xab048` (PC
  `0x423def`; PC finisher `0x423dd5`).
- Property hashes: every registered hash appears exactly once in the exe, at its registration
  (the `m_nbreast*` hashes among them); run-time reads go by slot, never by hash.
- Asset names use the folding hash too: FUN_005511b8 stores it at asset+0x50, FUN_0054ba59
  looks an asset up by it (impl). Bone names do not: FUN_0042c126 is `h*2+c` over bytes
  (see "Bone name lookup" in §4).
- Property type hashes in headers and the type id of `.kpw` records are the name hash of the
  type name.

### Command and native message signatures

- Command hash = name_hash(cpp name incl. `command_`) for a parameterless command (866
  distinct), else name_hash("name(type,type,...)") — no spaces, no return type (830 distinct).
  0x6eed1060 = command_set_achievement_earned(integer). All 1,696 distinct hashes reproduce.
  Type vocabulary: entity, integer, number, truth, vector, string, quaternion, list(T) and
  struct names; case is not recoverable. Inferred: the offline script compiler used this
  hasher on the signature string (no run-time code builds one).
- A handler takes one 4-byte slot per parameter, except vector = 3 and quaternion = 4.
- Native message hash (registration 0x50ed51, normaliser 0x4f9504, read from code;
  `kapow_props.native_message_signature` / `native_message_hash`). The registration string
  loses its argument names first:
  1. Let `p` be the first `(`. If there is none, the string is unchanged.
  2. Let `end` be the `)` just before the last `:` if that colon directly follows a `)`;
     otherwise the last `)`. If there is none, the string is unchanged.
  3. Let `c` be the first `:` at or after `p`. While `c < end`: erase the characters from
     `p+1` through `c` inclusive; set `p` to the next `,` after `p`, and stop if there is
     none; set `c` to the next `:` at or after `p`.
  4. `end` is not adjusted after an erase.

  Then hash = name hash of the result up to the first `:` (0x423d30). The hash is the message
  id: 0x4ef657 returns it, or −1 when the same hash is already registered with another
  signature, and 0x50ed51 registers it against the handler table 0xc8be20.
  `ApplyForceAtPos(position:vector,radius:number,force:vector)` →
  `ApplyForceAtPos(vector,number,vector)` → 0x400325F2; `IsLowViolence:truth` → 0xC8C0D741.
  In a mixed list an unnamed argument before a named one is erased with it:
  `GetNearbyAIAgents(number,agents:list(AIAgentInfo))` →
  `GetNearbyAIAgents(list(AIAgentInfo))` (the one shipped case). The 589 registration strings
  and their hashes are in `registered_names.json` (`native_messages`); the hash is not
  validated against a sender.

### Registration functions (`re/names.md`; `watchmen gendata regdump`)

    0x47e126 create class      (name, classId, nativeBase, scriptParent|0, flag, flag)
    0x47fde4 register property (hash, defaultVA|0, uiVA, flags, typeIdx)     flags in {0,1,3}
    0x47eccc register command  (name, kind, arg3, hash|-1, cmdHandler, stateHandler,
                                methodHandler, typeIdx)  -> 0x38-byte record, hash at +0x18
    0x47f650 native script function (signature "Name(type,..):ret", handler, doc)

441 classes, 5,090 property registrations (3,695 distinct hashes, all named), 6,630 command
registrations. typeIdx indexes DAT_00c89ebc = the DECLARING CLASS (equal to the class's own
id at 4,262 / 5,090 property sites), not a value type. No property name is pushed at a
registration site; it exists only as the hash. `kind` (+0x10) is 1 or 3 — 3 on commands,
`_root` and library methods, 1 elsewhere; no reader was found; its meaning ("callable from
outside") is inferred. `arg3` is the owning state's command-list index. Record +0x28 is the
declaring class (`DAT_00c89ebc[typeIdx]`, 0x47eccc). A class may be registered twice
(AnimationStateWM at 0x605ce3 and ~0x60b1xx); all four code refs to hash 0xc457385c are
registrations. Run-time reads of a property go through the native record at [node+0x10] at
fixed offsets assigned at registration (4 × registration index), never by hash.

Commands: the handler sits in one of three slots. cmdHandler (3,939, real hash) /
stateHandler (841: _root, StateActive, StateMain ...) / methodHandler (1,850: Init, ...).
State functions and script methods carry hash 0xFFFFFFFF and cannot be sent by hash
(FUN_004f99a4 refuses that value).

Property record (0x47fde4; 0x18 bytes):

| Offset | Content |
|---|---|
| +0x00 | flags |
| +0x04 | declaring class |
| +0x08 | global property descriptor from 0x4ee10d(hash) |
| +0x0c | 0 |
| +0x10 | default string or 0 |
| +0x14 | UI string |

A registered default is parsed into the slot at instance creation; fragments omit
default-valued properties, so `engine_schema.defaults(class)` is needed to read a fragment.

Handlers shared by many registrations (read from code; counted in `wlib/reg_dump.json`):

- 0x87b96e is the handler behind 86 registrations: 35 `*.command_is_behavior_running`, 11
  `command_condition_true`, the other 40 (most of them `is_…` queries) registered three times
  or fewer each. It writes 0 to the result and returns, so the default
  `command_is_behavior_running` answers false.
- 0x69ed29 returns self-data `[+0x10]->[+0x14]` for 5 registrations, among them
  `CharacterVisual.command_is_in_ragdoll_mode` and `Perception.command_get_target`.
- 0x73b97c (`FollowPivotBehavior.command_fill_debug_view`, hash 0xc5b7befb) builds AI debug
  text and writes nothing but a loop counter in its own locals (read from the recovered
  decompilation).
- 0x8127b5 (`SaveFragment.command_save_fragment`) casts self (0x48dc5f, class global
  0xe14674) and calls 0x48d55e, which is a bare `ret 4`: the command does nothing in this
  build.
- 0x770cfc (13 registrations) and 0x6a1b09 enter the class's handler-table entry 2 through
  0x47a533; 0x59d825 and 0x83ffea enter entry 0. 0x75b9a9, 0x84a3b2 and 0x7bfcda invoke
  handler-table entries 4, 3 and 11 through 0x479874. 0x7f0655 (10 registrations) calls
  0x48f65c(self, 0). 0x738a6c stores its argument in a state local and clears the wait
  (+0x2c = -1, bit 0x10000 of +0x30).
- `is_attack_successful` returns 1 through the shared body 0x7f09ac in 33 of its 37
  registrations; `BehaviorHandler` 0x618da2, `Underboss` 0x891084 and `UnderbossCombat`
  0x8832a4 forward it to their current behaviour (1 when none); the only body returning 0 is
  `UnderbossPhase1` in state `StateFleeToJumpPoint` (0x87b96e, Part 1 only).

Built-in node properties go through one typed wrapper per data type: 0x505514 integer,
0x505553 biginteger, 0x505592 number, 0x5055d1 string, 0x505610 truth, 0x50564f vector,
0x50568e quaternion, 0x5056cd netparticipant, entity wrappers via 0xe151a0; type objects are
created in FUN_00501f6a. That is what types a built-in property (impl: 862 names typed this
way); biginteger is 8 bytes in a fragment.

Property names: a native class registers each name with one literal; the capitalised variants
in the executable are editor captions (written to the caption slot +0x2c in
`TriggerActionCharacter__FilterExposedProperties`). 1,371 registrations, 1,224 hashes; the
dictionary had another case on 61 of them. `PLATFORM`, `Scene` and `physicsTimepassed` are
names of their own (BuiltinModule globals). `is3D` (Sprite 0x4c7801) and `is3d` (SoundAsset
0x55284f, MediaStreamAsset 0x554b67) are the one per-class difference.

`Node` property `visible`: getter `0x48e01b`, setter `0x48f69a`, byte at node +0x55. The
getter body is shared with `ToolbarOptions::GetUseSystemColors`, which is the name the dump
shows.

### Enum registration (`re/enums.md`)

FUN_005052c9(family, "PREFIX___NAME", value) is the only writer of the enum table
(0xc8bd78); FUN_0050574a is a thin wrapper. 1,813 registrations in 65 functions, 186
families, 1,801 names. The family is the first argument, not the text before `___`
(CHARACTER_TYPE___X goes into CHARACTER_TYPES). Nothing is loaded from game files. LANGUAGE
names are built at run time (0x47ffdd-0x48017d). The 34 families the toolkit uses are in
`wlib/engine_enums.json`; `re/enums.md` lists the animation ones in full. Animation families
are registered in 0x809e94 and 0x5e50f7; ANIMATION_HEAD_MODEL at 0x80b33e-0x80b4a0
(`part_0029.c` @0x0080b31c).

| Family | Values |
|---|---|
| ANIMATION_CRITERIA | VALUE 0, ACTION 1, ENUM 2, EVENT 3, PLAY_TIME 4, PLAY_POS 5, REVERSE_PLAY_POS 6, OVERLAY_PLAY_POS 7, REVERSE_OVERLAY_PLAY_POS 8, ANIM_PLAY_DONE 9, FORCE_ANIM 10, ANY_OF 11, ALL_OF 12 |
| ANIMATION_ENUM (criteria enum variables) | 0 ATTACK_DIR, 1 CHARACTER_MODE, 2 ATTACK_TYPE, 3 ATTACK_POSE, 4 DAMAGE_POSE, 5 WEAPON_ANIMATION_TYPE, 6 MODEL_ANIMATION_TYPE, 7 TARGET_MODE, 8 OVERRIDE_ATTACK_COMBO, 9 STATE_CHANGE_OVERRIDE, 10 TARGET_LOCK, 11 OPPONENT_MODEL_TYPE, 12 OPPONENT_WEAPON_TYPE, 13 KNEE, 14 SPECIFIC_MODEL, 15 SCENE_ID |
| OPPONENT_MODEL_TYPE | NONE 0, RORSCHACH 1, NITE_OWL 2, ENEMY_01 3, ENEMY_02_BIG_GUY 4, UNDERBOSS 5, ENEMY_03 6, ENEMY_04 7 |
| WEAPON_ANIMATION_TYPE (variable 5) | UNARMED 0, BASH_1H 1, BASH_2H 2 |
| OPPONENT_WEAPON_TYPE (variable 12) | NONE −1, BASH_1H 0, BASH_2H 1 |
| WEAPON_TYPES (registered in 0x6726d6; prefix WEAPON_TYPE___) | NONE −1, BASH_1H 0, BASH_2H 1 |
| WEAPON_TYPE (0x8bb4aa; same prefix) | MELEE_ONE_HAND 0, MELEE_TWO_HAND 1 |
| ANIMATION_EVENT_TYPES | PLAY_POS 0, ENTER_STATE 1, LEAVE_STATE 2, TOTAL_PLAY_TIME 3 |
| ANIMATION_SYSTEM_NODE_TYPE (`m_iAnimationSystemType`) | BLEND 0, CRITERIA 1, SLOT 2, STATE 3, TRANSITION 4, CLASS 5, EVENT 6, STATE_GROUP 7, PLAY_POS 8 |
| ANIMATION_LAYER | the AnimLayer enum (kernel/animation/animlayer.cpp) |
| LANGUAGE (0..5; 0x47ff8c) | English, French, Italian, German, Spanish, Danish; engine codes uk fr it de es dk (0x45fb96; consumers 0x54e890, 0x47b9ec) |
| PLATFORM (0..3) | EDITOR, PC, X360, PS3 |
| VolumeCurve (0x4d9436) | 0 linear, 1 VOLUME_CURVE_LOGARITHMIC, 2 square root, 3 = 1 − f(x·π/2) |
| frameRateScale (editor dropdown) | FULL 1, HALF 2, THIRD 3 |
| blendType (editor string) | standard 0, add 1, subtract 2, manual 3 |
| renderType (editor string) | Standard 0, Standard with blending 1, Glass 2, Water 3, Hair 6, SkyBox 7, Sprite 9, Falloff 10, Wet surface 11 |
| multiListenerDistanceAttenuationType | ADDITIVE 0, SATURATE 1, CLOSEST 2 |

ANIMATION_HEAD_MODEL (`m_iHeadModelType`; PUSH pairs): LARGE_HEAD_1=0 _2=1 _3=2
MEDIUM_HEAD_1=3 _2=4 _3=5 LARGE_3KT=6 SMALL_HEAD_1=7 SMALL_1KT=8 MEDIUM_HEAD_MERC_1=9 _2=10
SMALL_HEAD_MERC_1=11 _2=12 LARGE_GOATEE=13 MED_GOATEE=14 UNDERBOSS=15 NITE_OWL=16
TWILIGHT_LADY=17 DOMINATRIX_1=18 GIMP_1=19 GIMP_2=20 DOMINATRIX_2=21 HEAVY_1=22
DOMINATRIX_3=23 DOMINATRIX_4=24 DOMINATRIX_5=25 GIMP_3=26.

CHARACTER_TYPES (prefix CHARACTER_TYPE___; 32 names): INVALID=-1 RORSCHACH=0 NITE_OWL=1
BIKER=2 BIKER_BIG=3 PRISONER=4 PRISONER_FAST=6 THUG=8 THUG_BIG=9 THUG_FAST=10 THUG_LEADER=11
MERCENARY=12 MERCENARY_FAST=14 MERCENARY_LEADER=15 MINION=16 MINION_FAST=18 MINION_LEADER=19
COP=22 COP_LEADER=23 COP_FAST=24 UNDERBOSS=25 BIKER_HEAD=26 PRISONER_ELITE=27 GO_GO_DANCER=28
HEAVIES=29 KNOT_TOP_NORMAL=30 _FAST=31 _BIG=32 DOMINATRICE=33 GIMP=34 TWILIGHT_LADY=35
GIMP_WITH_GAGBALL=36. It is not what the animation criteria test as the opponent's model
type; that is OPPONENT_MODEL_TYPE.

CHARACTER_BONE_TYPES (`CharacterVisual.SetupBoneMap` 0x67a31e, 23 `FindBoneIndex` calls): 0
Head, 1 Neck, 2 Spine2, 3 Spine1, 4 Spine, 5 Pelvis, 6 L UpperArm, 7 L Forearm, 8 L Hand, 9
L Thigh, 10 L Calf, 11 L Foot, 12 R UpperArm, 13 R Forearm, 14 R Hand, 15 R Thigh, 16 R
Calf, 17 R Foot, 18 GamePivot, 19 L Clavicle, 20 LUpArmTwist, 21 R Clavicle, 22 RUpArmTwist
(same 23 strings in the same order on X360 Part 2, `0x82e21590`, and PS3 Part 2
`CharacterVisual.SetupBoneMap` 0x76ae68); command_get_boneID 0x69b54a returns entry 18 for a
type out of range.

TARGET_MODE is not an exe enum; its values are written by script code
(`CharacterVisual.command_update_animation` 0x69b988), table in `combat_meta.TARGET_MODE`;
the editor lists the CHARACTER_MODE names for it (`AnimationEnumEnumName` 0x7f0934).

Ruled out: a merged "WEAPON_TYPE enum BASH_1H/MELEE_ONE_HAND=0, BASH_2H/MELEE_TWO_HAND=1" —
those are two families sharing a prefix, and the animation criteria test neither.

### Fragment property keys

- `kapow_fragment_keys.pkl` (4564 keytable entries) is the crack result: names plus inferred
  value types (types drive parsing: `NAMES[hash]` selects the decode path). It is not
  regenerable; `gendata keys-export` / `-import` round-trips it to readable JSON. 480 keytable
  entries with digits in their names were filed under the wrong hash before the `& 0xDF` fold
  was known.
- `prop_hash_dict.pkl`: exe + naz string harvest with identifier tokenization
  (camelCase / underscore sub-tokens — names like 'Speed' only occur as substrings). Fully
  de novo from a retail install. Functional check against the canonical pb-family JSONs (297
  files): 202 byte-identical, 3 case-only, 92 strictly better (more hashes named), 0
  regressions. A null-terminated-string regex (`[\x20-\x7e]{3,}\x00`) backtracks O(n^2) on
  NUL-free printable stretches; `gen_data._runs` is the linear split-scan replacement.
  Naz-wide string harvest ~21 s.
- `prop_names_from_reg.json` is a pure aggregation of reg_dump (first registration wins incl.
  Nones; one `classes[]` entry per registering class object — duplicate class names stay
  duplicated); `engine_schema` derives it at run time and it is not shipped.
- `wlib/engine_schema.py`: `defaults(class)`, `prop_info` / caption, `BASE_FPS`. The
  interpreter's fallback defaults match the registered defaults.
- Type records in a fragment stream are `FFFFFFFF + nodeId + word count + TypeName`; they are
  not properties. Sync-marker names are m_nsupersynclocal1..8 / m_nsupersyncremote1..8 (hash
  pairs 0xee2a40XX / 0x4cadfbXX, default -1.0). The last unknown key, `0x0991b0d4`, is
  `CharacterGroup.m_ezonetrigger` (member +4, registered as an entity reference, caption
  "Combat Zone"; `name_hash` of the name gives the key; 141 occurrences, 22 of them set). No
  unknown key remains in the 906 Part 2 PC fragments.
