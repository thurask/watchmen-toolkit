#!/usr/bin/env python3
"""characters_export.py -- one folder per character, one GLB per fragment
variant, each GLB carrying EVERY animation of that variant's skeleton.

Characters come straight from the game's fragment definitions
(TNT/Production/Fragments/Enemy/*.fragment + the player refs in the level
fragments).  Bakes are cached per skeleton in <outdir>/_bake/<key>/ so the
export is resumable and variants of the same skeleton share the work.
"""

import dataclasses
import os
import struct
import glob
import numpy as np
from . import clip_index
from .wutil import default_naz, load_npz, order_name, platform_name

from . import run_options
from . import run_state

# skeleton-model ref -> bind key ; bind key -> clip prefix
SKEL_BIND = {
    "Female_Skeleton": "female",
    "Large_Gimp_Skeleton": "gimp",
    "Medium_Skeleton": "medium",
    "Large_Skeleton": "large",
    "Small_Skeleton": "small",
}
MODEL_BIND = (("rorschach", "rsh"), ("owl", "nto"), ("bs2", "bs2"))  # no-skeleton-ref models
# body-clip families per bind (FACE subdirs are excluded -- those are the
# expression poses).  BS2+EN4 = one family (identical 48-bone rig).
CLIP_PREFIX = {
    "female": ("EN4", "BS2"),
    "gimp": ("EN2",),
    "medium": ("EN1",),
    "large": ("EN1",),
    "small": ("EN1",),
    "rsh": ("RSH",),
    "nto": ("NTO",),
    "bs2": ("BS2", "EN4"),
}
# fragment stem -> character folder name (enemy defs); players added explicitly
ENEMY_FRAGS = [
    "Dominatrices",
    "Gimp",
    "GimpGagBall",
    "TwilightLady",
    "Heavies",
    "Thug",
    "ThugFast",
    "ThugBig",
]

# ---- Part 1 (WM06) cast. Part 1 enemy defs live under Enemy/
# with different stems; the whole cast rides the Medium/Small/Large binds
# (Part 1 ships no Female/Gimp skeletons -- and its M/S/L REST POSES DIFFER
# from Part 2's, so binds must be built from the Part 1 source, not game.naz).
# Clip families per the AnimationClass fragments: Enemy01 = EN1 (medium),
# Enemy03 = EN1+EN3 (small/fast), EnemyBig = EN1+EN2 (large) -- NOTE 'EN2'
# means gimp on Part 2 but big-enemy on Part 1, hence the per-platform map.
# Underboss (BS1 clips, no skeleton ref in its fragment) is NOT exported yet.
ENEMY_FRAGS_P1 = [
    "Biker",
    "BikerBig",
    "Cop",
    "CopFast",
    "CopLeader",
    "Mercenary",
    "MercenaryFast",
    "MercenaryLeader",
    "Minion",
    "MinionFast",
    "Prisoner",
    "PrisonerElite",
    "PrisonerFast",
    "ThugLeader",
]
CLIP_PREFIX_P1 = {"large": ("EN1", "EN2"), "small": ("EN1", "EN3")}


from .wutil import read_bytes as _read_bytes  # one copy, in wlib/wutil.py  # noqa: E402


def _find_fragment(root, stem):
    from . import kapow_json

    return kapow_json.find_fragment(root, stem)


def _load_fragment(path):
    """Fragment JSON, parsed from the binary `.fragment` when it is there (a
    `.fragment.json` beside it is never preferred)."""
    from . import kapow_json

    return kapow_json.load_fragment(path)


def bind_mismatches(extract_out):
    """{bind key: reason} for every bind in <extract_out>/binds that was NOT built
    from this extract: its skeleton model is on disk and gives other bones or
    another rest pose, or the extract has no such skeleton at all (a Part 2 bind in
    a Part 1 extract).  The test reads the content -- no path or folder name."""
    import contextlib
    import io
    import shutil
    import tempfile
    from . import build_bind_file
    from . import watchmenlib as wl

    bdir = os.path.join(extract_out, "binds")
    have = {
        k: os.path.join(bdir, "bind_%s_file_v1.npz" % k)
        for k in wl._SKEL_ASSETS
        if os.path.exists(os.path.join(bdir, "bind_%s_file_v1.npz" % k))
    }
    if not have:
        return {}
    midx = _model_index(extract_out)
    out = {}
    tmp = tempfile.mkdtemp(prefix="wm_bindcheck_")
    try:
        for k, p in sorted(have.items()):
            base = midx.get(os.path.basename(wl._SKEL_ASSETS[k])[:-6])
            if not base or not os.path.exists(base + ".model"):
                if midx:
                    out[k] = "the extract has no %s" % os.path.basename(wl._SKEL_ASSETS[k])
                continue
            ref = os.path.join(tmp, k + ".npz")
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    build_bind_file.build(base + ".model", None, ref)
                a, b = load_npz(p), load_npz(ref)
            except (Exception, SystemExit):
                continue  # not checkable: say nothing rather than guess
            if [str(x) for x in a["names"]] != [str(x) for x in b["names"]]:
                out[k] = "other bone list than %s" % os.path.basename(base + ".model")
                continue
            dev = max(
                float(np.abs(a["tb"] - b["tb"]).max()), float(np.abs(a["Rb"] - b["Rb"]).max())
            )
            if dev > 1e-4:
                out[k] = "rest pose differs from %s by up to %.4g" % (
                    os.path.basename(base + ".model"),
                    dev,
                )
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out


#: why a mesh piece has no NORMAL / TANGENT / COLOR_0 -- the case the log line of
#: the character names (variant_glb.buffer_vertex_attrs returns None)
VERTEX_ATTRS_REASON = (
    "the model header does not locate the vertex buffer of these pieces; viewers "
    "compute flat or smooth normals"
)
#: why a console piece has NORMAL / TANGENT but no COLOR_0 (buffer_vertex_attrs:
#: "color_not_decoded")
VERTEX_COLOUR_REASON = (
    "console pieces whose colour byte order is not known: Xbox 360 and PS3 store the "
    "colour bytes in a different order, the console of the source is not known (no "
    "derived_x360 / derived_ps3 path, WATCHMEN_CONSOLE not set) and the model's data "
    "does not show which; NORMAL and TANGENT are written"
)


def not_decoded_extras(
    part_lists, ragdoll_why=None, dropped=None, attrs_wanted=True, palette_names=None
):
    """asset.extras.watchmen.not_decoded of a character GLB: what the game data
    holds and this export does NOT -- so that a gap is stated, never silent.  None
    when nothing is missing (every PC Part 2 character).
      vertex_attributes  pieces without NORMAL / TANGENT / COLOR_0 (the header
                         does not locate the buffer:
                         variant_glb.buffer_vertex_attrs)
      vertex_colour      console pieces of a model whose colour byte order is not
                         known: NORMAL / TANGENT written, COLOR_0 (and the
                         vertex-alpha blend) not
      ragdoll            why there is no ragdoll rig / .ragdoll.json
      pieces             mesh pieces no loader could decode (char_lib.note_dropped)
      palette_names      nodes of a model with no slot in the bind, left out of
                         its rotate-by-one palette (char_lib.dropped_palette_names;
                         mesh_loader.palette_remap)"""
    out = {}
    n = k = c = 0
    for parts in part_lists:
        for pt in parts or ():
            n += 1
            at = getattr(pt, "attrs", None)
            k += at is not None
            c += bool(at is not None and at.get("color_not_decoded"))
    if attrs_wanted and k < n:
        out["vertex_attributes"] = {
            "missing": ["NORMAL", "TANGENT", "COLOR_0"],
            "pieces": n,
            "pieces_without": n - k,
            "reason": VERTEX_ATTRS_REASON,
        }
    if attrs_wanted and c:
        out["vertex_colour"] = {
            "missing": ["COLOR_0"],
            "pieces": n,
            "pieces_without": c,
            "reason": VERTEX_COLOUR_REASON,
        }
    if ragdoll_why:
        out["ragdoll"] = {"reason": ragdoll_why}
    if dropped:
        out["pieces"] = list(dropped)
    if palette_names:
        out["palette_names"] = list(palette_names)
    return {"not_decoded": out} if out else None


def _is_part1(extract_out):
    d = os.path.join(extract_out, "extracted", "TNT", "Production", "Fragments", "Enemy")
    return any(os.path.exists(os.path.join(d, "Biker.fragment" + e)) for e in ("", ".json"))


def track_names_for(extract_out):
    """The track lookup of the character export: "exact" for every set.  The engine binds a
    clip track to the bone of the same name, case-sensitive, in both parts (Part 2
    0x53c0dc / 0x539eaf, Part 1 0x5339d3 / 0x531a35; see bake_v4).  `extract_out` is kept
    so callers name the set the bake is for."""
    return "exact"


# RESTORATION overrides (material -> texture name), applied per variant.
# The game's own data gives the black-afro dominatrices (5/7/10) a black FACE
# (GogoHeadAfro) but a WHITE body: the in-game dark body skin is FemaleSkinBody_Dominatrix1 (white skin x neutral 0.606 shadow overlay, NinjaRipper capture); FemaleSkinBody_Black ships completely
# unreferenced (no model or fragment names it).  It is authored for these
# variants, so the export swaps it in.  Disable with WATCHMEN_NO_RESTORE=1.
# runtime-attached head models (not in the fragment's model_ref):
# char -> (head model basename, attach bone).  The head has its own facial rig
# (jaw/lips/eyelids) that the body skeleton doesn't carry -- exported rigid on
# the attach bone, aligned via both models' node FK.
EXTRA_HEADS = {
    "TwilightLady": ("TwilightLady_Head", "Head"),
    # Heavy variant is a headless wardrobe set; the game data does not
    # wire the face-rigged head, the export attaches it
    "Heavies": ("Heavies_Head_1", "Head"),
    # NiteOwl's mask model carries his facial rig (Bip01>Neck>Head +
    # Jaw/lips/teeth) -- the NTO face poses, which no shipped model wires, attach here.
    "NiteOwl": ("NiteOwl_MaskDry2", "Head"),
}

# static game head -> its face-rigged twin (same texture set; the game swaps
# these in for facial closeups).  The static head is dropped from the body
# mesh and the twin attached as the animated face skin.
HEAD_SWAPS = {
    "Girl_Head_White": "FemaleHead_White1",
    "GoGoBlack_Head": "Female_Black1",
    "GoGoWhite1_Head": "Female_White2",
    "GoGoWhite2_Head": "Female_White3",
    "FimaleGimpMask": "FemaleHead_White1_Gimp",
}

# char -> WeaponDB collections (engine: WeaponDB.fragment CharacterModelCollection
# groups per enemy class; players disarm+use any common weapon -> '*').
# For the enemies this is only the FALLBACK: char_weapon_colls reads the two
# collections from the character's own CharacterDef.  (The table gives ThugBig no
# two-handed collection; its CharacterDef names ThugsWeapons_2H.)
# Attach rule (decomp part_0023 + Bs2CharVisual): the engine BoneAttacher snaps
# the weapon model (grip authored at origin) onto the 'Attach RHand' bone;
# TwilightLady's TW_weapon is data-driven instead (HandAttach node:
# attachedBone index + authored local grip offset on the model node).
CHAR_WEAPON_COLLS = {
    "Thug": ("ThugsWeapons_1H", "ThugsWeapons_2H"),
    "ThugFast": ("ThugsWeapons_1H", "ThugsWeapons_2H"),
    "ThugBig": ("ThugsWeaponsBIG_1H",),
    "Heavies": ("HeaviesWeapons_1H", "HeaviesWeapons_2H"),
    "Gimp": ("GimpWeapons_1H", "GimpWeapons_2H"),
    "GimpGagBall": ("GimpWeapons_1H", "GimpWeapons_2H"),
    "Dominatrices": ("DominitrixWeapons_1H",),
    "Rorschach": "*",
    "NiteOwl": "*",
}
ATTACH_BONE = "Attach RHand"


class Loaded:
    """What this module has read from the extracts of a run (run_state): one per
    run, so a fragment or a texture header read in one run is not the next run's."""

    def __init__(self):
        #: (extract, character) -> its weapon collections (char_weapon_colls)
        self.weapon_colls = {}
        #: (extract, fragment stem) -> its model nodes (variant_nodes)
        self.frag_nodes = {}
        #: (extract, texture key) -> the sheets of that Texture asset (_texture_sheets)
        self.tex_sheets = {}


def loaded():
    """The Loaded in force: the run's, or outside a run the process's."""
    return run_state.of(Loaded)


def char_weapon_colls(extract_out, cname):
    """The weapon collections of a character: "*" for a player, else the names
    its CharacterDef points at -- `m_emodelcollbash1h` / `m_emodelcollbash2h`,
    the two collections CharacterRoot.command_set_weapon 0x694378 draws from --
    resolved in WeaponDB.fragment.  Falls back to CHAR_WEAPON_COLLS when the
    fragment does not name them (an extract whose fragments cannot be parsed)."""
    table = CHAR_WEAPON_COLLS.get(cname)
    if table == "*":
        return table
    key = (os.path.abspath(extract_out), cname)
    colls = loaded().weapon_colls
    if key not in colls:
        got = None
        fragroot = os.path.join(extract_out, "extracted", "TNT", "Production", "Fragments")
        try:
            wf, cf = _find_fragment(fragroot, "WeaponDB"), _find_fragment(fragroot, cname)
            if wf and cf:
                names = {}
                for n in _load_fragment(wf).get("nodes_full") or []:
                    for rec in n.get("props") or []:
                        if len(rec) == 3 and rec[0] == "name" and isinstance(rec[2], str):
                            names[n.get("id")] = rec[2]
                for n in _load_fragment(cf).get("nodes_full") or []:
                    if not str(n.get("type") or "").startswith("CharacterDef"):
                        continue
                    p = {r[0]: r[2] for r in n.get("props") or [] if len(r) == 3}
                    if "m_emodelcollbash1h" not in p and "m_emodelcollbash2h" not in p:
                        continue
                    got = []
                    for k in ("m_emodelcollbash1h", "m_emodelcollbash2h"):
                        x = p[k].get("xref") if isinstance(p.get(k), dict) else None
                        if x and names.get(x[-1]) and names[x[-1]] not in got:
                            got.append(names[x[-1]])
                    break
        except (OSError, ValueError, KeyError, IndexError):
            got = None
        colls[key] = tuple(got) if got is not None else table
    return colls[key]


# Whole-texture replacements by material name.  Empty since the variants' texture
# SHEETS are read from the fragment (variant_sheets): the dark skin of Dominatrix_5 /
# 7 / 10 is the "Black" sheet of FemaleSkinBody_White their nodes name, and the
# reconstructed Dominatrix_3 wears its "Dominatrix1" sheet (SYNTH_VARIANTS).
TEX_OVERRIDES = {}

# --- Synthetic (reconstructed) variants ----------------------------------------
# The Dominatrices fragment ships variants 1,2,4..10 -- there is NO Dominatrix_3
# in the shipped data. Pre-release screenshots show a _3 identical to Dominatrix_2
# but with Twilight Lady's hair (the TwilightLadyHair submesh of BS2_WithoutWeapon,
# no standalone hair model exists) tinted the FimaleGimpMask brown, and the dark
# FemaleSkinBody_Dominatrix1 body skin (the "Dominatrix1" sheet). discover() clones
# the base variant (minus its own hair mesh); export() grafts the hair submesh +
# fabricated brown texture. Disable with WATCHMEN_NO_SYNTH=1.
SYNTH_VARIANTS = {
    ("Dominatrices", "Dominatrix_3"): dict(
        base="Dominatrix_2",
        drop_mesh="GoGoWhite_HairLayered2",
        hair_from=("BS2_WithoutWeapon", "TwilightLadyHair"),
        hair_tint_from="FimaleGimpMask1",
        hair_mat="TwilightLadyHair_Brown",
        sheets={"/art/characters/dominatrix/textures/FemaleSkinBody_White.bmp": "Dominatrix1"},
    ),
}


def is_reconstruction(stem, vname):
    """True for a variant the game data does not contain (SYNTH_VARIANTS)."""
    return (stem, vname) in SYNTH_VARIANTS


def reconstruction_extras(stem, vname):
    """asset.extras.watchmen.reconstruction of such a variant's GLB, else None."""
    sv = SYNTH_VARIANTS.get((stem, vname))
    if not sv:
        return None
    return {
        "reconstruction": {
            "shipped": False,
            "base": sv["base"],
            "note": "not a variant of the shipped game: %s.fragment has no node of this "
            "name.  Rebuilt by the toolkit from %s (hair taken from %s, tinted; body skin "
            "sheet %s) after pre-release screenshots.  WATCHMEN_NO_SYNTH=1 leaves it out."
            % (
                stem,
                sv["base"],
                "/".join(sv.get("hair_from") or ()),
                ", ".join(sorted((sv.get("sheets") or {}).values())) or "-",
            ),
        }
    }


def variant_nodes(extract_out, stem):
    """The model nodes of an enemy fragment, in the engine's child-list order ->
    [{"name", "models": [asset path or ""], "sheets": textureSheetsDescription}].

    One fragment holds several nodes of the same name (18 `Heavy`, 11
    `KnotTop_Large` ...): each is one outfit -- its own model list and its own
    texture sheets.  The game hands them out in turn (CharacterModelCollection.
    command_get_model 0x66ca15: the member used least so far, the first on a tie)."""
    key = (os.path.abspath(extract_out), stem)
    frag_nodes = loaded().frag_nodes
    if key not in frag_nodes:
        fragroot = os.path.join(extract_out, "extracted", "TNT", "Production", "Fragments")
        hit = _find_fragment(fragroot, stem)
        nodes = []
        if hit:
            try:
                d = _load_fragment(hit)
            except (OSError, ValueError):
                d = {}
            for n in d.get("nodes_full") or []:
                p = {}
                for rec in n.get("props") or []:
                    if len(rec) == 3:
                        p[rec[0]] = rec[2]
                if isinstance(p.get("modelNames"), list) and p["modelNames"]:
                    desc = p.get("textureSheetsDescription")
                    so = p.get("siblingOrder")
                    nodes.append(
                        {
                            "name": p.get("name") or stem,
                            "models": [str(m or "") for m in p["modelNames"]],
                            "sheets": desc if isinstance(desc, str) else "",
                            "sibling_order": so if isinstance(so, int) else 0,
                        }
                    )
        # the engine's child list is sorted by siblingOrder (Node insert 0x48f556);
        # the sort is stable, so equal orders keep the file order
        nodes.sort(key=lambda n: n["sibling_order"])
        frag_nodes[key] = nodes
    return frag_nodes[key]


def sheet_records(description):
    """textureSheetsDescription -> [(model slot, pivot, lod, texture path, sheet id)].
    "2," then "slot,pivot,lod,<path>,<id>," per record (version 1: "1," and
    "slot,pivot,<path>,<id>,"; parsers 0x4a56c2 / 0x4a544a, getter 0x49f95e)."""
    tok = str(description or "").split(",")
    n = 5 if tok[0].strip() == "2" else 4 if tok[0].strip() == "1" else 0
    out = []
    for i in range(1, len(tok) - n + 1, n) if n else ():
        try:
            lod = int(tok[i + 2]) if n == 5 else 0
            out.append((int(tok[i]), int(tok[i + 1]), lod, tok[i + n - 2], int(tok[i + n - 1])))
        except ValueError:
            break
    return out


def _asset_file(extract_out, rel):
    """<extract_out>/extracted/<rel parts>: the exact spelling when it exists, else the
    file whose parts match without regard to letter case (the engine's lookup), else the
    exact path (which then does not exist)."""
    from . import anim_state_machine

    exact = os.path.join(extract_out, "extracted", *rel)
    if os.path.exists(exact) or not rel:
        return exact
    return (
        anim_state_machine._find_ci(os.path.join(extract_out, "extracted"), "/".join(rel)) or exact
    )


def _texture_sheets(extract_out, path):
    """texture_sheet.texture_sheets of the Texture asset `path` ([] if missing)."""
    from . import material_refs
    from . import texture_sheet

    key = (os.path.abspath(extract_out), material_refs.texture_key(path))
    tex_sheets = loaded().tex_sheets
    if key not in tex_sheets:
        rel = [x for x in path.replace("\\", "/").split("/") if x not in ("", ".", "..")]
        got = []
        try:
            with open(_asset_file(extract_out, rel), "rb") as fh:
                hdr = fh.read()
            got = texture_sheet.texture_sheets(hdr, "<") or texture_sheet.texture_sheets(hdr, ">")
        except OSError:
            pass
        tex_sheets[key] = got
    return tex_sheets[key]


def variant_sheets(extract_out, stem, vname, node=None):
    """Texture sheets the variant's fragment nodes select ->
    {model base name (lower): {texture key: sheet name}}, non-first sheets only.

    A record applies to the meshes of its model slot whose texture is the record's
    path, and picks the sheet with that uniqueID; an unknown id, or no record,
    leaves the texture's first sheet (BaseModel 0x4a56c2, sheet lookup 0x524caf).
    The last record for a (slot, texture) wins, as in the engine's loop.
    node: index among the nodes named `vname` -- that outfit only.  None: every
    model takes its sheets from the first node (file order) that lists it, which
    is what a GLB holding all the variant's models needs."""
    from . import material_refs
    from . import texture_sheet

    nodes = [n for n in variant_nodes(extract_out, stem) if n["name"] == vname]
    if node is not None:
        nodes = nodes[node : node + 1]
    out, seen = {}, set()
    for n in nodes:
        per = {}
        for slot, _pivot, _lod, path, sid in sheet_records(n["sheets"]):
            if not 0 <= slot < len(n["models"]) or not n["models"][slot]:
                continue
            mdl = os.path.basename(n["models"][slot].replace("\\", "/"))
            mdl = mdl.rsplit(".", 1)[0].lower()
            per.setdefault(mdl, {})[material_refs.texture_key(path)] = (path, sid)
        for m in n["models"]:
            mdl = os.path.basename(m.replace("\\", "/")).rsplit(".", 1)[0].lower()
            if not mdl or mdl in seen:
                continue
            seen.add(mdl)
            for tkey, (path, sid) in sorted(per.get(mdl, {}).items()):
                sheets = _texture_sheets(extract_out, path)
                sh = texture_sheet.select_sheet(sheets, sid)
                if sheets and sh is not sheets[0] and sh.get("name"):
                    out.setdefault(mdl, {})[tkey] = sh["name"]
    sv = SYNTH_VARIANTS.get((stem, vname))
    if sv and sv.get("sheets") and not run_options.raw("WATCHMEN_NO_RESTORE"):
        base = [n for n in variant_nodes(extract_out, stem) if n["name"] == sv["base"]]
        for n in base[:1]:
            for m in n["models"]:
                mdl = os.path.basename(m.replace("\\", "/")).rsplit(".", 1)[0].lower()
                for path, name in sv["sheets"].items():
                    if mdl:
                        out.setdefault(mdl, {})[material_refs.texture_key(path)] = name
    return out


def _brown_hair_layers(texroots, hair_mat, tint_mat):
    """Fabricate the tinted-hair texture layer dict: recolour the hair diffuse to
    the median-brown of `tint_mat`, preserving strand detail + the alpha cutout;
    reuse the hair's own normal/spec/specSize. Returns a layers dict or None."""
    from . import char_lib
    import io
    from PIL import Image

    src = char_lib.find_layers(hair_mat, texroots)
    if not src or "diffuse" not in src:
        return None
    out = dict(src)
    brown = np.array([87.0, 52.0, 27.0])  # fallback = measured FimaleGimpMask brown
    tl = char_lib.find_layers(tint_mat, texroots)
    if tl and "diffuse" in tl:
        g = (
            np.asarray(Image.open(io.BytesIO(tl["diffuse"])).convert("RGB"))
            .reshape(-1, 3)
            .astype(float)
        )
        r, gg, b = g[:, 0], g[:, 1], g[:, 2]
        lum = g.mean(1)
        m = (r > gg) & (gg >= b) & (lum > 30) & (lum < 200)  # brownish: warm, mid-value
        if m.any():
            brown = np.median(g[m], 0)
    im = Image.open(io.BytesIO(out["diffuse"])).convert("RGBA")
    a = np.asarray(im).astype(float)
    rgb = a[..., :3]
    alpha = a[..., 3]
    wl = np.array([0.299, 0.587, 0.114])
    L = rgb @ wl
    bl = float(brown @ wl) or 1.0
    scale = (L / (L.mean() + 1e-6)) * bl  # per-pixel target luminance vs brown
    new = np.clip((brown / bl)[None, None, :] * scale[..., None], 0, 255)
    buf = io.BytesIO()
    Image.fromarray(np.dstack([new, alpha]).astype(np.uint8), "RGBA").save(buf, "PNG")
    out["diffuse"] = buf.getvalue()
    out["alphaMask"] = True
    return out


#: model indexes of the `export` call in progress (extract folder -> index), None
#: outside one.  The extracted tree does not change while characters are exported, so
#: one walk serves discover, the bind check and every variant.
_MODEL_INDEX_RUN = None

#: the cached bakes that passed bake_is_current, or were written, in the `export` call
#: in progress ({(bake path, clip path, track lookup, bind digest)}), None outside one.
#: Characters share skeletons: a clip is hashed and its bake opened for the first only.
_CURRENT_BAKES_RUN = None


class _ModelIndex(dict):
    """model base name -> base path, with `files`: every .model file under
    {file name in lower case: [paths]}."""

    def __init__(self):
        super().__init__()
        self.files = {}


def _model_index(extract_out):
    """model base name -> base path.  Two models may share a name (AirVent_01): the
    one whose path sorts first is taken, whatever order the file system lists in.
    Inside `export` the index is built once per extract folder and shared (callers
    only read it); outside it every call walks the tree."""
    run = _MODEL_INDEX_RUN
    if run is not None:
        key = os.path.abspath(extract_out)
        if key not in run:
            run[key] = _scan_model_index(extract_out)
        return run[key]
    return _scan_model_index(extract_out)


def _scan_model_index(extract_out):
    """_model_index without the run cache: one recursive walk of extracted/."""
    idx = _ModelIndex()
    hits = glob.glob(os.path.join(extract_out, "extracted", "**", "*.model"), recursive=True)
    for p in sorted(hits, key=lambda q: (q.replace(os.sep, "/").lower(), q)):
        name = os.path.basename(p)
        idx.setdefault(name[:-6], p[:-6])
        idx.files.setdefault(name.lower(), []).append(p)
    return idx


def _model_named(extract_out, name):
    """Base path of the model file called `name` ("X.model") anywhere under extracted/,
    or None.  Of several the path that sorts first by its characters is taken -- not
    _model_index's order, which ignores letter case.  Where the file system ignores
    letter case so does the search, and the path ends in `name` as it was asked for
    (a weapon's node is named after it)."""
    hits = []
    for p in _model_index(extract_out).files.get(name.lower(), ()):
        q = os.path.join(os.path.dirname(p), name)
        if q == p or os.path.exists(q):
            hits.append(q)
    return min(hits)[:-6] if hits else None


def _model_ref_base(extract_out, ref, midx):
    """Base path of a fragment's model reference: the asset path itself
    ('/art/characters/.../X.model') when that file was extracted, else by name."""
    rel = [x for x in ref.replace("\\", "/").split("/") if x not in ("", ".", "..")]
    base = os.path.join(extract_out, "extracted", *rel)[:-6]
    if rel and rel[-1].lower().endswith(".model") and os.path.exists(base + ".model"):
        return base
    return midx.get(rel[-1][:-6] if rel else "")


def _one_head(meshes):
    """`meshes` with ONE head model kept (runtime head selection), a *_NoSKL one when
    there is any: the others carry their own embedded rig and mis-skin into the chest."""
    heads = [m for m in meshes if "head" in m.lower()]
    if not heads:
        return meshes
    keep = next((m for m in heads if "noskl" in m.lower()), heads[0])
    return [m for m in meshes if m == keep or m not in heads]


def _bind_key(basenames):
    """The bind a node's models are skinned to: its first skeleton reference, else the
    first MODEL_BIND pattern found in a model name, else None."""
    for b in basenames:
        if b in SKEL_BIND:
            return SKEL_BIND[b]
    for pat, key in MODEL_BIND:
        if any(pat in b.lower() for b in basenames):
            return key
    return None


def _fragment_variants(extract_out, stem, instances, midx):
    """{variantName: (bindKey, [model base paths])} of one character fragment's nodes."""
    vs = {}
    for i in instances:
        refs = i.get("model_ref")
        if not refs:
            continue
        name = i.get("name") or stem
        if name == "(preamble)":
            name = stem
        basenames = [r.rsplit("/", 1)[-1].replace(".model", "") for r in refs]
        key = _bind_key(basenames)
        if key is None:
            continue
        refbase = {
            b: _model_ref_base(extract_out, r, midx)
            for b, r in zip(basenames, refs, strict=True)  # one name per reference
        }
        meshes = _one_head([b for b in basenames if b not in SKEL_BIND])
        models = [refbase[b] for b in meshes if refbase[b]]
        missing = [b for b in meshes if not refbase[b]]
        if missing:
            print("  ! %s/%s: missing meshes %s" % (stem, name, missing))
        if models:
            vs[name] = (key, models)
    return vs


def _enemy_cast(extract_out, midx):
    """The enemies, read from their fragments."""
    chars = {}
    fragroot = os.path.join(extract_out, "extracted", "TNT", "Production", "Fragments")
    stems = list(ENEMY_FRAGS)
    if _is_part1(extract_out):
        stems += ENEMY_FRAGS_P1
    for stem in stems:
        hit = _find_fragment(fragroot, stem)
        if not hit:
            print("  ! fragment %s not found" % stem)
            continue
        try:
            d = _load_fragment(hit)
        except (OSError, ValueError, KeyError, IndexError) as ex:
            ex.add_note("character fragment %s (%s)" % (hit, stem))
            raise
        vs = _fragment_variants(extract_out, stem, d.get("instances", []), midx)
        if vs:
            chars[stem] = vs
    return chars


def _player_cast(midx):
    """The players (refs live in the level fragments; canonical models).  Both
    outfits ship: base + _Dry (dried inkblot / dried cowl rain variant)."""
    chars = {}
    for cname, key, variants in [
        ("Rorschach", "rsh", [("Rorschach", "Rorschach"), ("Rorschach_Dry", "Rorschach_Dry")]),
        (
            "NiteOwl",
            "nto",
            [("NiteOwl", "NightOwl_No_Mask"), ("NiteOwl_Dry", "NightOwl_No_MaskDry")],
        ),
    ]:
        vs = {vn: (key, [midx[mdl]]) for vn, mdl in variants if mdl in midx}
        if vs:
            chars[cname] = vs
    return chars


def _add_synthetic(chars):
    """Add the synthetic (reconstructed) variants to `chars`: clone the base variant's
    models minus its own hair mesh (export() grafts the replacement hair submesh +
    texture)."""
    for (frag, vname), sv in SYNTH_VARIANTS.items():
        base = sv["base"]
        if frag in chars and base in chars[frag] and vname not in chars[frag]:
            key, models = chars[frag][base]
            drop = sv.get("drop_mesh")
            models = [m for m in models if not (drop and os.path.basename(m) == drop)]
            chars[frag][vname] = (key, models)


def discover(extract_out):
    """-> {charName: {variantName: (bindKey, [model base paths])}}"""
    midx = _model_index(extract_out)
    chars = _enemy_cast(extract_out, midx)
    chars.update(_player_cast(midx))
    if not run_options.raw("WATCHMEN_NO_SYNTH"):
        _add_synthetic(chars)
    return chars


def ensure_bind(key, extract_out, naz=None):
    """bind npz path for key; builds the BS2 (or any missing) bind from the
    model's own embedded skeleton if needed."""
    if naz is None:
        naz = default_naz()  # 01_game.naz, else game.naz
    bdir = os.path.join(extract_out, "binds")
    p = os.path.join(bdir, "bind_%s_file_v1.npz" % key)
    if os.path.exists(p):
        return p
    if key == "bs2":
        from . import build_bind_file

        midx = _model_index(extract_out)
        build_bind_file.build(midx["BS2_WithoutWeapon"] + ".model", None, p)
        return p
    from . import watchmenlib as wl

    # extract_dir lets ensure_binds build from the skeleton .model headers
    # already on disk -- a completed extract needs no naz to make binds.
    try:
        got = wl.ensure_binds(naz, bdir, extract_dir=extract_out)
    except RuntimeError:  # no skeleton at all in the extract and the archive
        got = {}
    if key not in got:
        raise FileNotFoundError(
            "no bind for skeleton %r: its skeleton model is not in %s/extracted and the archive"
            " %r %s; name the game archive as the third argument (characters EXTRACT_OUT OUT_DIR"
            " NAZ)"
            % (key, extract_out, naz, "has none" if os.path.exists(str(naz)) else "does not exist")
        )
    return got[key]


LERP_ERR_DEG = 8.0  # max tolerated mid-frame world-rotation error (glTF LERP)


def _lerp_err(pal, bind_B4):
    """Max mid-frame error (deg) if only every other frame is kept and the
    viewer LERPs between them.  pal: (F,NB,3,4) palettes at 2x rate; even
    frames = kept keys, odd frames = ground truth midpoints.  glTF lerps each
    joint's WORLD rotation independently -- fast wrist/finger motion shears
    mid-keyframe (measured: EN4_COM_WPN_1H_heavy_B hands, 35 deg at 1x)."""
    F, NB = pal.shape[:2]
    if F < 3:
        return 0.0
    A4 = np.concatenate(
        [
            pal.astype(np.float64),
            np.tile(np.array([0, 0, 0, 1.0]).reshape(1, 1, 1, 4), (F, NB, 1, 1)),
        ],
        2,
    )
    W = np.einsum("fkab,kbc->fkac", A4, bind_B4)[:, :, :3, :3]
    from . import variant_glb as vg

    n = (F - 1) // 2
    Q = vg.batch_m2q(W[::2].reshape(-1, 3, 3)).reshape(-1, NB, 4)
    for f in range(1, len(Q)):
        fl = np.einsum("kc,kc->k", Q[f], Q[f - 1]) < 0
        Q[f, fl] *= -1
    qm = Q[:n] + Q[1 : n + 1]
    qm /= np.linalg.norm(qm, axis=2, keepdims=True)
    x, y, z, w = qm[..., 0], qm[..., 1], qm[..., 2], qm[..., 3]
    R = np.empty(qm.shape[:2] + (3, 3))
    R[..., 0, 0] = 1 - 2 * (y * y + z * z)
    R[..., 0, 1] = 2 * (x * y - z * w)
    R[..., 0, 2] = 2 * (x * z + y * w)
    R[..., 1, 0] = 2 * (x * y + z * w)
    R[..., 1, 1] = 1 - 2 * (x * x + z * z)
    R[..., 1, 2] = 2 * (y * z - x * w)
    R[..., 2, 0] = 2 * (x * z - y * w)
    R[..., 2, 1] = 2 * (y * z + x * w)
    R[..., 2, 2] = 1 - 2 * (x * x + y * y)
    D = np.einsum("fkba,fkbc->fkac", R, W[1 : 2 * n : 2])
    tr = np.clip((np.einsum("fkaa->fk", D) - 1) / 2, -1, 1)
    return float(np.degrees(np.arccos(tr)).max())


def bind_digest(bind):
    """sha1 of what a bake reads from bind npz `bind` (Rb, tb, tloc, par, names): equal for
    two binds that bake the same, whatever their zip bytes."""
    import hashlib

    h = hashlib.sha1()
    with load_npz(bind) as z:
        for k in ("Rb", "tb", "tloc", "par", "names"):
            a = z[k]
            if a.dtype.kind in "OUS":
                data = "\0".join(str(x) for x in a.ravel()).encode("utf-8")
            elif a.dtype.kind in "iu":
                data = np.ascontiguousarray(a, "<i8").tobytes()
            else:
                data = np.ascontiguousarray(a, "<f8").tobytes()
            h.update(("%s %s\n" % (k, a.shape)).encode())
            h.update(data)
    return h.hexdigest()


def clip_digest(clip):
    """sha1 of clip file `clip`."""
    import hashlib

    with open(clip, "rb") as fh:
        return hashlib.sha1(fh.read()).hexdigest()


def bake_is_current(path, clip=None, track_names=None, bind=None):
    """Is the cached bake `path` one this toolkit would write?  Yes when it carries the pose
    rule of this baker (bake_v4.POSE_RULE) and was read with this baker's name scan: it
    stores `scan` = bake_v4.NAME_SCAN_START, or its clip file `clip` reads the same with
    the scan that bakes without `scan` used (bake_v4.scan_start_matters; without `clip`
    the scan is not tested).  A bake written by another rule (or before the rule was
    stored) is baked again.  So is one whose stored `track_names` differs from the
    argument `track_names` (the track lookup the caller would bake with); the lookup is
    not tested when either is missing.  Identity: with `clip` the bake must store the
    sha1 of that clip file (`clip_sha`, clip_digest), with `bind` (a bind_digest) the
    digest of the bind it was baked with (`bind_sha`); a bake without them, or of other
    bytes, is baked again."""
    from . import bake_v4

    try:
        with np.load(path) as z:
            if "rule" not in z.files or int(z["rule"]) != bake_v4.POSE_RULE:
                return False
            if "twist_align" in z.files and int(z["twist_align"]) != 1:
                return False  # baked without the twist pass
            if track_names is not None and "track_names" in z.files:
                if str(z["track_names"]) != track_names:
                    return False  # baked with the other track lookup
            if bind is not None and ("bind_sha" not in z.files or str(z["bind_sha"]) != bind):
                return False  # another bind (or not recorded)
            if clip is not None and (
                "clip_sha" not in z.files or str(z["clip_sha"]) != clip_digest(clip)
            ):
                return False  # other clip bytes (or not recorded)
            if "scan" in z.files:
                return int(z["scan"]) == bake_v4.NAME_SCAN_START
        if clip is None:
            return True
        with open(clip, "rb") as fh:
            return not bake_v4.scan_start_matters(fh.read(400))
    except Exception:  # torn or foreign file: bake again
        return False


def newest_bake_time(cdir):
    """Modification time of the newest raw bake in cache folder `cdir` (None without one)."""
    times = [
        os.path.getmtime(f)
        for f in glob.glob(os.path.join(cdir, "*.npz"))
        if not f.endswith(".tmp.npz")
    ]
    return max(times) if times else None


def clip_files(key, extract_out):
    """{clip name: .animation path} of skeleton `key`: the clips the extract has now
    (without the FACE poses).  Of two files with one name the first is taken, in the
    order of CLIP_PREFIX, then of the paths (duplicate_clips names them)."""
    return {
        clip_index.clip_name(files[0]): files[0]
        for files in _clip_candidates(key, extract_out).values()
    }


def duplicate_clips(keys, extract_out):
    """{clip name in lower case: [paths, the one taken first]} of the names that more than
    one file has within one of the skeletons `keys`."""
    out = {}
    for key in sorted(keys):
        out.update(clip_index.body_duplicates(_clip_candidates(key, extract_out)))
    return out


def _clip_candidates(key, extract_out):
    """{clip name in lower case: [paths]} of skeleton `key`, the one clip_files takes first.
    A folder that cannot be listed raises, so that an unreadable clip is not taken for a
    removed one."""
    prefs = CLIP_PREFIX[key]
    if _is_part1(extract_out):
        prefs = CLIP_PREFIX_P1.get(key, prefs)
    if isinstance(prefs, str):
        prefs = (prefs,)

    def failed(ex):
        if not isinstance(ex, FileNotFoundError):  # a set need not have every prefix
            raise ex

    clips = {}
    for pref in prefs:
        animroot = os.path.join(extract_out, "extracted", "Animation", pref)
        for dp, dn, fn in os.walk(animroot, onerror=failed):
            dn.sort()  # result must not depend on the file system's listing order
            if os.sep + "FACE" in dp or dp.endswith("FACE"):
                continue
            for f in sorted(fn):
                if f.endswith(".animation"):
                    clips.setdefault(clip_index.clip_name(f).lower(), []).append(
                        os.path.join(dp, f)
                    )
    return clips


def clip_list_id(clips):
    """The clip names `clips` as one string for the options record: count and sha1."""
    import hashlib

    names = sorted(clips)
    return "%d %s" % (len(names), hashlib.sha1("\n".join(names).encode()).hexdigest())


def stray_bakes(cdir, clips):
    """File names of the raw bakes in cache folder `cdir` that are of no clip in `clips`:
    left by a clip the extract no longer has."""
    have = {nm + ".npz" for nm in clips}
    return [
        f
        for f in sorted(os.path.basename(p) for p in glob.glob(os.path.join(cdir, "*.npz")))
        if f not in have and not f.endswith(".tmp.npz")
    ]


def bake_cache(key, bind, extract_out, outdir, budget=None):
    """Bake every <prefix>_* clip for this skeleton into <outdir>/_bake/<key>/.
    Resumable: a bake that bake_is_current passes is kept (tested once per `export`
    run, whichever characters share the skeleton).  Returns (done, remaining).
    ADAPTIVE RATE: bake at 2x, keep 1x when LERP mid-frame error <= LERP_ERR_DEG,
    escalate to 4x (keeping 2x/4x) for fast clips -- fixes hand/finger shear."""
    from . import bake_v4

    bake_v4._load_bind(bind)
    _tn = track_names_for(extract_out)
    bv = load_npz(bind)
    _NB = len(bv["Rb"])
    _B4 = np.tile(np.eye(4), (_NB, 1, 1))
    _B4[:, :3, :3] = bv["Rb"]
    _B4[:, :3, 3] = bv["tb"]
    clips = clip_files(key, extract_out)
    cdir = os.path.join(outdir, "_bake", key)
    os.makedirs(cdir, exist_ok=True)
    import time

    t0 = time.time()
    done = 0
    todo = 0
    _bsha = bind_digest(bind)
    current = set() if _CURRENT_BAKES_RUN is None else _CURRENT_BAKES_RUN
    for nm in sorted(clips):
        dst = os.path.join(cdir, nm + ".npz")
        ident = (dst, clips[nm], _tn, _bsha)
        if os.path.exists(dst) and (ident in current or bake_is_current(dst, *ident[1:])):
            current.add(ident)
            done += 1
            continue
        if budget and time.time() - t0 > budget:
            todo += 1
            continue
        try:
            pal2, dur = bake_v4.bake(nm, 2, bank=clips, track_names=_tn)
            if _lerp_err(pal2, _B4) <= LERP_ERR_DEG:
                pal = pal2[::2]  # 1x is safe
            else:
                pal4, _ = bake_v4.bake(nm, 4, bank=clips, track_names=_tn)
                if _lerp_err(pal4, _B4) <= LERP_ERR_DEG:
                    pal = pal4[::2]  # keep 2x
                else:
                    pal = pal4  # keep 4x
                print("  dense bake %s: %dx frames" % (nm, len(pal) // len(pal2[::2])))
            # fps stored EXPLICITLY (header-exact: frames span dur seconds).
            # A cache without 'fps' is read at a fallback rate (cached_fps);
            # a full rebake is the real fix.
            np.savez(
                dst + ".tmp.npz",
                pal=pal.astype(np.float32),
                dur=np.float32(dur),
                fps=np.float32(bake_v4.fps_for(len(pal), dur)),
                rule=np.int32(bake_v4.POSE_RULE),
                scan=np.int32(bake_v4.NAME_SCAN_START),
                twist_align=np.int32(1),  # bake(twist_align=None): applied
                track_names=np.str_(_tn),
                bind_sha=np.str_(_bsha),  # identity: which bind and clip bytes
                clip_sha=np.str_(clip_digest(clips[nm])),
            )
            os.replace(dst + ".tmp.npz", dst)  # atomic: chunked runs get killed
            current.add(ident)
            done += 1
        except Exception as e:
            print("  bake fail %s: %s" % (nm, e))
            todo += 1
    return done, todo


def grip_anims(anims, bn, par):
    """Synthesize GRIP 1H/2H overlay poses from the WPN idle clips (engine:
    AnimLayer over the hand bones while armed -- state machine in
    AnimationClass*.fragment; here exposed as 2-frame partial anims to layer
    in NLA, same pattern as FACE poses).  anims: [(name, pal, fps)]."""

    def subtree(root):
        out = set()
        for k, n in enumerate(bn):
            j = k
            while j >= 0:
                if bn[j] == root:
                    out.add(k)
                    break
                j = par[j]
        return out

    rh = sorted(subtree("R Hand"))
    lh = sorted(subtree("L Hand"))
    out = []
    for tag, hand, bones in (
        ("GRIP 1H", "wpn_1h", rh),
        ("GRIP 2H", "wpn_2h", sorted(set(rh + lh))),
    ):
        low = [(a[0].lower(), a) for a in anims]
        src = (
            [a for n, a in low if hand + "_idle_stand" in n]
            or [a for n, a in low if hand + "_idle" in n]
            or [a for n, a in low if hand in n]
        )
        if not src or not bones:
            continue
        pal = src[0][1][:1]
        out.append((tag, np.repeat(pal, 2, axis=0), 2.0, bones))
    return out


def anim_meta_is_current(m, extract_out):
    """True when a stored anim_meta table `m` is what this toolkit would write:
    its own format and content revision, the float mode of this run
    ($WATCHMEN_JSON_FLOATS, `float_values`), the rig layout its `skeletons` describe
    (--rig, `skeleton_rig`), and the format marker of every block the
    build adds (face, combat, fx).  A table without one of those blocks, or with one in
    another format, is not reused by a resumed export -- it would keep the stale table
    for good."""
    from . import anim_meta
    from . import combat_meta
    from . import f32json
    from . import face_rule
    from . import frame
    from . import fx_meta
    from . import variant_glb as vg

    return (
        isinstance(m, dict)
        and m.get("format") == anim_meta.FORMAT
        and m.get("revision") == anim_meta.REVISION  # content, not layout: see anim_meta
        and m.get("float_values") == f32json.mode()  # a table in the other mode is rebuilt
        and m.get("skeleton_rig") == vg.rig_mode()  # `skeletons` describes this run's rig
        and frame.frame_of(m) == frame.mode()  # a table in the other frame is rebuilt
        and (
            _block_current(m, "face", face_rule.FACE_FORMAT)
            or not face_rule.find_face_fragments(extract_out)
        )
        and _block_current(m, "combat", combat_meta.COMBAT_FORMAT)
        and _block_current(m, "fx", fx_meta.FORMAT)
    )


def _block_current(m, block, fmt):
    """The table has block `block` in format `fmt`, or records that building it in
    that format was attempted and failed (anim_meta.BUILD_FAILED_KEY): a failure
    is the same on every run over the same extract, so it is not retried."""
    from . import anim_meta

    if m.get(block + "_format") == fmt:
        return True
    failed = m.get(anim_meta.BUILD_FAILED_KEY)
    failed = failed.get(block) if isinstance(failed, dict) else None
    return isinstance(failed, dict) and failed.get("format") == fmt


def anim_meta_failures(m):
    """["combat: attempted, failed: <reason>", ...] of a table (anim_meta.BUILD_FAILED_KEY)."""
    from . import anim_meta

    failed = m.get(anim_meta.BUILD_FAILED_KEY) if isinstance(m, dict) else None
    return [
        "%s: %s: %s" % (k, v.get("status", "attempted, failed"), v.get("reason"))
        for k, v in sorted(failed.items() if isinstance(failed, dict) else ())
        if isinstance(v, dict)
    ]


#: bump when what the GLB writers put into a file changes for the same inputs and options
GLB_REVISION = 4
#: per output folder: {GLB path relative to the folder: the options it was written with}
OPTIONS_FILE = "_glb_options.json"
OPTIONS_FORMAT = "watchmen-glb-options/1"


def _env_flag(name):
    return (run_options.raw(name) or "").strip()


def writer_options(**over):
    """What the GLB writers' output depends on besides the game files and the bakes:
    the coordinate frame, materials, naming, vertex attributes, the rig layout, the
    float mode of the decoded fragments the clip extras copy ($WATCHMEN_JSON_FLOATS), the
    environment switches
    WATCHMEN_MATERIAL_OPTS / NORMALS / CONSOLE / NO_SYNTH / NO_RESTORE and GLB_REVISION.
    `over` adds the options of one command (characters_options)."""
    from . import canonical_names
    from . import f32json
    from . import frame
    from . import materials
    from . import variant_glb as vg

    o = {
        "glb_revision": GLB_REVISION,
        "frame": frame.mode(),
        "materials": materials.mode(),
        "names": canonical_names.mode(),
        "vertex_attrs": vg.vertex_attrs_enabled(),
        "rig": vg.rig_mode(),
        "json_floats": f32json.mode(),
    }
    for k in ("MATERIAL_OPTS", "NORMALS", "CONSOLE", "NO_SYNTH", "NO_RESTORE"):
        o["env_" + k.lower()] = _env_flag("WATCHMEN_" + k)
    return o | over


def characters_options(
    jiggle_model=None,
    face_rule=None,
    face_idle=None,
    parts=None,
    ragdoll=None,
    meta=None,
    world=None,
):
    """writer_options of a `characters` GLB: plus the jiggle cache signature (model,
    constants, the extract's PhysicsWorld values), face rule and idle cycle, parts mode,
    ragdoll, and the format and revision of the animation table embedded in the clips."""
    from . import face_rule as _fr
    from . import jiggle_d6
    from . import parts_rule

    return writer_options(
        jiggle=jiggle_d6.cache_signature(jiggle_model, props=world),
        face_rule=_fr.rule(face_rule),
        face_idle=bool(_fr.idle_enabled(face_idle)),
        parts=parts_rule.mode(parts),
        ragdoll=ragdoll_enabled(ragdoll),
        anim_meta=[meta.get("format"), meta.get("revision")] if isinstance(meta, dict) else None,
    )


def read_glb_options(root):
    """{relative GLB path: options} recorded in folder `root` ({} without a record)."""
    import json

    try:
        with open(os.path.join(root, OPTIONS_FILE), encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        return {}
    if not isinstance(doc, dict) or doc.get("format") != OPTIONS_FORMAT:
        return {}
    files = doc.get("files")
    return files if isinstance(files, dict) else {}


def _rel(out, root):
    return os.path.relpath(out, root).replace(os.sep, "/")


def record_glb_options(out, root, options):
    """Record that GLB `out` (under folder `root`) was written with `options` (atomic).
    Only after a complete write; drop_glb_options comes before it."""
    files = read_glb_options(root)
    files[_rel(out, root)] = options
    _write_glb_options(root, files)


def drop_glb_options(out, root):
    """Remove the record of GLB `out` (atomic), before the file is replaced: whatever
    stops the write, no record of an earlier file stands for the new one."""
    files = read_glb_options(root)
    if files.pop(_rel(out, root), None) is not None:
        _write_glb_options(root, files)


def _write_glb_options(root, files):
    import json

    path = os.path.join(root, OPTIONS_FILE)
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as fh:
        json.dump(
            {"format": OPTIONS_FORMAT, "files": dict(sorted(files.items()))},
            fh,
            indent=1,
            sort_keys=True,
        )
    os.replace(path + ".tmp", path)


def glb_is_current(out, bakes=None, options=None, root=None, stray=()):
    """Does a resumed export skip `out`? Yes when the file exists, is a complete GLB
    (frame.glb_is_complete), is in the coordinate frame of this run (frame.mode()), is
    not older than `bakes`, the time of the newest raw bake of its skeleton
    (newest_bake_time; None = not tested), and, when `options` is given, was recorded
    in `root`/_glb_options.json as written with exactly these options (writer_options;
    a GLB without a record is written again). A GLB written with the other --frame or
    other options is rewritten, so one folder holds one set of options; a GLB older
    than a bake holds clips of a cache that has been baked again since.
    `options` of a character GLB name its clip list ("clips", clip_list_id).  A record
    without one is of a GLB that holds every raw bake its cache folder had: it passes
    when that folder has no bake of a clip the extract lacks (`stray`, stray_bakes)."""
    from . import frame

    if not os.path.exists(out):
        return False
    if not frame.glb_is_complete(out):
        print("  %s is not a complete GLB: rewriting" % out)
        return False
    if bakes is not None and os.path.getmtime(out) < bakes:
        print("  %s is older than a bake of its skeleton: rewriting" % out)
        return False
    if frame.glb_frame(out) != frame.mode():
        print("  %s is in the other coordinate frame: rewriting" % out)
        return False
    if options is not None:
        old = read_glb_options(root or os.path.dirname(out)).get(
            _rel(out, root or os.path.dirname(out))
        )
        if old is not None and "clips" in options and "clips" not in old and not stray:
            old = old | {"clips": options["clips"]}
        if old != options:
            if old is None:
                why = "no record of its options"
            else:
                diff = sorted(k for k in set(old) | set(options) if old.get(k) != options.get(k))
                why = "written with other %s" % ", ".join(diff)
            print("  %s: %s: rewriting" % (out, why))
            return False
    return True


def animation_meta(extract_out, outdir):
    """The game's animation metadata table (anim_meta.build), written once to
    <outdir>/anim_meta.json and reused by later (resumed) runs.  None when the
    extract has no AnimationClass fragments (it is optional decoration: a
    failure here must not stop the character export)."""
    import json
    from . import anim_meta

    path = os.path.join(outdir, "anim_meta.json")
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                m = json.load(fh)
            if anim_meta_is_current(m, extract_out):
                for line in anim_meta_failures(m):  # reused although a block is missing
                    print(
                        "  anim_meta: reusing %s without the %s block (%s); delete the file"
                        " to try again" % (path, line.split(":", 1)[0], line.split(": ", 1)[1])
                    )
                return m  # (a table without the face / combat / fx block is rebuilt)
        except (OSError, ValueError):
            pass
    try:
        if not anim_meta.find_class_fragments(extract_out):
            return None
        bdir = os.path.join(extract_out, "binds")
        m = anim_meta.build(extract_out, binds=bdir if os.path.isdir(bdir) else None)
    except Exception as ex:
        print("  WARNING: anim_meta: skipped (%s: %s)" % (type(ex).__name__, ex))
        return None
    os.makedirs(outdir, exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as fh:
        json.dump(m, fh, indent=1)
    os.replace(path + ".tmp", path)
    print("  anim_meta: %s -> %s" % (anim_meta.summary(m), path))
    unchecked = pairs_without_contact_check(m)
    if unchecked:
        print(
            "  anim_meta: %d of %d placed pairs have no contact check (a bind or a skeleton"
            " key is missing)" % (len(unchecked), sum(1 for p in m["pairs"] if p.get("placement")))
        )
    for line in anim_meta_failures(m):
        print("  anim_meta: %s (the table is written without that block and reused)" % line)
    return m


def pairs_without_contact_check(m):
    """Indices of the pairs of an anim_meta table that have a placement but no
    `placement.check.contact`: the contact check could not bake one of the two clips."""
    return [
        i
        for i, p in enumerate((m or {}).get("pairs") or [])
        if p.get("placement") and "contact" not in (p["placement"].get("check") or {})
    ]


def ensure_all_binds(keys, extract_out, naz=None):
    """Build every missing bind of `keys` now ({key: reason} for those that fail), so the
    animation table that is written next can run its contact check on every pair, the
    `bs2` bind included (ensure_binds would otherwise build it during the export,
    after the table)."""
    if naz is None:
        naz = default_naz()  # 01_game.naz, else game.naz
    failed = {}
    for key in sorted(keys):
        try:
            ensure_bind(key, extract_out, naz)
        except Exception as ex:
            failed[key] = "%s: %s" % (type(ex).__name__, ex)
    return failed


def jiggle_cache_dir(cdir, jiggle_model=None, props=None):
    """Directory of the jiggled-palette memo of bake cache `cdir`.  Its name
    carries the jiggle model, mode and constants (jiggle_d6.cache_signature), and the
    extract's PhysicsWorld values `props` when they differ from the shipped ones, so a
    directory baked with another model or other values -- including a bare `<key>_j`
    -- is never read.  Such directories are unused and can be deleted."""
    from .jiggle_d6 import cache_signature

    return cdir + "_j_" + cache_signature(jiggle_model, props=props)


def bake_fps(d):
    """The rate a cached bake `d` (an opened npz) is written at: its stored header-exact `fps`,
    else bake_v4.fps_for(frames, dur).  No clip gets a multiplier (variant_glb, "Clip
    timing")."""
    from . import bake_v4

    if "fps" in d.files:
        return float(d["fps"])
    return bake_v4.fps_for(len(d["pal"]), float(d["dur"]))


#: clip names whose jiggle memo, when it stores no `fps`, was solved at 2.3 / 2.6 x the
#: clip's rate (a walk / run multiplier that no clip gets)
_LEGACY_MULTIPLIED = ("walk_cycle", "run_cycle")


def jiggle_memo_is_current(memo, bake, clip, fps):
    """Is the jiggled palette `memo` of clip `clip` usable with raw bake `bake` written at
    `fps`?  It must exist, be no older than the bake and have been solved at `fps`: a memo
    stores the rate it was solved at; one without it is used only for a clip that is
    not in _LEGACY_MULTIPLIED (never written at another rate)."""
    if not (os.path.exists(memo) and os.path.getmtime(memo) >= os.path.getmtime(bake)):
        return False
    try:
        with np.load(memo) as z:
            if "fps" in z.files:
                return abs(float(z["fps"]) - float(np.float32(fps))) <= 1e-6 * max(1.0, fps)
    except Exception:  # torn or foreign file: solve again
        return False
    return not any(k in clip for k in _LEGACY_MULTIPLIED)


def clip_loops(meta, name):
    """The game's loop flag of clip `name` in an anim_meta table (False when unknown)."""
    from . import variant_glb

    return variant_glb.clip_loops(meta, name)


def export(
    extract_out,
    outdir,
    naz=None,
    budget=None,
    only=None,
    jiggle_model=None,
    face_rule=None,
    face_idle=None,
    parts=None,
    ragdoll=None,
):
    """Write <outdir>/<Char>/<Variant>.glb.  Resumable: an existing glb is kept when
    glb_is_current says so -- a complete file, same coordinate frame, not older than the
    newest raw bake of its skeleton, and recorded in <outdir>/_glb_options.json as
    written with the options of this run (characters_options) and the clips the extract
    has now; any other is written again.  A GLB with a clip whose jiggle failed is not
    recorded, so the next run writes it again.  Bakes are cached.
    budget: seconds of baking per skeleton per call.
    jiggle_model: 'solver' / 'pivot' / 'pinned' (None = jiggle_d6.DEFAULT_MODEL, 'solver';
    'pinned' reproduces the jiggle of 1.2.0 - 1.3.0).
    face_rule: "engine" (default; $WATCHMEN_FACE_RULE) = the face track of the
    game's face animation classes on every body clip, and the game's own
    face-rigged head on the characters whose fragment only lists a static one;
    "legacy" = the name-based faces and static heads of 1.3.0.  face_idle: see
    variant_glb.write_glb.
    parts: "game" (default; $WATCHMEN_PARTS) = the GLB shows what the game shows
    for the variant -- the models of the collection's first member, no weapon --
    and keeps the other members' models and the weapons as alternatives outside
    the scene (parts_rule; node "alternatives"); "all" = every listed model and every weapon
    at once, as up to 1.3.0.
    ragdoll: True (default; $WATCHMEN_RAGDOLL=0 turns it off) = the ragdoll rig of the
    variant's slot-0 model as helper nodes in the GLB (node "ragdoll", outside the
    scene) and <Variant>.ragdoll.json beside it (ragdoll_rig)."""
    global _MODEL_INDEX_RUN, _CURRENT_BAKES_RUN
    outer = _MODEL_INDEX_RUN, _CURRENT_BAKES_RUN
    if _MODEL_INDEX_RUN is None:
        _MODEL_INDEX_RUN, _CURRENT_BAKES_RUN = {}, set()
    try:
        return _export_run(
            extract_out,
            outdir,
            naz,
            budget,
            only,
            jiggle_model,
            face_rule,
            face_idle,
            parts,
            ragdoll,
        )
    finally:
        _MODEL_INDEX_RUN, _CURRENT_BAKES_RUN = outer


@dataclasses.dataclass
class _CharRun:
    """What one `export` run holds fixed: its arguments (`parts_mode` is the
    `parts` switch), the switches resolved (`game_parts`, `engine_faces`), the
    texture roots, the animation table, the PhysicsWorld values, the options
    record and the cast."""

    extract_out: str
    outdir: str
    naz: str
    budget: object
    jiggle_model: object
    face_rule: object
    face_idle: object
    parts_mode: object
    ragdoll: object
    game_parts: bool
    engine_faces: bool
    texroots: list
    meta: object
    world: object
    opts: object
    chars: dict


def _run_setup(
    extract_out, outdir, naz, budget, jiggle_model, face_rule, face_idle, parts, ragdoll
):
    """The run before its first character: the cast, the binds (every one first:
    the animation table's contact check bakes with them), the animation table,
    the PhysicsWorld values and the options record."""
    if naz is None:
        naz = default_naz()  # 01_game.naz, else game.naz
    from . import extract_out as _xo
    from . import face_rule as _fr
    from . import parts_rule
    from .jiggle_d6 import load_world_props

    _xo.require(extract_out)  # a mistyped folder is an error, not an empty export
    game_parts = parts_rule.mode(parts) == "game"
    engine = _fr.rule(face_rule) == "engine"
    chars = discover(extract_out)
    texroots = [os.path.join(extract_out, "textures")]
    for _k, _why in sorted(bind_mismatches(extract_out).items()):
        print(
            "  WARNING: binds/bind_%s_file_v1.npz does not match this extract (%s). Rest "
            "poses DIFFER between Part 1 and Part 2 -- delete <extract_out>/binds and run "
            "again (binds are rebuilt from the extract's own skeleton models)." % (_k, _why)
        )
    keys = {k for vs in chars.values() for k, _ in vs.values()}
    for _nm, _files in sorted(duplicate_clips(keys, extract_out).items()):
        print(
            "  WARNING: clip %s is stored %d times, the first is taken: %s"
            % (_nm, len(_files), ", ".join(os.path.relpath(f, extract_out) for f in _files))
        )
    # every bind first: the animation table's contact check bakes with them
    for _k, _why in ensure_all_binds(keys, extract_out, naz).items():
        print("  bind %s: not built before the animation table (%s)" % (_k, _why))
    meta = animation_meta(extract_out, outdir)
    world = load_world_props(extract_out)  # this extract's PhysicsWorld
    opts = characters_options(jiggle_model, face_rule, face_idle, parts, ragdoll, meta, world)
    return _CharRun(
        extract_out,
        outdir,
        naz,
        budget,
        jiggle_model,
        face_rule,
        face_idle,
        parts,
        ragdoll,
        game_parts,
        engine,
        texroots,
        meta,
        world,
        opts,
        chars,
    )


def _export_run(
    extract_out, outdir, naz, budget, only, jiggle_model, face_rule, face_idle, parts, ragdoll
):
    """The body of `export` (which holds the run's model index around it)."""
    from . import char_lib

    run = _run_setup(
        extract_out, outdir, naz, budget, jiggle_model, face_rule, face_idle, parts, ragdoll
    )
    pending = 0
    kept = 0
    for cname, vs in sorted(run.chars.items()):
        if only and cname != only:
            continue
        keys = {k for k, _ in vs.values()}
        for key in sorted(keys):
            bind = ensure_bind(key, extract_out, run.naz)
            done, todo = bake_cache(key, bind, extract_out, outdir, budget=budget)
            if todo:
                print(
                    "%s [%s]: %d baked, %d remaining -- rerun to continue"
                    % (cname, key, done, todo)
                )
                pending += todo
                continue
            cdir = os.path.join(outdir, "_bake", key)
            baked = newest_bake_time(cdir)
            clips = clip_files(key, extract_out)
            stray = stray_bakes(cdir, clips)
            opts = run.opts | {"clips": clip_list_id(clips)}
            anims = None  # lazy-load once per key
            for vname, (k2, models) in sorted(vs.items()):
                if k2 != key:
                    continue
                out = os.path.join(outdir, cname, vname + ".glb")
                if glb_is_current(out, baked, opts, outdir, stray):
                    kept += 1
                    continue
                char_lib.dropped_pieces(reset=True)
                char_lib.dropped_palette_names(reset=True)
                os.makedirs(os.path.dirname(out), exist_ok=True)
                if anims is None:
                    anims, failed = _load_anims(run, cdir, key, bind, clips)
                _export_variant(run, cname, vname, key, models, bind, anims, out)
                if failed:
                    print(
                        "  WARNING: %s/%s: %d clip(s) without jiggle; the GLB is not recorded"
                        " as current, a rerun writes it again" % (cname, vname, len(failed))
                    )
                else:
                    record_glb_options(out, outdir, opts)
    if kept:
        print("  kept %d existing GLB(s) written with these options" % kept)
    return pending


def _load_anims(run, cdir, key, bind, clips):
    """-> ([(clip, palette, fps)] of the clips `clips` of skeleton `key`, the names whose
    jiggle failed): the raw bakes, jiggled (d6 jiggle, capture-verified), a failed one as
    it was baked.  A failure of the whole skeleton leaves every clip as it was baked, the
    ones with a memo too, so the result does not depend on what the memo holds."""
    from . import jiggle_d6

    jdir = jiggle_cache_dir(cdir, run.jiggle_model, run.world)  # disk memo (chunked runs)
    # a skeleton without jiggle bones gets no memo: its "jiggled" palette
    # equals the raw bake, and solving it again costs a copy
    with load_npz(bind) as _bz:
        memo = bool(jiggle_d6.jiggle_bones(_bz["names"]))
    if memo:
        os.makedirs(jdir, exist_ok=True)
    for f in glob.glob(os.path.join(cdir, "*.tmp.npz")):
        os.remove(f)  # torn write from a killed run
    anims, jig_todo = _raw_anims(run, cdir, jdir, memo, clips)
    failed, whole = _jiggle_anims(run, anims, jig_todo, bind, jdir, memo)
    if whole:
        anims, _ = _raw_anims(run, cdir, jdir, False, clips)
        failed = [a[0] for a in anims]
    jn = len(anims) - len(failed)
    if jn and memo:
        print("  jiggle_d6: %d clips [%s]" % (jn, key))
    return anims, failed


def _raw_anims(run, cdir, jdir, memo, clips):
    """-> (anims, the indices still to jiggle).  Only the bakes of `clips` are read: the
    folder can hold the bake of a clip the extract no longer has.  With `memo` a clip's
    palette comes from its jiggle memo when that is current and usable."""
    from .jiggle_d6 import cache_file

    anims = []
    jig_todo = []  # anim indices needing a jiggle attempt
    for fn in sorted(nm + ".npz" for nm in clips):
        f = os.path.join(cdir, fn)
        nm = fn[:-4]
        with np.load(f) as d:
            pal, fps = d["pal"], bake_fps(d)  # header-exact, for every clip
        jf = os.path.join(jdir, cache_file(nm, run.jiggle_model, clip_loops(run.meta, nm)))
        jp = None
        if memo and jiggle_memo_is_current(jf, f, nm, fps):
            jp = _memo_palette(jf, pal.shape)
        if jp is None:
            jig_todo.append(len(anims))
        anims.append((nm, pal if jp is None else jp, fps))
    return anims, jig_todo


def _memo_palette(memo, shape):
    """The palette of jiggle memo `memo`, or None when it has none of the raw bake's
    `shape` (frames, bones, 3, 4): solved again."""
    try:
        with np.load(memo) as z:
            pal = z["pal"]
    except Exception:  # torn or foreign file, or no palette in it
        return None
    return pal if pal.shape == shape and pal.dtype.kind == "f" else None


def _skeleton_jiggles(run, bind, bones):
    """Does the jiggle solve this skeleton at all?  Tried on its bind pose held for eight
    frames (a palette of identities; fewer than four are not solved), which depends on
    the bind, the model and the PhysicsWorld values and on no clip."""
    from .jiggle_d6 import apply_jiggle

    rest = np.tile(np.eye(3, 4, dtype=np.float32), (8, bones, 1, 1))
    try:
        apply_jiggle(rest, 30.0, bind, model=run.jiggle_model, loop=False, props=run.world)
    except Exception:
        return False
    return True


def _jiggle_anims(run, anims, jig_todo, bind, jdir, memo):
    """Jiggle the clips `jig_todo` of `anims` in place (and into the memo) -> (the names
    that failed, whether the whole skeleton does).  The first failure is told apart by
    _skeleton_jiggles: when that fails too no other clip is tried, else each clip stands
    for itself."""
    from .jiggle_d6 import apply_jiggle, cache_file

    failed = []
    # d6 jiggle in the character glbs (capture-verified)
    for i in jig_todo:
        nm, pal, fps = anims[i]
        try:
            jp = apply_jiggle(
                pal,
                fps,
                bind,
                model=run.jiggle_model,
                loop=clip_loops(run.meta, nm),
                props=run.world,
            )
        except Exception as ex:
            if not failed and not _skeleton_jiggles(run, bind, pal.shape[1]):
                print(
                    "  WARNING: jiggle: %s failed (%s: %s); no clip of this skeleton is jiggled"
                    % (nm, type(ex).__name__, ex)
                )
                return [nm], True
            print("  WARNING: jiggle: %s not jiggled (%s: %s)" % (nm, type(ex).__name__, ex))
            failed.append(nm)
            continue
        if memo:
            jf = os.path.join(jdir, cache_file(nm, run.jiggle_model, clip_loops(run.meta, nm)))
            np.savez(jf + ".tmp.npz", pal=jp.astype(np.float32), fps=np.float32(fps))
            os.replace(jf + ".tmp.npz", jf)
        anims[i] = (nm, jp, fps)
    return failed, False


def _variant_models(run, vname, models):
    """-> (the collection members, the models shown, the alternatives, the models
    used): the collection member the game hands out first (parts_rule) is the
    character, the other members' models are alternatives."""
    from . import parts_rule

    usemodels = list(models)
    members = parts_rule.members(run.extract_out, vname)
    shown_models, alt_models = list(models), []
    if run.game_parts:
        names = [os.path.basename(m) for m in models]
        keep, _alt = parts_rule.split(names, members)
        shown_models = [m for m in models if os.path.basename(m) in keep]
        alt_models = [m for m in models if os.path.basename(m) not in keep]
        usemodels = list(shown_models)
    return members, shown_models, alt_models, usemodels


def _variant_face(run, cname, vname, usemodels, midx, bind, bn):
    """The face-rigged head of a variant (a head swap, an extra head, else the
    game's own), or None; the static head it replaces leaves `usemodels`."""
    face = None
    for m in list(usemodels):
        base = os.path.basename(m)
        if base in HEAD_SWAPS and HEAD_SWAPS[base] in midx:
            usemodels.remove(m)
            face = face_attach(
                midx[HEAD_SWAPS[base]],
                "Head",
                bind,
                bn,
                cname,
                run.extract_out,
                run.outdir,
                align_ref=m,
            )
            break
    extra = EXTRA_HEADS.get(cname)
    if cname == "NiteOwl" and "Dry" not in vname and "NiteOwl_Mask2" in midx:
        extra = ("NiteOwl_Mask2", "Head")  # non-dry cowl variant
    if face is None and extra and extra[0] in midx:
        face = face_attach(midx[extra[0]], extra[1], bind, bn, cname, run.extract_out, run.outdir)
    if face is None and run.engine_faces:
        face = _game_face(run, cname, vname, usemodels, midx, bind, bn)
    return face


def _game_face(run, cname, vname, usemodels, midx, bind, bn):
    """The head the game itself attaches (CharacterHeadModel type -> head
    collection), or None; the static copy leaves the body mesh, and so does the
    body's eye model when the rigged head brings the same eyes."""
    from . import char_lib
    from . import face_rule as _fr

    face = None
    gh = _fr.game_head(run.extract_out, vname, [os.path.basename(m) for m in usemodels])
    if gh is not None and gh["head"] in midx:
        static = [m for m in usemodels if os.path.basename(m) == gh["static"]][0]
        usemodels.remove(static)
        face = face_attach(
            midx[gh["head"]],
            "Head",
            bind,
            bn,
            cname,
            run.extract_out,
            run.outdir,
            align_ref=static,
        )
        face["game_head"] = gh
        # the rigged head brings its own eyes: the body's
        # separate eye model would be a second pair
        # (bare names: the two eye models may point at different
        # copies of the texture, e.g. knottops/ and bikers/ EnemyEye)
        fmats = {str(pt[5]) for pt in face["parts"]}
        for m in list(usemodels):
            if "eyes" not in os.path.basename(m).lower():
                continue
            if all(str(pt[5]) in fmats for pt in char_lib.load_parts([m], bn)):
                usemodels.remove(m)
                gh["dropped_body_models"] = gh.get("dropped_body_models", []) + [
                    os.path.basename(m)
                ]
    return face


def _outfit_split(run, cname, vname, models, members, shown_models, usemodels):
    """-> (the variant's texture sheets, outfit nodes, sheets per member, the models
    common to every outfit or None, the models used).  The texture sheets this
    variant's nodes select (outfit colours).  Several outfits: each takes its
    sheets from ITS OWN node, and the models that differ between outfits become
    nodes of their own (parts_rule.outfits) so that an outfit can be switched
    cleanly."""
    from . import parts_rule

    vsheets = variant_sheets(run.extract_out, cname, vname)
    outfit_nodes, msheets, common_names = [], {}, None
    if run.game_parts and len(members) > 1:
        msheets = {
            m["index"]: variant_sheets(run.extract_out, cname, vname, node=m["index"] - 1)
            for m in members
        }
        vsheets = msheets.get(1, {})
        _names = [os.path.basename(m) for m in models]
        _used = {os.path.basename(m) for m in usemodels}
        _skip = [
            n for n in _names if n not in _used and n in {os.path.basename(m) for m in shown_models}
        ]
        common_names, outfit_nodes = parts_rule.outfits(_names, members, msheets, skip=_skip)
        if not any(os.path.basename(m) in common_names for m in usemodels):
            common_names, outfit_nodes = None, []  # nothing would be left
        else:
            usemodels = [m for m in usemodels if os.path.basename(m) in common_names]
    return vsheets, outfit_nodes, msheets, common_names, usemodels


def _variant_textures(run, cname, vname, usemodels, bn, vsheets, midx, face, bind):
    """-> (the mesh pieces, their textures, the attachments): the synthetic hair, the
    texture overrides, the face's and the attachments' textures."""
    from . import char_lib
    from . import variant_glb as vg

    parts = char_lib.load_parts(usemodels, bn, sheets=vsheets)
    # synthetic variant: graft a hair submesh from another model,
    # retextured (Dominatrix_3 = Twilight Lady hair, brown-tinted).
    sv = SYNTH_VARIANTS.get((cname, vname))
    if sv and sv.get("hair_from") and not run_options.raw("WATCHMEN_NO_SYNTH"):
        hmodel, hmat = sv["hair_from"]
        if hmodel in midx:
            # (collapsed-UV tangent sanitation happens for every
            # normal-mapped part in variant_glb.write_glb.)
            hp = [
                vg.keep_attrs(pt, (pt[0], pt[1], pt[2], pt[3], pt[4], sv["hair_mat"]))
                for pt in char_lib.load_parts([midx[hmodel]], bn)
                if pt[5] == hmat
            ]
            if hp:
                parts = list(parts) + hp
                print(
                    "  synth: %s/%s + %s hair (%d submesh, brown-tinted)"
                    % (cname, vname, hmat, len(hp))
                )
    tex = char_lib.find_textures(parts, run.texroots)
    if sv and sv.get("hair_from") and not run_options.raw("WATCHMEN_NO_SYNTH"):
        bl = _brown_hair_layers(run.texroots, sv["hair_from"][1], sv["hair_tint_from"])
        if bl:
            tex[sv["hair_mat"]] = bl
    if not run_options.raw("WATCHMEN_NO_RESTORE"):
        for mat, repl in TEX_OVERRIDES.get((cname, vname), {}).items():
            layers = char_lib.find_layers(repl, run.texroots)
            if layers and mat in tex:
                if "alphaMask" in tex[mat]:
                    layers["alphaMask"] = tex[mat]["alphaMask"]
                tex[mat] = layers
                print("  restore: %s/%s %s -> %s" % (cname, vname, mat, repl))
    if face is not None:
        tex.update(_face_textures(face, run.texroots, run.extract_out))
    atts = char_attachments(cname, bind, bn, run.extract_out)
    for _, apts in atts:
        tex.update(char_lib.find_textures(apts, run.texroots))
    return parts, tex, atts


def _outfit_parts(run, models, outfit_nodes, msheets, bn, tex):
    """The mesh pieces of each outfit node with its sheets; their textures go into `tex`."""
    from . import char_lib

    by_name = {os.path.basename(m): m for m in models}
    out = []
    for node, k, m, sheets in outfit_nodes:
        ap = char_lib.load_parts([by_name[m]], bn, sheets=msheets.get(k, {}))
        if ap:
            out.append((node, ap, sheets))
            tex.update(char_lib.find_textures(ap, run.texroots))
    return out


def _alternative_parts(run, alt_models, bn, tex):
    """The mesh pieces of the other members' models; their textures go into `tex`."""
    from . import char_lib

    out = []
    for a in alt_models:
        ap = char_lib.load_parts([a], bn)
        if ap:
            out.append(("ALT " + os.path.basename(a), ap))
            tex.update(char_lib.find_textures(ap, run.texroots))
    return out


def _parts_record(
    run,
    cname,
    models,
    members,
    shown_models,
    alt_models,
    usemodels,
    outfit_nodes,
    msheets,
    common_names,
    atts,
    bn,
    tex,
):
    """-> (the alternatives, the outfit parts, the parts record) of a variant with
    the game's parts rule (empty lists and None otherwise); their textures go
    into `tex`."""
    from . import parts_rule

    alt_parts, outfit_parts, prec = [], [], None
    if not run.game_parts:
        return alt_parts, outfit_parts, prec
    outfit_parts = _outfit_parts(run, models, outfit_nodes, msheets, bn, tex)
    if common_names is None:
        alt_parts = _alternative_parts(run, alt_models, bn, tex)
    names = [os.path.basename(m) for m in models]
    prec = parts_rule.record(
        members,
        names,
        [os.path.basename(m) for m in shown_models],
        [os.path.basename(a) for a in alt_models],
    )
    if common_names is not None:
        _have = {n for n, _p, _s in outfit_parts}
        prec = parts_rule.outfit_record(
            prec,
            [n for n in common_names if n in {os.path.basename(m) for m in usemodels}],
            [x for x in outfit_nodes if x[0] in _have],
            msheets,
        )
    always = [n for n, _ in atts] if cname == "TwilightLady" else []
    prec["weapons"] = parts_rule.weapon_record(
        [n for n, _ in atts],
        weapon_sets(run.extract_out),
        char_weapon_colls(run.extract_out, cname),
        always,
    )
    return alt_parts, outfit_parts, prec


def _not_decoded(cname, vname, parts, face, atts, alt_parts, outfit_parts, rwhy):
    """What this GLB does not carry, stated in it and in the log."""
    from . import char_lib
    from . import variant_glb as vg

    _nd = not_decoded_extras(
        [parts, (face or {}).get("parts")]
        + [a for _, a in atts]
        + [a for _, a in alt_parts]
        + [a for _, a, _s in outfit_parts],
        rwhy[0] if rwhy else None,
        char_lib.dropped_pieces(reset=True),
        vg.vertex_attrs_enabled(),
        char_lib.dropped_palette_names(reset=True),
    )
    if _nd and "vertex_attributes" in _nd["not_decoded"]:
        _va = _nd["not_decoded"]["vertex_attributes"]
        print(
            "  note: %s/%s: no NORMAL / TANGENT / COLOR_0 on %d of %d mesh pieces "
            "(the header does not locate the buffer)"
            % (cname, vname, _va["pieces_without"], _va["pieces"])
        )
    if _nd and "vertex_colour" in _nd["not_decoded"]:
        _vc = _nd["not_decoded"]["vertex_colour"]
        print(
            "  note: %s/%s: no COLOR_0 on %d of %d mesh pieces (console pieces "
            "whose colour byte order is not known: set WATCHMEN_CONSOLE=x360 or "
            "ps3)" % (cname, vname, _vc["pieces_without"], _vc["pieces"])
        )
    return _nd


def _export_variant(run, cname, vname, key, models, bind, anims, out):
    """One variant GLB: its models, head, outfits, textures, attachments, grips,
    ragdoll helpers and what it does not carry, then the file.  Its options record is
    removed before the first file is replaced (the ragdoll sidecar)."""
    from . import fx_meta
    from . import variant_glb as vg

    bv = load_npz(bind)
    bn = [str(x) for x in bv["names"]]
    midx = _model_index(run.extract_out)
    members, shown_models, alt_models, usemodels = _variant_models(run, vname, models)
    face = _variant_face(run, cname, vname, usemodels, midx, bind, bn)
    vsheets, outfit_nodes, msheets, common_names, usemodels = _outfit_split(
        run, cname, vname, models, members, shown_models, usemodels
    )
    parts, tex, atts = _variant_textures(
        run, cname, vname, usemodels, bn, vsheets, midx, face, bind
    )
    alt_parts, outfit_parts, prec = _parts_record(
        run,
        cname,
        models,
        members,
        shown_models,
        alt_models,
        usemodels,
        outfit_nodes,
        msheets,
        common_names,
        atts,
        bn,
        tex,
    )
    grips = grip_anims(anims, bn, bv["par"])
    _rwhy = []
    # the joint node names write_glb gives this file (None: flat rig)
    _jnames = vg.glb_joint_names(
        bn,
        [int(p) for p in bv["par"]] if "par" in bv else None,
        [n for n, _ in atts] + [n for n, _ in alt_parts] + [n for n, _, _s in outfit_parts],
    )
    drop_glb_options(out, run.outdir)
    rag = ragdoll_helpers(
        run.extract_out,
        key,
        models,
        bind,
        out,
        run.ragdoll,
        why=_rwhy,
        joint_names=_jnames,
        world=run.world,
    )
    _nd = _not_decoded(cname, vname, parts, face, atts, alt_parts, outfit_parts, _rwhy)
    # write_glb writes <out>.tmp and renames it: chunked runs get
    # SIGTERM'd mid-call and a partial glb must not survive (export
    # skips existing files); the log names the final file.
    vg.write_glb(
        parts,
        anims + grips,
        out,
        bind,
        textures=tex,
        face=face,
        attachments=atts,
        meta=run.meta,
        face_rule=run.face_rule,
        face_idle=run.face_idle,
        alt_parts=alt_parts,
        parts_record=prec,
        outfit_parts=outfit_parts,
        asset_extras=fx_meta.with_attachments(
            ((reconstruction_extras(cname, vname) or {}) | (_nd or {})) or None,
            run.extract_out,
            cname,
            bn,
            run.meta,
        ),
        ragdoll=rag,
    )


def ragdoll_enabled(value=None):
    """Export the ragdoll rig?  `value`, else $WATCHMEN_RAGDOLL ("0" = off), else on."""
    if value is not None:
        return bool(value)
    return run_options.raw("WATCHMEN_RAGDOLL", "1") not in ("0", "off", "false", "no")


def ragdoll_source_model(extract_out, key, models):
    """Path of the model whose articulated body the game instantiates for a
    variant = the model in slot 0 of its list (Character vtable slot 41, 0x4bee1e):
    the skeleton model for the enemies, the body model itself for the players and
    the Twilight Lady.  None when it is not on disk."""
    from . import watchmenlib as wl

    midx = _model_index(extract_out)
    if key in ("rsh", "nto"):
        base = models[0] if models else None
    elif key == "bs2":
        base = midx.get("BS2_WithoutWeapon")
    else:
        base = midx.get(os.path.basename(wl._SKEL_ASSETS.get(key, ""))[:-6])
    path = base + ".model" if base else None
    return path if path and os.path.exists(path) else None


def ragdoll_helpers(
    extract_out, key, models, bind, out, enabled=None, why=None, joint_names=None, world=None
):
    """ragdoll_rig.glb_helpers for one variant (None when switched off or the
    model has no rig); writes <out stem>.ragdoll.json as a side effect.  Without a
    rig one line says why, and the reason is appended to the list `why`.  The byte
    order is the one the model header states (console headers are big-endian).
    joint_names: the GLB's joint node names (variant_glb.glb_joint_names; None =
    the flat rig's 'b<k>'). world: the extract's PhysicsWorld values
    (jiggle_d6.load_world_props; None = read here); its gravity goes into the sidecar."""
    if not ragdoll_enabled(enabled):
        return None
    import json
    from . import jiggle_d6
    from . import ragdoll_rig

    def _none(reason):
        expected = reason.endswith((ragdoll_rig.NO_LAYOUT, ragdoll_rig.NO_BODY))
        print(
            "  %s no ragdoll rig for %s: %s"
            % ("note:" if expected else "WARNING:", os.path.basename(out), reason)
        )
        if why is not None:
            why.append(reason)
        return None

    src = ragdoll_source_model(extract_out, key, models)
    if not src:
        return _none("the slot-0 model of bind %r is not in the extract" % key)
    try:
        mb = _read_bytes(src)
        order = ragdoll_rig.byte_order(mb)
        rig, reason = ragdoll_rig._build(mb, order)
    except Exception as e:  # the rig is optional, the character is not
        return _none("%s not read: %s" % (os.path.basename(src), e))
    if rig is None:
        return _none("%s: %s" % (os.path.basename(src), reason))
    mat = None
    pb = os.path.join(extract_out, "extracted", "pivotbooks", "default.pb")
    if os.path.exists(pb):
        try:
            mat = ragdoll_rig.material_from_pivot_book(_read_bytes(pb), ragdoll_rig.sheet_for(key))
        except (KeyError, ValueError) as e:
            print("  ! pivot book %s: %s" % (pb, e))
    bv = load_npz(bind)
    names = [str(x) for x in bv["names"]]
    doc = ragdoll_rig.sidecar(
        rig,
        names,
        material=mat,
        source_model=os.path.relpath(src, os.path.join(extract_out, "extracted")).replace(
            os.sep, "/"
        ),
        group=ragdoll_rig.group_for(key),
        glb=os.path.basename(out),
        joint_names=joint_names,
        gravity=(world or jiggle_d6.load_world_props(extract_out))["gravity"],
    )
    side = out[:-4] + ".ragdoll.json"
    with open(side + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, separators=(",", ":"))
    os.replace(side + ".tmp", side)
    helpers = ragdoll_rig.glb_helpers(
        rig, names, bv["Rb"], bv["tb"], material=mat, joint_names=joint_names
    )
    helpers["extras"]["sidecar"] = os.path.basename(side)
    helpers["extras"]["source_model"] = doc["source_model"]
    return helpers


def weapon_sets(extract_out):
    """WeaponDB.fragment -> {collection name: [model base paths]} (file-only)."""
    hit = _find_fragment(
        os.path.join(extract_out, "extracted", "TNT", "Production", "Fragments"), "WeaponDB"
    )
    if not hit:
        return {}
    try:
        d = _load_fragment(hit)
        props = {n["id"]: {k: v for k, t, v in n["props"]} for n in d["nodes_full"]}
    except (OSError, ValueError, KeyError, IndexError, TypeError) as ex:
        ex.add_note("weapon fragment %s" % (hit,))
        raise
    colls = {
        i: p["name"]
        for i, p in props.items()
        if isinstance(p.get("name"), str) and "Weapons" in p.get("name", "")
    }
    ex = os.path.join(extract_out, "extracted")
    out = {}
    for i, p in props.items():
        lp = p.get("logicalParent")
        ref = lp.get("ref") if isinstance(lp, dict) else None
        if ref in colls and p.get("modelNames"):
            m = p["modelNames"][0].lstrip("/")
            base = os.path.join(ex, *m.split("/"))[:-6]  # strip .model
            if not os.path.exists(base + ".model"):
                base = _model_named(extract_out, os.path.basename(m))
                if base is None:
                    continue
            out.setdefault(colls[ref], []).append(base)
    return out


def _q2m_conj(q):
    """fragment/model-node quaternion (xyzw) -> rotation in the conj bind gauge."""
    from . import build_bind_file as bbf

    x, y, z, w = q
    return bbf.q2m(np.array([-x, -y, -z, w]))


def _weapon_attach_parts(model_base, slot, bind, bn, offset=None):
    """Decode an unskinned prop model rigid on bind slot `slot`.
    Weapon meshes are authored with the grip at the model origin; engine
    BoneAttacher gives them the attach bone's world transform (identity local),
    optionally composed with an authored (localPos, localOrient) offset
    (TwilightLady's TW_weapon).  Verts -> body bind space, all weights on slot."""
    bv = load_npz(bind)
    Rb, tbb = bv["Rb"][slot], bv["tb"][slot]
    M, t = Rb, tbb
    if offset is not None:
        p, q = offset
        Ro = _q2m_conj(q)
        M = Rb @ Ro
        t = Rb @ np.asarray(p, float) + tbb
    return _rigid_parts(model_base, M, t, slot, "%s_sub%d")


def _rigid_parts(model_base, M, t, slot, fallback_name):
    """Every piece of `model_base` (mesh_loader.load_submeshes, no skin) moved
    rigidly into the body's bind space (V' = M V + t, its normal / tangent frame
    turned by M) with all weight on bind slot `slot`."""
    from . import model_mesh
    from . import variant_glb as _vga
    from . import char_lib as _cl
    from . import mesh_loader as ml

    mh = _read_bytes(model_base + ".model")
    ms = _read_bytes(model_base + ".model.stream")
    plat = model_mesh.console_platform_for(model_base + ".model")  # the console colour order
    name = os.path.basename(model_base)
    order = _cl.model_order(mh, name)
    try:
        subs, _rep = ml.load_submeshes(
            mh,
            ms,
            name,
            order=order,
            platform=plat,
            fallback_name=fallback_name,
            skin=False,
        )
    except (ValueError, KeyError, IndexError, struct.error) as ex:
        ex.add_note(
            "model %s.model (%d header bytes, %d stream bytes, %s, platform %s)"
            % (model_base, len(mh), len(ms), order_name(order), platform_name(plat, order))
        )
        raise
    parts = []
    for sb in subs:
        V = (sb["V"] @ M.T) + t
        SI = np.full((len(V), 4), slot, np.uint16)
        SW = np.zeros((len(V), 4), np.float32)
        SW[:, 0] = 1
        # the mesh buffer's own vectors, turned with the positions
        parts.append(
            _vga.with_attrs((V, SI, SW, sb["T"], sb["UV"], sb["material"]), sb["attrs"], rot=M)
        )
    return parts


def _tw_weapon_spec(extract_out, bn):
    """TwilightLady's data-driven weapon: (model base, slot, (pos, quat)) from
    Bs2CharVisual.fragment (HandAttach node: attachedBone + child model node
    local offset), or None."""
    hit = _find_fragment(
        os.path.join(extract_out, "extracted", "TNT", "Production", "Fragments"), "Bs2CharVisual"
    )
    if not hit:
        return None
    d = _load_fragment(hit)
    props = {n["id"]: {k: v for k, t, v in n["props"]} for n in d["nodes_full"]}
    for i, p in props.items():
        mns = p.get("modelNames") or []
        if any("weapon" in m.lower() for m in mns):
            lp = p.get("logicalParent")
            par = props.get(lp.get("ref")) if isinstance(lp, dict) else None
            slot = (
                par["attachedBone"]
                if par and isinstance(par.get("attachedBone"), int)
                else bn.index(ATTACH_BONE)
            )
            m = mns[0].lstrip("/")
            ex = os.path.join(extract_out, "extracted")
            base = os.path.join(ex, *m.split("/"))[:-6]
            if not os.path.exists(base + ".model"):
                # the reference's folder case ("/Art/Characters/...") is not the
                # extract's ("art/characters/..."): find it by name, as weapon_sets
                base = _model_named(extract_out, os.path.basename(m))
                if base is None:
                    return None
            return base, slot, (p.get("localPos", [0, 0, 0]), p.get("localOrient", [0, 0, 0, 1]))
    return None


def char_attachments(cname, bind, bn, extract_out):
    """-> [(name, parts)] weapon attachments for this character (file-only)."""
    out = []
    if cname == "TwilightLady":
        spec = _tw_weapon_spec(extract_out, bn)
        if spec:
            base, slot, off = spec
            out.append(
                (
                    "WPN_" + os.path.basename(base),
                    _weapon_attach_parts(base, slot, bind, bn, offset=off),
                )
            )
        return out
    colls = char_weapon_colls(extract_out, cname)
    if not colls:
        return out
    ws = weapon_sets(extract_out)
    if colls == "*":
        bases = sorted({b for lst in ws.values() for b in lst}, key=os.path.basename)
        if cname == "NiteOwl":  # his gadget (CharacterRootTemplate_NiteOwl)
            gun = _model_named(extract_out, "GrappringGun.model")
            if gun is not None:
                bases.append(gun)
    else:
        bases = []
        for c in colls:
            for b in ws.get(c, []):
                if b not in bases:
                    bases.append(b)
    if ATTACH_BONE not in bn:
        return out
    slot = bn.index(ATTACH_BONE)
    seen = set()
    for base in bases:
        nm = os.path.basename(base)
        if nm in seen:
            continue
        seen.add(nm)
        parts = _weapon_attach_parts(base, slot, bind, bn)
        if parts:
            out.append(("WPN_" + nm, parts))
    return out


def _rigid_attach_parts(model_base, bone, bind, bn):
    """Decode a runtime-attached model (e.g. facial-rigged head) as rigid parts
    on `bone`: verts moved from the model's own node space into the body's bind
    space, all weights on the attach bone's slot.  The export itself attaches
    heads with their face rig (face_attach); this rigid form is kept for
    callers of the module and reads its pieces through _rigid_parts, like the
    weapon loader."""
    from . import parse_model_nodes
    from . import build_bind_file as bbf

    names, pos, quat, parent = parse_model_nodes.parse(_read_bytes(model_base + ".model"))
    pos[0] = 0
    quat[0] = np.array([0, 0, 0, 1.0])
    parent[0] = -1
    Wq = bbf.fk_conj(names, pos, quat, parent)
    # tb-style FK positions in the same gauge
    N = len(names)
    tb = np.zeros((N, 3))
    R = [bbf.q2m(Wq[i]) for i in range(N)]
    done = [False] * N

    def go(k):
        if done[k]:
            return
        pnt = parent[k]
        if pnt >= 0:
            go(pnt)
            tb[k] = tb[pnt] + R[pnt] @ pos[k]
        else:
            tb[k] = pos[k]
        done[k] = True

    for k in range(N):
        go(k)
    hi = names.index(bone)
    bv = load_npz(bind)
    bidx = bn.index(bone)
    Rb, tbb = bv["Rb"][bidx], bv["tb"][bidx]
    M = Rb @ np.linalg.inv(R[hi])
    t = tbb - M @ tb[hi]
    return _rigid_parts(model_base, M, t, bidx, "head_sub%d")


def _icp_refine(A, B, M, t, iters=7):
    """Rigid ICP: refine (M,t) so that M@A+t lands on B (both (N,3))."""
    rng = np.random.default_rng(0)
    A = A[rng.choice(len(A), min(1000, len(A)), replace=False)]
    B = B[rng.choice(len(B), min(2500, len(B)), replace=False)]
    for _ in range(iters):
        A2 = A @ M.T + t
        d = ((A2[:, None, :] - B[None, :, :]) ** 2).sum(2)
        nb = B[d.argmin(1)]
        ca, cb = A2.mean(0), nb.mean(0)
        H = (A2 - ca).T @ (nb - cb)
        U, S, Vt = np.linalg.svd(H)
        R = Vt.T @ U.T
        if np.linalg.det(R) < 0:
            Vt[-1] *= -1
            R = Vt.T @ U.T
        M = R @ M
        t = R @ t + (cb - R @ ca)
    A2 = A @ M.T + t
    d = np.sqrt(((A2[:, None, :] - B[None, :, :]) ** 2).sum(2).min(1))
    return M, t, float(np.median(d))


def _face_textures(face, texroots, extract_out):
    """Texture layers of the face parts.  A head taken from the head collection
    uses the texture SHEET that collection node names: when that sheet overrides a
    layer with another texture (face_rule.sheet_overrides -- KnotTop_Large's
    Large_Head_1 wears the "Goatee" sheet of bikers/head.bmp, whose diffuse is
    bikers/head02.bmp), the layer is taken from there.  The part gets a material
    key of its own, so a body part with the same texture keeps the default sheet."""
    from . import char_lib
    from . import face_rule
    from . import variant_glb as vg
    from . import material_refs

    gh = face.get("game_head") or {}
    over = face_rule.sheet_overrides(extract_out, gh.get("texture_sheets"))
    if over:
        used, parts = [], []
        for pt in face["parts"]:
            nm = pt[5]
            o = over.get(material_refs.texture_key(getattr(nm, "path", None) or ""))
            if o:
                new = material_refs.TexRef(str(nm), "%s#sheet=%s" % (nm.path, o["sheet"]))
                pt = vg.keep_attrs(pt, (pt[0], pt[1], pt[2], pt[3], pt[4], new))
                pt_over = dict(o, texture=nm.path)
                if pt_over not in used:
                    used.append(pt_over)
            parts.append(pt)
        face["parts"] = parts
        gh["sheet_overrides"] = used
    tex = {}
    for pt in face["parts"]:
        nm = pt[5]
        if nm in tex:
            continue
        path = getattr(nm, "path", None) or ""
        base, _, sheet = path.partition("#sheet=")
        layers = char_lib.find_layers(
            material_refs.TexRef(str(nm), base) if sheet else nm, texroots
        )
        if layers and sheet:
            layers = dict(layers)
            for layer, opath in over[material_refs.texture_key(base)]["overrides"].items():
                src = char_lib.find_layers(material_refs.texture_ref(opath), texroots) or {}
                if layer in src:
                    layers[layer] = src[layer]
                    if layer == "diffuse":
                        if src.get("alphaMask"):
                            layers["alphaMask"] = True
                        else:
                            layers.pop("alphaMask", None)
                        for _k in ("texAlpha", "texAlphaFlag"):
                            if _k in src:
                                layers[_k] = src[_k]
                            else:
                                layers.pop(_k, None)
                else:
                    print("  ! sheet %s: %s layer of %s not found" % (sheet, layer, opath))
        if layers:
            tex[nm] = layers
    return tex


def _face_bind(model_base, extract_out):
    """The bind file of the head model's own nodes, built when it is not there yet."""
    from . import build_bind_file as bbf

    fdir = os.path.join(extract_out, "binds", "face")
    os.makedirs(fdir, exist_ok=True)
    fbind = os.path.join(fdir, "bind_face_%s.npz" % os.path.basename(model_base))
    if not os.path.exists(fbind):
        bbf.build(model_base + ".model", None, fbind)
    return fbind


def _below_head(names, par):
    """One bool per bone of a face rig: is Head among its ancestors?"""

    def below(k):
        pnt = par[k]
        while pnt >= 0:
            if names[pnt] == "Head":
                return True
            pnt = par[pnt]
        return False

    return [below(k) for k in range(len(names))]


def _rigid4(R, t):
    """The 4x4 matrix of the rotation R and the translation t."""
    out = np.eye(4)
    out[:3, :3] = R
    out[:3, 3] = t
    return out


def _ride_offset(A, B, at):
    """How far the rigid matrices A and B disagree: (metres at the point `at`, degrees)."""
    dist = np.linalg.norm(A[:3, 3] - B[:3, 3] + (A[:3, :3] - B[:3, :3]) @ at)
    cos = (np.trace(A[:3, :3].T @ B[:3, :3]) - 1) / 2
    return dist, np.degrees(np.arccos(np.clip(cos, -1, 1)))


def _name_proxies(fb, fbn, bv, bn, M, t):
    """The name-proxy ride (docs/ENGINE_CONSTANTS.md; without it the NiteOwl cowl moves
    separately from the body) -> (body slots, their alignments, {face slot: proxy slot}).

    The cowl / head models blend real weight onto Bip01 / Neck / clavicles / twists; a
    rigid Head ride over-rotates all of it.  Face-rig slots NOT under Head whose names
    exist in the body bind ride the matching BODY joint through the per-body-slot
    proxies the weight transfer uses too."""
    slots, aligns, slotmap = [], [], {}
    M4 = _rigid4(M, t)
    below = _below_head(fbn, fb["par"])
    for k, n in enumerate(fbn):
        if below[k] or n in ("Head", "GamePivot", "Interact", "interact"):
            continue
        body_name = {"Bip01": "Bip"}.get(n, n)
        if body_name not in bn:
            continue
        slot = bn.index(body_name)
        # PER-BONE alignment: the engine drives the face-rig bone with the body bone's
        # WORLD, skinning stays against the FACE rig's own bind => proxy skin =
        # P_body(slot) @ B_body(slot) @ inv(B_face(k)).  It equals the head-frame M4
        # where the two binds align (Neck / clavicles / twists do).
        align = _rigid4(bv["Rb"][slot], bv["tb"][slot]) @ np.linalg.inv(
            _rigid4(fb["Rb"][k], fb["tb"][k])
        )
        dist, deg = _ride_offset(align, M4, fb["tb"][k])
        if dist > 0.02 or deg > 5.0:
            # A misaligned match is the mini-rig ROOT (NTO cowl Bip01: 0.34 m / 122 deg
            # off the body's Bip; its verts are the skirt base at chest height), NOT an
            # engine ride target: the cowl is authored rest-coherent, one rigid M4
            # places all of it.  Driven by the body root the skirt is slung around
            # (giraffe neck), a Head ride pitches it with the head and an entity ride
            # leaves it behind when the torso moves -> it rides the UPPER TORSO with the
            # global M4 (exact at rest, follows the chest).
            slot = next((bn.index(c) for c in ("Spine2", "Spine1", "Spine") if c in bn), 0)
            align = M4
            print("  name-proxy %s -> %s ride (bind off %.2fm/%.0fdeg)" % (n, bn[slot], dist, deg))
        slotmap[k] = len(fbn) + len(slots)
        slots.append(slot)
        aligns.append(align)
    return slots, aligns, slotmap


def _remap_joints(part, slotmap):
    """`part` with its joint indices replaced through `slotmap`; others stay."""
    from . import variant_glb as vg

    V, SI, SW, T, UV, nm = part
    mapped = np.vectorize(lambda x: slotmap.get(int(x), int(x)))(SI)
    SI = np.where(np.isin(SI, list(slotmap)), mapped, SI).astype(SI.dtype)
    return vg.keep_attrs(part, (V, SI, SW, T, UV, nm))


def _register_on_static(parts, ref_parts, M, t, head):
    """GROUND-TRUTH alignment: (M, t) refined so that the face twin lies on the static
    head it replaces (authored in body space) -- cutscene heads carry a slightly
    different head-vs-bone orientation than the game heads, so pure bone-frame
    alignment tilts the face (verified in Blender)."""
    A = max((pt[0] for pt in parts), key=len)  # twin's biggest submesh
    B = np.vstack([pt[0] for pt in ref_parts])
    M1, t1, res = _icp_refine(np.asarray(A, float), np.asarray(B, float), M, t)
    dang = np.degrees(np.arccos(np.clip((np.trace(M.T @ M1) - 1) / 2, -1, 1)))
    print("  face align %s: ICP residual %.4f, correction %.2f deg" % (head, res, dang))
    return M1, t1


def _nearest_rows(P, Q, block=512):
    """For every row of P the index of the nearest row of Q."""
    out = np.empty(len(P), int)
    for i in range(0, len(P), block):
        d = ((P[i : i + block, None, :] - Q[None, :, :]) ** 2).sum(2)
        out[i : i + block] = d.argmin(1)
    return out


def _body_blend(si, sw):
    """{body slot: weight} of one static-head vertex."""
    out = {}
    for s, w in zip(si, sw, strict=True):
        w = float(w)
        if w > 0:
            out[int(s)] = out.get(int(s), 0) + w
    return out


def _vertex_influences(si, sw, on_face, blend, nface, proxy_slots):
    """The up to four (joint, weight) of one twin vertex, heaviest first, weights
    summing to 1: face-bone weight stays, the rest is dealt out over the body `blend`
    of its static-head vertex through proxy joints (`proxy_slots` grows as needed)."""
    comps, core = [], 0.0
    for s, w in zip(si, sw, strict=True):
        w = float(w)
        if w <= 0:
            continue
        if on_face[s]:
            comps.append((int(s), w))
        else:
            core += w
    if core > 0:
        tot = sum(blend.values()) or 1.0
        for bs, w in blend.items():
            if bs not in proxy_slots:
                proxy_slots.append(bs)
            comps.append((nface + proxy_slots.index(bs), core * w / tot))
    comps.sort(key=lambda x: -x[1])
    comps = comps[:4]
    tw = sum(w for _, w in comps) or 1.0
    return [(j, w / tw) for j, w in comps]


def _transfer_weights(parts, ref_parts, M, t, on_face):
    """WEIGHT TRANSFER -> (parts, body slots of the proxies): the static head is
    body-skinned with a soft blend (e.g. 92 % Head + 8 % Spine2 at the neck base) and a
    rigid ride on Head over-rotates.  Each twin vertex takes the body blend of its
    nearest static-head vertex for its core (non-face-bone) weight, on per-body-slot
    PROXY joints; face-bone weight stays on the face rig."""
    from . import variant_glb as vg

    refV, refSI, refSW = (np.vstack([pt[i] for pt in ref_parts]) for i in range(3))
    out, proxy_slots = [], []
    for part in parts:
        V, SI, SW, T, UV, nm = part
        near = _nearest_rows(np.asarray(V, float) @ M.T + t, refV)
        nSI, nSW = np.zeros_like(SI), np.zeros_like(SW)
        for vi, ri in enumerate(near):
            blend = _body_blend(refSI[ri], refSW[ri])
            infl = _vertex_influences(SI[vi], SW[vi], on_face, blend, len(on_face), proxy_slots)
            for c, (joint, w) in enumerate(infl):
                nSI[vi, c] = joint
                nSW[vi, c] = w
        out.append(vg.keep_attrs(part, (V, nSI, nSW.astype(np.float32), T, UV, nm)))
    return out, proxy_slots


def _expression_anims(fam, fbind, extract_out):
    """[("FACE " + clip, palette, fps)]: the expression poses of the head's family, baked
    on its own bind; a clip that fails is printed and left out."""
    from . import bake_v4
    from . import face_export

    clips = {
        k: v for k, v in face_export.face_clips(extract_out).items() if k.startswith(fam + "/")
    }
    bake_v4._load_bind(fbind)
    anims = []
    for nm in sorted(clips):
        try:
            # a head model's own node list: its roots keep their bind position
            pal, dur = bake_v4.bake(
                nm, 2, bank=clips, root_rest="bind", twist_align=False, track_names="prefix"
            )
            if len(pal) == 1:
                pal = np.repeat(pal, 2, axis=0)
            # static expression holds (nk 2): 1s hold beats header-exact 30s
            fps = 2.0 if len(pal) <= 3 else bake_v4.fps_for(len(pal), dur)
            anims.append(("FACE " + nm, pal, fps))
        except Exception as e:
            print("  face bake fail %s: %s" % (nm, e))
    return anims


def _synth_face_anims(poses):
    """SYNTH (tier-3) -> (anims, the closed-eyes pose or None): blink and talk loops made
    from shipped poses only."""
    from . import face_synth as fs

    def first(*names):
        return next((poses[n] for n in names if n in poses), None)

    neutral = first("MouthClosed_EyesOpen", "NiteOwl_MouthClosed")
    closed = first("MouthClosed_EyesClosed")
    talk = first("MouthTalk_EyesAnger", "NiteOwl_Talk")
    anims = []
    if neutral is not None and closed is not None:
        anims.append(("FACE SYNTH Blink", fs.blink_anim(neutral, closed), 15.0))
    if neutral is not None and talk is not None:
        anims.append(("FACE SYNTH Talk", fs.talk_anim(neutral, talk), 15.0))
    return anims, closed


def face_attach(model_base, bone, bind, bn, cname, extract_out, outdir, align_ref=None):
    """Animated face attach: face bind from the head model's own nodes, its
    family's expression poses baked on, alignment M,t mapping face-model space
    -> body bind space.  Weight on bones outside the face rides the body: through
    the bones of the same name, or with `align_ref` (the static head this one
    replaces) through that head's own blend."""
    from . import char_lib
    from . import face_export

    head = os.path.basename(model_base)
    fbind = _face_bind(model_base, extract_out)
    fb, bv = load_npz(fbind), load_npz(bind)
    fbn = [str(x) for x in fb["names"]]
    hi, bidx = fbn.index(bone), bn.index(bone)
    M = bv["Rb"][bidx] @ np.linalg.inv(fb["Rb"][hi])
    t = bv["tb"][bidx] - M @ fb["tb"][hi]
    parts = char_lib.load_parts([model_base], fbn)  # face-model space
    if align_ref is None:
        proxy_slots, proxy_align, slotmap = _name_proxies(fb, fbn, bv, bn, M, t)
        if slotmap:
            parts = [_remap_joints(pt, slotmap) for pt in parts]
            print("  name-proxy ride: %s" % [bn[b] for b in proxy_slots])
    else:
        ref_parts = char_lib.load_parts([align_ref], bn)
        M, t = _register_on_static(parts, ref_parts, M, t, head)
        parts, proxy_slots = _transfer_weights(parts, ref_parts, M, t, _below_head(fbn, fb["par"]))
        proxy_align = None
        print("  weight transfer: proxy body slots %s" % [bn[b] for b in proxy_slots])
    fam = face_export.head_family(head)
    anims = _expression_anims(fam, fbind, extract_out)
    # the pose table for body-clip category pairing in write_glb
    poses = {nm.split("/")[-1]: pal[0] for nm, pal, _f in anims}
    synth, closed = _synth_face_anims(poses)
    return dict(
        bind=fbind,
        parts=parts,
        anims=anims + synth,
        attach_idx=bidx,
        M=M,
        t=t,
        proxy_slots=proxy_slots,
        proxy_align=proxy_align,
        auto_poses=poses,
        blink_closed=closed,
        family=fam,
        head=head,
    )


_face_attach = face_attach  # the private spelling, kept for existing callers
