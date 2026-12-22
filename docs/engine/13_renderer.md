# Engine constants, section 13

One of the sixteen sections of [`../ENGINE_CONSTANTS.md`](../ENGINE_CONSTANTS.md), which says which
image an address belongs to and what the evidence tags mean. § numbers are its section numbers;
document names such as `re/placement.md` are relative to `docs/`.

## 13. Renderer, materials and texture sheets

Reports: `re/wp1_renderer.md`, `re/vcolor.md` (+ `vcolor_shaders.json`). Toolkit:
`wlib/materials.py`, `wlib/rig_glb.py`, `wlib/texture_sheet.py`, `wlib/obj_mtl.py`.

### Device and frame [code + measured]

- **Device** [measured, capture]: behaviour flags 0x50, back buffer X8R8G8B8, windowed 1920 × 1080.
- **Clears** [code]: the only `IDirect3DDevice9::Clear` call is `GfxDx9` virtual slot 19 (0x455263:
  `Clear(0, NULL, flags & 7, colour)`); Gfx singleton `[0xd91c70]`, called as `[vtbl+0x4c](colour*, flags)`. Call
  sites (all 16 found by a scan for `call [reg+0x4c]` / `[reg+0x50]` after a load of 0xd91c70):
  - Frame entry 0x563ca4: target only (1) on the target `GfxDx9` slot 23 (`[vtbl+0x5c]`) returns (0x563d34); then flags −1, i.e. target + Z +
    stencil on the default state, colour 0xc917d0 before the camera loop (0x563f11) or 0x9e80dc on the other branch
    (0x563da4).
  - Target only (1): `REBloom` 0x57bb5d, `REShadowVolume` 0x584afc (colour 1,1,1,1), `REDeferredLightLayer`
    0x5853e6 (colour 0; RT0 and RT1 bound), 0x5615db, 0x8bf4b2 (in 0x8bef92), the reflection passes 0x56d037 /
    0x56d87f (before their sky boxes).
  - Z + stencil (6): `REShadowMap` 0x5838ee (its own map), `REScaleZBuffer` 0x586cd6 (after binding its own target
    and depth surface), the ends of both reflection passes (0x56d24e, 0x56da46, after re-binding the main target),
    and slot 20.
  - Slot 20 0x455140 (`[vtbl+0x50](value)`): draws a full-screen quad that fills the bound colour target with
    `value`, then Clear(6). Called only by `REDepth` begin 0x57bbb7 (state reset to the camera default, RT0 = the
    R32F depth target, value FLT_MAX) and by the refraction pass (0x56d621).
  - State cache (flushed by `GfxDx9` slot 11 0x458794): +0x38 vertex shader, +0x3c pixel shader (0x453da3 sets this
    one), +0x4c RT0 (null → the swap-chain target at +0x518), +0x50 RT1, +0x54 depth-stencil, +0x58 viewport.
  - Order inside one camera (`DeferredRA` draw 0x56f9fb): reflection passes → stencil shadow volumes (mode 0) →
    depth pre-pass (Z + stencil clear) → lights → scaled Z → shadow volumes (mode 1) → sky boxes, terrain, wet
    surfaces, water, hard alpha, fall-off, grass, detail, soft alpha, particles, `Aux3DRA`, refractive particles,
    lens flares. After the depth pre-pass nothing in the draw clears the camera's default depth surface, and every
    other clear outside it is target only or on another surface, so the main depth is not cleared again before Present. Inferred: the default
    depth-stencil of the state stack is the main depth surface (the slot is not traced to its creation).

- **Device**: HAL with hardware vertex processing and pure device (0x50); X8R8G8B8, no MSAA;
  the ATI2 texture format is mandatory.
- **Render algorithm**: Deferred when pixel and vertex shader major ≥ 3, else Simple3D.
  Deferred always uses REDeferredMain2 (slot 2) for the model lists.
- One deferred renderer (`DeferredRA`, collect 0x575da5, draw 0x56f9fb) per camera, each pass
  wrapped in a named PERF event: depth pre-pass (R32F), scaled Z, stencil shadow volumes in
  four layers written to the four colour channels of a half-size target and blurred, material
  bloom, deferred lights into two light-layer targets, then the colour passes on the scene
  target — sky boxes, terrain, wet surfaces, water, "main hard alpha" (render list 0: opaque
  and alpha-tested), "main fall-off" (list 10), grass / detail, "main soft alpha" (list 1:
  blended, sorted), particles — and post-processing (down-scale, bloom filter,
  `PostProcessPS`: brightness, saturation, contrast, tint, gamma), HUD. Checked (measured) on
  the main menu capture and on gameplay captures of Bordello (`KapowMulti.1.trace`,
  7,643 frames) and NightClub (`KapowMulti.3.trace`, 15,887 frames). Gameplay frames add the planar
  reflection passes (`Reflection`, ` Reflection - depth`, ` - render lights`, ` - Sky boxes`,
  ` - Main`, ` - Particles`). No `Refractions` or `Shadowmap` pass ran in either.
- **Frame calls**: 0x567e25 is the depth pre-pass begin (REDepth vfunc +8, 0x57bbb7): it
  binds the R32F depth target and fills it with FLT_MAX (0xa3f114). 0x581f81 zeroes
  REParticles' nine per-frame counters (+0x78..+0x98: particles per shader set, mesh
  particles, systems drawn).
- **REDeferredTerrain** (effect slot 0x11) is drawn only in the refraction pre-pass
  (0x56d299); the main frame draws terrain with REDeferredMain2.
- **Render list 9** (Sprite) is filled and never drawn by the deferred frame. Type-9 sheets
  are drawn by Sprite nodes (vfunc +0x98, 0x4c85e8) from Aux3DRA (gated by `sprites3D`),
  Graphics2DRA and the lens-flare path, with blendType 0 → dst 6 op 1, 1 → dst 2 op 1, 2 →
  dst 2 op 3, 3 → the sheet's own triple. In PC Part 2, 21 textures have a type-9 sheet; the
  only one a model references (`Sky_SunFlare_01`, three sky models) has a type-7 first sheet
  (measured).
- **Config keys beside the `renderOption_*` keys** (read by 0x8be7e4 through the same config
  singleton 0x41ca72): `shadowmode` — `stencil` (mode 1, the default), `shadowmaps` (0),
  `none` (2); `usescaledbuffers` — half-resolution buffers, default on (key absent → 1). The
  shipped PC configuration sets neither key: the three baked configs (0xc8f178, 0xc8e328,
  0xc8e2e0; loader 0x40d7e9) and the installed `local_config.txt` hold neither, and the
  launcher holds only `screensize`, `fullscreen` and seven `renderOption_*` names (measured).
- **Shadows**: in stencil mode only Point and Spot lights draw volumes, in 4 layers (passes
  0x11–0x14), then a blur. A mesh casts iff its node's `castShadow` (PivotNode+0x12b) is set
  and its model instance has a non-empty shadow item list (0x4995c6 → tree entry bit 0 →
  0x4764d1; re-tested in 0x5748e2; that this list is the shadow hulls is inferred from its
  use); the sheet's `castShadow` (+0xa2) is not read. A light gets the shadowed light-layer
  shader when `renderShadows`, the effect's own flag, `causeShadows` (+0x135) and
  `shadowPower` (+0x154) > 0 all hold, and never for Box or Frustum (0x582db0). In shadow-map
  mode the node flag is not read: a render item of the chosen LOD (sheet type ≠ 7) joins the
  caster list when its sheet's `castShadow` is on, and the node's box widens the fitted
  bounds when any item has `castShadow` or `receiveShadow` (0x565f39); `shadowSlopeBias` /
  `shadowDepthBias` (GFXEffect+0xf8/+0xfc) feed REShadowMap (0x58380a). Sheet `shadowPower ×
  globalShadowPower` (0 when `receiveShadow` is off) is sent as PS c16.y by 0x58acbd and
  0x58a836, but no DeferredMainPS or DeferredMain2PS path reads it: only the forward MainPS
  does, which the deferred frame reaches for mesh particles (REParticles 0x58d5f3 →
  0x58c8ee). `isLit` and the material-LOD choice (0x58ab34) are reachable only from
  REAdvTerrain and REForwardGrass, which neither render algorithm draws.
- **Occlusion culling** (`renderOptions_occlusionCulling`, 0x574048): software depth buffer of
  side 128 with coarser levels 64, 32, 16; at most 128 occluders per frame (0x443292); test
  0x40e0e4: a box whose nearest view z ≤ 0 is visible; a box whose screen rectangle is off
  screen is not visible; otherwise it is hidden iff its nearest depth is not in front of the
  stored depth over its whole rectangle, walking the levels from coarsest to finest;
  undecided at the finest level means visible. The per-part proxy buffer of a model is an
  occluder mesh.
- **Post chain** (0x57e066, 0x57bae4): the global node is the first enabled, in-scene
  GFXEffect (0x4b500c); the camera's own node overrides it for the post pass only; fog, LOD,
  light fade and shadow values always use the global node. `enableFilters` gates the bloom
  filter, the grade, gamma and noise; noise also needs a noise texture and intensity > 0; DOF
  and AA are independent of it. GFXEffect defaults: edgeDetectGradient 2, edgeDetectCutoff 3,
  focalDist 2, near 15, far 70, maxFocalBlur 0.75, gamma 1, shadowMaxRange 25.
  `noiseIntensity` is registered twice on the same getter and setter (0x4c0af2:
  "noiseIntensity" and a misspelt "noiseIntensisty"); the level nodes store both keys with
  the same value. `watchmen grademeta` lists the post-process settings of a level's GFXEffect
  nodes; the script blends several at run time.
- **Grade adjustment** (FXGfxEffectCtrl: MapValueCenter 0x73504c, InitializePlatform 0x735084,
  contrast 0x73c139, brightness 0x73c1e5, gamma 0x73c28f, saturation 0x73c33a):

      m(v, c)    = v > 0.5 ? c + 2(1 − c)(v − 0.5) : 2·c·v     v = option 0..1
      contrast   = node + (m − 0.5) · 1.1     (0xa3f068)
      brightness = node + (m − 0.5) · 0.5     (0x9e5dc8)
      gamma      = node + (m − 0.5) · 1.2     (0x9ecf08)
      saturation = max(node + (m − 0.5) · 1.5, −1)   (0x9e8320, 0x9e8468)
      centres (gamma, brightness, contrast, saturation):
        PC 0.6 0.6 0.6 0.5 · X360 0.5 0.7 0.6 0.5 · PS3 0.4 0.4 0.2 0.5 · other 0.5 each

  On PC at v = 0.5: +0.12 gamma, +0.05 brightness, +0.11 contrast. The four options start at
  0.5 (`SettingsState` properties `m_nbrigtness` [sic], `m_ncontrast`, `m_ngamma`,
  `m_nsaturation`, default "0.500000"; `command_set_default_settings` 0x82be66 stores the
  float at 0x9e6174), so a fresh PC profile adds exactly these offsets. With the same default
  the console centres give X360 +0 / +0.10 / +0.11 and PS3 −0.12 / −0.05 / −0.33 (gamma /
  brightness / contrast); the console executables were not read. A saved profile replaces
  the values. `materials.PLATFORM_ADJUSTMENT` carries them as `option_default` and
  `default_offsets` (`grademeta`).

### Lighting equation [bytecode + code]

`DeferredMain2PS` lights every opaque and alpha-tested surface (REHair, REMain and REGlass
are not reached). The sheet chooses the render list by `renderType` and the "extra" shader
variant when it has a real glow or specSize layer, `selfIlluminance` ≠ 0 or `twoSided`
(0x571d5d, 0x56bcb8). Per light, on display-encoded values with no sRGB conversion:

    n        = specularSize                       (× (specSize.g² · 256 + 1) in the extra variant)
    specular = specularPower · NH / (n − n·NH + NH) · NL
    glow     = selfIlluminanceColor · selfIlluminance · glow layer
    colour   = albedo · (ambient + lights + glow) + specular layer · (specular lights + glow)

Cube reflection (`reflectionType` 2) is a lerp toward the cube by specular layer ·
`reflectionLightFactor`, not saturated. `renderType` 10 adds gradient(sat(N·V)) ·
`fallOffPower` · (ambient + directional + positional diffuse + positional specular +
`fallOffColor`), after the vertex-colour multiply and before fog. In the extra variant the
glow term is inside both light sums, and the fall-off factor is 0 where `vFace` ≥ 0 (the back
side of a two-sided sheet; which sign is the front is inferred). The directional light gives
no highlight in any of the eight main-pass variants. (Read from the shader text of
`CreatePixelShader` calls 1036 and 1029 in `KapowMulti.1.trace`.) The gradient is the sheet's
`depthFadeGradient` string `pos,r,g,b,a|…` baked to a texture at load (0x525650, 0x524565;
parser 0x413360, keys at int(pos · 1000), clamped ends, linear between, white when empty).
Missing layers: specular white, glow white, specSize black; the specSize channel read is G.
Hair is alpha-tested (reference 95 / 255), not blended. Sheet offsets: `specularPower` +0x8c,
`specularSize` +0x90, `writeDepthBuffer` +0xa1, `twoSided` +0xa4. The constants z = 250 and
w = 2 pushed with every material are read only by the low-quality variant, as a scale and
bias; they are not rim or Fresnel terms. The hashes 0xf4142d28 / 0xb3ab3306 (`$specularData`)
are the sheet properties `specularSize` / `specularPower` of the selected sheet, not per
texture.

- **Gradient texture**: 128×1 A8R8G8B8, bytes B,G,R,A, each channel int(value · 255)
  truncated, alpha stored inverted (key alpha 1.0 → 0); only for type 10 or water with depth
  fade. Created white with alpha 0 and rewritten when the sheet's gradient is set. Of three
  texel mappings tested, position = i / 127 fits the capture best (measured: 48 draws, max
  difference 2.2 of 255). **UV scroll** uses scaled scene time.
- **Pixel shader constants**: c2 = (specularSize, specularPower, 250, 2); c11 =
  (normalMapPower or 0, selfIlluminanceColor · selfIlluminance); c12 = (reflectionLightFactor,
  reflectionBumpPower); c14 = (fallOffColor, fallOffPower). c16 `$factors` = (normalMapPower
  when `enableNormalMapping`, else 0; sheet shadowPower × globalShadowPower); c17/c18
  `$effectAttenuation` from sheet+0x218 (only .y read: a scale and bias fading the normal-map
  power); c28/c29 `$uvChannelSelector` from sheet+0x238 (UV_CHANNEL_SELECTION variants); c13
  `$wetSurfaceConstants` = (1/waterTileScale, waterMaxDisplacement [read by no shader],
  fresnelPower, maxReflection), with s4 = the sheet's height layer and s5 = the
  water-simulation normal map (0x56debe). Confirmed on gameplay captures (measured): 63
  skinned draws of a Dominatrix (3 frames) and a Heavy (3 frames) equal `sheet.json` to
  float32 on every register the bound shader reads. Registers a variant does not read keep
  stale values (c12 on non-cube variants, c14 on non-falloff ones). The full fall-off cube
  variant reads c12.x only; `reflectionBumpPower` (c12.y) is not read by it.
- **Reflection**: effective type per 0x529e14; the cube is the nearest of the CubeMapNodes
  that are candidates in that frame. `FUN_004d5ca9` (from `MasterRA::vfunc_01` 0x561521)
  rebuilds the candidate list every frame from all cube nodes, keeping a node only if byte
  +0x54 ≠ 0, bit 0 of +0x40 is set and byte +0x55 ≠ 0 on the node and on all its parents
  (0x48e028); position = node+0x88. `FUN_004d1299` takes the smallest squared distance to the
  object's world translation, or null when there is no candidate. +0x55 is the node property
  `visible`; +0x54 and bit 0 of +0x40 together are `Node::IsEnabled` (0x481762), the getter
  of `globalEnabled`; that bit 0 of +0x40 is the enabled state of the parents is inferred.
  The run-time switch is `CullingCtrl`: `Culling` 0x70e0a4 runs a sphere overlap (radius 1.0,
  mask 0x10) at the camera position, `InsideFilter` 0x70dfa8 / `InsideTest` 0x7111b9,
  `GetCullingGroups` 0x705410, `CullUncullSplit` 0x7052b9 and `ApplyCulling` 0x70e06e →
  0x7054b8, which calls `Node::SetVisible` 0x48f69a with 0 on the culled and 1 on the shown
  `CullingVisibilityGroup` nodes (native `PVSRootNode`), so a cube node below a hidden group
  is no candidate. `StateMain` 0x705138 sends `command_viewport_render_begin` once per frame:
  viewport 0 in game modes 1 and 4, viewport 1 in mode 2, not in mode 3; the position is that
  of `CameraLib.GetCamera(0)` in every mode but 3 (0x704d7f). The controller is also a
  viewport-render listener (0x70db16); whether that listener fires in modes 1 and 2 is not
  established. `Culling` returns at once when the controller's own +0x54 is 0 or bit 0 of
  +0x40 is clear. Any other switch of the flags at run time is not established. A sheet whose
  reflection type is not cube gets a NULL cube and c12.x = 0 even when its shader variant has
  the cube sampler; a shader without the cube sampler leaves stage 3 as the last draw set it.
  Measured on three D3D9 captures (Bordello, NightClub), counting the draws whose pixel
  shader declares `dcl_cube s3`: the nearest candidate under the culling rule is the bound
  cube in 4,041 of 4,041 draws of 87 frames (file state alone: 3,254) and in 659 of 659 draws
  of 18 other frames (nearest of all nodes of the level file: 586 — Bordello 328 of 328,
  NightClub 258 of 331); in the seven frames with the camera in two groups only the union of
  their lists fits (312 of 312; intersection 250). The terrain looks up its cube only while
  its own weak handle is empty and then keeps it (0x537194, 0x537296, 0x538a8e; when the
  handle is emptied was not read). `levelmeta` applies the rule to the state of the file
  (`cube_maps[].candidate_at_load`, `models[].cube_map`) and per culling group
  (`culling.groups[].cube_maps`, `models[].cube_map_by_area`; LEVEL_META.md).
- **CullingBox** (`CullingCtrl.InsideTest` 0x7111b9): inside iff |local|·2 ≤ (width, height,
  depth); depth from MockupBox+0x1a0, CollisionBoxNode *(+0x198)+0x2c or Light+0x174, and
  unbounded for any other class. `CullingCtrl.Culling` 0x70e0a4 collects boxes with a physics
  overlap sphere of radius 1.0 and mask 0x10 at the test position. `levelmeta` lists the boxes
  under `culling`.

Toolkit (`wlib/materials.py`, `--materials engine`): roughness (2 / (n + 2))^0.25, F0 = 4 · (2
/ (n + 2)) · peak through `KHR_materials_specular` / `KHR_materials_ior`, a display-space
correction of both (the 0.6 lit level in it is the test scene's, not an engine value),
emission, alpha mode from the render list. Where F0 is 0 (no highlight in the game) the
roughness written is 1.0 without a texture: the lobe's width has no meaning there, and a
viewer that ignores `KHR_materials_specular` would otherwise show a highlight the game does
not have. Measured against a reference implementation of the equation: 3 to 17 % lower mean
error than the legacy materials on skin, clothing, latex and hair in three.js and Blender;
not on every light direction; lace and ring of the Dominatrix suit slightly worse. The rim
term and display-space lighting dominate what is left and cannot be expressed in glTF.
Specular and glow are tinted by the vertex colour in the game but not in glTF. The legacy
bake `roughnessGen.png` took the specSize layer for a matte map (roughness rising with
specSize) and used sqrt(2 / (n + 2)), which is the GGX alpha, not glTF roughness; a larger
specSize is a larger exponent, a narrower and — the lobe is not normalised — smaller
highlight: lower roughness together with lower specular strength.

### Render lists, alpha and blend states [code + data]

- `0x582eb6` (callers 0x58a836, 0x58acbd, 0x571d5d) sets the blend state from the sheet
  (blendType +0x154, srcBlend +0x158, dstBlend +0x15c, blendOp +0x160), then the cull mode
  from `twoSided`. The editor shows `blendType` only for render types 1, 7 and 9 (mask 0x282
  in 0x525d0e), and no sheet in the corpus sets it on another one; the draw path also applies
  it to a type 0 / 10 sheet with opacity < 0.99 (one Part 2 sheet is of that kind,
  `Sewer_Dirt_02`, blendType 0).

  | blendType | SRCBLEND / DESTBLEND, BLENDOP | result |
  |---|---|---|
  | 0 standard | SRCALPHA / INVSRCALPHA, ADD | alpha blend |
  | 1 add | SRCALPHA / ONE, ADD | dst + src·a |
  | 2 subtract | SRCALPHA / ONE, REVSUBTRACT | dst − src·a |
  | 3 manual | the sheet's three values | D3DBLEND 1…11, D3DBLENDOP add 1, subtract 2, revSubtract 3, max 4, min 5 |

  The sky box path (0x589dd9) uses ONE / ONE ADD for `add` and ONE / ONE SUBTRACT for
  `subtract`. Data: first sheets with a non-standard blend are used by 11 models — add: 4 sky /
  flare models, Disco_Ball_01, PickupTruck_OnFire, Sedan_BurnedOut; manual: `Sky_stars_01`
  (SRCALPHA / DESTALPHA) and `Sky_SunRay_01` (SRCALPHA / ONE) on sky boxes; subtract:
  Rorschach and Rorschach_Dry (two inkblot textures with `blendType` 2 and `renderType` 1:
  white blots on black, subtracted from the mask under them).
- **Render list and alpha** (0x5739d0, 0x57552b, 0x571d5d, 0x429e77). The list is the
  sheet's renderType; a type 0 or 10 item whose alpha (sheet opacity × item opacity × LOD
  weight) is below 0.99 (double at 0xa000b0) goes to list 1 and is drawn with the sheet's own
  blendType. Lists 2, 6 and 9 are not drawn by 0x56f9fb. The opaque lists are drawn with
  blending off (blending is enabled only by passes 3, 4, 7 and 0x1a). The alpha test is
  enabled from bit 0 of the layer-0 texture buffer's flags, which the loader copies from the
  header's `u8 hasAlpha`; pixels are not inspected; the capture shows `D3DRS_ALPHAREF 95`.
  Cull is none when twoSided; blend triple by blendType 0–3 (≥ 4 leaves the state
  unchanged); depth mode 0 or 2 by writeDepthBuffer.
- **Culling** (code + capture): the render-state cache keeps the cull mode in bits 4–7 of
  state+0xB8 (`FUN_0042aa66`); `FUN_00571d5d` sets `D3DCULL_NONE` when the texture sheet's
  two-sided byte (sheet+0xA4) is set, otherwise the value on the state stack. Model draws in
  the capture use `D3DCULL_CW` or `D3DCULL_NONE`; `D3DCULL_CCW` occurs only for light volumes.
  So the front face is the side the stored normal is on (cull state and measured winding; the
  projection is read too, see "Handedness: view, projection, cull" below).
- **Sky pass and opacity**: the deferred frame draws render list 7 in the pass `Sky boxes`
  (0x56f9fb: effect slot 0x5c, the list at +0xd0) through RESkyBox vfunc 4 (0x58bc85), one
  call of 0x589dd9 per item. 0x589dd9 sets pixel-shader constant 0 to (0, 0, 0, sheet+0x98)
  with 0x42ab39 (0x589e5e `fld [esi+0x98]`, call at 0x589e6a; device vtable +0x1b4,
  SetPixelShaderConstantF); sheet+0x98 is the opacity 0x5739d0 multiplies into the item alpha
  (0x573db2). The item alpha itself (node opacity × LOD fade) is not read by this pass.
  `SkyBoxPS` (4 instructions, bytecode): `texld r0, v1, s0`; `mul r0, r0, v0`; `mul oC0.w,
  r0.w, c0.w`; `mov oC0.xyz, r0` — alpha = texture alpha × vertex alpha × opacity. Blend
  factors by blendType: 0 → SRCALPHA / INVSRCALPHA (0x42aa07(5, 6)), 1 and 2 → ONE / ONE, 3 →
  the sheet's triple. The pass begin (0x58469d) sets bit 8 of the render-state word next to
  the blend factors (0x42a9d0(1)); that this bit is the blend enable is inferred from its
  place, not traced to SetRenderState. Alpha test is on only when the material flag bit 0 is
  set (reference sheet+0xa0). So a type-7 sheet with the standard blend type and opacity 0
  adds nothing to the frame: `skyflash` and `moon_01` of Part 1 (opacity 0.0, blendType 0,
  no texture alpha). Not established: whether a script or effect (`FXLightningLightUpSky`, UI
  string "Sky Flash Model" at 0xa6fc10) changes the sheet or swaps the model at run time. The
  node's own `opacity` (BaseModel node+0x1b8, clamped 0..1, copied to item+0x18 by 0x5835f8)
  multiplies the sheet's; it is exported per placement (`levelmeta` `models[].opacity`) and
  not multiplied into the model files.
- **Header flag against pixel alpha**: Part 2 PC 931 of 937 agree (6 flagged but fully
  opaque); Part 2 X360 905 of 908 (one unflagged DXT1 with alpha pixels, `ArrowMore.bmp`);
  Part 1 PC 1,144 of 1,152 (8 flagged but opaque). The byte is at the same place in the X360
  header: equal on all 908 shared textures. PS3: not checked. The 20 `hasAlpha` buffers on
  `renderType` 0 sheets (`Sewer_Dirt_02`, two terrain textures) blend only through the
  opacity rule above.
- **Toolkit rule** (engine materials): BLEND iff renderType == 1, or opacity < 0.99 on a type
  0 / 10 sheet (the only types 0x5739d0 moves to list 1 for their alpha) or on a sky-box (7)
  sheet (exported as base-colour alpha); else MASK when the header flag is set; else opaque.
  The MTL writes that opacity as `d`. Vertex alpha gives BLEND on sky box (7) and sprite (9)
  sheets and on materials without a known sheet; with engine materials vertex alpha does not
  select BLEND. `rig_glb.material_alpha` for `extract --glb`: `doubleSided` = `twoSided`
  (true without a `sheet.json`); cutoff `alphaThreshold` / 255 (95 → 0.372549), 0.5 when the
  sheet has no threshold, and no alpha mode at all when the threshold is 0; normal texture
  `scale` = `normalMapPower` when it is not 1, and no normal texture when
  `enableNormalMapping` is false. The legacy character writer (`variant_glb.buffer_vertex_attrs`:
  PC format 5 / 6 render buffer with the same offset, vertex count and stride, else nothing)
  keeps `doubleSided` true, does not make a character material BLEND on `renderType` 1, and
  gives a part whose vertex alpha varies a BLEND copy of its material.
- No per-material rule sends a model to `REDeferredMain2`: the `DeferredRA` constructor 0x574f74 sets +0x3c4
  to 1 and calls the toggle 0x567dce once (0x575041), which flips it to 0 and stores {2, 2, 2, 2}; the toggle
  has no other caller and no data reference, so the main, wet, terrain and fall-off model lists always use
  REDeferredMain2 (read from code). Not established: console shader microcode (FORMATS_MISC.md).

### Vertex colour (`re/vcolor.md`)

Shader archive: 243 shaders (95 vertex shaders, 73 of which declare `COLOR0`), all
disassembled; 240 of the 242 shaders the game creates in the capture match an archive entry
by opcode sequence. The integer in a shader's file name is the hash of its compile key
(`FUN_0042a25c`: name, profile, each `#define` in alphabetical order, through the engine CRC
`FUN_00423d7c`); reproducing it names the define set of 224 of 243; 19 define sets are not
established. Three of the unnamed entries (`MainVS-1480351135`, `MainVS901430857`,
`SimpleLightVS1431484195`) are requested by no PC compile site (every "MainVS" and
"SimpleLightVS" call site read); they are the TERRAIN variants with the vertex colour
replaced by (1, 1 − v.w, 1 − v.w) of a texcoord.

- What it is (bytecode). `DeferredMain2VS` with `VERTEX_COLORS` passes TEXCOORD0 = (r, g, b,
  a · `$alphaFactor`) (`mul o1.w, c11.x, COL.w` / `mov o1.xyz, COL`); without the define the
  shader does not declare `COLOR0` and passes (1, 1, 1, `$alphaFactor`). `DeferredMain2PS`
  ends with `mul oC0.w, r2.w, v0.w` (output alpha = diffuse alpha × vertex alpha) and `mul
  r1.xyz, r0, v0` (the complete lit colour — diffuse lighting, specular, glow, reflections —
  × vertex rgb), fog after. All 16 `DeferredMain2PS` variants and the lit `MainPS` /
  `DeferredMainPS`, `MainVertexLightPS`, `SimpleLightPS` and `HairPS` have this structure.
  No shader uses a model's `COLOR0` as ambient occlusion on ambient only, as a layer weight,
  as a sway weight or as a specular mask. The depth and shadow passes do not declare it, so
  vertex alpha does not affect depth or shadows.
- When it is used (code + capture). Per draw item `FUN_0056bc16` calls
  `FUN_00569734(skinned, hasColor)` with `hasColor = *(u8*)(MeshBuffer + 0x31)`, the first of the
  two flag bytes of the file's MeshBuffer header (`FUN_004336ec`); +0x32 is `hasAlpha`.
  `REDeferredMain2` (`FUN_00570d06`, vtable 0xA3E81C) holds 12 vertex shaders, { –, `SKIN`,
  `TERRAIN` } × { –, `VERTEX_COLORS` } × { –, `TANGENTSPACE` }. In the capture every model
  colour-pass draw uses `DeferredMain2VS`: 5,524 format-5 and 1,620 format-6 draws with
  `VERTEX_COLORS`, 8,120 and 2,916 without. No reader of `hasAlpha` was found in the render path (by
  search, not exhaustive).
- The flags (code + data). The mesh builder (0x434341–0x43469d) clears `hasColor` when the
  minimum of all colour components is 1.0 and `hasAlpha` when the minimum alpha is 1.0;
  `hasAlpha` forces `hasColor`. On the files, `hasColor` equals "has a non-white vertex" on
  2,657 of 2,657 format 5 / 6 buffers: 1,204 with neither flag (every byte 255), 1,400 with
  colour only, 53 with varying alpha (21 of those with rgb all white).
- Census (data): 387 of 735 models, 1,453 buffers, 1,289,427 vertices; 39 models under
  `art/characters` and `Animation`. No palm, fern or tree buffer has colours. Mean factor
  0.84 (mean R, G, B 214 / 215 / 216); 51 % of coloured vertices exactly white, 85 % grey (r
  = g = b); 99.7 % have alpha 255. The 53 alpha buffers are decals, puddles, wine stains, sky
  layers, disco-ball glints, garbage piles and Rorschach's `layer03` / `layer04`; their alpha
  fades to zero at the border. What produced the values (bake or paint) is not established.
- Colour space (capture): the trace contains no `SRGBTEXTURE` or `SRGBWRITEENABLE` call, so
  the multiply acts on display-encoded values.
- Toolkit: COLOR_0 only for buffers with `hasColor`; VEC4 float, rgb sRGB → linear (the
  engine multiplies display-encoded colour, glTF linear base colour), alpha as stored
  (`rig_glb.linear_vertex_colors`).

### Tangent frame, culling and winding (`re/vcolor.md`)

- Vertex shader (bytecode): rigid `TANGENTSPACE` passes normal, tangent (TEXCOORD1) and
  bitangent (TEXCOORD2) raw; skinned transforms each by the blended bone matrix and
  normalises it on its own. No cross product.
- Pixel shader (bytecode): `x, y = 2·tex − 254/255`, both × `$effectFactors.x` (the sheet's
  `normalMapPower`), `z = sqrt(1 − x² − y²)`, `N′ = normalize(x·T + y·B + z·N)` with the
  STORED tangent and bitangent (`mul r1.xyz, r0.y, v5` / `mad r1.xyz, r0.x, v4, r1`). No
  handedness sign, no orthogonalisation. `TWO_SIDED` variants negate the normal by `vFace`.
- Stored data (1.80 M format 5 / 6 vertices, 1.40 M triangles of Part 2 PC): tangent and
  bitangent are unit length; the tangent agrees with the geometric ∂P/∂u and the bitangent
  with +∂P/∂v on 97.5 % of triangles; `s = sign(dot(cross(N, T), B))` is + on 66.5 % and − on
  33.0 % of vertices (mirrored UV islands); |N·T| > 0.1 on 9.5 % (a 244,791-triangle sample
  gave 29 %; the two figures have not been reconciled; median |n.t| 0.035), |T·B| > 0.1 on
  13.9 %, B more than 10° from ±cross(N, T) on 15.5 %; 99.85 % of triangles wind clockwise
  against their normals (the counter-clockwise face normal agrees with the vertex normals on
  0.16 % of the sample).
- What this means for the export (impl): the engine's space is left-handed. "Clockwise
  against the normal" is a statement about the numbers read right-handed, i.e. about the
  mirrored frame (`--frame mirrored`, the layout of releases before 1.4.0), where the writers
  reverse the winding of a primitive that carries normals. In the default true frame (x =
  −engine x) the reflection reverses the sense of every triangle, so the FILE order is
  counter-clockwise seen from the normal side — glTF's front face — and is written as it is.
  TANGENT there has x negated and w negated: glTF's bitangent is cross(N, T)·w, and cross(S n,
  S t) = −S cross(n, t) for the reflection S, while the stored bitangent reflects as a vector.
  Checked on three real sign models and two full character exports: the counter-clockwise
  triangle normal lies on the side of the vertex normals in the same number of triangles in
  both frames (56 of 56, 184 of 184, 13,476 of 13,484, 11,398 of 11,410), and the true-frame
  indices of the signs equal the file's. That Kynapse's navigation space is the engine's with
  x negated (bridge 0x48110f, NAV_DATA.md) fits the same picture.
- Toolkit: NORMAL as stored; a primitive that gets NORMAL has its triangles reversed when they
  wind against it. TANGENT = stored tangent, `w = −s` (`model_mesh.gltf_tangents`,
  `green_up=False` gives +s), written only for a material with a normal map; the embedded
  normal texture has green inverted. A GLB without NORMAL is shaded flat by glTF consumers;
  no model GLB of the six-set export lacks NORMAL (§15).

### Handedness: view, projection, cull (`re/frame_and_pair_height.md`) [code + measured]

- **Projection** `FUN_0042bb74(fovDeg, near, far, aspect, out)`: t = tan(fov/2 in radians);
  out[0] = 1/(t·aspect), out[5] = 1/t, out[10] = far/(far − near), out[11] = 1.0 (0x42bc0b),
  out[14] = −near·far/(far − near) (0x42bc1e), the rest 0: row vectors, clip w = +view z, depth
  0..1, the left-handed Direct3D form. Twins: PC Part 1 0x42a9c3 (identical instructions), Xbox
  360 Part 2 `FUN_82a654e0`, PS3 Parts 1 and 2 0xc5468 (same values; lanes from the permute
  masks at 0x1482460 in Part 2).
- **View** = rigid inverse of the camera node's world matrix, no axis sign changed:
  `FUN_00560cba` (node +0x58 at 0x560d1e → `FUN_004210e7` → `FUN_00420f81`; projection at
  0x560da2; view·projection after it). Twins: PC Part 1 `FUN_0055f4a4` / 0x41d319 (node +0x54),
  Xbox 360 `FUN_8232d728` / `FUN_82a80120` (node +0x60, projection inline), PS3 Part 2 inside
  `FUN_004223e0` (0x4228a8, 0x42293c) / `FUN_000a1d48`.
- **Node matrix**: `FUN_00422a16` writes m01 = 2(xy − zw), m10 = 2(xy + zw), m02 = 2(xz + yw),
  m20 = 2(xz − yw), m12 = 2(yz − xw), m21 = 2(yz + xw); with row vectors that is conj(q)·v·q,
  determinant +1. PC Part 1 0x41f60a has the same elements. Not located on the consoles.
- **Cull field** (bits 4–7 of state +0xb8) per platform. PC: the Direct3D value, default 2 =
  D3DCULL_CW (constructor `FUN_00429236`), passed to `SetRenderState(0x16, …)` at 0x459163;
  two-sided 1; the "Reflection" pass sets 3 (0x56cdad). PC Part 1: constructor 0x42609d, flush
  0x45441d, identical. PS3: 0 "counter-clock-wise", 1 "clock-wise" (default, constructor
  `FUN_000adf90`), 2 "none" (names at 0x14821d8 / 0x14821f0 / 0x1482200); applied as culling
  off for 2, else cull face 0x404 + field (`FUN_001533f0`, flush `FUN_00158fc8`); front face
  0x901 set once (0x16d47c in `FUN_0016d230`). Xbox 360: default 2 (`FUN_82a72bb0`), the
  mirrored pass sets 1 (`FUN_828c3a68`), a full-screen helper 0 (0x82a32408); the flush
  `FUN_82a32ae8` passes the field unchanged to `FUN_82596548` (0x82a3349c), which writes it
  into the low 3 bits of device +0x2948 (the rasteriser mode word; bit meanings inferred:
  cull front, cull back, front-face sense). Mirrored pass against default on the three
  platforms: PC 2 → 3 (PC Part 1 0x5626cd), Xbox 360 2 → 1, PS3 1 → 0 (`FUN_00437f08`).
- **PS3 viewport** `FUN_00153578` (call at 0x153754): scale (w·0.5, −h·0.5, 1.0), offset
  (x + w·0.5, y + h·0.5, 0), depth 0..1; the height is negated at 0x1536a4. PS3 Part 1 has the
  same functions at the same addresses, word for word apart from branch targets and TOC
  displacements (projection 81 words, inverse 46, constructor 117, cull 45, viewport 197,
  flush 283).
- **Files** (measured, raw model data of the current export): `rorschach.model` 5,281
  vertices, 6,868 triangles, 6,866 against the normal; two signs 2 of 2 and 12 of 12; index
  lists equal on all six sets; positions equal (0 on PC Part 1 and on the signs, at most
  0.00049 m on the console character, half floats).
- Verdict: the true-handed marking is confirmed from code on pc_p2, pc_p1, x360_p2, ps3_p2
  and ps3_p1 (up to the graphics library's raster origin and winding
  sense, inferred); not established from code on x360_p1 (no unpacked image), whose files are
  the same as the other five sets'.

### PC `ATI2` normal maps store Y first [data + bytecode + render test]

Direct3D 9 `ATI2` keeps the Y block first and the X block second. `texture_decode.ati2_xy`:
PC enum 9 decodes X from the second block, Y from the first. The per-platform format table at 0x009E8F78 gives the format (normal maps PC 9
-> X360 10 -> PS3 7), not the channel order: the X360 (enum 10) and PS3 (DXT5) layers are
X-first. Evidence:

- bytecode: sampler `.x` goes with the tangent, `.y` with the bitangent (instructions above).
- mixed partials on the art: a tangent-space normal of a height field satisfies ∂x/∂v =
  ∂y/∂u. On 59 PC character normal PNGs decoded first-block-to-red the pair correlates 0.17 in
  the median and the swapped pair 0.57 (57 of 59 files favour "swapped"); on 57 Part 1 PC
  files 0.13 against 0.85 (57 of 57); on the X360 and PS3 copies of the same maps 0.78 against
  0.15 (59 of 59 the other way). The sign is positive in 230 of 234 files: Y points along +v,
  the stored bitangent. One texture (`Generator_01`, correlation −0.92) has the opposite
  green sign; it is left as authored.
- renders against a numpy rasteriser with the pixel shader's math, in three.js r160 and
  Blender 5.0.1 (Cycles), median angle between the consumer's shading normal and the
  reference, three.js / Blender, swapped decode against the correct one:

      model                  swapped PNG, no NORMAL   character GLB   extract --glb
      Fimale_GimpSuit_01     14.4° / 17.0°            1.1° / 1.4°     1.1° / 1.4°
      NightOwl_No_Mask       12.2° / 13.9°            1.1° / 1.0°     1.4° / 1.2°
      Generator_HoneyPot     (no GLB)                 —               0.9° / 0.4°

  With the correct PNG and green inverted for glTF, TANGENT `w = −s` gives 1.1° / 1.1° / 0.9°
  in three.js and `w = +s` 17.0° / 8.2° / 2.2°. With the swapped PNG no choice of `w` or of
  the green flip comes below 10° on the two characters. Blender's importer ignores TANGENT
  and builds its own from the UVs, so there only the texture decides. The remaining degree is
  texture filtering and the non-orthogonal stored bitangent, which glTF cannot carry. No real
  game frame was used as reference.

### How a model's textures are resolved [code + data]

- `ModelRes::Read` 0x547006: the header holds `u32 nTex { bool flag; string path }`; the
  string is a full asset path (`/art/characters/bikers/textures/head.bmp`). Each goes through
  0x49ebc2 → 0x49b2b2 → the AssetManager lookup 0x55243f by that path. The submesh record
  0x542541 indexes this list. No bare-name lookup exists; a texture is never looked up by
  material name.
- Data: 120 character model headers, 247 references, all full paths; 245 exist in the
  texture tree (the two missing are `…/baseballbat/texture/Nail.bmp`). Twelve bare names
  occur in more than one folder of Part 2 (`head`, `head02`, `EnemyEye`, `skinarms`,
  `Biker_DenimVest1`, `Head_Beard`, `KnotTop_LargeHeadF`, `Teeth`, `EyeBlow`, `WomanMouth`,
  `white`, and `gray`, which only the full extract shows and only helper models use); 30
  texture folders end in upper-case `.BMP`; two have a blank before the dot
  (`rorschachspots01 .bmp`, `RorschachSpots02 .bmp`). Letter case: §15 "Asset names".

### Texture sheets [code + data]

- A Texture asset holds one or more `TextureSheet` objects. Each has a `name`, a 64-bit
  `uniqueID` and, besides the material switches, eight path properties: `diffuseMapOverride`,
  `normalMapOverride`, `specularMapOverride`, `specSizeMapOverride`, `glowMapOverride`,
  `heightMapOverride`, `fallOffMapOverride`, `ambOccMapOverride` (names from the executable's
  strings; hashes matched in the headers). In the header a property record is `[salt
  u32][key hash u32][type hash u32][payload dwords u32][payload]` (20-byte records; both
  hashes the engine name hash of the strings), the salt the same for all records of one
  sheet; a string payload is `[dwords u32][bytes]`, a `uniqueID` payload is the id's high
  dword then its low dword (data).
- Material switches, from the registration strings of texturesheet.cpp (0xA2F7A7 onward):
  `renderType` (integer), `isLit`, `writeDepthBuffer`, `twoSided`, `enableNormalMapping`
  (truth), `alphaThreshold`, `blendType` (integer), `opacity`, `normalMapPower` (number).
  `renderType` values: 0 Standard, 1 Standard with blending, 2 glass, 3 water, 6 hair, 7
  skybox, 9 sprite, 10 falloff, 11 wet (editor string `items=Standard:0,Standard with
  blending:1,Glass:2,Water:3,Hair:6,SkyBox:7,Sprite:9,Falloff:10,Wet surface:11`);
  `blendType` from `items=standard:0,add:1,subtract:2,manual:3|caption=blend type`.
  `twoSided` is the byte at sheet+0xA4. `alphaThreshold` is the alpha-test reference, 0..255.
  `texture_sheet.texture_sheet` reads the first sheet of a header; the further sheets are
  named alternatives, not defaults; texture extraction writes the result as `sheet.json`
  beside the PNGs (with `stored_name` and `overrides`).
- Animated sheets [code]: constructor 0x525964 (`enableAnim` +0xa7 = 0, `animDelayInMs` +0xa8 with +0xac =
  ms / 1000, frame +0x6c = 0, frame player +0x68 = null). The per-frame sheet update 0x5231de first counts +0xac
  down by the script clock (0xe14304); once it is ≤ 0 and a frame player exists, +0x6c = the player's current frame
  (0x52fb0d: time accumulates, and while it exceeds the frame's duration the player steps on, 0x52c75e, reading the
  next frame index 0x52929b and duration 0x5292bb). The same update scrolls four UV offsets (+0x128..+0x134). Every
  layer getter (0x49c838 → 0x49be2d) uses +0x6c as the index into the texture's frame table, so an override
  texture is drawn at the same frame as its sheet.
- Sheet lookup: a collection node selects sheets through `textureSheetsDescription`
  (`BaseModel::Get/SetTextureSheetsDescription` 0x49f95e / 0x49d26c; setter dispatcher
  0x4a6ed7; the getter writes `%d,%d,%d,%s,%s,`): the first token is a version. Version 1 →
  0x4a544a, records `slot,pivot,<texture path>,<sheet id>`; version 2 → 0x4a56c2, records
  `slot,pivot,lod,<texture path>,<sheet id>` (the stored string is `2,` followed by records
  `modelSlot,pivot,lod,<texture path>,<sheet id>,`). Per record: slot, pivot and LOD are
  bounds-checked; every mesh of that slot / pivot / LOD whose own texture path equals the
  record's (0x53bc74, string compare; the branch returns the mesh's Texture object) gets
  `0x524caf(texture, id64)`: a linear search of the texture's sheet array for the 64-bit
  uniqueID (+0x48 / +0x4c). Not found → the FIRST sheet. A later matching record overwrites an
  earlier one. No record → first sheet. There is no default flag and no name hash. Data: 2,996
  records in 390 fragments; 2,411 name the first sheet, 330 another one, 147 an id the texture
  does not have (→ first), 108 a texture not in the corpus. All enemy records are pivot 0,
  LOD 0. Sheets per texture (936 textures): 1: 769, 2: 123, 3: 24, 4: 14, 5: 2, 6: 1, 8: 3.
  The deprecated property `textureSheets` (the fragment JSON's `texture_table`) is registered
  beside it with the message "Texture sheet string has been updated, use
  texturesheetsdescription instead". The sheet a submesh uses is the one the placing
  fragment's `textureSheetsDescription` names per model slot, else the first; the export gives
  every part the sheet its outfit node selects.
- Data, end to end: `bikers/textures/head.bmp` has the sheets `default` (uniqueID
  0x47b2ba3e66d9986d) and `Goatee` (0x47bed84ecd7a1a32); Goatee's `diffuseMapOverride` is
  `/art/characters/bikers/textures/head02.bmp`. In `ThugFace` the node of type 13
  (LARGE_HEAD_GOATEE) names `…/bikers/textures/head.bmp,5169807255234288178` = the Goatee id,
  the node of type 0 (LARGE_HEAD_1) names the default id, both for `Large_Head_1.model`. So
  the large thug's rigged head is `Large_Head_1` wearing `head02`'s diffuse on `head`'s other
  layers. `knottops/textures/head02.bmp` has the sheets `default` and `NoBear`, without
  overrides. Diffuse-only texture folders such as `Heavy_Outfit2..4`, `Biker_DenimVest2/3`
  and `Heavy_ButtonBlue` are override targets of other textures' sheets.
- How a sheet's layers reach the renderer: a sheet holds a resource handle per layer
  override: +0x190 diffuse, +0x19c normal, +0x1a8 specular, +0x1b4 glow, +0x1c0 height,
  +0x1cc fallOff, +0x1d8 ambOcc, +0x1e4 specSize (setters 0x524749, 0x52479d, 0x5247f1,
  0x524845, 0x524899, 0x5248ed, 0x524941, 0x524995; a sheet may not name its own texture,
  0x5243d3). Its own texture is at +0x64. `0x4991f0(sheet, layer)` returns the override handle
  of that layer when it is set, else the sheet's own texture (layer index 0 and 1 diffuse, 2
  normal, 3 height, 4 specular, 5 glow, 6 fallOff, 7 ambOcc, 8 specSize). `0x49c838(sheet, layer)`
  calls it and then asks THAT texture for the same layer (0x49be2d). The material
  binds call 0x49c838 per sampler: 0x58a849 … 0x58a923, 0x58acd0 …, REDeferredMain2 0x571da8
  …, the sky box 0x589d35 …. So an override replaces one layer with the same layer of another
  texture, on whichever sheet the mesh wears — the first included. Data: 43 textures have
  overrides; 3 on their first sheet (`KnotTop_TShirt` → `KnotTop_TShirtBeige`, `SkinTorso` →
  `KnotTop_SmallTorsoSkin`, `denim` → `DenimB2`).
- Engine layer → file slot: 0, 1 → 0; 2 → 1; 3 → 4; 4 → 2; 5 → 3; 6 → 5; 7 → 6; 8 → 7
  (0x49be2d, getters 0x49bcbe…0x49bdff; loader 0x5382aa stores the slots in file order). So
  the shader's "extra" input is slot 3 (glow) or slot 7 (specSize), and file slot 4 is the
  height map (KAPOW_NAZ_FORMAT.md §4.2).
- Animated sheets (0x5231de): scroll offset i grows by `fmod(speed_i × game step, 1.0)` per
  frame and is not wrapped (speeds at sheet +0x114..+0x120, offsets at +0x128..+0x134). A
  start delay at +0xac counts down by `timepassed`; once it is ≤ 0 the flipbook timer
  (0x52fb0d) adds `timepassed` and steps a frame each time it exceeds the frame duration.
- Run-time sheet changes (block flash and the override-model path at call-site level only):
  MaterialSheet registry: dead. Runs: block flash, event 84 (`SetTextureSheetData` 0x677be0
  copies the sheets of `_emodelntoflashing`; copied back at the next state start). Runs:
  `WeaponBase.SetSheetFromModel` 0x8b38c3 from `StateDetach` 0x8b4780 (durability 0 → ref;
  game mode 1 → glowing; mode 2 → ref), `StateAttach` 0x8b53e0 (ref) and
  `command_viewport_render_begin` 0x8b3578 (owned → ref; not owned in game mode 3 → viewport 0
  glowing, viewport 1 ref). Runs: sequence tracks on sheet properties. The Rage sheets are
  animated by an auto-started sequence but only the disabled Rorschach_Rage model uses them
  (never shown: `LevelSceneCtrl._emodelrshrage` is returned only by `command_get_rage_model`
  0x69ed29, whose hash 0x0599741a occurs once in the image, at its registration (measured);
  the node is disabled in the five Part 2 play levels (measured)). Not traced:
  `AiSheetChanger`, `CloneSheet_Prototype`, the bodies of `SetTextureSheetData` and
  `SetSheetFromModel`, whether weapons receive `viewport_render_begin`. Wet / dry
  (NiteOwl_Dry, Rorschach_Dry) are separate models, not sheets. Nothing was found that swaps
  sheets by damage.

### Light node [code; constants from exe bytes]

- Constructor 0x4a3d8e: type 1; range 25.0 (0x9f8094); `attnStart` 0.75 (0xa01020);
  brightness 1.0; shadow power 1.0; cones 45 / 55 (0x9fffa8 / 0xa0101c); texture offsets
  −0.5, scales 0.5.
- Type 5 is stored as 2 with `textured` set (0x4a1c4a). Range floor 0.2 (0x9ebc18). The outer
  cone setter 0x49e119 keeps inner ≤ outer. `distFadeEnd` is zeroed for types 0, 3, 4
  (0x499bb3 via 0x4a3f99). The axis is local +Z (0x9e808c = (0, 0, 1)).
- Attenuation constants 0x579fdf: a = `attnStart`, replaced by 0.99 when above 0.99; distance
  scale = −1 / (R(1 − a)), bias = R / (R(1 − a)); cones are cos(angle × π/180) on the stored
  angle (0xc8d968 = 0.0174533), so the stored angles are half-angles; spot scale = 1 / (cos
  inner × (1 − r)) with r = cos outer / cos inner, capped at 0.99. Colour = RGB × brightness ×
  distance fade (0x56a4c0). The shadow weight is `shadowPower` only with `causeShadows` and
  slot +0x1a0 ≠ −1. The saturate form of the two terms is the shader's (inferred from the
  constants).
- `LightFlicker` 0x774baf, 0x7703c9, 0x774c92: 1600.0 at 0xa743b8 is the squared 40 m;
  `_nrangerandomizetime` has no reader in the class.
- Measured (level instances): PC Part 2 2,267 native `Light` nodes (types 1, 2, 4, 7): 2,087
  of class `Light`, 180 `LightFlicker`; PC Part 1 4,240 (types 1–7, 11 stored as type 5):
  3,755 `Light`, 460 `LightFlicker`, 21 `LightViewportSelector`, 4 `FXLightningShowLight`.
  `SearchLight` is on no native `Light` node of the PC levels (measured): its nodes are
  `PivotNode`s, 3 in StreetsOfRiot and 4 each in Prison and Streets2. LightFlash,
  SearchLight, LightViewportSelector and FXLightningShowLight: not established.
