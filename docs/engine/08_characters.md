# Engine constants, section 8

One of the sixteen sections of [`../ENGINE_CONSTANTS.md`](../ENGINE_CONSTANTS.md), which says which
image an address belongs to and what the evidence tags mean. § numbers are its section numbers;
document names such as `re/placement.md` are relative to `docs/`.

## 8. Characters: outfits, weapons, LOD

### Which outfit a character gets [code + data]

- A `CharacterModelCollection` owns `CharacterHeadModel` children, each a complete outfit:
  `modelNames` (slot 0 the skeleton, empty string = empty slot), `m_iheadmodeltype`,
  `m_iprioritymodel`, `textureSheetsDescription`. `initialize_local` 0x66cd2a walks the child
  list (first child at node+0x4c, next sibling at +0x50) and gives every member an instance
  count of 0.
- The child list is kept sorted by `siblingOrder` (int16 at node+0x46): the insert 0x48f556
  puts a node before the first sibling with a larger order, after those with an equal one
  (ties keep insertion order); `Node::SetSiblingOrder` 0x48f5e9 unlinks (0x48f5b9) and
  re-inserts. Data: in the four collections with several same-named members the orders ascend
  in file order (Heavy 1…18).
- `command_get_model` 0x66ca15 (PS3 0x71a980): with a non-zero request the LAST member whose
  `m_iprioritymodel` equals it (the loop has no break; a request of 0 never selects), else
  the member with the LOWEST instance count (`imincount` starts at 1000, strict `<`), the
  first of them in list order; its count is incremented. No random number is drawn. Asked by
  `CharacterDef.command_get_override_model` 0x666d03 from
  `CharacterRoot::InstantiateSubSystems` 0x67884e; a placement asks through its
  `m_iprioritymodel` (the level export says per placement whether a member matches,
  `characters[].variant`). `command_decrease_model_ref` 0x66ccad gives a model back (sent
  only for the body model, 0x6791b9; never for a weapon); counts fall in
  `DeleteCharacterVisualFragment` 0x67909b (on delete, and on deactivation of a dead
  character). Weapon collections are shared between definitions, so their counts are too.
- Data: Heavy 18 members, KnotTop_Medium 11, KnotTop_Large 11, KnotTop_Small 9, all under
  one name; the Dominatrices collection has 9 members with 9 names (1, 2, 4–10; there is no
  `Dominatrix_3` in the game), Gimp 2, GimpGagBall 5. The least-used pick runs over the whole
  collection, so a level's first Dominatrix is `Dominatrix_1`, its second `Dominatrix_2`, and
  so on.
- No member limit at 10: a Dominatrices collection of 12 members (two copied nodes added after
  `Dominatrix_10`) loads and deals out all 12 [measured: add-on block pair, Bordello]. A fragment's
  header chunk count must equal its chunks (0x409a94 reads exactly that many) and no property
  value may span two chunks (0x545e1b -> 0x405f88 reads a value from one chunk) [code].
- The enemy collections are instanced by the level's root fragment, inside the level block.
  A restart or checkpoint restore from the in-game menu (`MenuIngameCtrl` →
  `MasterSceneCtrl.command_load_current_level` 0x78de32) deactivates that block;
  `SceneScope.StateDeactivate` 0x813f5d unloads it (`LoadBlock::Unload` 0x4a02f0) and the
  reload runs `initialize_local` 0x66cd2a again, so instance counts restart at 0 and the
  variants repeat per attempt. Weapon and player collections under `GameEssentials`: not
  established. Which member a "candidates" placement gets in a given session is history
  dependent.
- Per-level override models run: `CharacterDef.command_get_override_model` 0x666d03 →
  `LevelSceneCtrl` 0x76ef49.

### Which weapon [code + data]

- `InstantiateSubSystems` 0x67884e creates the weapon attach node on bone `Attach RHand` and
  sends `command_set_weapon` (hash 0xdb10269e) with the root's `_iweapontype` (root+400;
  WEAPON_TYPES −1 NONE, 0 BASH_1H, 1 BASH_2H; default −1).
- `CharacterRoot.command_set_weapon` 0x694378: −1 removes the weapon; 0 / 1 take ONE model
  from the CharacterDef's `m_emodelcollbash1h` / `m_emodelcollbash2h` collection through the
  same get_model rule, clone and attach it. At most one weapon. The selection also goes
  through the script blackboard vars thas1h / 2hweapon. The second call for character type
  0x23 (Twilight Lady) is inert in shipped data: `command_set_weapon` 0x6943b8 sets
  `g_efaketwilightladyweapon` only when the type-0x23 definition has `m_emodelcollbash1h`,
  which is null on PC, PS3 and X360.
- Data (the CharacterDef cross-references, resolved in `WeaponDB.fragment`): Thug and
  ThugFast `ThugsWeapons_1H` + `ThugsWeapons_2H`; ThugBig `ThugsWeaponsBIG_1H` +
  `ThugsWeapons_2H`; Heavies `HeaviesWeapons_1H` + `HeaviesWeapons_2H`; Gimp and GimpGagBall
  `GimpWeapons_1H` + `GimpWeapons_2H`; Dominatrices `DominitrixWeapons_1H` only (police baton,
  paddle); Twilight Lady none (her whip is a model of her own visual). There is no exe table
  for the class -> weapon binding. Hit-effect entityrefs (Sharp / Body / Head weapon wood /
  steel ...) belong to the CharacterEffectDef class @0x66f652. Players get all 15 weapons in
  the export (a choice).
- Not established: which weapon model a character holds in a pair.

### Character LOD [code]

One incoming character per frame, in registration order; the nearest 16 get level 2, the
rest 1, deleted ones 0 (`CharacterLodCtrl.StateActive` 0x66bb68).

What a level does depends on the root's state [code]: `command_set_lod_level` 0x85ba729b is
registered in StatePlaceholder (0x694d78), StateActive (0x694e04) and StateDead (0x69500e). Levels
0 and 1 reach `SetLODLevel` 0x69715b → `DeleteSubSystems` (method #164, 0x696e73), level 2
`EnableSubSystems` (#165). In StateActive a level below 2 moves the root to StatePlaceholder
(0x694bbe: leaves the active-character list, `m_tisplaceholder` = 1, game event 205, then
`SetLODLevel`) when the visual's `command_is_lod_allowed` 0x0ec4a196 answers true (visual in
StateAnimationDriven, not ragdoll in world, no animation partner); otherwise it forces anim state 9.
In StateDead the handler only sets the state's frame[1] (`binstadeath`) to 1 for a level below 2. Senders: the per-frame ranking (level 1 past `_imaxenemycount`, 0x66c1e0)
and `DeleteCharacterIndex` 0x66568b (level 0 when a character leaves through
`command_unregister_enemy` 0x7affb503).

`m_elogic` (+0x144) is cleared in one place, `CharacterRoot.DeleteCharacterRootFragment` (method
#162, 0x67625b; store at 0x676333), which also clears the AI brain and behaviour handler and
deletes the capsule and the character fragment [code]. Callers: StateDead's loop exit (0x6bbb54,
§10 "Ragdoll") and `DeleteSubSystems`, which is reached from `SetLODLevel`,
`command_character_deactivate` 0xa24fe695 (0x68f21d; sent by `CharacterSpawner.command_deactivate`
/ `StateActive`, `TriggerActionCharacter.RecursiveSetCharActivationState` and
`UnderbossPhase1.JumpOnCharacter`) and `command_delete` 0x250a2226 (0x69498f; sent by
`CharacterSpawner.EraseBody`). `DeleteSubSystems` ends with `m_tisplaceholder` (+0x198) = 1.

### Skeleton binds and head rigs (toolkit)

- Rest pose: `ModelRes` part records, read verbatim by 0x546181 / 0x545927; node 0 is an unnamed
  root with parent −1. The skeleton container (0x545019) drops it and pairs each twist bone with
  its sibling (0x5955b6; the rule is in §4). Palette size: female 48, gimp 47, medium / large /
  small 46, players 64 names in 63 slots (`GamePivot` dropped, slot 0 = `interact`, the identity).
- Palette matrix = bone world · inverse(bind world), uploaded from vertex-shader constant c40 by
  0x45737d, 3 float4 per bone. The blend indices are read as a D3DCOLOR, so the shader's order is
  bytes 2, 1, 0, 3.
- Female node order: 0 GamePivot, 1 Bip, 2 Pelvis, 3–5 Spine / 1 / 2, 6 Neck, 7 Head, 8–22 left
  arm (attach at 18), 23–37 right arm (attach at 33), 38–39 BreastL / R, 40–43 left leg, 44–47
  right leg. Medium serves Thug and the Heavies, Large `ThugBig`, Small `ThugFast`,
  `Large_Gimp` Enemy02; the players' rigs, with five fingers, are in `Rorschach.model` and
  `NightOwl_No_Mask.model`, the Twilight Lady's in `BS2_WithoutWeapon.model`.
- Bind FK: tb == Rb[par] @ tloc + tb[par] exactly (0 error) on all skeletons; Rb orthonormal
  to 1e-15; world bone lengths constant (rel-std 0.0000) across clips. Shared EN1 clips give
  identical world motion across medium / large / small (same lerp metric values). Caches:
  222 / 222 / 222 / 190 / 235 clips for medium / large / small / bs2 / nto. nto against its
  raw capture (`nto_captured_palettes_t1.npy`, 63-bone, bind order offset 0) locks tight
  windows down to d = 0.01 (`NTO_COM_ATT_combo_super_B`); medium / large / small / bs2 have
  no captures.
- Capture palettes are in BIND-BONE ORDER (rotate-by-one gives garbage); worn-cowl rigs
  (`NiteOwl_Mask2`, 17 slots, vc51) use ordered names filtered + rotate-by-one.
- Worn-cowl palettes (`KapowMulti.1.trace`, v7 parser with vc >= 40; vc48 = 16-bone rigs,
  vc51 = 17-bone, beside the known 138 / 144 / 189; 159k live palettes across 5.8k frames;
  446-frame sample, all orthonormal; identified by the rigid bone-length fingerprint, Neck-Head
  0.055): the 'Bip01' and 'Interact' slots are exactly constant (identity in the draw's
  instance space) — the engine never drives a mini-rig root; its verts ride the model
  instance. 'L/R Clavicle' + 'LUpArmTwist' are rigid to Head (relD rot_sd 0.014), not driven
  from the body clavicles; Neck is independently driven (sd 0.18 vs Head 0.30); Jaw / face
  bones carry pose locals (Jaw rot_sd 0.04 = talking). Engine truth: entity-ride skirt base +
  head-rigid clavicles. The body 'interact' palette is the entity transform (0 rotation in
  all clips; a walk carries 4.9m of translation). vc48 palettes (54k; weapons / other heads)
  are unmined. Trace record format: `[u32 frame][u32 vc][vc*4 floats]`; gate real palettes on
  orthonormal rotation blocks first (rank-1 arrays pass naive fingerprints).
- The cowl's `Bip01` is a zeroed mini-rig root (Head's grandparent, bind at origin); M4 =
  90deg + 0.40m (the cowl is authored in model space, not body space), 0.34m/122deg off the body
  root; Twilight Lady's Bip01 0.29m/123deg, weightless. 273 skirt-base verts carry
  Bip01 weight.
- Toolkit choice (deliberate fidelity improvement over the engine): in `face_attach`, face-rig
  slots not under Head whose names exist in the body bind (NAME_MAP Bip01 -> Bip) are
  re-slotted to per-body-slot proxy joints (the weight-transfer mechanism; `proxy_slots`
  returned unconditionally), gated by alignment — only bones whose bind agrees with the body
  bind under M4 (2 cm / 5deg) are proxied, with per-bone `proxy_align` (B_body @ inv(B_face))
  threaded through `write_glb`; misaligned bones (the mini-rig root) proxy to Spine2 (fallback
  Spine1 / Spine) with align = M4 (S = P_spine2 @ M4: exact at rest, follows the chest). NTO
  rides Bip / Neck / 2×Clavicle / 2×UpArmTwist; TwilightLady rides Bip / Neck. A Head-anchor
  ride pitches the skirt base 22.5deg with the head in idles; an entity ride leaves it at
  rest height while the torso moves. HEAD_SWAPS heads' body weights (Bip01 / Neck) go through
  the weight-transfer path; EXTRA_HEADS masks proxy Neck / clavicles / twists; Heavies_Head_1
  is wired in EXTRA_HEADS (the Heavy variant is a headless wardrobe set; `Heavy.glb` carries
  the face attach). Head-twin ICP /
  weight transfer is accurate to 0.7 mm. gimp `JiggleBelly` receives no clip track by design
  (physics bone).
- `characters_export.py` applies jiggle per skeleton to the loaded animations (per-clip try;
  skeletons without jiggle bones detected on the first failure); GLB and bake npz writes are
  atomic (tmp + os.replace); jiggled palettes are memoized under `_bake/<key>_j...`; npz
  members are read lazily. RSH / NTO palette-set mixing residual 0.03-0.06 (data analysis,
  not decomp). Profiled (stdlib + numpy): bake 29ms/clip, jiggle 21ms/clip, write_glb
  0.15s/30 anims, face attach 0.85s, `_icp_refine` 0.45s, load_parts vertex decode 0.5s,
  weight-transfer python loop ~1s on the worst head; the wall clock is file I/O and repeated
  per-variant work (`char_lib._texdir` is an os.walk index, 2.2s -> ~0.2s per process;
  `char_lib.find_layers` is memoized per (mat, roots, flip), so the normal-map green-flip
  re-encode is paid once, find_textures repeat 0.00s).
