# Engine constants from the decompilation

What the Kapow engine of *Watchmen: The End Is Nigh* does, read from the executables and the
PhysX DLLs, measured on the shipped files and on captures, and what the toolkit does with it.
Each constant is listed once, with its value, where it lives and its evidence.

This file is the index. The text is in [`engine/`](engine/), one file per section; the lists below
are the headings of each file, so a reference such as `ENGINE_CONSTANTS.md` "DCC joint" or §9
is found here first. `grep -rn 0x6574cd docs/engine/` finds an address.

Addresses are in `KapowMultiDEDRM.exe` (Part 2 PC, image base 0x400000) unless a line names
another image: `PhysXCore.dll` (PhysX 2.8.1.1, image base 0x10000000, addresses `0x10……`),
`NxCharacter.dll` 2.8.1.6, the Xbox 360 Part 2 image (`0x82……`), the PS3 Part 2 ELF, the
Xbox 360 Part 1 image `default.pe` (`0x828…`; it resolves only when read as a memory image,
file offset = RVA, address − image base 0x82000000; mapping it through its section table gives
other bytes).

Evidence tags: **read** / [code] = read from the decompiled or disassembled code; **data** /
[measured] = measured on the shipped files, on captured palettes or on a D3D9 trace;
**bytecode** = read from shader instructions; **inferred** = fits the evidence but was not
read; **not established** = unknown. "impl" marks a fact found while implementing the toolkit
and not in a research report. Where a count was taken, the corpus is named.

The research reports with the full evidence trail are in `docs/re/`; [`re/README.md`](re/README.md)
lists every one with what it establishes and what was corrected afterwards. The consumer-facing
rules are in the format and `*_META.md` documents ([`INDEX.md`](INDEX.md)). Counts marked Part 2 PC
were reproduced on the full extract and on `game.naz` (all six levels, seven blocks, the
26-character export).

## 1. Decompilation sources and tooling

[`engine/01_decompilation.md`](engine/01_decompilation.md)

- The Ghidra dump (`tools/ghidra/`)
- Byte-scan workflow
- PS3 PPU vector idioms (the PS3 Part 2 executable)
- Ruled out

## 2. Name hash, registration and enums

[`engine/02_names_and_registration.md`](engine/02_names_and_registration.md)

- Name hash (`re/names.md`)
- Command and native message signatures
- Registration functions (`re/names.md`; `watchmen gendata regdump`)
- Enum registration (`re/enums.md`)
- Fragment property keys

## 3. Script runtime, frame and clocks

[`engine/03_script_runtime.md`](engine/03_script_runtime.md)

- Command dispatch
- RNG
- Frame, clocks and the native update
- Global objects [code; the reading functions are not listed]
- Script database
- `MasterSceneCtrl.StateActivateScene` (0x7a63b2)

## 4. Animation clips

[`engine/04_animation_clips.md`](engine/04_animation_clips.md)

- `.animation` header [measured: 1185/1185 files, zero mismatches]
- Sampler [code]
- Playback rate [code]
- Toolkit: baking
- Track types and constant positions [code]
- Bone name lookup and track binding [code + measured]
- Twist bones: per-frame alignment (0x5958f5, pairs 0x545019) [code + measured]
- Layers and the layer mix [code]

## 5. Animation state machine (AnimationCtrlWM / AnimationStateGroupWM)

[`engine/05_animation_state_machine.md`](engine/05_animation_state_machine.md)

- Classes, method table and handlers [code]
- Record offsets (`re/pages.md`, `re/sync.md`) [code]
- Owners and criteria [impl]
- AnimationCriteriaMet (0x5c5781) [code]
- State selection and transitions [code]
- Pages (`re/pages.md`) [code]
- EvaluateTransitions 0x5cbbc2 and overlay pages [code]
- Blend nodes [code + data]
- Events (`re/events.md`) [code]
- Toolkit: `wlib/anim_state_machine.py`
- Ruled out

## 6. Paired animations: master and slave (`re/placement.md`, `re/events.md`)

[`engine/06_paired_animations.md`](engine/06_paired_animations.md)

- Handshake [code]
- Placement [code]
- DCC joint [code; constants from exe bytes]
- Heading constants of `StateActive` [code; constants from exe bytes]
- Event cases 23, 38, 70 and the footstep block [code; constants from exe bytes]

## 7. The face system

[`engine/07_face.md`](engine/07_face.md)

- The head is a second character [code + data]
- What drives the face class [code]
- The face classes [data]
- Toolkit: face tracks
- Ruled out

## 8. Characters: outfits, weapons, LOD

[`engine/08_characters.md`](engine/08_characters.md)

- Which outfit a character gets [code + data]
- Which weapon [code + data]
- Character LOD [code]
- Skeleton binds and head rigs (toolkit)

## 9. Jiggle (CharacterAddonCtrl + PhysX NxD6Joint)

[`engine/09_jiggle.md`](engine/09_jiggle.md)

- File constants [code + data]
- Addon setup (FUN_006574cd = 0x6574cd) [code]
- Update per frame (FUN_006563a0 = 0x6563a0) [code]
- What PhysX does with the joint (`re/physx_d6.md`) [code, `PhysXCore.dll`]
- Capture facts [measured]
- Which characters get the addon controller [measured]
- Toolkit: `wlib/jiggle_d6.py`
- Not established
- Ruled out

## 10. Ragdoll, character controller, PhysX scenes

[`engine/10_ragdoll_and_physics.md`](engine/10_ragdoll_and_physics.md)

- PhysX scenes [code]
- Ragdoll [code + data]
- Character controller [code; `NxCharacter.dll` 2.8.1.6]

## 11. Combat, damage and AI

[`engine/11_combat_and_ai.md`](engine/11_combat_and_ai.md)

- Combat
- Damage
- Enemy AI, spawning, groups
- Partner AI (COMBAT_META.md, `combat.rules.partner_ai`)
- AIBrainNode and the Kynapse bridge
- Navigation data (NAV_DATA.md, `wlib/nav_data.py`)

## 12. Cameras, effects and particles

[`engine/12_cameras_effects_particles.md`](engine/12_cameras_effects_particles.md)

- Finisher camera cuts
- Damage effects
- Gameplay cameras (FX_META.md "Gameplay cameras", `fx.camera.gameplay`)
- Particles (PARTICLE_FORMAT.md, `wlib/particle_asset.py`)

## 13. Renderer, materials and texture sheets

[`engine/13_renderer.md`](engine/13_renderer.md)

- Device and frame [code + measured]
- Lighting equation [bytecode + code]
- Render lists, alpha and blend states [code + data]
- Vertex colour (`re/vcolor.md`)
- Tangent frame, culling and winding (`re/vcolor.md`)
- Handedness: view, projection, cull (`re/frame_and_pair_height.md`) [code + measured]
- PC `ATI2` normal maps store Y first [data + bytecode + render test]
- How a model's textures are resolved [code + data]
- Texture sheets [code + data]
- Light node [code; constants from exe bytes]

## 14. Audio

[`engine/14_audio.md`](engine/14_audio.md)

- Audio path
- SoundSlot (registration 0x4da99c, constructor 0x4d08af, property filter 0x4d654e)
- SoundSystemNode (registration 0x4caea5, constructor 0x44a22d)
- SoundEffectDefinitionNode (registration 0x4d6c5e)
- Streams, music, packages, triggers, options

## 15. File formats

[`engine/15_file_formats.md`](engine/15_file_formats.md)

- Archives and loading (KAPOW_NAZ_FORMAT.md §1.1, §2.4) [code + data]
- Block header and directory (`block_h_z`) [code + data]
- Asset header blob [code + data]
- Texture header [code]
- ModelRes: vertex declarations, header, stream [code + data]
- Node collision volumes and the third list (`re/skeleton_blobs.md`) [code + data]
- The ModelRes header of the stand-alone Part 1 [code + data]
- Console model streams [data]
- `.sequence` [code + data]
- `.pb` (kapow_props) [data]
- `.fragment`, levels, saves (FRAGMENT_FORMAT.md, LEVEL_META.md) [code + data]
- Text and subtitles (TEXT_ASSETS.md, `wlib/text_assets.py`) [code + data]
- Small asset formats (FORMATS_MISC.md) [code + data]
- Asset names and letter case [data + code]

## 16. Scene graph, levels and triggers

[`engine/16_scene_and_levels.md`](engine/16_scene_and_levels.md)

- Scene graph
- Track / TrackPoint, GeometryEffect, Wind, DecalManager (no instance in the level data)
- Trigger, use-trigger, waypoint and level-flow classes
