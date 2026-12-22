# Engine constants, section 7

One of the sixteen sections of [`../ENGINE_CONSTANTS.md`](../ENGINE_CONSTANTS.md), which says which
image an address belongs to and what the evidence tags mean. § numbers are its section numbers;
document names such as `re/placement.md` are relative to `docs/`.

## 7. The face system

Research notes: the face mechanism and the map of all body states are in `face.md` /
`face_map.json`; the numbers the toolkit uses are in `wlib/face_rule.py`.

### The head is a second character [code + data]

- A character with a face has, in its CharVisual fragment, a `Character` node named
  `HeadModel` with its own `AnimationCtrlWM`. `CharacterHeadCtrl` (class 193, registration
  0x671099) owns the body and the head; `Init` 0x664a11 finds both controllers by name
  (read). Rorschach's CharVisual has no HeadModel: no face controller (data).
- Animation classes of the heads (data, `m_ianimationclassid` of the two controllers):
  `EN1_FACE` 7 (Enemy01Face) for body classes Enemy01 (3) and EnemyBig (5); `EN4_FACE` 11
  (Enemy04Face) for Enemy04 (10); `NTO_FACE` 8 (NiteOwlFace) for NiteOwl (1).
- **Which head model** (read): `command_activate` 0x669496 reads the variant's head model
  type (`m_iHeadModelType`, enum ANIMATION_HEAD_MODEL, §2), asks the body collection's
  `_eheadmodelcollection` (property 0x6ed452d4) for the model of that type —
  `CharacterModelCollection.command_get_model_by_id` 0x66cbdd, hash 0x8ffd39d: the first
  member whose `m_iHeadModelType` equals the id — and copies that node's model settings to
  the head character (`Character::CopyModelResSettingsFromCharacter`). So the head collection
  node (ThugFace, BordelloFace, NightClubFace, TwilightHeadFace) decides both the model and
  its texture sheets. This is the only head the head controller instantiates; nothing in
  0x669496 selects by distance or LOD. Runtime classes: CharacterHeadModel
  (characterheadmodel_tnt.cpp, autodropdown over the enum) + HeadCtrl script (FUN_0069c8e3
  reads m_iHeadModelType and picks the model from the level's head
  CharacterModelCollection — BordelloFace.fragment holds GimpHead1-3 + the 5 female cutscene
  heads; gimpmask special-cased). Not established: what the body character does with the
  static head (`KnotTop_Large_Head1`, `GimpHead3_NoSKL`, …) that its own model list names —
  the list of a Gimp variant even names two heads.
- Data: KnotTop_Medium type 3 → `Medium_Head_1`; KnotTop_Small type 8 → `Small_Head_1KT`;
  KnotTop_Large type 13 (LARGE_HEAD_GOATEE) → `Large_Head_1`; Gimp1/2 type 26 → `GimpHead3`.
  The gag-ball Gimps' types are crossed against their static heads (Gimp7 lists
  `GimpHead1_NoSKL` and `GimpHead1`, type 20 = HEAD_GIMP_2); the export takes the rigged twin
  named in the variant's own list there and records both. Dominatrix variants map: 1→21 (D2),
  2→18 (D1), 4→24 (D4), 5/7/10→23 (D3 = afro / dark head), 6→25 (D5), 8→24, 9→21.
- Body skin (data): no code or data path selects a dark body texture.
  FemaleSkinBody_{Dominatrix1,Black} both ship with zero references; every suit model and
  every variant sheet says FemaleSkinBody_White. The dark trio differs only by head (enum 23).
  The toolkit's `_Black` TEX_OVERRIDES is a deliberate restoration, not game-exact.
- **Attachment** (read, 0x669496): the head model is placed at the body's world transform
  turned 90° about +Y (half-angle constant π/4 at 0xa0f240) and attached at the body's
  `Spine2`. Every frame `HeadCharacterUpdate` 0x66a2a5 / `UpdateHeadBone` 0x663ea5 overwrite
  the head's `Head` and `Neck` bones with the body's (bone map entries 0..2 = Head, Neck,
  Bip01; with head type 1, Nite Owl, also the clavicles and upper-arm twists). Bones below
  `Head` keep the face controller's pose.

### What drives the face class [code]

All nine sites that fetch the head's animation controller (command hash 0x31908a4d) were
read. Four inputs, nothing else:

| input | when | where |
|---|---|---|
| enum CHARACTER_MODE (1) | every frame | `CharacterVisual.command_update_animation` 0x69b988, at 0x69c728 |
| action NORMAL_ATTACK (1) | every frame while the body state has "Attack state" | 0x69c764 |
| action HITTAKEN (2) + enum DAMAGE_POSE (4) | a hit | `command_hit_soon` 0x6903ea (0x6906be), `command_give_damage` 0x691b10 (0x6929e9), event IMPACT_EFFECTS 0x6ab6a6 (pose = the event's `m_ivalue00`, through DirectionManipulateDamage 0x802ae8), event DO_CHOKE_EFFECT 0x6a7512 (pose 16) |
| actions START_SPEAK (31) / STOP_SPEAK (32) | a voice line or grunt starts; every frame no voice has the character root as pivot | 0x69b7a1, 0x69b806, 0x69c7d7 |

- An IMPACT event in a state that is not an attack state builds a damage record with pose 0
  (0x6ac9dd); DIE (0x6ac4e1) and KILL_ANIMATION_PARTNER (0x6ac5f6) use pose 0 and damage
  100000; `is_attack_successful` returns 1 in 33 of 37 registrations (§2), so a pair's IMPACT
  is delivered. `give_damage` reaches the head when the victim's health is above 0, it is
  not dead and its +0x16c is not 1; a PRE_IMPACT hit uses the state's `m_idamagepose` after
  ComboManipulateDamage 0x675ce6, DirectionManipulateDamage and the size / height modifiers
  (`SetCloseCombatDamageToTarget` 0x6ae57f) — run-time values, not in the animation data.
- **CHARACTER_MODE.** 1 when (in combat, or weapon held, or `m_tforcecombat`) and (playable,
  or player-controlled, or `m_istateofmind != 0`); also for non-playable types 8–11 without a
  player controller; 3 while the stun timer runs; 2 in StateDead. The head gets it when the
  body controller updated, the character moves, or it is being pushed.
- **Face evaluation.** Every frame while the head is in a camera frustum within 9.0 m
  (0xa45bec). STOP_SPEAK fires every frame no voice has the character root as pivot (a
  footstep's voice has it). Category 0 lines send no START_SPEAK; category 1 lines are the
  only ones that send it; category 2 are grunts (§14). DAMAGE_POSE on the head is never
  cleared (39 `SetAnimationEnum` sites). Not traced: whether `EvaluateTransitions` runs on
  every update of a face whose character is making a sound.

### The face classes [data]

Every face clip is a one-frame pose; states ease in over 0.21 s (0.37 s on Enemy04
`KnockDownMiddleLeft(ClosedEyes)`). Groups: Alive { Active { Idles (random), HitResponse
(ACTION HITTAKEN), Combat }, Talk (random) }, Dead.

- Idles: IdleA for at least 3 s, IdleB for at least 0.5 s, each left by a PLAY_TIME
  transition back into the random group, which may pick the same state again (then nothing
  happens): with two members a 1/2 chance per frame. EN1: IdleB = `Provocatively`. EN4: IdleB
  = `MouthClosed_EyesClosed` — the blink. NTO: one idle state. Idle group entry is random
  (`command_get_valid_state` 0x5f076f).
- HitResponse: members test DAMAGE_POSE; the group returns to Idles at PLAY_TIME ≥ 0.75 s
  (EN1, EN4) unless the class leaves earlier (`STUN_MIDDLE` (20) → `Retreat` after one
  update on a silent character). NTO has no timed exit: it leaves on STOP_SPEAK, i.e. when
  the grunt ends.
- Talk: members re-rolled after 0.2 s (0.15 s); no visemes, no amplitude.
- Dead: not random; DeadA.
- The Alive group's transition to Active fires on STOP_SPEAK, i.e. on every silent frame. It
  does not re-roll the idle state each frame because of the tested-list rule of
  `command_get_valid_state`.
- The Attack state plays its first slot alone (uncontrolled blend); when the mode is COMBAT.

`anim_meta.json` `face` holds the classes, the inputs per body state and pair and the
simulated tracks; docs/ANIMATION_META.md describes the block. Not established: which voice
and wave plays (the length of a line is that of its wave); the pose a hit ends with after the
run-time conversions (their rules are read: `combat.rules.damage_pose`).

### Toolkit: face tracks

The default export bakes the face track the game's face classes produce. `--face-rule legacy`
writes the older synthesis instead: `wlib/face_synth.py` `blend_pal` (per-bone slerp between
static pose palettes), `blink_anim` (open->0.07s close->0.07s hold->0.10s open, loopable
4s), `talk_anim` (4Hz syllable bursts × phrase envelope, seeded, loop-clean),
`category_pose` (body-clip name -> shipped pose name); `face_attach` appends 'FACE SYNTH
Blink' / 'FACE SYNTH Talk' (shipped poses only: blink = BS2 family only, males / NTO ship no
eyes-closed pose); every body animation's face channels = category pose (ATT / WPN / counter
-> Attack1 | Shout | Biting, DMG -> DamageL/R/Stomach, dead -> Dead1/2, dance / flirt ->
Provocatively | Smile) or neutral + sparse BLINK keys on the EyeLid bone (~3s cadence,
deterministic per clip name through zlib.crc32, so rebuilds are byte-reproducible). The legacy
blink cadence is an invention.

### Ruled out

- There is no procedural blink timer: zero blink / eyelid / facectrl strings in the exe. The
  blink is data (Enemy04Face IdleB after at least 3 s of IdleA, held at least 0.5 s).
- Blink / talk timing is not audio-driven in the face class; talk is a random pose re-roll.
