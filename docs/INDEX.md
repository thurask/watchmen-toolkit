# Documentation index

Reading order for someone new to the codebase. Each document describes the current state of
what it documents; the evidence behind a statement is tagged in place (read from code,
measured on the files, inferred, not established). Changes between releases are in
[`../CHANGELOG.md`](../CHANGELOG.md).

## 1. [KAPOW_NAZ_FORMAT.md](KAPOW_NAZ_FORMAT.md) — the archive
The `.naz` container and the Kapow block, from the bytes. §1 the obfuscated-ZIP layout, zlib
framing and the naz→zip mapping, and what the engine does with an archive (§1.1). §2 the
`.block_h_z` / `.block_s_z` header+stream pair: the 400-byte block header with its version
signature at 32, the directory record, the stream-binding rule, compression by asset type,
loading rules, stream sets and Part 1's stream-only blocks, the trailing blob and the memory
budgets (§2.4). §3 the per-asset property-bag header, the byte order a header states and the
untyped property-record layout of the standalone Part 1. §4 the Texture asset: header body,
image descriptor, console texture header, Xbox 360 format 8 and the cube map storage of the
three platforms (§4.2), layer sizing and decoding, the channel order of PC `ATI2` normal maps
(Y block first), the material switches (`sheet.json`, §4.6) and how the GLB material is built
from a sheet, texture sheets in full (§4.7: uniqueID, layer overrides, per-sheet switches, the
blend enum) and the fragment property that selects them (`textureSheetsDescription`). §5 the
recipe of a clean extractor, §6 the engine function reference, §6b the ModelRes header and
stream (console streams, vertex fields with vertex colour, tangent and bitangent, the
articulated-body (ragdoll) section, the stand-alone Part 1 header, part transforms, submesh
fields, occluder buffers and LOD distances), §7 the status of the wider format, §8 the
multi-track layout of music streams.

## 2. [WATCHMEN_EXTRACTION_MASTER.md](WATCHMEN_EXTRACTION_MASTER.md) — the overview
The index of the extraction pipeline: a status board per subsystem, the file map, and one
section per layer (archive, block, property-bag header, models, textures, audio, the
StreamBuffer serialization primitives, the decompilation corpus, how to run things, workflow,
gotchas) that says which document holds the authoritative layout — the byte layouts
themselves are in KAPOW_NAZ_FORMAT.md — and keeps the facts that live nowhere else: the
verification counts and the memory-dump cross-check, **§13** Part 1 support (loose-file
trees, WM06 16-byte property records), **§14** console support (X360/PS3: big-endian
payloads, XMA2/MP3 audio segment chains, PS3 texture segments, X360 tiling/untiling, packed
mip tails), **§15** the Part 1 console extraction and the 3-way PC/PS3/X360 audit
(scorecard, accepted residuals, ops patterns for long jobs), **§16** reconstructed content
and export fixes.

## 3. [FRAGMENT_FORMAT.md](FRAGMENT_FORMAT.md) — level/character data
The `.fragment` / `.scene` property-bag: the stream grammar (type records and instances in
one chunked stream), the file header (version, singleton, name, reapplyable, typed), the
value sizes by type, the key hash (CRC32 0x04C11DB7 over the name's bytes `& 0xDF` — not
upper-case; `name_hash` in `wlib/kapow_props.py`), entity references as the engine resolves
them (singleton index, host levels, scope search), which registered properties a fragment
stores, the transform keys, the sections of `.fragment.json` (built from the exact parse),
exact float32 output (`float_values`), the refused type guesses, the seven Part 1 keys (all
seven spellings are entries of the Part 1 `database.bin`; the `inferred_names` marker is
unused but kept), and the Bordello spawn and camera maps as a worked example. The lossless
parser is `wlib/kapow_fragment.py`.

## 4. [FORMATS_MISC.md](FORMATS_MISC.md) — the small formats
The Kapow property hash and the universal property-bag record (typed and untyped layouts),
then `.grass`, `.detailmesh` (with its `.stream`), `.pb`, `.font`, `.terrain` (header,
stream, vertex layouts, the height field, the exported maps and GLB), `.terraincoloringasset`,
`.scene`, the `.sequence` engine grammar (loop mode, action track, `hosts_up` entity paths,
target kinds, interpolators), the collision volumes and particle emission surfaces
(`MeshParticleData`) in a `.model` node tail, the `sound` asset header on PC, Xbox 360 and
PS3 (and how the game plays MS-ADPCM), the `.pb` pivot book, the PS3 shader archive, and the
JSON emitters in `wlib/kapow_json.py` (`export` also writes the font atlas, the terrain maps
and the terrain GLB; `undecoded` reads the markers of a JSON that is not a complete decode).
`.particle` has its own document:

## 4a. [PARTICLE_FORMAT.md](PARTICLE_FORMAT.md) — particle systems
The engine's `.particle` grammar (format `kapow-particle/2`): system, types and their
affector / spawner / initializer lists, the untyped Part 1 PC / X360 record layout, all 28
classes with every property (hash, type, constructor default, offset, meaning), enums,
gradients, what the simulation and the renderer do with the parameters, the JSON tree and the
generic property-bag walk beside it, and the `watchmen particlemeta` command with its
`index.json` (`watchmen-particle-meta/1`).

## 5. [ENGINE_CONSTANTS.md](ENGINE_CONSTANTS.md) and [engine/](engine/) — the engine
`ENGINE_CONSTANTS.md` is a short index of headings; the text is one file per section in `engine/`.
Read the index, then the one section needed.

What the Kapow engine does, read from the executables and the PhysX DLLs, measured on the
shipped files and on captures, and what the toolkit does with it; each constant listed once
with its value, where it lives and its evidence. By topic: §1 the decompilation sources and
tooling, §2 name hash, registration and enums, §3 script runtime, frame and clocks, §4
animation clips (quat/10000, POSITION/1000, the frame-rate scale), §5 the animation state
machine and overlay pages, §6 paired animations (master and slave), §7 the face system (how
the head is attached, what drives its animation class), §8 characters: outfits, weapons, LOD
(which outfit a character gets, 0x66ca15; which weapon, 0x694378), §9 jiggle (PhysX NxD6Joint
soft limits and what PhysX does with the joint per step), §10 ragdoll, character controller
and PhysX scenes, §11 combat, damage and AI, §12 cameras, effects and particles, §13 renderer,
materials and texture sheets (the frame's passes, the lighting equation the materials are
derived from, how a mesh finds its sheet and its layers, the render state of each blend type,
what the shaders do with the vertex colour and the tangent frame, the `ATI2` channel order),
§14 audio (the path from a game event to the speaker), §15 file formats (skeleton rest poses,
the file-only bind construction Rb = conjugated FK, asset names and letter case), §16 scene
graph, levels and triggers.

## 6. [ANIMATION_META.md](ANIMATION_META.md) — states, events, transitions, pairs
Format 2 of the `anim_meta.json` sidecar and the `extras` embedded in the character GLBs:
every state with its criteria, speed and events (trigger kind and real time), transitions
with sync markers, layers, which clip plays against which (from the game's `Master of`
table), where the partner stands and when it is anchored and released, the bone names and
parents, the coordinate conventions, "Outfits and weapons in the GLB" (the `parts` record,
`weapon_use`) and "The face block": the face classes, which face state the game shows during
which body state or pair, and how the character GLBs carry it. The three additive blocks
(`face_format`, `combat_format`, `fx_format`) each have their own marker.

**Coordinate frame.** GLBs, OBJs and the data given in their frame are true-handed by
default (x = −engine x; marker `coordinate_frame: "right-handed-true"`); `--frame mirrored`
writes the engine's left-handed numbers (the layout of releases before 1.4.0), and a file
without the marker is in that frame. The rules are in README.md "Coordinate frame" and
ANIMATION_META.md "Coordinate conventions"; LEVEL_META.md, NAV_DATA.md, RAGDOLL_RIG.md and
FX_META.md say which of their values follow the GLBs and which stay in engine coordinates;
the code is `wlib/frame.py`.

## 6a. [RAGDOLL_RIG.md](RAGDOLL_RIG.md) — the exported ragdoll
What `<Variant>.ragdoll.json` and the `ragdoll` helper nodes of a character GLB contain:
bodies, shapes with their three size records, D6 joints and limits, cloths, units and frames,
the platforms, the Blender axis mapping and settings that work for a rigid-body setup, what
the game does with the rig at run time (going limp, get-up failure, corpse settle).

## 6b. [SOUND_META.md](SOUND_META.md) — what the game plays
`sound_meta.json`: sound definitions and their variation rules, the sound, speech and
footstep events of every animation state with times and durations, footsteps by character
type and surface, attack and hit sounds, speak groups and voices with their subtitle keys,
music setups with cue-driven state changes, and the engine rules (speak blocking, voice
limits, listeners, obstruction, zones, pitch, equalizer, attenuation, volume taper, Doppler).

## 6c. [FX_META.md](FX_META.md) — effects, camera cuts, rumble
Event payloads, the per-state `fx` section, pair camera cuts (the finisher and counter
cameras are procedural, there are no camera tracks), the effect database and the
damage-effect rule, weapons, character attachments, the cut placement rule and the camera rig,
the gameplay cameras; what of it a character GLB carries.

## 6d. [COMBAT_META.md](COMBAT_META.md) — combat rules as data
The `combat` block of `anim_meta.json` (`combat_format`): per attack state the attack class,
damage, timings, reach, damage pose and defender options; per pair the trigger rule and
damage; the combo databases, CharacterDefs, AI reaction tables with the effective damage
modifier, the partner AI, the Underboss of Part 1, the achievements, and the fixed rules (hit
damage and its receiving side, ragdoll contact damage for throws, area attacks, sweep
stepping, bull rush, attack permission) with the script handlers and exe constants they were
read from.

## 6e. [LEVEL_META.md](LEVEL_META.md) — levels and save files
`watchmen levelmeta`: one `<level>.level.json` per level with the fragment tree and world
transforms, character / model / volume placements with their glTF node transforms, the
condition / action graph, checkpoints, camera tours, movies (with their subtitle tables),
path objects and their link by id to the navigation data, what is fixed about each
placement's model and weapon, AI start state, combat presets, cube maps per culling area,
renderer flags of model nodes, lights, waypoints, culling groups and stream blocks, where
each terrain is placed (`files.terrain`), the hero models, the host-offset copies, and the
Blender importer `tools/blender_import_level.py`. `watchmen savemeta`: `.kpw` save files.

## 6f. [TEXT_ASSETS.md](TEXT_ASSETS.md) — text and subtitles
The `text/` folder of an extract (every text table in five languages, raw, JSON and CSV),
the `textRes` format and its markup, the language slots and how each platform picks one, how
a playing sound finds its subtitle (the wave's file name) and when the line is shown, the
cutscene subtitle tables of each movie, the TextBox layout rules and the `%N` parameter and
sender tables, and the `textmeta` table that joins strings, waves, speak lines and movies.

## 6g. [NAV_DATA.md](NAV_DATA.md) — navigation mesh and graph
The Kynapse path data (`.hpd`) and world definition (`.aipathdata`), byte by byte, the `nav/`
folder (`<Level>.nav.json`, `<Level>.nav.glb`), the coordinate space, the 1 m height of the
data above the ground, the generation stamp, how a path-object id names a level node, the
values the engine overrides at run time, the AI sight rule and the mesh-link gate.

## 6h. [SCRIPT_DATABASE.md](SCRIPT_DATABASE.md) — the script name database
`database.bin`: layout, the four retail files, what its names look like, how it compares
with the toolkit's name tables, the seven Part 1 keys. `watchmen scriptdb`.

## 6i. [BUILTINS.md](BUILTINS.md) — the builtin script module
The 123 functions and 19 properties scripts can call without a node, their calling
convention, type codes, stubs, enums, the differences in other builds, and which builtins the
game's scripts call.

## 6j. [MATERIAL_COMPARISON.md](MATERIAL_COMPARISON.md) — exported materials beside captured frames
One measurement: the engine's lighting equation and the exported GLB materials rendered next
to three captured game frames, the per-material differences, what follows for a comparison,
and the open proposals with their verdicts.

## 7. [re/](re/README.md) — research reports
The decompilation reports with their tables: `events.md`, `placement.md`, `sync.md`,
`enums.md`, `pages.md`, `skeleton_blobs.md`, `jiggle.md`, `formats.md`, `names.md`,
`physx_d6.md` (the PhysX 2.8.1 solver's treatment of the jiggle joint, read from
`PhysXCore.dll`), `vcolor.md` (vertex colour, tangent frame and winding, read from the shader
bytecode), the script layer (`wp0_script_names.md`), the renderer (`wp1_renderer.md`),
ragdolls and the PhysX layer (`wp2_physics.md`, with `wp2_ragdoll_rigs.json`), combat rules
(`wp3_combat.md`), enemy AI (`wp4_ai.md`), the runtime core and level flow
(`wp5_runtime.md`), audio (`wp6_audio.md`), effects / camera / HUD (`wp7_fx_camera_hud.md`),
which finisher plays and where finishers can be changed (`finisher_selection.md`,
`finisher_opportunity.md`), the outfit copy at spawn (`outfit_mix.md`), handedness on the six
sets and the partner's height (`frame_and_pair_height.md`), the character capsule and the ragdoll
switch (`controller_and_ragdoll_switch.md`),
the audit that started them (`dominatrix_audit.md`) and the face system (`face.md`), with
their JSON tables. `re/README.md` says what each establishes, at what evidence level, which
statements were corrected afterwards — by the implementation and by the later reports — and
the coverage of the executable. The lifted script corpus those reports read is research
output outside the toolkit; its second version (builtin calls by name, the task flags named,
typed format calls) is kept on the project PC under
`ghidra_kapow_out\engine\script_lifted_v2`, the third (every registered handler as C text,
native members named from their accessors) under `ghidra_kapow_out\engine\script_lifted_v3`.

## 8. [../tools/ghidra/](../tools/ghidra/README.md) — Ghidra scripts
Define the registered command handlers, repair the functions truncated at `__EH_prolog`,
dump the decompilation. Needed only to read the executable, not to extract assets. Its last
section describes research tooling kept outside the toolkit, on the project PC under
`ghidra_kapow_out\`: `engine\gap_sweep` (the code between the dumped functions of the PC
executable: 16,309 more functions, 28 of them registered command handlers), `ps3_p2\lang_cell`
(the three Cell VMX instructions Ghidra lacks, for the PS3 executable), `x360_p2\lang_vmx128`
(a Ghidra language for the Xbox 360 executables, VMX128), `engine\dump_v5` (the merged dump of
the PC executable, 35,542 functions: the 19,233 dumped ones, 21 of them with their cut tails
restored, and the 16,309 of the gap sweep; with call references, exact body ranges and the
lookup scripts `fn.py`, `hh.py` and `xdis.py`), `engine\script_lifted_v3` (the lifted script
corpus, third version), the console dumps `x360_p2\dump_vmx128` (Xbox 360 Part 2, decompiled
with VMX128) and `ps3_p2\dump_cell` (PS3 Part 2, decompiled with the Cell instructions), each
with its table of registered commands joined to the PC registry, and
`engine\engine_notes\step7_2026-10-07` (the per-function coverage table behind the figures of
`re/README.md`). They are needed only to read the executables.

## Code map

| Area | Module |
|---|---|
| CLI | `wlib/cli.py` (`cli`, `main`; `watchmen` / `watchmen-kapow` after an install, `python -m wlib`); `watchmen.py` in the toolkit folder is a shim that calls it from a checkout |
| Facade (import this) | `wlib/watchmenlib.py` |
| Extract driver | `wlib/extract_driver.py` (`main`: parse the `extract` command line, run it; `ExtractOptions`: the options, `from_args`, `options_of_run` (`--rig`, `--frame`, `--names` and `--json-floats` over the options in force), `load_glb`; `ExtractRun`: one run, one method per pass: `plan` (pass 1), `blocks`, `stream_set_report`, `music`, `sounds`, `console_music`, `skeletons`, `models`, `text`, `nav`, `summary` (exit code), `run`; `BlockPlan`, `AudioQueue`, `RunReport`; `ModelSpool`; `BLOCK_CACHE_BYTES`). The extractor is the driver plus the modules in the rows below (`extract_log`, `byte_reader`, `extract_paths`, `naz_archive`, `kapow_block`, `texture_header`, `texture_sheet`, `texture_decode`, `texture_carve`, `material_refs`, `model_header`, `model_mesh`, `obj_mtl`, `model_export`, `sound_header`, `audio_decode`); run on its own as `python wlib/extract_driver.py game.naz -o OUT`, or as `watchmen extract` |
| Fragment parser (lossless: parsed to the end, every stored value exact) | `wlib/kapow_fragment.py`; `wlib/f32json.py` writes a float32 as the shortest decimal that reads back as it (`--json-floats exact\|rounded`, `$WATCHMEN_JSON_FLOATS`) |
| Archive reading, one block at a time | `wlib/naz_archive.py` `block_plan`, `iter_blocks(naz, streams=)`, `naz_entries` / `loose_entries`, `naz_key`, `naz_read`, `inflate` / `max_inflate` (the inflate ceiling, `$WATCHMEN_MAX_INFLATE`); `wlib/extract_driver.py` `ModelSpool` |
| Block header, directory and assets | `wlib/kapow_block.py` (`parse_block_header`, `parse_block_toc`, `parse_block_trailer`; `detect_block_order`, `Toc.order` (the block's byte order on every directory entry); `extract_block`, `maybe_inflate`, `standalone_preamble` / `inflate_standalone`, `STANDALONE_SIGNATURES`; `asset_type_name`, `asset_class`, `header_order`; `language_slot`, `BLOCK_LANGUAGE_NAMES`; `prop_walk`, `propbag_end`) |
| Texture header | `wlib/texture_header.py` (`TEX_FMT` / `TEX_ENUMS`; the exact reader `read_texture_header` on `ByteReader` (`TextureHeaderError`; `parse_texture_frames` returns `None` where it raises), the 29-byte descriptor `read_descriptor` / `descriptor_ok`, a layer's stored length by platform `layer_bytes`; `plan_texture_layers`, `chain_bytes` / `chain_bytes_exact`; `texture_alpha_flag`; `TEXTURE_SLOTS`, `TEXTURE_SLOT_LABELS`, `TEXTURE_LAYER_SLOTS`, `texture_layer_label`, `CUBE_FACE_ORDER`, `texture_frame_ms`; `source_name`) |
| Texture sheets (material switches) | `wlib/texture_sheet.py` (`TEXTURE_SHEET_PROPS`, `SHEET_PROPERTIES`, `SHEET_RENDER_TYPES`; `texture_sheet`, `texture_sheets`, `select_sheet`, `first_sheet`; `sheet_blend`, `blend_layer_image`, `blend_material`; `extract_specular`; `sheet.json`: `write_sheet_json`, `read_sheet_json`, `mark_texture_decode` / `TEXTURE_DECODE_KEY`, `mark_stored_name`) |
| Texture pixels | `wlib/texture_decode.py` (`make_dds`, `mip_chain_size`; `decode_dxt_base`, `decode_bc5_base`, `ati2_xy` (the PC `ATI2` channel order), `normal_to_png`; `decode_one_layer`; Xbox 360 `xg2d_offset`, `bswap16`, `x360_layer_bytes`, `x360_base_level`; PS3 `ps3_segments`, `rsx_unswizzle`, `ps3_layer_image`; `layer_image`, the top mip of one descriptor's layer on any platform) |
| Texture assets to PNG | `wlib/texture_carve.py` (`carve_texture`: the planned layers as PNGs with `sheet.json` / `spec.txt`; `carve_texture_console`; `PC_CUBE_LEVEL_MAJOR`) |
| Material references of a model | `wlib/material_refs.py` (`extract_materials`: one `TexRef` per render submesh from the ModelRes material list; `texture_ref`, `texture_key`; `material_stem`) |
| Model header | `wlib/model_header.py` (`parse_model_header(layout=)`, `MODEL_LAYOUTS`, `model_header_layout_hint`; `read_meshbuffer`, `index_triangles`, `PRIMITIVE_NAMES`; `VERTEX_STRIDES` / `VERTEX_FORMATS`, `CONSOLE_VERTEX_STRIDES` / `CONSOLE_VERTEX_FORMATS`; `model_stream_layout`; `model_property_bag`, `model_lod_info`, `check_lod` / `model_lod_arg`; `model_surfaces`; `select_model_buffers`, `BUFFER_KINDS`; `model_part_transforms`, `apply_part_transform`) |
| Model mesh | `wlib/model_mesh.py` (`decode_model_mesh(part_space=)`, `decode_mesh_vertices`, `decode_vertex_attributes`, `gltf_tangents`, `half_to_float`; `no_mesh_reason`; `console_platform_of` / `set_console_platform` / `detect_console_platform` / `console_platform_for` (`WATCHMEN_CONSOLE`), `console_color_order`, `CONSOLE_COLOR_ORDERS`; `LASH_RESTORE`, `lash_strips`, `lash_restored_uvs`, `lash_is_restored`) |
| Models as OBJ + MTL | `wlib/obj_mtl.py` (`write_obj_mtl`; `TextureIndex` / `build_texture_index` / `resolve_texture`: textures by the asset path the model stores; `sheet_layer_dirs`, `find_layer`; `unique_material_names`; `mtl_no_highlight`, `mtl_const_roughness`, `mtl_ns_of_roughness`; `materials_mode`) |
| One model asset to files | `wlib/model_export.py` (`decode_model(status=)`: OBJ + MTL, and a GLB with `--glb`; the `status` dict says why a model has no GLB; `model_meta`: `<name>.model.json`; `GlbOptions` / `glb_options`: the `--glb` switches, passed as `decode_model(glb=)`) |
| Sound and music-stream headers | `wlib/sound_header.py` (`sfx_info`, `adpcm_layout`, `mp3_frame_stats`; `media_tracks_pc`, `media_track_name`, `media_tracks_console`, `console_media_parse`, `xma_frame_count`; `media_meta_from_header`, `media_desc_from_header`) |
| Audio assets to files | `wlib/audio_decode.py` (music streams as Ogg Vorbis per track: `decode_audio`, `decode_audio_tracks`, `audio_packets`, `ogg_from_packets`, `vorbis_blockflags`, `OGG_PAGE_BYTES`; console streams: `decode_console_audio`, `decode_sfx_console`; sounds as WAV: `decode_sfx`, `adpcm_mono`, `adpcm_predict`, `ADPCM_COEF_PAIRS`, `write_wav`) |
| Extract log and the header reader | `wlib/extract_log.py` (`is_warning_line`, `extract_logger`; `warn` for helpers without a log argument, through the run's log between `push` and `pop`), `wlib/byte_reader.py` (`ByteReader`, the bounds-checked reader of the model header; `ReadError`, a `ValueError`, the base of the reading modules' typed errors `naz_archive.ArchiveError`, `kapow_block.BlockError`, `texture_header.TextureHeaderError`, `model_header.ModelHeaderError`, `sound_header.SoundHeaderError`) |
| Output names and paths of `extract` | `wlib/extract_paths.py` (`OutputNames`: one output per asset name; `standalone_output_name`; `safe` / `out_rel`: archive entry names as paths under the output folder; `names_module`: `canonical_names`, imported on first use) |
| Name hash (`name_hash`) + prop-bag JSON | `wlib/kapow_props.py`, `wlib/kapow_json.py` |
| Skeleton/mesh decode | `wlib/parse_model_nodes.py` (the node decoder), `wlib/extract_skeletons.py`, `wlib/skeleton_records.py` (node collision volumes; byte-order aware) |
| File-only binds | `wlib/build_bind_file.py` |
| Clip → palette baker (engine-exact) | `wlib/bake_v4.py` |
| Character mesh pieces | `wlib/mesh_loader.py` (the one loader of every character path): `load_submeshes` reads each render buffer where the model header puts it (`model_mesh.decode_model_mesh`; strips as strips), with the texture its record names, and notes a model that does not read (`char_lib.note_model_dropped`); `palette_remap` (the rotate-by-one palette, names without a bind slot logged), `remap_skin` (an influence outside the palette is dropped, not clamped) |
| Character GLBs | `wlib/variant_glb.py`, `wlib/char_lib.py`, `wlib/characters_export.py`, `wlib/rig_glb.py` (`extract --glb`). Both writers put NORMAL, TANGENT and COLOR_0 into the GLBs and reverse the winding to match; `--no-vertex-attrs` (character commands also `WATCHMEN_VERTEX_ATTRS=0`) writes GLBs without them (the attribute set of releases before 1.4.0). `rig_glb.material_alpha`, `linear_vertex_colors`, `gltf_normal_png`; `variant_glb.Part`, `buffer_vertex_attrs`, `VariantGlb` (one `write_glb` call: `build` then `glb`, one method per block of the file); `wlib/gltf_build.py` (`GltfDoc`: the document, its packer, `add_trs` for one node's rotation + translation channels, `add_skinned_primitive`, `finish`) |
| Faces | `wlib/face_rule.py` (the game's rule: face classes, inputs per body state, face tracks, idle entry (`idle_entry`), `clip_mix`, track choice per clip, the head a variant gets, texture sheets; `--face-rule engine|legacy`, `--no-face-idle`), `wlib/face_export.py` (`watchmen faces`), `wlib/face_synth.py` (pose blending; the name-based pose of `--face-rule legacy`) |
| Jiggle | `wlib/jiggle_d6.py` (`apply_jiggle(…, model=…, loop=…)`: `"solver"`, the default, which steps PhysX's soft swing-limit row with the file constants only — class `SoftLimitJoint` — and bakes looping clips as a closed lap; `"pivot"`, the engine-geometry model with capture-fitted constants; `"pinned"`, file constants through a softening formula (the jiggle of releases before 1.4.0); `--jiggle-model solver|pivot|pinned` on `characters` / `char`), `wlib/exact_math.py` (the solver's trigonometry, nearest rotation and sums in plain float arithmetic, bit-identical on every platform) |
| State machine | `wlib/anim_state_machine.py` (loader, the engine's rules, `slot_clip` = the clip a slot plays, interpreter; `python3 -m wlib.anim_state_machine FRAG.json [--seed N]`) |
| Which file a clip name means | `wlib/clip_index.py` (names stored in more than one folder; used by `anim_meta`, `char`, `characters`) |
| Pairs, placement, events, skeleton tables | `wlib/anim_meta.py` (`watchmen animmeta`; see [ANIMATION_META.md](ANIMATION_META.md)) |
| Combat rules | `wlib/combat_meta.py` (the `combat` block of `anim_meta.json`; `python3 -m wlib.combat_meta ANIM_META.json` prints the totals; see [COMBAT_META.md](COMBAT_META.md)) |
| Effects, camera cuts, rumble | `wlib/fx_meta.py` (`watchmen fxmeta`; `cut_camera`, `halfbell`, `blend_real_s`, `damage_slots`, `resolve_slots`, `character_attachments`; see [FX_META.md](FX_META.md)) |
| Levels, save files | `wlib/level_meta.py` (`watchmen levelmeta`, `savemeta`; `link_nav`; see [LEVEL_META.md](LEVEL_META.md)) |
| Text and subtitles | `wlib/text_assets.py` (`watchmen text`, `textmeta`; `extract` writes `text/`; see [TEXT_ASSETS.md](TEXT_ASSETS.md)) |
| Particle systems | `wlib/particle_asset.py` (`parse`, `build`, `values`; the extractor's `.particle.json`), `wlib/particle_meta.py` (`watchmen particlemeta`: all files plus an index); see [PARTICLE_FORMAT.md](PARTICLE_FORMAT.md) |
| Asset names | `wlib/canonical_names.py` (+ `canonical_names.json`: the one spelling of the 41 asset paths whose letter case differs between the six sets; `--names canonical|stored`; `extract` writes `_canonical_names.json`; `ExportIndex`, `resolve`, `respell_export`: the strings of a table that name an exported file, spelled as the file is written; see "Asset names and letter case" in [ENGINE_CONSTANTS.md](ENGINE_CONSTANTS.md)) |
| Navigation data | `wlib/nav_data.py` (`watchmen navmeta`; `extract` writes `nav/`; see [NAV_DATA.md](NAV_DATA.md)) |
| Script name database | `wlib/script_database.py` (`watchmen scriptdb`; see [SCRIPT_DATABASE.md](SCRIPT_DATABASE.md)) |
| Builtin script module | `wlib/script_builtins.py` (+ `builtins.json`; see [BUILTINS.md](BUILTINS.md)) |
| Level grade | `wlib/materials.py` `level_grades` (`watchmen grademeta`; `PLATFORM_ADJUSTMENT`, `grade_adjustment`) |
| Alpha mode of a material | `wlib/materials.py` `alpha`, `texture_has_alpha`; `wlib/rig_glb.py` `material_alpha`; `texture_header.texture_alpha_flag` (`sheet.json` `textureHasAlpha`), `texture_sheet.sheet_blend` |
| Is a folder an extract output | `wlib/extract_out.py` (`require`: the test the EXTRACT_OUT commands make first) |
| Options of a run | `wlib/run_options.py` (`RunOptions`: every `WATCHMEN_*` option, read once per command from its switches and the variables, `read`; `running`, `current`; `raw(variable)`, what every module that follows an option calls: the run's text, or the environment's outside a run). `watchmen.main` builds it after `parse_options`, `extract_driver.main` puts its own four switches over it. Pinned per command, switch and variable by `tests/test_run_options_paths.py` |
| State of a run | `wlib/run_state.py` (`RunState`, `of(kind)`): what the modules load and note between calls belongs to the run `run_options.running` starts, and is gone when it ends; a run inside a run shares it; outside a run one state lives as long as the process. Held there: the bind and gauge of the baker (`bake_v4.Bind`, `bind_state`), the texture indexes, layer cache and dropped pieces and palette names of `char_lib` (`Loaded`, `loaded`), the logged palette notes of `mesh_loader` (`Notes`), the folder spellings and the extract in progress of `canonical_names` (`Spellings`, `spellings`), the weapon collections, fragment nodes and texture sheets of `characters_export` (`Loaded`, `loaded`), the attachment tables of `fx_meta` (`Attachments`), the parsed fragment files of `kapow_json` (`Fragments`), the pivot sheets and reapplyable fragments of `level_meta` (`Tables`), the console set and detected of `model_mesh` (`Console`, `console`), the buffer layouts of `variant_glb` (`Layouts`), the reported headers of `kapow_block.prop_walk` (`Notes`). Not run state: tables read once from the shipped data files, the open count of `kapow_json.tree_cache`, the log stack of `extract_log`. Two runs in one process: `tests/test_run_state.py` |
| Coordinate frame of the output | `wlib/frame.py` (`--frame true\|mirrored`, `$WATCHMEN_FRAME`; `reflect_gltf`, the scalar rules, the marker) |
| Engine serialization schema | `wlib/engine_schema.py` (+ `reg_dump.json` format 2, `command_signatures.json`; prop-names view derived at runtime) |
| Engine enum tables | `wlib/engine_enums.py` (+ `engine_enums.json`: 34 families, criteria variables, event semantics) |
| Data-table regeneration | `wlib/gen_data.py` (`watchmen gendata`; provenance of every shipped table in its docstring and README; `respell` applies the registered spellings of `registered_names.json` to the property dictionary; `add_dispatch` derives the command dispatch keys of `reg_dump.json`) |
| Small formats | `wlib/decode_sequence.py` (`.sequence`, engine grammar; `evaluate`, `play_position`) |
| Fonts, terrain, terrain colouring, detail mesh tail | `wlib/font_asset.py` (`parse`, `build`, `atlas_image`), `wlib/terrain_asset.py` (`parse`, `build`, `decode_stream`, `height_field`, `build_glb`; `coloring_*`; `detail_tail`); both read and write the texture descriptor with `texture_header.read_descriptor` / `pack_descriptor` and decode it with `texture_decode.layer_image` |
| Model header layouts, console streams | `wlib/model_header.py` (`parse_model_header(layout=)`, `MODEL_LAYOUTS`, `model_stream_layout`, `CONSOLE_VERTEX_STRIDES`), `wlib/model_mesh.py` (`console_color_order`, `CONSOLE_COLOR_ORDERS`, `console_platform_of` / `set_console_platform` / `detect_console_platform` / `console_platform_for` (`WATCHMEN_CONSOLE`)), `wlib/model_export.py` (`decode_model(status=)`: why a model has no GLB), `wlib/skeleton_records.py` (`read_property_records(layout=)`, the untyped records) |
| Multi-part models, texture layer slots, standalone files | `wlib/model_header.py` (`model_part_transforms`, `apply_part_transform`), `wlib/model_mesh.py` (`decode_model_mesh(part_space=)`), `wlib/texture_header.py` (`TEXTURE_SLOT_LABELS`, `TEXTURE_LAYER_SLOTS`, `CUBE_FACE_ORDER`, `texture_frame_ms`), `wlib/kapow_block.py` (`standalone_preamble`, `STANDALONE_SIGNATURES`), `wlib/extract_paths.py` (`standalone_output_name`); tests `test_multi_part_models`, `test_texture_layer_slots`, `test_sheet_opacity_and_glow`, `test_level_renderer_flags` |
| Archive walk | `naz_archive.iter_blocks` (one block at a time), `watchmenlib.grab_blocks` / `iter_blocks` (default archive); `mesh_loader.mesh_arrays` (a skinned model's pieces as one buffer) |
| Shared helpers | `wlib/wutil.py`: `read_bytes`, `default_naz`, `load_npz` (no pickle), `restricted_load` (plain-data pickle), the quaternion conventions, the GLB buffer packer, the Windows long-path form, `find_ci` (an asset path below an extracted tree without regard to letter case) |
| Exported materials beside captured frames (one measurement) | `docs/MATERIAL_COMPARISON.md` |
| Tests (no game files needed) | `tests/` — run `pytest` (2,713 tests; shared builders and fixtures in `conftest.py`, the jiggle rig in `jiggle_rig.py`, a level tree of made-up nodes in `level_tree.py`; `test_gltf_validator`, the Khronos validator over a GLB of every writer, runs when `WATCHMEN_GLTF_VALIDATOR` names it). By area: `test_rig_hierarchy`, `test_face_ride`, `test_mesh_loader`, `test_block_streaming`, `test_clip_resampling`, `test_json_floats`, `test_adpcm_and_ogg`, `test_header_scans`, `test_untrusted_input`, `test_command_line`, `test_character_export_and_carves`, `test_extract_end_to_end`, `test_error_notes_extractor`, `test_error_notes_tables`, `test_error_notes_characters`, `test_error_notes_parsers` and `test_mtl_ns_and_first_sheet` (the face rig riding the skeleton, the character mesh loader and the half floats, block-at-a-time reading and the inflate ceiling, clip resampling, exact JSON floats, MS-ADPCM against ffmpeg and Ogg paging, the header scans against their earlier implementation; `.npz` without pickle, plain-data pickles, CSV cells and output names; the command line; the character export, face attach, RSX unswizzle and texture carves; an end-to-end extract of a synthetic archive; the length checks and error notes of the Python 3.13 code; the MTL's plain `Ns` and the sky-pass light-layer opacity); `test_frame` and `test_frame_yaw_and_normals` (the coordinate frame, `--frame`: the true-handed output is the exact reflection of the mirrored one; the sense of the yaw numbers); `test_materials_no_highlight` (a material without a highlight is fully rough); `tests/test_skin_slots_and_material_pairing.py` (regressions, each verified to fail on the release before its fix); `test_names`, `test_formats_v2`, `test_phys_v2`, `test_interp_v2`, `test_anim_meta_v2`, `test_state_machine_rules`; `test_jiggle_solver`, `test_jiggle_default`, `test_vcolor`, `test_face_rule`, `test_texture_lookup`, `test_texture_sheets`, `test_parts_and_face2`, `test_outfits_integration`, `test_materials_v2`, `test_ragdoll_rig`, `test_audio_v2`, `test_cached_table_face_format`, `test_combat_meta`, `test_fx_meta`, `test_level_meta`, `test_text_assets`, `test_particle_asset`, `test_particlemeta`, `test_nav_data`, `test_feature_seams`, `test_twilight_lady_weapon`, `test_fullextract` and the engine rules' `test_combat_damage_rules`, `test_level_models_and_path_objects`, `test_blend_idle_and_pair_rules`, `test_parser_fields`, `test_alpha_and_grade_rules`, `test_table_revision_and_spellings` (`test_blend_idle_and_pair_rules`: the first-child blend rule, the random idle entry, the turned-master placement and the fixed cut camera; `test_table_revision_and_spellings`: the table revision and the registered spellings); for Parts 1 and 2 on all platforms, `test_console_characters` (header byte order, console parts and ragdoll, the `not_decoded` marker), `test_console_sound_headers` (PS3 / Xbox 360 sound headers, durations), `test_part1_streams_and_records` (stream sets, the untyped record layout), `test_fragment_json` (JSON sections from the exact parse, type guesses, Part 1 keys), `test_console_textures` (console texture header, DXT3A, cube maps), `test_output_names_and_sidecars` and `test_table_and_memo_reuse` (one output per name, loose-folder nav, `stable_uid`, cache keys) and `test_byte_order_and_record_layouts` (the seams between them); `test_raw_formats` (font, terrain, terrain colouring, detail mesh tail, scene), `test_part1_model_header` (the stand-alone Part 1 model header, untyped records, console streams and colour order), `test_not_decoded_reporting` (the not-decoded markers and summary lines, the `glb` marker, `inferred_names`, the block order) and `test_not_decoded_marker` (the reason text of the character `not_decoded` marker); `test_canonical_names` (one spelling for asset paths, folders and the strings of the tables, `--names`); `test_lash_restore` (the restored eyelash UVs and their mark, `WATCHMEN_NO_SYNTH`), `test_loose_file_names` (movie strings below `files/data/`, `asset_names` of the particle index), `test_sky_glow_opacity` (a sky light layer's opacity as `emissiveFactor`), `test_jiggle_determinism` (`exact_math` and the solver bake pinned by digest), `test_fragment_scan`, `test_tree_glob`, `test_mean_fsum`, `test_sound_event_lists`, `test_path_objects_unbound` and `test_file_handles` (no `open()` outside a `with`); `test_stale_bakes_and_stored_names` (the clip name scan and stale bakes, the clip families of `char`, `host_offset_copy` and the stored transform of level models, `code_names`, the movie strings of `text_meta.json`); `test_engine_rules` and `test_text_layout` (rules read from the executable: the animation type rule, waypoint links, culling groups, lights, the sequence action track, PVS-root visibility, triangle strips, the typed fragment stream, the TextBox line breaker, the `%N` and sender tables; the twist pass and exact track names of `bake`, the cube map per culling area); `test_clip_rate_and_exit_codes` (clip timing without a walk / run multiplier, the options record of a resumed export, the bake identity, the jiggle constants of the extract, the exit codes, the error on a folder that is not an extract output and the GLB name in the log); `test_resumed_export` (what a resumed `characters` / `faces` run writes again), `test_slot_clip_and_pair_height` (the clip a slot plays against its caption, the partner's height in both frames), `test_output_paths_and_lookups` (shared output paths, binds and navigation data of the wrong source, block textures of any size, clip names stored twice, outputs that were not written), `test_exit_status_and_strict_reads` (exit codes after a failed read or write, short block directories and archive entries) and `test_vgmstream_output` (the file a console sound is said to be in, with a stand-in decoder); `test_state_layers_and_field_names` (layer fields of a state and `layer_use`, the partner's waypoint constants and the Underboss movement, flee and flamethrower rules, the exploration camera collision block, the field names and aliases of the terrain, colouring, detail-mesh, font and pivot-book JSON, `skinned_bone_count`, `hidden`, `from_cloth` / `cloth_submesh`, texture `usage`) |
| Blender | `tools/blender_import_level.py` (a `<Level>.level.json` as instanced models, terrain, sky, characters; LEVEL_META.md "A level in Blender"; test `test_blender_import_level`), `tools/blender_attach_extras.py` (clip metadata onto imported actions), `tools/blender_place_pair.py` (one pair of `anim_meta.json` placed and timed, each actor carried by its GamePivot track; ANIMATION_META.md "Pair placement"; test `test_blender_place_pair`) |
| Ghidra scripts | `tools/ghidra/` |
| Reading the D3D9 captures | `tools/apitrace/` (`atx.c`, a seekable apitrace reader; research tool, not used by the toolkit) |

## Options and output conventions of note

- `--model-lod N|all` (`extract`; default 0: the full-detail LOD only) and
  `--language 0..5|NAME` (slot, language name or code for localized block entries, default
  0).
- `--frame true|mirrored` (`all`, `extract`, `characters`, `char`, `charlibs`, `faces`,
  `animmeta`, `fxmeta`, `levelmeta`, `navmeta`, `ragdoll`). `true`, the default: GLBs, OBJs
  and the data in their frame are true-handed (x = −engine x), marked `coordinate_frame:
  "right-handed-true"`. `mirrored`: the engine's left-handed numbers verbatim, no marker (the
  layout of releases before 1.4.0).
- `--jiggle-model solver|pivot|pinned` (`characters`, `char`). The three jiggle models:
  `solver` (the default: engine geometry, PhysX's soft swing-limit arithmetic, file constants
  only; looping clips are baked as one closed lap, other clips get a 0.25 s lead-in), `pivot`
  (engine geometry, capture-fitted spring), `pinned` (file constants through a softening
  formula). Each has its own cache directory under `_bake/`.
- `--no-vertex-attrs` (`extract` with `--glb`, `all`, `characters`, `char`, `charlibs`,
  `faces`): GLBs without NORMAL / TANGENT / COLOR_0 and with the file's winding; from
  `extract --glb`, skinned models only. It does not write separate normal-map PNGs.
- Vertex attributes in the GLBs: NORMAL; TANGENT (stored tangent, w = −sign(dot(cross(N, T),
  B)), on normal-mapped materials); COLOR_0 (float, rgb sRGB → linear, only for buffers with
  the `hasColor` flag); winding reversed to glTF's. PC Part 2 header-decoded models only.
- `sheet.json` beside each extracted texture: `renderType`, `twoSided`, `alphaThreshold`,
  `opacity`, `blendType`, `normalMapPower`, `isLit`, `writeDepthBuffer`,
  `enableNormalMapping`. `extract --glb` builds its materials from it; the character GLBs
  take the `MASK` cutoff and the normal scale from it.
- `--face-rule engine|legacy` and `--no-face-idle` (`characters`): the face channels of body
  clips follow the game's face classes (`engine`, default) or the clip name (`legacy`).
  `anim_meta.json` has a `face` block. Thug, ThugFast, ThugBig, Gimp and GimpGagBall get the
  game's rigged head.
- Textures are resolved by the asset path in the model header (`TexRef`, `TextureIndex`); a
  face-rigged head taken from a head collection uses the texture sheet that collection names,
  including a sheet's layer override; subtractive layers (Rorschach's inkblots) are written as
  black ink with alpha.
- `--no-meta` (`char`): `char` otherwise builds the animation metadata from the extract its
  fragment lies in.
- `anim_meta.json` carries two more blocks, each with its own format marker: `combat`
  (`combat_format`, COMBAT_META.md) and `fx` (`fx_format`, FX_META.md). The table stays
  `watchmen-anim-meta/2`; a table without the markers is rebuilt by `characters`.
- Commands: `levelmeta`, `savemeta`, `text`, `textmeta`, `fxmeta`, `navmeta`,
  `particlemeta`. `extract` also writes `text/` (`--no-text`) and `nav/` (`--no-nav`).
- `<name>.particle.json` is the `kapow-particle/2` tree; fragment JSON has a `header`;
  `.scene` files are parsed as fragments; fragment property keys are spelt as the engine
  registers them (`visible`, `open`, `useRealtime`).
- Level files say which collision volumes block AI sight (`ai_sight`), what a forced-state
  action asks for and which models the two heroes take; nav files name the mesh-link gate
  and the path-object flags; the sound and text tables carry the speak, cue and
  subtitle-route rules (LEVEL_META.md, NAV_DATA.md, SOUND_META.md, TEXT_ASSETS.md).

Changes that affect output are recorded in [`../CHANGELOG.md`](../CHANGELOG.md).
