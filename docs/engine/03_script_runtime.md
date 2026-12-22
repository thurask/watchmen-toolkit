# Engine constants, section 3

One of the sixteen sections of [`../ENGINE_CONSTANTS.md`](../ENGINE_CONSTANTS.md), which says which
image an address belongs to and what the evidence tags mean. § numbers are its section numbers;
document names such as `re/placement.md` are relative to `docs/`.

## 3. Script runtime, frame and clocks

### Command dispatch

- **Command by index** (0x596d91 → 0x47c9fd): refused if the type has no script class, the
  entity flag bit 0 is set, the index is out of range, or the stored hash differs. Otherwise
  a task is created if absent (`_root` pushed and run once), the command function is called
  synchronously, and the after-call runs at depth 0. There is no "enabled" test.
- **Send by hash** (0x47decf), by dispatch kind (`ScriptClass_ResolveCommandTable` 0x47c752;
  `reg_dump.json` `dispatch_kind`, 3,166 / 295 / 61 / 134): kind 0, one version owned by
  `_root` — the root command, creating a task if none; kind 1, one version owned by a state —
  needs a live frame of that state, else unhandled; kind 2, several versions and none owned
  by `_root` — needs a task, the topmost frame whose state owns the hash wins, else
  unhandled; kind 3, several versions with a root one — with no task the root version runs,
  with a task the topmost owning frame wins and the `_root` frame at the bottom supplies the
  root version as fallback (0x47c95b pushes `_root` as a normal frame). Unhandled sends go to
  the native message table in 0x4f92a2.
- A class method is invoked by its class-record slot through the thunk 0x479874(handlerVA,
  ctx, args), which sets the script context global 0xe12d9c; an AnimationStateGroupWM
  command is dispatched by command-table index (0x596d91: idx 6 is
  `command_get_valid_state`, hash 0x499d201a at [class+0x1c][6]+0x18).
- **State changes** are one pending record per task; a second request overwrites the fields
  and appends saved arguments. `CALL_STATE` pushes above the named state; `GOTO_STATE` /
  `LEAVE_STATE` unwind through it, then push the callee (0x47a572).
- **Task lifetime**: the stack is `_root` at the bottom plus states; a task is released to a
  pool of 10 when fewer than 2 frames remain after a call or resume (0x47b8ba, 0x47a836). The
  shared `_root` sleeps with `WAIT_SECONDS(-1.0)` and never leaves by itself. A kill (entity
  deleted, task reset) skips state exit blocks. No instruction in any indexed function sets
  the "marked for suspend" task flag 0x40000, so suspend never happens on PC (inferred from
  the absence of a writer).
- `_root` is never absent from a live stack. All 106 `_root` functions (441 classes) only
  declare locals and sleep with `WAIT_SECONDS(-1.0)`. Root leaves only on a kill or on a
  request it cannot satisfy; `Task_LeaveFrame` 0x47a165 then frees the pending record and
  0x47a836 releases the task. State changes are compiled three ways: 359 goto/leave requests
  (0x47a513), 207 call requests (0x47a533) and 48 direct pushes from a state body (0x47a447).
  Every request targets the owner state of the requesting code; no direct push names `_root`
  (all 48 carry an immediate index; 0x7e53eb passes 4, `State_CheckDeviceX360`). Five
  root-owned commands compile a bare `LEAVE_STATE` = 'unwind all states and release the
  task': `AnimationCtrlWM.command_terminate`, `CharacterHeadCtrl.command_terminate`,
  `CharacterVisual.command_terminate`, `CircleTargetEnemy02.command_react_to_attack`,
  `SpeakCtrl.command_initialization`. A request whose target state is not on the stack
  unwinds everything, root included, and drops the callee.
- **Type operations** take `[ret][right][left]`. List `+` (0x504e0d case 0) returns the left
  list's slots followed by the right's, as raw slot copies. One compiled use:
  `AnimationCtrlWM.command_get_list_of_top_level_anims` (0x5b112c).
- **Type ids**: 0 nothing, 1 number, 2 integer, 3 biginteger (2 slots), 4 string, 5 truth, 6
  vector (3), 7 quaternion (4), 8 color, 9 netparticipant, 10 list, 0xb dict, 0xc entity, 0xd
  struct, 0xe asset family. Heap-owning: 4, 10, 0xb, 0xd.
- **Builtins** (0x47ff8c): 123 functions and 19 properties (`wlib/builtins.json`). Float to
  integer truncates toward zero (`c_int` / `NumToInt`, 0x990ba0 = `cvttsd2si`). Direction
  vectors (bytes): in (0, 0, 1) 0x9e808c, out (0, 0, −1) 0x9e80cc, right (1, 0, 0) 0x9e806c,
  left (−1, 0, 0) 0x9e80ac, up (0, 1, 0) 0x9e807c; `pi` = 3.14159274 (0x9f52a8).
- **Entity index**: a new entity takes the lowest free, non-reserved index (0x4f01a9).
- **Property by hash** (0x4ff93b, 0x50e94c): get tries the script member, then the native
  property; set tries native, then the script member. A native property with no setter
  swallows the write. The set-by-hash wrapper 0x510737 queues the property for network
  replication; set by slot has no such hook. It acts only if the entity has an entry for that
  property in its table at `entity+0x38`, `NetworkPlatformManagerWinsock` (0xd91cc8) is
  started, and `NetworkManager+0x7c` is non-zero. The dirty list is in the `NetworkManager`
  (`+0x64`, keyed by listener, then entity). The platform manager is started only by the
  native message `NetworkManager.StartNetwork`; its hash 0x64a4ab78 occurs nowhere in the exe
  and the builtin `GetNetworkManager` has no caller, so no compiled script starts it.
- **Node enable**: `Node+0x54` = own `enabled`; `Node+0x40` bit 0 = all ancestors enabled
  (pushed down by 0x48e51d, which stops at a node whose own flag is clear); `globalEnabled`
  (0x481762) = both; `Node::IsThisEnabled` = +0x54 alone; virtual slot 3 (0x481773) =
  `globalEnabled` and not suspended (`+0xc` bit 0). Virtual +0x68 is called on each node
  whose `globalEnabled` changed. `on_enabled` / `on_disabled` are sent by the script setter
  0x48f65c, only to the node whose own flag changed.
- **`DeleteNode` is immediate** (scalar deleting destructor, virtual +0x2c). Deleting the
  running handler's own entity frees the task stacks and the entity data under the handler.
  From a command handler the runtime itself then does one stale byte write (`task+0x46`); any
  handler code after the call runs on freed memory. From a state body the kill re-enters the
  state function, and the after-call then uses the freed entity (inferred crash at
  0x47a741). No shipped `DeleteNode` site (60) passes its own entity.
- **Savepoint / rewind is residue on PC**: `flushrewind` sets `scene+0x2e9`, never read;
  `rewindResumeTime` (`scene+0x2cc`) is always -1.0; play mode 3 is tested but never set;
  `rewind_or_retry_finished(integer)` is never sent; `recordInSavepoints` (`entity+0x2d`) has
  only its getter and setter.
- **Game mode**: `ProjectLib.g_igamemode` (+0xac) is written only by `MainMenuSceneCtrl` (7
  sites; 4 = MAINMENU in `initialize_external`). `GetGameMode` (0x7f09db) returns it if
  non-zero, else `g_ioverridegamemode` if non-zero, else 1. `PlayerManager.command_game_event`
  (0x7f9d1b) sets players up on event 1 and handles only 1, 2, 0x6a and 0x6b; player
  controllers are activated only there: the hash of `PlayerCtrl.command_activate_player_ctrl`
  (0x22213c24) occurs at 0x7fa57a and 0x7fa773 (both in the event-1 branch), at 0x7fb557
  (`command_character_take_control` 0x7fb48b, whose loop needs the editor-selection builtin
  0x4fa89c, which returns 0) and in the registration 0x803a60; the handler address 0x7f4929
  occurs only in the registration (0x803a5b). Events 0x6a / 0x6b are PLAYER_VS_PLAYER_BEGIN /
  END. There is no mid-level join (read from code; a send with a hash computed at run time is
  not excluded).
- `nanimspeed` (strings.tsv 0x00a5f3f0) is registered once (0x6c1259) as a script-VM local
  of an AI / character script class (alongside nsign, etargetlist...); no value anywhere in
  extracted data; nothing reads it for playback.

### RNG

One script generator, MT19937 seeded with 5489 in the module constructor (0x47fbd3); no
handler in the lifted scripts calls `rand_seed`. `rand_integer(n)` (0x47aa2e, also
FUN_0047aa2e): rejection sampling with limit = (0xffffffff / (n + 1)) × (n + 1), then `r % n`
— range 0..n−1, slightly non-uniform, and a division by zero for n = 0. `rand_number`
(0x576418): r × 2^-32 (double 0x9f5300) stored as a float32, so the range is [0, 1] with
probability 2^-25 of exactly 1.0. 1.0 is returned for draws ≥ 0xFFFFFF80. No handler that
calls `rand_number` (116 sites, 67 functions) converts a value to an integer in the same
handler; `rand_integer` has 27 sites. Every float-to-int conversion in the 4,516 registered
script handlers is a call to 0x990ba0 (77 sites in 39 handler bodies; no inline conversion
instruction; the 28 handlers outside the function index have none). None takes a random
value: 38 convert pow(2.0, x) and one an integer power (0x5aa626), 14 viewport sizes, 8 menu
values × 10.0, 8 clock values, 6 text or fixed arithmetic. The two value × size + 0.5 sites
use a clamped input × (count − 1) (`LockpickCtrl.StateActive` 0x794bca) and a product of two
animation values (`AnimationStateWM.AnalyzeFootsteps` 0x5f2db5) (read from code). Not
scanned: conversions inside native commands that take a `number`. The particle RNG is
separate (§12).

### Frame, clocks and the native update

- **Frame**: clocks, then the native update 0x495fec, then ScriptUpdate 0x495e41
  (pre-message, the scene, a snapshot of entities in table-index order — resumed if
  `useRealtime` or the game step is > 0 — post-message), then both frame counters increment
  (they are always equal). `WAIT_FRAME` wakes at counter + 1. `WAIT_SECONDS(t)` wakes at
  `now_ms + trunc(t × 1000)` (1000.0 at 0x9e5a60); `t < 0` means never. The native update runs
  the first node list (0xe14454, virtual +0x30 false), then three calls, then the second list
  (0xe14448).
- **Between the native lists**: 0x5427a6 ticks every model-animation instance (playhead +=
  speed × `timepassed`, joints written, skin matrices and software skin jobs when model flag
  bit 18 is set); 0x529f71 ticks every animated `TextureSheet`; 0x50305c fetches PhysX
  results for scenes 0 (rigid) and 1 (cloth) if they are simulating, sends `SimulateDone`
  when scene 0 was fetched, and calls virtual +0x9c once per frame on the owner of each moved
  actor. Both scenes are started at the end of render prepare (0x567c04, cloth first), so the
  rigid scene simulates during the render of frame N and is normally fetched in frame N+1;
  physics-node virtuals can force an earlier blocking fetch. Cloth is fetched in the same
  frame, at the start of the draw stage (0x5632f6) or already in 0x567c04 if its job has
  finished. All software skin jobs are waited by 0x42f352 at the start of the draw stage. The
  animation tick 0x53fee6 runs only here, so a pose changed by script later in the frame is
  not in that frame's software-skinned mesh. The three calls read `timepassed` as the last
  first-list node left it.
- **Clocks** (writer 0x496294; dt = ms / 1000): the real step is capped at 0.1 s (double
  0x9e9628, float 0x9e664c); game step = real step × scene+0x2dc × scene+0x2e0; pause zeroes
  it. The writes of game time and `timepassed`, and the pause zeroing, sit in the
  `scene+0x2d8 == 0` branch: when that byte is set, only ScriptUpdate runs and neither is
  updated. `Node::FrameUpdateMSG` 0x48e3a9 sets 0xe14304 to 0xe14308 (game step) or 0xe14300
  (real step) when node +0x2c is set. During the script update 0xe14304 holds the step chosen
  for the last natively updated node (0x495fec does not restore it). No node of a second-list
  class has UseRealTime set in the Part 2 PC data (906 fragments + scene, 137 true).

| Global | Meaning |
|---|---|
| 0xe14300 | real frame dt, capped at 0.1 s (f32 0x9e664c) |
| 0xe1430c | real time |
| 0xe14308 | real dt × scene +0x2dc × +0x2e0 (game dt; 0 in pause mode 2) |
| 0xe14314 | game time |
| 0xe14304 / 0xe14310 | "current" dt / time (`timepassed`): the game values, or the real ones for nodes on real time |

- **Scene play mode**: `SceneNode` singleton `[0xe14324]`+0x2d4: 0 PLAY, 1 STOP (set by the
  constructor at 0x4934cc; Play 0x495d11 sets 0 and runs at scene open, 0x8bef31, unless the
  command-line switch `stopmode` is given), 2 PAUSE (0x495d93; cleared to 0 at 0x495e2b), 3
  rewinding (tested in 0x495d93, never written). In STOP, `AILib.CharacterRootToAiType`
  0x5974a3 returns 0 for every character. `LoadBlock::Unload` 0x4a02f0 unloads a common base
  block only when the mode is not 0.

World matrices update at once [code]: `Transform::SetWorldPos` 0x47e785 → 0x47da30 writes the
local row (+0x4c) and calls the owner's vtable +0x90 (`PivotNode` slot 36, 0x49325d). That slot
recomputes the world matrix (0x48d789: local from position +0x4c and quaternion +0x60, times the
parent matrix at +0x40) and the bounding box, then calls the same slot on every child, except a
child with +0xcc set while `[0xe14324]+0x2d4` is 0. A read of entity +0x58 / +0x88 right after the
write sees the new value.

### Global objects [code; the reading functions are not listed]

| Address | Object |
|---|---|
| 0xe12d9c | `g_self`, the entity a script handler runs on |
| 0xe14300 / 0xe14304 / 0xe14308 | real step, script `timepassed`, game step |
| 0xe1431c / 0xe14320 | frame counters (0x493976, `re/wp5_runtime.md`) |
| 0xe14324 | `SceneNode` singleton: +0x294 the camera node being drawn, +0x2d4 play mode, +0x2dc time multiplier, +0x2e0 `editorTimeMultiplier` |
| 0xe14acc | `GfxConsole` |
| 0xe15124 | entity manager |
| 0xe1528c | `PhysicsSystem` |
| 0xe165ac | `MasterRA`, the render singleton |
| 0xe171a8 / 0xe171b8 / 0xe171cc | `GameEventCtrl`, `SoundLib`, `PlayerManager` |
| 0xe171f8 | script-class instance global that leads to the KillNode (§9 reads a member through it) |
| 0xe17200 / 0xe17204 | `characterlib` (+0x14 playable list, +0x18 active list, +0x2c `g_tAllAbilitiesUnlocked`), `GroupManager` |
| 0xd91d04 / 0xd91d1c | `MouseWin32`, `KeyboardWin32` |
| 0xd92a14 | platform object |

Script-class globals lie in 0xe17194–0xe17208 (`re/wp0_script_names.md`).

### Script database

`Database.bin` under `/data/tnt/production/` (path built by 0x4ef41c; loader 0x47c5f5, called
from 0x820e5b). Layout: `u32 n; n × [u32 len ≤ 0x3fe; char[len] "name:type"]; u32 m; m ×
[u32 len; char[len] message]`. `wlib/script_database.py` (`watchmen scriptdb`) reads it: the
Part 2 PC file has 3,693 properties and 1,672 messages and is consumed exactly, 174,824 of
174,824 bytes (SCRIPT_DATABASE.md).

### `MasterSceneCtrl.StateActivateScene` (0x7a63b2)

```
_tisactivatingscene = true
eloadtext = _eloadscreen.findnode("LoadingText")
if eloadtext: SetTextResMode(1); SetTextSlotIndex(ProjectLib.TextslotIndexFromSceneId(eScene.m_isceneid))
eScene.command_activate()
both tutorial load screens: SetRunScript(false); SetupLoadscreenHint(); ResumeScript; RecursiveSetOpacity(1.0)

if eScene.m_ecutscenemovie and tPlayCutscene and !_trestorecheckpoint:
    if eScene == _emainmenuscene: _efadectrl.command_set_value(1.0)
    else: _eloadscreen.enabled = true; _efadectrl.command_set_value(0.0)
    if !getconfigtruth("skipcutscenes"): CALL StatePlayMovie(eScene.m_ecutscenemovie, eScene)

SceneCtrlLib.LockMenuInput(true)
SoundCtrl.command_set_master_volume(0.0)
if eloadtext: MenuLib.g_ebuttonpulsatectrl.command_start_pulsate(eloadtext)

if _trestorecheckpoint:
    _eloadscreen.enabled = true; _efadectrl.command_fade_out()
    do WAIT_FRAME while !_efadectrl.command_is_faded_out()

if eScene.m_tisloadblock:
    if SceneNode.GetLoadedLoadBlock() == 0:
        CALL StateWaitForLoad(eScene); eScene.command_finalize(); WAIT_FRAME
    estreamblock = StreamBlockManager.command_get_streamblock_for_loading(_trestorecheckpoint)
    if estreamblock:
        estreamblock.AddLoadedCallback(self, "callback_streamblock_load_done(truth)")
        tresult = <start load>
        GameStateCtrl.command_set_current_streamblock(estreamblock)
        ntimer = realtime
        while !tisstreamblockloadingdone: WAIT_FRAME

if eloadtext: command_stop_pulsate(eloadtext)
while MenuLib.g_tisconsoleuivisible: WAIT_FRAME
WAIT_FRAME
if tFade: _efadectrl.command_fade_in(); do WAIT_FRAME while !command_is_faded_in()
_eloadscreen.enabled = false
while CharacterLodCtrl.command_get_num_incoming() > 0: WAIT_FRAME

if _trestorecheckpoint: GameStateCtrl.restore_checkpoint()
else:                   GameStateCtrl.command_reset_checkpoints()
broadcast_gameevent(1, self, 0.0, eScene)                         # SCENE_ACTIVATED
broadcast_gameevent(_trestorecheckpoint ? 5 : 4, self, 0.0, eScene)
nmastervol = SoundCtrl.command_get_master_volume(); set_master_volume(0.0)
while MenuLib.g_tisconsoleuivisible: WAIT_FRAME
WAIT_SECONDS(0.5)                                                 # 0x9e6174 = 0.5
broadcast_gameevent(6, self, 0.0, eScene)                         # SCENE_STARTING

if tFade:
    _efadectrl.command_fade_out()
    while !command_is_faded_out(): set_master_volume((1 - _efadectrl.opacity) * nmastervol); WAIT_FRAME
else: _efadectrl.command_set_value(0.0)

set_master_volume(nmastervol)
SceneCtrlLib.LockMenuInput(false)
_ndebugscenecountdown = _ndebugscenesoakduration
ProjectLib.SetRichPresenceData()
exit block (skipped on kill): _tisactivatingscene = false
```

`command_finalize` is sent only when no load block was loaded yet. The start cutscene needs a
movie on the scope, `tPlayCutscene`, no checkpoint restore and config `skipcutscenes` false.
The closing volume ramp is (1 − fade `opacity`) × the saved master volume. Events: 1, then 5
(restore) or 4, then 6 after 0.5 s. The statement order between these points was lifted once
and not independently re-read.
