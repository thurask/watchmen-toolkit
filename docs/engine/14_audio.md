# Engine constants, section 14

One of the sixteen sections of [`../ENGINE_CONSTANTS.md`](../ENGINE_CONSTANTS.md), which says which
image an address belongs to and what the evidence tags mean. § numbers are its section numbers;
document names such as `re/placement.md` are relative to `docs/`.

## 14. Audio

Report: `re/wp6_audio.md`. Consumer doc: `docs/SOUND_META.md` (`wlib/sound_meta.py`). Read
from code unless marked.

### Audio path

Animation event, AI decision or trigger → `SoundDef` (script class on the native `SoundSlot`)
→ variation choice in `command_sounddef_play_all` 0x831365 → `SoundSlot::play` 0x4d2758
(random pitch and volume) → `SoundSystem` 0x44a8fa (distance cull, priority steal) → one
XAudio2 source voice per sound (0x40271b; MS-ADPCM or PCM16) → the engine's own 3D code
0x44882d → effect and reverb submixes → mastering voice. Speech is a separate queue
(`SpeakCtrl` 0x83d414): a speak event is (speak id, character type, character); each type has
a group of definitions with one `SoundDef` per voice; a character draws its voice once.
Category 1 lines are the only ones that send `START_SPEAK` to the face; category 2 are
grunts; category 0 sends none either. A looping sound loops its whole buffer (0x40228c).
Music streams hold up to seven synchronous tracks (KAPOW_NAZ_FORMAT.md §8). Body classes per
character, from the fragments: Heavies, Thug, ThugFast `Enemy01`; ThugBig, Gimp, GimpGagBall
`EnemyBig`; Dominatrices and Twilight Lady `Enemy04`.

Sound system limits (writer 0x4af2d7, use 0x44a8fa): 1024 live prioritised sounds, 96 playing
voices, 128 for playing voices plus source voices queued for destruction (slot 3 0x44a868 =
fill of the ring at system +0x22c; pushed by `Voice_XAudio2` slot 5 0x402a3d, drained by the
worker loop 0x446e86 / 0x4468b0; that the drained call, vtable +0x40, is `DestroyVoice` is
inferred). The rules that use them are in SOUND_META.md ("Engine rules").

### SoundSlot (registration 0x4da99c, constructor 0x4d08af, property filter 0x4d654e)

| property | control / range | note |
|---|---|---|
| `sound`, `streamingSound` | resource `*.wav` | `streaming_sound` is the deprecated alias |
| `volume` | slider 0..1 | tapered, see below |
| `pitch` | slider 0..5 | |
| `minRange`, `maxRange` | slider 1..5000 (3D properties) | constructor default of `maxRange` 100.0 (f32 0x9e5bd8) |
| `reverbMinRange`, `reverbMaxRange` | slider 1..5000 (3D properties) | constructor default of `reverbMaxRange` 100.0 |
| `reverbMixFactor` | slider 0..1 (3D properties) | |
| `dopplerFactor` | slider 0..1 (3D properties) | `doppler_factor` deprecated |
| `enableObstructionAndOcclusion` | truth (3D properties) | |
| `lfeChannelLevel` | slider 0..1 (Routing) | `lfe_level` deprecated |
| `useCenterChannelOnly` | truth (Routing) | `center_channel_only` deprecated |
| `useBackChannels` | — | deprecated 23/9-08 |
| `randomPitchLength`, `randomVolumeLength` | slider 0..100 | jitter 0x4d094c (constants 0.01 f64 0x9e8460, 1.0 f64 0xc3cc48) |
| `priority` | string | |
| `assetIsLooping`, `numStreamTracks` | read-only getters | |

- The property filter takes the channel count only from the static `sound` asset (0x4350ac);
  for a `streamingSound` the count stays 0, so only the 3D flag (asset +0x95) hides
  `useCenterChannelOnly`.
- Volume taper 0x445b43: g(v) = 0.85·v² + 0.15·v, v clamped 0..1 (f64 0x9eb190, 0x9eb188).
- Distance attenuation 0x447274: the curve of SOUND_META.md "Engine rules"; step 0.25 (f64
  0x9eb370), clamp 0.001 / 0.999 (f64 0x9e76c8 / 0x9eb380). That 0x993980 is `log` and
  0x990e3c `exp` is inferred.
- Doppler 0x44785f: c = 346.6 (f64 0x9eb388), denominator floor 1e-6 (f32 0x9e6da4).
- Pan 0x4460f9 was not read in full; its four angle constants are 30°, 110°, 80°, 140° (exe
  bytes). The channel order stays inferred.
- The other constructor defaults of SoundSlot are not listed here.

### SoundSystemNode (registration 0x4caea5, constructor 0x44a22d)

Stored = node `9f587bcc` `SoundCtrl(SoundSystemNode)` of `GameEssentials/Sound.fragment`, the
same on PC Part 2 and Part 1 unless noted (measured):

| property | control / range | constructor | stored |
|---|---|---|---|
| `maxVoices` | — | not established | |
| `linearDistAtt` | truth | false (+0x1d = 0) | false |
| `obstructionFactor` | slider 0..1 | 0.5 (f32 0x9e6174) | 0.5 (Part 2 only) |
| `rollOffScale` | slider 0..10 | | 1.0 |
| `masterAttenuationPC` | slider −12..0 dB | | −2.0 |
| `masterAttenuationX360` | slider −12..0 dB | | −2.0 |
| `masterAttenuationPS3` | slider −12..0 dB | | 0.0 |
| `movieAttenuation` | slider −12..0 dB | | −3.0 |
| `lfeDownMixLevelPC` | slider 0..1 | | 0.0 |
| `multiListenerDistanceAttenuationType` | ADDITIVE 0, SATURATE 1, CLOSEST 2 | 2 | 2 |
| `multiListenerDisableOrientationPanning`, `multiListenerDisableDoppler` | truth | | |
| `multiListenerSeparationPanning`, `multiListenerGeneralAttenuation` | slider 0..1 | | |
| `testSound1..3` | resource `*.wav` | | |

- `_inumberofsoundcontrollers` of the script class is 20 on Part 2 and 0 on Part 1 (measured).
- dB law 0x445f4d: gain = 10^(clamp(dB, −96, 12) / 20) (constants 0x9eb1f0, 0x9eb1e0,
  0x9eb1d8, 0x9e5c68).
- VolumeCurve enum 0x4d9436, evaluator 0x4463bf: 0 linear, 1 `VOLUME_CURVE_LOGARITHMIC` (the
  0.85 / 0.15 taper), 2 square root, 3 = 1 − f(x·π/2) with π/2 at f32 0xc7e3d4 (that f,
  0x402b11 → 0x990d10, is the cosine is inferred). The buffer constructor 0x449b8d sets curve
  1 and 0x4d8c22 copies it to the controller: the default SoundController curve is 1.

### SoundEffectDefinitionNode (registration 0x4d6c5e)

Two parameter blocks, `effect_type_ps3` (item `ps3_i3dl2_reverb:0`) and `effect_type_xaudio2`
(item `xaudio2_i3dl2_reverb:1`), each with twelve I3DL2 parameters, plus
`editorTest1..5_<platform>`:

| parameter | range | type default (0x404407, exe bytes) |
|---|---|---|
| Level | 0..1 | 0 |
| Room | −10000..0 | −10000 |
| RoomHF | −10000..0 | −10000 (0x9e6730) |
| DecayTime | 0.1..20 | 1.49 |
| DecayHFRatio | 0.1..2 | 0.83 |
| Reflections | −10000..1000 | −10000 |
| ReflectionsDelay | 0..0.3 | 0.007 |
| Reverb | −10000..2000 | −10000 |
| ReverbDelay | 0..0.1 | 0.011 |
| Diffusion | 0..100 | 100 |
| Density | 0..100 | 100 |
| HFReference | 20..20000 | 5000 |

The description strings in the exe quote the I3DL2 defaults ("-1000 mB"), not these. The
preset table built on the stack of 0x404407 has 30 presets (index: name): 0 `default`, 1
`generic`, 2 `paddedcell`, 3 `room`, 4 `bathroom`, 5 `livingroom`, 6 `stoneroom`, 7
`auditorium`, 8 `concerthall`, 9 `cave`, 10 `arena`, 11 `hangar`, 12 `carpetedhallway`, 13
`hallway`, 14 `stonecorridor`, 15 `alley`, 16 `forest`, 17 `city`, 18 `mountains`, 19
`quarry`, 20 `plain`, 21 `parkinglot`, 22 `sewerpipe`, 23 `underwater`, 24 `smallroom`, 25
`mediumroom`, 26 `largeroom`, 27 `mediumhall`, 28 `largehall`, 29 `plate`. A preset is
applied by copying its value vector (0x4d0eca → 0x4495d0); the values were re-derived from
the exe bytes and are not listed here.

### Streams, music, packages, triggers, options

- **Stream assets**: a PC stream record is a 32-bit `ogg_packet` — 0x45cbae copies eight
  dwords to decoder +0x120 and replaces dword 0 by the data pointer; 0x8d3b20 reads dword 3
  into the block's end flag, dwords 4–5 into the granule position and 6–7 into the sequence
  number; 0x8d29c0 reduces the output count when the running position exceeds the packet's
  granule position and the end flag is set; 0x45db71 hands on whatever the decoder returns.
  `MediaStreamAsset` defaults 0x5548df: +0x94 = 0, +0x95 = 1, +0x96 = 0, +0x98 = 60 (the
  names follow the folded getters, inferred). `mediastream` is the only asset type whose
  compressible flag is cleared (0x554a2e).
- **Music**: `MusicPlayer.command_allocate` 0x7cf2a8 makes one SoundController per track
  (curve 2), plays each with volume 0 in the first child of the node
  `command_get_music_group` returns, and registers the cue event on controller 0;
  `MusicTrigger.command_trig` 0x7d1113..0x7d14ff has no `[ebp+0xc]` access, so its truth
  argument is never read; a one-shot slot already queued is not queued again and keeps its
  first cue id (0x7cf896).
- **SoundPackageCtrl**: `initialize_local` 0x83304e stores, for each enum value i, the last
  child whose `command_get_sound_effect_type` returns i with owner flag 1;
  `initialize_external` 0x83325a gives every index whose owner flag is 0 the entity, name and
  id of `m_elocaldefault`; lookup 0x6e0f13 by the position of the surface id in the
  package's id list.
- **TriggerActionSound**: `command_fire_action` 0x86150a withholds the children whenever
  `_tchildrenafter` is set, for every action type; `command_sound_done` 0x861583 fires them;
  its only sender is `SoundDef.Active` on exit (0x82aecf), to the callback given by
  `command_play_activator`, which only types 0 and 4 pass.
- **Option volumes**: `MenuSettingsCtrl.StateAudioSettingsMenu` 0x7b84da — the option is the
  selector's value × 0.1 (f64 0x9e9628), the selector is set with option × 10 (f64 0x9e5c60);
  default 1.0 for master, effects, voice and music (`command_set_default_settings` 0x82be66);
  the group volume is nVol × option (0x82fd6a).
- **Which option scales which group** [code + data]: the group tree is `GameEssentials/SoundDb/SoundDb.fragment`
  (`SoundGroups` → `MasterSoundGroup` → `EffectsGroup`, `VoiceGroup`, `MusicGroup`, `ProcessorGroup`;
  `ProcessorGroup` → `ProcessorVoiceGroup` → `VoiceEnemies`, `VoiceRorschach` 0.9, `VoiceNiteOwl` 0.96,
  `MissionSpeaks`, and `ProcessorEffectsGroup` → `Effect` 0.95, `EnemiesCombatSounds`, `PlayerCombatSounds`).
  `command_set_voice_volume` 0x8300e0 sets `_evoicesoundgroup`, `_emenuvoicegroup` and `_eprocessedvoicegroup`
  (members +0x44 = `ProcessorVoiceGroup` in `Sound.fragment`), so enemy voices follow the Voice option.
  `VoiceEnemies` itself (found by name under the master group) is only set to 1.0 or the damp factor
  (`StateActive` 0x829f70, `command_damp` 0x83104a).
- Subtitles: §15 "Text and subtitles".
