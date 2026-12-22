# Engine constants, section 15

One of the sixteen sections of [`../ENGINE_CONSTANTS.md`](../ENGINE_CONSTANTS.md), which says which
image an address belongs to and what the evidence tags mean. § numbers are its section numbers;
document names such as `re/placement.md` are relative to `docs/`.

## 15. File formats

Report: `re/formats.md`, `re/skeleton_blobs.md`. Layouts: KAPOW_NAZ_FORMAT.md, FORMATS_MISC.md,
FRAGMENT_FORMAT.md, TEXT_ASSETS.md.

### Archives and loading (KAPOW_NAZ_FORMAT.md §1.1, §2.4) [code + data]

- `.naz` mount 0x4428fb: a modified ZIP that round-trips. The engine indexes entries by the
  raw CRC of the lower-cased, '/'-normalised name (`naz_key(name)`; measured on three
  archives: 57 entries, 57 unique keys, every key = `naz_key(name)`); it uses the size at naz
  +16, never inflates an entry, accepts a plain zip, and the lowest archive slot wins. A
  capacity of five archives is inferred from the handle array (0xd91d24 to 0xd91d38), which
  the mount does not bounds-check.
- A blob is zlib-compressed if and only if `useCompressedAssets` (config key, default 1, read
  in 0x8be5ed) and the type's compressible flag (0x5480fe); only `mediastream` clears it
  (0x554a2e).
- The directory record keeps only `size[currentLanguage]`; the stream worker seeks
  `offset[language]` and reads `size[language]` (0x4e0e5d). A path already known is rebuilt
  (0x551f10) and re-read from this block's header.
- Load is a state machine (1 → 3 → 4 → 5 → 6 → 7) driven from frame end (0x42af4f) with the
  spare milliseconds of the frame, keeping a 5 ms margin (0x9e617c); header blob i+1 is read
  while blob i is deserialised. All stream entries of a load block are requested (at most 10
  queued) and must be delivered before state 7; the fragment is applied only then.
- With asset blocks (`useassetblocks`, default true, read in 0x8be426), an asset no loaded
  block lists is created empty and a notice is logged; it is marked "missing" only when
  single-file loading is forced on and the derived file fails (0x552532). A standalone
  derived header starts with [u32 version + 0x80000][u32 source CRC]. Measured on the 36
  standalone `_h_z` files of the six sets: the zlib stream starts at offset 8 on 36 of 36,
  and the first word is one value per type and build (KAPOW_NAZ_FORMAT.md §2.4); that the
  second word is the source CRC is from the code only.
- Stream manager defaults `prestreamtime` 2, `poststreamtime` 1 (0x4e155a, decompile only).
  Memory budget table: KAPOW_NAZ_FORMAT.md §2.4 (config text at 0xc8f178, every value read
  from the bytes).
- Script (TNT) classes are read by their native base class's loader (FUN_0047e126 stores the
  base at desc+0x5c; FUN_00511f96 re-types the entity).

### Block header and directory (`block_h_z`) [code + data]

Loader FUN_004a36d8 (loadblock.cpp), directory walker FUN_004a3525, header consumer
FUN_0049dd0e. The fixed header is exactly 400 bytes, read in one call (`push 0x190`
@0x4ae315).

    @0    f32 x8   bounds (two vec4)                -> LoadBlock+0x180
    @32   u32      block version signature (0x49db60: CRC over "8" and each asset type's
                   version + 0x80000; computed and discarded by the loader, 0x4a3b5e);
                   0x79D3E0DA in Part 2 and PS3 Part 1, 0xEE1FB0A3 in PC / X360 Part 1
    @36   char[36] GUID text: no reader. The header lands at load state +0x10; all 64
                   `[reg+0x1e8]` load-state accesses in the exe touch none of +0x34..+0x57,
                   and the only two hand-offs of the header pointer are the bounds copy
                   0x42af16 (bytes 0-31) and the fingerprint reader 0x49dd0e (@72, @327)
                   [instruction scan]
    @72   char[255] fingerprint: C string, 3-LFSR stream cipher, key
                   "1E564E3B-D243-4ec5-AFB7"; shipped blocks decrypt to
                   "THIS IS THE DEFAULT FINGERPRINT KEY, PLEASE CHANGE IT!"
    @327  u8       fingerprint display mode -> LoadBlock+0x1e4 (0 = overlay page 2 until
                   20 s after its first draw, 1 = always, 2 = never; 2 in every block)
    @328  u32 LE   fingerprint CRC: kapow_hash (no fold) of the 255-byte plaintext field;
                   bytes 0a 88 3f 59 = 0x593F880A on every platform; no reader
    @332  u32      tablesSize        directory bytes, starting at 400
    @336  u32      entry0Size        header-blob size of entry 0
    @340  u32      ioBufferSize      max(tablesSize, largest header blob)
    @344  u32      fragmentOffset    = 400 + tablesSize + sum of blob sizes (= fileSize − 8)
    @348  u32      fragmentSize      8
    @352  u32      numEntries
    @356  u32      numLocalized      records behind the per-language seek
    @360  u32      numStreams        records with hasStream = 1 (bordello 581)
    @364  u32 x6   languageHeaderOffset
    @388  u8       low-violence flag (0x435c0b); 389-399 zero

Directory record, from 400:

    6 x u32 headerBlobSize   one per LANGUAGE slot (FUN_0045c762), not per platform
    u32 typeHash             name_hash(asset type name)
    u32 nameLen; name
    u8 hasStream             the LAST field of a record (0 = header-only, 1 = has 6 stream chunks)
    if hasStream: 6 x { u32 offset, u32 size }   the record's OWN stream

A walk started at 399 (a zero pad byte that parses as flag = 0) gives a "+1 shift". The
localized records (numLocalized: watchmenpart2 has 14 `_uk` textRes entries, mainmenu 1 logo
bmp) sit behind the per-language seek. The header file tail is 8 zero bytes. `block_s_z` is a
pure stream pool with zero head / tail (6 of 7 exact; mainmenu has 109KB past the last
reference = other-language logo streams, zlib blobs of identical 174800B decompressed).
Corpus: 35 `.block_h_z` files = 7 levels × 5.

Trailing blob ("loadblock fragment"): [u32 nAuto] sets, [u32 nManual] {n, pathId[n], set}
(0x4ab461, 0x4a01d7, 0x4e1a59); both 0 in nine staged blocks, which end with eight zero bytes
(`fragmentOffset == fileSize − 8`); the stream-set lists are empty in every shipped block
except Part 1's `Prison.block_h_z`. The bounds of a stream set in the trailing blob are two
12-byte vectors, not two vec4 (StreamBuffer 0x4354a8 reads 12 bytes; the 16-byte readers are
0x4354d1 and 0x43553c; 0x4353e9 is ReadBool, 0x435403 ReadU8). Order in 0x4addf6: auto sets,
fragment apply (0x49e1ad), fragment buffer free (0x499b02), manual sets.

Asset-type hashes (name_hash of the type name): sound 0x80aa346d, Texture 0x7d8d9a63,
animation 0x45870ad6, fragment 0xa048cb21, modelRes 0xf2e47acb, PropertySequenceAsset
0x5cf8a3cf, ParticleSystemAsset 0x46b6f587, grass 0x86a9d7dd, mediastream 0xe1faf50f,
DetailMeshAsset 0xdeb3f74e, textRes 0x7d6d720b, ModelEffects(ModelRes) 0x41764525 (doors /
rubble / carpets / leaves), TextureEffects(Texture) 0x96ea413f (terrain detail / decals),
terrain 0x6532e9b4, pivotbook 0xd8c06967, aipathdata 0x48d86c33, font 0x62f2722a (0x5431f5),
terrainColoringAsset 0xf1fdbe49 (0x531981; 5 records in Part 1 data, none in Part 2). The
hashes are computed at run time; the names are not in the exe strings. The asset type
`fragment` is registered with the source extensions `scene` and `fragment` (0x542c1a) and
has one header reader (0x54306d): a `.scene` is a Fragment (8 `SceneScope` nodes in Part 2, 9
in Part 1, identical on the three platforms of a part).

Ruled out: the four bytes at 328 are not a magic 0x593F430A and not the version stamp; the
version signature is the u32 at 32.

### Asset header blob [code + data]

`[u32 typeNameLen][typeName][u32 bagDwords][bag]`, body at 4 + typeNameLen + 4 + 4 ×
bagDwords. The u32 is the property bag's length in dwords (FUN_00511f96), not a class id: 45
Texture, 91 ModelRes, 55 TextureEffects, 96 ModelEffects. An asset header's opening name
length states the byte order of the header (`kapow_block.header_order`). A 64-bit
property value is two u32 words, low word first, each byte-swapped on console. The standalone
Part 1 (PC, Xbox 360) stores property records without the type hash (KAPOW_NAZ_FORMAT.md §3).

### Texture header [code]

FUN_005382aa (descriptor FUN_00429e77): `u32 nFrames, u8 hasAnim`, then per frame 8 slots —
slot 0 always, slots 1-7 each behind a presence byte — and the source path. Descriptor
29 bytes: width, height, format enum, 0, type (1 = 2D, 2 = cube), u8 hasAlpha, mipCount, 0.
Linear formats store every mip row padded to 4 bytes. Per-platform format table at 0x009E8F78
(normal maps PC 9 -> X360 10 -> PS3 7; channel order §13). File slots: 0 diffuse, 1 normal,
2 specular, 3 glow, 4 height, 5 fallOff, 6 ambOcc, 7 specSize (KAPOW_NAZ_FORMAT.md §4.2). Not
answerable from the PC executable: the PS3 cube-map framing and the X360 2D mip-tail offsets
(the tiling code is in XBox360LibraryWrapper.dll; the 2D bake path is compiled out).

### ModelRes: vertex declarations, header, stream [code + data]

Stride table 0x00C791B0 (u32 x 11): 28, 24, 68, 16, 56, 44, 56, 60, 48, 20, 32. Declarations
are created in FUN_0045544e. The format id is stored in the file: it is the third u32 of the
vertex-buffer descriptor (not an element count).

    5  rigid         44  pos f32x3 @0, normal half3 @12, colour D3DCOLOR @20 (bytes B,G,R,A),
                         uv half2 @24, tangent half3 @28, bitangent half3 @36
    6  skinned       56  format 5 + bone indices @44 (idx0..3 = bytes 46, 45, 44, 47),
                         weights half4 @48
    9  shadow hull   20  pos f32x3 @0, normal half3 @12
    10 skinned hull  32  format 9 + bone indices @20, weights half4 @24
    8  terrain       48  pos, half4 normal, colour, 3 x half4 texcoord
    3                16  FLOAT2 pos + FLOAT2 uv (2D / UI)

Positions are raw floats: no quantisation, scale or bias in any format, and no declaration
has a SHORT element. Indices are always u16 triangle lists; the descriptor stores a byte
count. Part 2 PC census (740 models, 3,118 buffers): format 5 x2370, 6 x287, 9 x357, 10
x104, nothing else.

Header after the property bag: ModelRes::Read FUN_00547006 -> Part FUN_00545927 -> Submesh
FUN_00542541 -> MeshBuffer FUN_004336ec; layout in `KAPOW_NAZ_FORMAT.md` §6b. Stream: for
each MeshBuffer in header order, vertices, indices, `[u32 n][n x 40 B]` cluster table, `[u32
n]` lists, `[u8 has][vertexCount x 8 B]` (order of FUN_00433ef4). Reproduces the stream
length exactly on 740 / 740 models. Vertices are part-local: model space = conj(q)·v·q + pos
up the parent chain (KAPOW_NAZ_FORMAT.md §6b). The per-part proxy buffer is an occluder mesh.

- Submesh bool +0x24: set = skipped by the callers of 0x4b3886; 0 in all 2,575 staged
  submeshes. Submesh u32 +0x28: 0..10 = the shadow-hull group id (builder 0x544ae4: same id
  above 0 and +0x24 clear → one hull; no run-time reader). Part u32 (node +0x2c): index into
  the model's pivot-book list (0x53e987; consumer 0x4a5961 reads part 0's); 0 on all 6,220
  parts.
- Writers: ModelRes header writer 0x543e10; submesh writer 0x53f736 (fourth bool
  `submesh+0x14 != 0`, fifth `MeshBuffer+0x34 != 0`, then the cooked cloth); MeshBuffer
  0x42f110, 0x428d3d, 0x4291e0; part chain 0x53b605; primitive table 0xc7f398 = {5, 4, 6, 1,
  2, 3}; count rule 0x417bf2 (n / 3 for type 1, else n − 2); strip rule 0x431206; morph
  targets 0x430abd (stride 0x44); stride table 0xc791b0 = 28, 24, 68, 16, 56, 44, 56, 60, 48,
  20, 32; joint shifts 0x9e8c48 = 16, 8, 0, 24; box pad 0x9ebc04 =
  0.05.
- Mesh node inner items (cnt34 / cnt40 > 0 only on mesh nodes): inner item 0x2c =
  `[str][u32 n][n ids][u8][u8][u32][u8]` (material / palette binding); cnt40 items =
  meshbuffer descriptors (`[vec3 bbox x2][u8 hasBuf][deep]`).
- Part 2 PC model counts, one basis (the six-set export, extract log; measured): 743 model
  names = 740 `.model` headers + the three engine unit primitives (`unit_box`, `unit_cone`,
  `unitsphere`, `.modelres`); the 5 skeleton models have no stream, so 735 models have mesh
  data and 738 outputs are written (735 + 3). 984 / 978 are records over all blocks before a
  name is written once. Model GLBs (JSON chunk of every GLB of the six-set export, 782 per
  Part 2 set, 1,182 per Part 1 set): 738 model GLBs / 2,388 primitives per Part 2 set (NORMAL
  2,388, TANGENT 2,223), 1,088 / 3,568 per Part 1 set (NORMAL 3,568, TANGENT 3,331); COLOR_0
  on 1,367 primitives on PC Part 2 against 1,349 on both consoles, and 1,942 on PC Part 1
  against 1,907 (PS3) and 1,909 (Xbox 360); 13 model GLBs per Part 2 console set, 23 on PS3
  Part 1 and 22 on Xbox 360 Part 1 have fewer COLOR_0 primitives than PC. Characters: 4 mesh
  primitives per console set are without NORMAL (two body primitives each in `Rorschach.glb`
  and `Rorschach_Dry.glb`, which carry the `not_decoded` marker); faces: all primitives have
  NORMAL on all platforms. Attribute values were counted, not compared with PC.
- The name-anchored node reader (`skeleton_records.parse`) refuses a mesh-free bone that has
  one empty shadow group: reading those by default would add 345 nodes (1,078 volumes) to
  the skeleton JSON and the jiggle candidates. The header-driven readers see all nodes.
  `skeleton_records.py` holds the volume parser (`parse_node_tail`); its older transform
  parser is off by one (the transform belongs to the FOLLOWING name) and is kept for
  reference only.

### Node collision volumes and the third list (`re/skeleton_blobs.md`) [code + data]

Node::Deserialize 0x545927, lists at 0x545c7f-0x545d94, factory 0x524b23. After a node's
name: `[u32 f1][i32 parent][u32 cnt34][cnt34 x u32][u32 cnt40][u8 flag]`, then:

    [u32 n0] n0 x volume     shapes for PhysX scene 0   (node+0x4c)
    [u32 n1] n1 x volume     shapes for PhysX scene 1   (node+0x58)
    [u32 n2] n2 x surface    (node+0x64)

    volume  = [u32 type][u32 base][type data][f32x3 pos][f32x4 quat xyzw][u32 blobLen][blob]
    surface = [u32 nT][nT x (f32x3, f32, i32)][u32 nV][nV x f32x3][u32 nI][nI x u32]

    type 2 concave mesh   u32 mode, u32 nV, verts, u32 nI, u32 indices   + cooked blob
    type 4 convex mesh    same; blob starts "NXS\x01CVXM"
    type 5 box            f32x3 FULL extents                (52 bytes)   reader 0x521396
    type 6 sphere         f32 radius                        (44 bytes)   reader 0x521c3f
    type 7 capsule        f32 diameter, f32 height along local Y (48 bytes)  reader 0x52213d

The blob is a cooked PhysX mesh and exists only for types 2 and 4. PC corpus (740 models):
934 volumes in 23 models — 743 capsules, 123 boxes, 51 spheres, 17 convex meshes; all 2,069
mesh-free node regions tile (5217 node regions in all, 7/7 character skeletons 100 %; the
female skeleton has 24 capsules). The breast capsule on Spine2 has diameter 0.1429, height
0.2428 at local position (-0.1887, -/+0.0953, 0.0237); its quaternion is the capsule's
orientation. These are collision volumes (ragdoll shapes in scene 0, cloth-collision shapes
in scene 1), not joints. `wlib/parse_model_nodes.py:parse_node_aux()` and
`skeleton_records.parse_node_tail` read them.

The third list is non-empty on 29 nodes of 19 models; it is a particle-emission surface,
`MeshParticleData` (ctor 0x560601, vtable 0xa3d538, reader 0x561d1c), consumed by
SurfaceSpawner 0x54fc6b / 0x54decc; budget trunc(particleAmount × sum of weights) 0x553c41;
weight = triangle area in m2 on 27 of 29 staged surfaces; 1.0 per triangle, whatever the
area, on 2 Part 2 and 17 Part 1 surfaces (2–292 triangles; 8 on nodes named like splash
emitter / surface — `ACUnit_Wall_02` "splash emitter" among them — 2 on other named nodes, 7
on the unnamed root); why is not established, and the constant weight is not tied to a node
name. Stored normals are unit length and opposite to the index winding; on Rorschach's arm
surfaces they are 21–36° off the face normal (measured). Centroid factor 1/3 at 0xa37828, used for a
horizontal (x, z) distance test against `radius` (0x54decc with a material test, 0x54e23e without); the
collector stops at 1,500 triangles. On a character the surfaces are collected per ragdoll
body from that body's node (0x54fba7), culled by `faceCullLimit` and material id, with no
radius test.

### The ModelRes header of the stand-alone Part 1 [code + data]

- It is the Part 2 record stream with two differences: one flag byte fewer per submesh record
  — the Part 1 readers (PC 0x539078, Xbox 360 0x828bccc0) read 1, 1, 4, 1 bytes before the
  MeshBuffer, the Part 2 readers (PC 0x542541, Xbox 360 0x828fea68) read 1, 1, 4, 1, 1; the
  kept byte is the dynamic-copy flag — and untyped property records in the bag and in the articulated-body
  blob.
- Version chain: the submesh term is 10 in the Part 1 builds (PC 0x5320a4, Xbox 360 0x828b4ff0)
  against 11 in Part 2 (0x53a563, 0x828f54c0); the model (46), node (10) and mesh-buffer (15,
  8, 2, 3) terms are equal. Of the PC asset terms only `DetailMeshAsset` differs as well (PC
  Part 1 0x522a4e: 3, Part 2 0x52af3f: 4). The header stores no version and no loader branches on one.
- An untyped record's type comes from its key (data: 86 keys, each with one type on all 918
  typed blobs of PS3 Part 1 and PC Part 2).
- Data: 1,090 of 1,090 headers of PC and Xbox 360 Part 1 read in this layout, 1,085 in
  exactly one of the two layouts (the 5 without a submesh read in both and take the bag's
  answer); the stream is consumed exactly on 1,085 of 1,085.
- Code (PC Part 1 against PC Part 2, instruction by instruction with addresses and source line
  numbers masked): the model root reader 0x53d563 (Part 2 0x547006) and the 201 functions it
  reaches within three calls are equal but for the submesh byte (0x539078), the untyped record
  reader 0x50513c (Part 2 0x510e5f), and three checks or flags that read the same bytes
  (KAPOW_NAZ_FORMAT.md, "The stand-alone Part 1 header").

### Console model streams [data]

- Same header as PC; in the stream the vertex strides are `[28, 24, 68, 16, 56, 32, 44, 60,
  36, 16, 28]` by format, the cluster record is 48 bytes (PC 40) and a list item 0x50 bytes
  (PC 0x44). Exact tiling on 735 of 735 models of each Part 2 console set and 1,085 of 1,085
  of each Part 1 console set; against the PC copy, vertex for vertex, on all 3,640 console
  models: same buffers and triangles, UVs, joints and weights equal, normal, tangent and
  bitangent within 0.00195. Not read from console code.
- Console positions are coarser in the files (power-of-two steps, up to 0.5 m on the Part 2
  sky domes, 1.0 m in Part 1).
- Vertex colour is stored A,R,G,B on Xbox 360 (`D3DCOLOR`) and R,G,B,A on PS3. A model does
  not name its console; the exporter takes the order from the console the source path names
  (KAPOW_NAZ_FORMAT.md §6b) and checks it with the rule "a buffer without `hasAlpha` has
  alpha 255 on every vertex" (6,419 of 6,419 such PC buffers); all 13,378 console buffers
  decoded this way equal PC. Where the rule does not decide, the colour is not written.
- Inferred, not compared: the joint offsets of the skinned shadow hull (format 10).

### `.sequence` [code + data]

Asset FUN_0054558c, track FUN_005415bf, keys FUN_00547f4c / FUN_00547fdb, evaluation
FUN_0053aa43; deserialisation is a constructor chain (0x543729 -> 0x550905 -> ...); grammar
in `FORMATS_MISC.md`. Header: `[f32 duration seconds (0.3..60.0)][u32
loop mode][u32 nobjects]`. Loop mode (asset+0x94, describe 0x53cfce): 0 loop, 1 oneshot, 2
oneshot_reverse, 3 loop_reverse, 4 pingpong (shipped values 0, 1, 4). Start 0x49d705, update
0x49d7fe (a loop resets the position to 0.0, it is not a modulo); time base `speedFactor` ×
[0xe14304]. Object header: path, then `u32 flag` = the number of fragment hosts to climb
above the playing node's own host before the id path is resolved (0x5411dc -> 0x53c224;
equals a tag-4 reference's `a - 1`), `u32 id count` (an object can have a path and ids), then
the class name. A track uses spline keys iff its property type is number, vector or
quaternion (FUN_00539dd9): per-key spline handles (inT, inV, outT, outV per component).
Quaternion properties are keyed as Euler degrees and converted q = qx.qy.qz (FUN_00499733).
Linear keys: number 0x4fa5bb, vector 0x4fbf8d, quaternion tracks 0x53aa43 (vector rule on
Euler keys), integer 0x4fac1c `a + trunc((b - a) t)` (0x990ba0 = cvttsd2si), all other types
0x47fc01 = key A. Action track of a PropertySequenceNode: 0x4ab2fe → 0x4ab2e3 → 0x4ab230,
0x4a5d5e, 0x49d529, 0x4999e7, 0x498192. Events: 0xe146ec `OnSequenceStart`, 0xe146e8
`OnSequenceStop` (registered at 0x4ad6c1 / 0x4ad6d1). Corpus: 194 files; the parser reads
every object (`decode_sequence.py`).

### `.pb` (kapow_props) [data]

File prefix (the nskip dwords) = [u32 bankId (sequential 0x16269ef8..fa)][u32 0x2964
version][u32 nblocks-1]. Zero trailing bytes on all 3 files. Pivot books: `CollisionNode`
book `/pivotbooks/default.pb` (0xa2f164).

### `.fragment`, levels, saves (FRAGMENT_FORMAT.md, LEVEL_META.md) [code + data]

- Fragment header 0x54306d; reference readers 0x500b81 / 0x505d84; scope search 0x53a5ff
  (depth-first, child order, nested hosts not entered); singleton registry 0x4a1d63 /
  0x49aadf; `FragmentNode::SetFragmentAssetByName` 0x498db7 with case-folding lookup
  0x54ba59.
- Fragment streams: 0x545e1b creates entities at `0xFFFFFFFF` records and applies each
  property as it is read; the typed branch reads `[typeHash][wordCount]` (0x545e1b, 0x53c5c3);
  0x53c5c3 is the transcoder (log strings `Offset: %d: Entity ID: %u Signature: %s`); 0x5409da
  writes the header in the order +0xa4, +0xbc, +0xbd, name +0xac, +0xbe, `typed`. Measured on the
  stream bytes: a node's block stores `logicalParent`, `siblingOrder`, `parentLink`, then
  `localPos`, `localOrient` (44,281 of 44,281 nodes with a transform in PC Part 1, 20,577 of 20,577
  in PC Part 2), and every in-file `logicalParent` names an earlier record (78,064 / 56,391).
- Trigger graph: `TriggerConditionBase` 0x8632fa, `TriggerActionBase` 0x84afa9 (child order,
  aux action), `TriggerActionDelay` 0x852ecd (delay of child i = `m_ndelaynumber<i>`),
  `TriggerActionCheckpoint` 0x85d2de (children run on restore; `_estreamblock` is its
  property at +0x18), `CharacterGroup` 0x66267e, checkpoints `GameStateCtrl` 0x74f382 (reach)
  / 0x74f5f1 (restore).
- World transform: `world.quat = local (x) parent`, vectors rotate as conj(q) v q; a toolkit
  GLB is placed with translation = world position and rotation = conj(world quaternion);
  verified by assembling the Bordello main hall (73 model instances at 0 / 90 / 180 / 270
  degrees close into a ring; ten enemies stand 0.000 m above their rooms' floor triangles).
- Save file `.kpw`: `u32 5, "KPWF", u8, u32, u32 titleChars, UTF-16LE title, u32
  payloadBytes`, then records `[entity id][property hash][type id][nWords][words]`; the type
  id is the name hash of the type name. Both files of a real profile decode completely.
- Part 2 PC: 6 levels, Part 1 PC: 7 levels, 0 unresolved references. 11 fragments are
  reapplyable. Block file names are derived from the load block's name.

### Text and subtitles (TEXT_ASSETS.md, `wlib/text_assets.py`) [code + data]

- `textRes` loader 0x5387ae: `[u32 rows]` then per row two counted UTF-16 strings (0x4374d1),
  key and text; big-endian on consoles.
- Language slots = the `LANGUAGE` enum (0x47ff8c), current language 0x45c762 in the block
  directory reader 0x4a3525: English, French, Italian, German, Spanish, Danish. Slot 5 is a
  byte copy of slot 0 in all six shipped sets. PC mapping 0x45c7a6 from GetLocaleInfoA(0x800,
  LOCALE_ILANGUAGE), English fallback, Danish unreachable on PC; X360 0x82a34a20; PS3
  0x154ee0. Table: TEXT_ASSETS.md.
- `SubtitleSlot` builds a map key hash -> (start, end, row) when its text resource is set
  (0x4da4db); key hash 0x4d24aa (lower-cased A-Z, raw Kapow hash 0x423ca1); times `mm:ss:zzz`
  (0x4d21be); lookup at time t 0x4da273; cutscene tables by `GetIndexFromTime` 0x4da37f.
  Time constants 60.0 (0x9e6120), 0.001 (0xaad40c), 10.0 (0x9e5c60), error -1.0 (0x9e6a8c).
  `0 <= end < start` drops the end (0x4da710). Line clock = real frame time, capped at 0.1 s
  (0x496294). Movie subtitles: 0x49c557, movie time 0x435a65.
- A sound's key (0x4d89d0): the wave's file name without directory and extension, cut at the
  first `_uk`, then at the first `_pc`, both case-sensitive (bytes at 0xa1435c
  "_pc\0_uk\0"). Driven by `SoundDef.Active` 0x82aecf through `SubtitleHUD` (0x8492fa,
  0x84a20c); mission speech replaces non-mission speech.
- Data: no shipped in-game key has times (0 of 4,477); `defaultDuration` 6.999999 s in game,
  5.0 s for the eight cutscene slots. Part 2 PC: 1,205 waves with subtitle rows; all 1,664
  category-1 speak lines have one, none of the 2,835 category-2 entries.
- HUD text: TEXT_ASSETS.md "TextBox layout" has the rules. Constants (exe bytes): break table
  0x9eaab0 = `20 2d 5f 0a 09 0d 00`; 0xa06998 = 1280.0, 0xa06990 = 720.0; 0x9e814c = (1, 1,
  1, 1); Sprite constructor 0x4c3765: 0.05 (0x9ebc04), 0.0888889 (0xa0aac4), 4.0, 10.0,
  25.0, cull mode 1, axis 4. `StringLib.FormatNum` 0x848ba8 prints `"%f"` and cuts trailing
  zeros; its 28 call sites are editor filters and debug views, none a HUD class.
- TextBox markup (`%N`, `\n`, `#RRGGBBAA`) is read from code in TEXT_ASSETS.md. Not established:
  which movie uses which cutscene slot.

### Small asset formats (FORMATS_MISC.md) [code + data]

- **`.font`** (read: `Font` reader 0x540c6e, `FontBuffer` reader 0x44245e, texture descriptor
  0x429e77): a flag byte, the 29-byte descriptor, the atlas inline, eight fields, then
  27-byte glyph records. Atlas block: PC the full mip chain; Xbox 360 the size the descriptor
  states; PS3 behind a 36-byte RSX descriptor. Data: 18 of 18 files rebuild byte for byte,
  the decoded atlas is the same image on the three platforms; 211 / 211 / 202 glyphs in Part
  2, 209 / 209 / 200 in Part 1. Inferred (holds on every glyph of the 18 files): `uv` is the
  top-left corner in atlas units and `u_width = width / atlas width`. The descriptor's `x` is
  the texture usage (0x456d46); `b04`, `b38`, `b3c`, `v28`, `v30`, `f24`, the glyph `flag` and
  `offset` are read from code. The format holds no kerning data.
- **`.terrain`** (read: header 0x5397d0, sector 0x52e011, cell 0x529a1a; stream 0x535e15 →
  0x532a6a; per-layer ranges 0x5370f7 and 0x5371ef; grass map 0x52e3ab, detail map
  0x53260b): quad size, sector grid, texture layers, grass and detail lists, a second texture
  list with rectangles drawn after the terrain, then per sector and cell the boxes, the
  vertex and index buffer descriptors and two masks. Stream per cell: vertices, u16 indices,
  a whole-cell draw range, per-layer index ranges for two passes, two per-vertex byte maps
  (grass id + 1, detail mesh id + 1). **The file stores no height field**: the engine fills a
  16-bit height texture from the mesh at load (read: 0x535e15). The stand-alone Part 1 uses
  the same grammar (data: 24 of 24 files of the six sets parse to the last byte). PC vertex
  48 bytes, console 36 (data, matched against the PC values: positions, colours, UVs,
  indices and both byte maps identical on 16 of 16 console streams, normals within 0.002;
  not read from console code). Inferred (agree on 24 of 24, counted in each JSON's `checks`):
  the two boxes are all vertices / the vertices the indices use; the four `place` words of a
  rectangle; pass 2 is the blend overlay (every pass 2 triangle repeats a pass 1 triangle);
  the name "decal" for the rectangles. Sector `flag`, `b10`, `b19` / `b1a`, the index
  buffer's `x` and the buffer `flags` are read from code, `f14` and `f1c` measured
  (FORMATS_MISC.md, `.terrain`: `enabled`, `texture`, `wrap_u` / `wrap_v`, `primitive_type`,
  `uv_rotation_deg`, `uv_scale` / `uv_offset`). `b18` is read only by the terrain writer and is 0 on every PC decal; rotation, `uv_scale` and `uv_offset`
  are read only by the loader and the writer, so the decal vertex buffers carry the final UVs (FORMATS_MISC.md). No collision data and no LOD table exist in the file; a hole is a quad
  without triangles. Terrain draw 0x49c3be: 0xc79520 (the identity; 53 absolute references
  to it and 208 to 0xc79520..0xc7955f, none a store — measured) to 0x42c8fa with slot 0x28
  (0x49c3ef) and to effect vtable +0x24 (0x49c41b); the node to vtable +0x2c (0x49c423); then
  0x53886b. Ray test 0x49c4fb. `TerrainNode` vfunc 36 0x49f3e4 copies node +0x88..+0x94 to
  asset +0x114..+0x120; queries 0x52a22f, 0x531002.
- **`.terraincoloringasset`** (read: 0x52da01): eight values, three flags, one 64-byte
  texture descriptor; the stream is that texture, one 8-bit channel. Data: 5 files per Part 1
  set, none in Part 2; PS3 equals PC pixel for pixel, Xbox 360 (DXT3A, 4 bits) within 16. The
  eight values and three flags are the map size and nine registered properties
  (FORMATS_MISC.md; getters 0x52cb15 … 0x53a5f8, bake 0x52d646). Not established: the texel
  position of the one 1×1 Xbox 360 map. That it is an ambient map is inferred from the editor
  caption "Generate Terrain Ambient".
- **`.detailmesh`** (read: 0x52de50; stream 0x5322c6): after the property bag `u8 hasMesh`
  and the vertex and index buffer descriptors, 25 bytes. The stand-alone Part 1 has no flag
  byte, 24 bytes (read: the Part 1 readers, PC 0x525b7e and Xbox 360 0x828dae50, go from the
  bag straight to the two descriptors; the PC Part 1 version term is 3 against 4). Data: the stream tiles with a 60-byte vertex on 30 of 30 files.

### Asset names and letter case [data + code]

- Each archive stores an asset path in the letter case of its own build: three Part 2
  textures differ between the platforms, and the source path inside the texture header
  differs the same way. Within one archive 30 / 29 / 29 names (PC / Xbox 360 / PS3 Part 2)
  and 187 names (Part 1, each of the three platforms) occur under two spellings in different
  blocks, as the extract logs print them with `--names stored` (the default naming prints 23
  on each Part 2 set: a later copy under the canonical spelling is not a second one); the
  first in block order is the same spelling on the three platforms for all of them.
- Each of the three paths is stored once, in one block header per archive (bordello,
  streetsofriot, tutorial). Model and particle headers use their archive's spelling;
  fragments use one spelling on all platforms, and on PC `TrashCan_03.fragment` names
  `GarbagePile_01.bmp` while the archive stores `garbagepile_01.bmp`, so resolution cannot
  depend on letter case. `name_hash` is equal for both spellings; the string compare
  `0x42536e` accepts bytes that differ only in bit 0x20.

  | Texture | Block | PC (both archives) | PS3 | Xbox 360 |
  |---|---|---|---|---|
  | `/art/Effects/Particles/Textures/…` | bordello | `Fire_01.BMP` | `Fire_01.BMP` | `Fire_01.bmp` |
  | `/art/props/common/garbage/textures/…` | streetsofriot | `garbagepile_01.bmp` | `GarbagePile_01.bmp` | `garbagepile_01.bmp` |
  | `/art/props/common/junction_boxes/textures/…` | tutorial | `WallCables_03.bmp` | `wallcables_03.bmp` | `wallcables_03.bmp` |

  Part 1 does not differ: `WallCables_03.bmp`, `GarbagePile_01.bmp` and `Fire_01.BMP` on all
  three Part 1 sets. Referrers (2,687 raw files per Part 2 set): `.model` → garbage pile
  `garbagepile_01` ×4 on PC and Xbox 360, `GarbagePile_01` ×3 on PS3; `.model` → wall cables
  (`Sewer_Cable_Hanging_04`) `WallCables_03` on PC, `wallcables_03` on both consoles;
  `.particle` → fire (`MatressFire_03`) `Fire_01.BMP` on PC and PS3, `Fire_01.bmp` on Xbox
  360; `.fragment` → garbage pile `garbagepile_01` ×4 and `GarbagePile_01` ×1, wall cables
  `WallCables_03` ×4, the same on the three platforms. Not established: which of the two
  (hash or the compare) the texture lookup uses; inferred: the stored spelling comes from the
  build of each platform's model or particle (the packer was not read).
- **The toolkit writes one spelling** (`--names canonical`, the default;
  `wlib/canonical_names.py`, table `wlib/canonical_names.json`, format
  `watchmen-canonical-names/1`). 40 asset paths have two spellings among the six sets: the
  three textures above, and 37 that are spelled one way on the three Part 2 sets and another
  on the three Part 1 sets (32 textures, the models `Rubble_RoofTop_02` and
  `Rubble_Rooftop_03`, and the folders `art/environments/common/Decals`,
  `art/environments/constructionsite/Textures`, `art/props/common/chains`). All 40 exist in
  Part 1, where the three platforms agree, and the table gives each its Part 1 spelling,
  keyed by the folded path up to and including the component it respells (folding: ASCII
  letters only, the letters `name_hash` and `0x42536e` do not tell apart). A 41st entry names
  a folder that has two spellings inside one set: `art/props/common/streetlines` (two Part 1
  models are stored under `Streetlines`; every fragment and texture of the six sets says
  `streetlines`). Case-only path differences with the stored spelling: 14 / 13 / 12 between
  PC and PS3, PC and Xbox 360, PS3 and Xbox 360 Part 2; 6 between PS3 Part 1 and each
  loose-folder set (`files/data/Levels/Game_Levels/<Level>/Gameplay/<name>.hpd` against the
  archive's lower case); 304 / 307 / 317 between the parts of PC / PS3 / Xbox 360. In the
  six-set export: 0 file paths and 0 folders in the nine comparisons.
  - An asset is written under the table's spelling in `extracted/`, `textures/` and `models/`;
    a path the table does not list keeps the archive's. A later copy of the asset under
    another spelling is the "twin" of the item above.
  - A folder takes the table's spelling, else the spelling of the first path written into it,
    once for `extracted/`, `textures/`, `models/` and `audio/` together (`share_folders`; a
    case-insensitive file system does the first-path part by itself, per tree). `extract`
    writes each asset to `extracted/` first, so the other trees follow that one. As stored
    (the same on the three platforms), 5 folders of Part 2 and 21 of Part 1 are spelled
    otherwise by their first model or texture than by their first asset: `Environments`,
    `Common`, `Archie`, `Doors`, `Doors_Slidedown` in Part 2; in Part 1 those five, ten
    `Building_*` folders, `Level02`, `Models`, `AutoBody`, `Shop_Signs`, `Streetlines` (models)
    and `prison_lamp` (textures, beside `Prison_Lamp`). `extract` on the six sources with
    stubbed decoders, 10,386 / 13,237 paths per Part 2 / Part 1 set: no folder of `models/`
    (232 / 330) or `textures/` (1,316 / 1,660) differs from `extracted/`, and the nine set
    comparisons give 0 case-only files and 0 folders. The six-set export has 231 / 329
    folders below `models/` and 1,316 / 1,660 below `textures/`; why `models/` has one fewer
    than the stub run is not established.
  - Files brought from beside a loose-folder source are named in lower case: none of the 235
    entry paths of the four archives (57 per Part 2 archive, 64 in PS3 Part 1) holds an
    upper-case letter.
  - A texture reference is resolved without regard to letter case and named like the texture
    written: during `extract` by the spelling the asset got, elsewhere by the table. Of the
    material references of a set, 48 / 48 / 46 (Part 2: PC / PS3 / Xbox 360, of 2,186 / 2,185
    / 2,187) and 188 / 187 / 187 (Part 1, of 3,525) name their texture in another letter case
    than its folder has (raw model headers of the six sources); 173 texture paths have such a
    reference in a `.model` or `.fragment` of at least one set.
  - Texture-sheet records (`textureSheetsDescription`, `characters_export.sheet_records`) are
    read through `characters_export._asset_file`: the exact path, else the file whose parts match
    ignoring letter case, else nothing. Measured on the 1.6.0 PC export: 129 of the 671 distinct
    sheet paths of Part 2 (750 of 5,422 records) and 197 of 900 of Part 1 (1,495 of 7,927) miss
    under exact case; 88 / 166 of them exist in another case, 41 / 31 name a texture the set does
    not ship (21 of the Part 2 ones are Part 1 textures). On a case-sensitive copy of each
    `extracted/` tree (same names, empty files) the lookup returns the case twin for all 88 / 166
    and nothing for the 41 / 31; it also finds the 50 model-header texture paths of Part 2 that
    miss exactly (models resolve those through the lower-case `TextureIndex` keys anyway).
  - The tables written from an export spell a string that names an exported file as the file
    is written (`ExportIndex`, `respell_export`: level JSON, particle index, `fx_meta.json`,
    `grade_meta.json`, `anim_meta.json`, `sound_meta.json`), with the stored string under
    `"stored"` in the same record. The lookup is by folded path: a `.bmp` / `.tga` is the
    folder `textures/<path>`, a `.model` the files `models/<path>.obj` / `.glb`, anything else
    the file below `extracted/`, `audio/`, `files/data/` or `files/` (the game names a loose
    file of its `data` folder without that folder: the 15 movie strings of a Part 2 set's
    level files and the 17 of a Part 1 set's name `.bik` files below
    `files/data/art/cutscenes/`). The strings of the level fragments as stored, against the
    paths `extract` writes: in the 6 level files of PC Part 2, 3,432 `.fragment`, 3,090
    `.model` and 153 `.sequence` strings differ from their file in letter case only; in the 7
    of PS3 Part 1, 15,355 `.bmp`, 4,159 `.fragment`, 12,151 `.model` and 341 `.sequence`
    strings. Respelled, none does. The particle index: 49 of 56 texture strings on PC Part 2,
    56 of 66 on PS3 Part 1. Decoded asset data (every JSON under `extracted/`, the per-file
    particle JSON, `config` / `config_tree` of a nav JSON, the `overrides` of `sheet.json`)
    keeps the stored strings; `canonical_names.resolve(export_dir, string)` gives the file
    one names.
  - The stored spelling stays on record: `_canonical_names.json` of the export (`renamed`,
    `twins`, `folders`), `stored_name` in the texture's `sheet.json` (only where the texture
    has one: all 939 Part 2 and 1,208 Part 1 texture folders do), the model's `.model.json`
    and the particle index. Names respelled per set: 42 / 42 / 44 (Part 2), 29 / 11 / 29 (Part
    1; 18 of the 29 are the loose-folder files, 2 the `Streetlines` models).
  - `--names stored` (`$WATCHMEN_NAMES`): the spelling of each set's archive everywhere, and
    the stored strings in the tables.
