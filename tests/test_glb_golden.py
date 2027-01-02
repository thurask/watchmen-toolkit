"""Golden GLB output: fixed synthetic input through the two GLB writers, over the
switches a `pc_p2` export does not run, checked against a recorded fingerprint.

A change to `variant_glb.write_glb` or `rig_glb.build_rigged_glb` that is meant
to leave the output as it is must leave every case here passing.  A change that
is meant to alter the output re-records the table on purpose (the failure
message prints the new fingerprint) and says why.

Each case records a fingerprint: an exact SHA-256 over everything but the float
values (`content`: the JSON with its floats taken out, every integer and index
byte, every image as pixels) and four weighted sums of all float values (the
JSON numbers and every float32 buffer view), which must agree to 1e-9 of their
scale.  An equal fingerprint says: the same nodes, meshes, materials, names and
extras in the same order, the same buffer views in the same order and length,
the same indices, joints and pixels, and floats that agree to that tolerance.

It does not say that the files are byte-identical.  Outside it are the last
bits of the floats, the bytes an image is compressed to, the key order inside a
JSON object, padding, and two float values swapped at positions a multiple of
2,001 apart (the sums' weights repeat).  File bytes are not compared here
because no list of versions fixes them (measured): OpenBLAS picks its matrix
kernel by CPU, and with one numpy the kernels write other last bits into the
float64 node transforms; `rig_glb` re-encodes textures, and Pillow 13.0.0 over
two builds of zlib-ng wrote one 4x4 image as 84 and as 86 bytes.  A
byte-identical claim needs both versions of the code run on one machine, or an
export compared with the last one.

Every input is built here or by the conftest / test-module builders with a
fixed seed; no game file is read.  The WATCHMEN_* switches are cleared first,
so the defaults are the code's own and each case sets only what it names.
"""

import hashlib
import io
import json
import os

import numpy as np
import pytest
from PIL import Image

from wlib import ragdoll_rig as rr
from wlib import rig_glb
from wlib import texture_sheet
from wlib import variant_glb as vg
from wlib import material_refs
from wlib import obj_mtl
from conftest import parse_glb

import test_frame as tfr
import test_face_rule as tface
import test_ragdoll_rig as trag
import test_rig_hierarchy as trh

FLOAT32 = 5126
#: weighted sums per file; the weights are exact small integers, so every
#: platform sums the same weights
SUMS = 4
TOLERANCE = 1e-9


def _float_views(j):
    """Buffer views read only by float32 accessors."""
    kinds = {}
    for acc in j.get("accessors", []):
        if "bufferView" in acc:
            kinds.setdefault(acc["bufferView"], set()).add(acc["componentType"])
    return {k for k, t in kinds.items() if t == {FLOAT32}}


def _take_floats(obj, out):
    """The JSON with every float replaced by a marker; the floats go to `out`."""
    if isinstance(obj, float):
        out.append(obj)
        return "<f>"
    if isinstance(obj, dict):
        return {k: _take_floats(v, out) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_take_floats(v, out) for v in obj]
    return obj


def fingerprint(path):
    """-> (SHA-256 of the file, SHA-256 of everything but the floats,
    the weighted float sums, their scale)."""
    raw = open(path, "rb").read()
    glb = parse_glb(path)
    j = json.loads(json.dumps(glb.j))
    images = {im["bufferView"] for im in j.get("images", []) if "bufferView" in im}
    floats_bv = _float_views(j)
    h = hashlib.sha256()
    floats = []
    for k, bv in enumerate(j.get("bufferViews", [])):
        o, n = bv.pop("byteOffset", 0), bv["byteLength"]
        data = glb.bin_chunk[o : o + n]
        if k in images:
            # images as pixels: a writer that re-encodes with Pillow gets other
            # PNG bytes from another Pillow / zlib build
            del bv["byteLength"]
            im = Image.open(io.BytesIO(data))
            data = ("%s %dx%d " % (im.mode, *im.size)).encode() + im.tobytes()
        elif k in floats_bv and n % 4 == 0:
            floats.append(np.frombuffer(data, "<f4").astype(np.float64))
            data = b"float32 view"
        h.update(len(data).to_bytes(8, "little") + data)
    j.get("buffers", [{}])[0].pop("byteLength", None)
    json_floats = []
    h.update(json.dumps(_take_floats(j, json_floats), sort_keys=True).encode())
    v = np.concatenate(floats + [np.array(json_floats, np.float64)])
    i = np.arange(v.size, dtype=np.int64)
    w = np.stack([((i * (2 * s + 1) * 2654435761 + s) % 2001 - 1000) for s in range(SUMS)])
    w = w.astype(np.float64) / 1000.0
    sums = [float(x) for x in w @ v]
    scale = float(np.abs(w).max(axis=0) @ np.abs(v)) if v.size else 0.0
    return hashlib.sha256(raw).hexdigest(), h.hexdigest(), sums, scale


def _check(path, case):
    _sha, content, sums, scale = fingerprint(path)
    new = {"content": content, "sums": sums, "scale": scale}
    ref = GOLDEN.get(case)
    msg = "%s: GLB output changed; now %r" % (case, new)
    assert ref is not None, msg
    assert content == ref["content"], msg
    tol = TOLERANCE * max(ref["scale"], 1.0)
    assert all(abs(a - b) <= tol for a, b in zip(sums, ref["sums"])), msg


@pytest.fixture
def clean_env(monkeypatch):
    for k in [k for k in os.environ if k.startswith("WATCHMEN_")]:
        monkeypatch.delenv(k)
    return monkeypatch


# Fixed PNG bytes: the inputs must not depend on how the installed Pillow / zlib
# compress (two builds of the same Pillow version write different IDAT bytes).
#: 4x4 RGBA (200, 150, 100), alpha 255 but 0 at (0, 0)
DIFFUSE_RGBA = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000004000000040806000000a9f19e7e0000001b49444154"
    "78da633c312d85818181e13f031430217360020c780500e05103c8a869156d0000000049454e44ae426082"
)
#: 4x4 RGB (128, 128, 255)
NORMAL_RGB = bytes.fromhex(
    "89504e470d0a1a0a0000000d494844520000000400000004080200000026930929000000144944415478"
    "da636c68f8cf00034c0c480037070064530207281792e30000000049454e44ae426082"
)
#: 4x4 greyscale, 0 to 240 in steps of 16, row by row
SPECSIZE_L = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000040000000408000000008c9ac1a20000001c49444154"
    "789c636410101060741010106071101010603c202020000010440208649265e40000000049454e44ae426082"
)
#: 2x2 RGB (90, 90, 90) and (128, 128, 255): test_frame.tface_png's two images
TFACE_PNG = {
    (90, 90, 90): bytes.fromhex(
        "89504e470d0a1a0a0000000d4948445200000002000000020802000000fdd49a7300000016494441"
        "5478da638c8a8a6260606062606060606000000cd20112f8bddc500000000049454e44ae426082"
    ),
    (128, 128, 255): bytes.fromhex(
        "89504e470d0a1a0a0000000d4948445200000002000000020802000000fdd49a7300000016494441"
        "5478da636c68f8cfc0c0c0c4c0c0c0c0c00000179f0203547ecca40000000049454e44ae426082"
    ),
}


def test_the_fixed_pngs_hold_the_pixels_they_name():
    rgba = np.asarray(Image.open(io.BytesIO(DIFFUSE_RGBA)))
    assert rgba.shape == (4, 4, 4) and (rgba[..., :3] == (200, 150, 100)).all()
    assert rgba[0, 0, 3] == 0 and (rgba[..., 3] == 255).sum() == 15
    assert (np.asarray(Image.open(io.BytesIO(NORMAL_RGB))) == (128, 128, 255)).all()
    grey = Image.open(io.BytesIO(SPECSIZE_L))
    assert grey.mode == "L" and np.asarray(grey).ravel().tolist() == list(range(0, 256, 16))
    for rgb, data in TFACE_PNG.items():
        assert (np.asarray(Image.open(io.BytesIO(data))) == rgb).all()


def _full_character(tmp_path, rig, name, monkeypatch):
    monkeypatch.setattr(tfr, "tface_png", lambda rgb=(90, 90, 90): TFACE_PNG[tuple(rgb)])
    return tfr._full_character(tmp_path, rig, name)


# ------------------------------------------------------------ write_glb inputs
def _blink_face(tmp_path, rig):
    """The face rig of test_face_rule with an EyeLid bone, a neutral pose named
    as the legacy rule looks for it and an eyes-closed pose (the legacy rule then
    writes its synthetic blink keys), plus the Open / Closed / DamageL poses the
    face class of test_face_rule names (the engine rule's track and idle cycle)."""
    names = np.array(["Bip01", "Neck", "Head", "Jaw", "EyeLid"])
    par = np.array([-1, 0, 1, 2, 2])
    Rb = np.tile(np.eye(3), (5, 1, 1))
    tb = np.array([[0, 0, 0], [0, 0.1, 0], [0, 0.2, 0], [0, 0.2, 0.05], [0, 0.25, 0.04]], float)
    bind = tmp_path / "bind_blink_face.npz"
    np.savez(bind, Rb=Rb, tb=tb, names=names, par=par)

    def pal(jaw_drop=0.0, lid=0.0):
        p = np.tile(np.eye(4)[:3], (1, 5, 1, 1)).astype(np.float32)
        p[0, 3, 1, 3] = -jaw_drop
        c, s = np.cos(lid), np.sin(lid)
        p[0, 4, :3, :3] = [[1, 0, 0], [0, c, -s], [0, s, c]]
        return np.repeat(p, 2, axis=0)

    anims = [
        ("FACE EN1/MouthClosed_EyesOpen", pal(), 2.0),
        ("FACE EN1/Open", pal(0.01), 2.0),
        ("FACE EN1/Closed", pal(0.01, 0.6), 2.0),
        ("FACE EN1/DamageL", pal(0.03), 2.0),
    ]
    V = np.array([[0, 0.2, 0], [0.02, 0.2, 0.05], [-0.02, 0.25, 0.05]], np.float32)
    SI = np.array([[2, 0, 0, 0], [3, 0, 0, 0], [4, 0, 0, 0]], np.uint16)
    SW = np.array([[1, 0, 0, 0]] * 3, np.float32)
    part = (V, SI, SW, np.array([[0, 1, 2]], np.uint32), np.zeros((3, 2), np.float32), "head")
    return dict(
        bind=str(bind),
        parts=[part],
        anims=anims,
        attach_idx=rig.NB - 1,
        M=np.eye(3),
        t=np.zeros(3),
        proxy_slots=[],
        proxy_align=None,
        auto_poses={nm.split("/")[-1]: p[0] for nm, p, _f in anims},
        blink_closed=pal(lid=0.6)[0],
        family="EN1",
        head="Test_Head",
    )


def _long_manifest(rig):
    """The rig's clip at 0.4 frames per second: 7.5 s, long enough for blink keys
    and for the idle cycle to change pose."""
    return [("clip_long", rig.palette, 0.4)]


def _face_meta():
    """anim_meta.build's shape for `clip_long`: a hit face from 1 s to 2 s."""
    track = [
        tface.seg(0.0, 1.0, "IDLE"),
        tface.seg(1.0, 2.0, "HitLeft", ["DamageL"]),
        tface.seg(2.0, None, "IDLE"),
    ]
    st = tface.body_state("Hit", "clip_long", track, duration_s=7.5)
    clip = {"used_by": [tface.used("Hit")], "pairs": [], "duration_s": 7.5}
    return tface.meta_with([st], {"clip_long": clip})


# ------------------------------------------------------------- write_glb cases
def test_write_glb_default(tmp_path, rig, clean_env):
    out = tmp_path / "default.glb"
    vg.write_glb(rig.parts, rig.manifest, str(out), str(rig.bind_npz))
    _check(out, "write_glb_default")


def test_write_glb_flat_rig(tmp_path, rig, clean_env):
    out = tmp_path / "flat.glb"
    vg.write_glb(rig.parts, rig.manifest, str(out), str(rig.bind_npz), rig="flat")
    _check(out, "write_glb_flat")


def test_write_glb_flat_rig_from_the_environment(tmp_path, rig, clean_env):
    clean_env.setenv("WATCHMEN_RIG", "flat")
    out = tmp_path / "flat_env.glb"
    vg.write_glb(rig.parts, rig.manifest, str(out), str(rig.bind_npz))
    _check(out, "write_glb_flat")


def test_write_glb_mirrored_frame(tmp_path, rig, clean_env):
    clean_env.setenv("WATCHMEN_FRAME", "mirrored")
    out = tmp_path / "mirrored.glb"
    vg.write_glb(rig.parts, rig.manifest, str(out), str(rig.bind_npz))
    _check(out, "write_glb_mirrored")


@pytest.mark.parametrize("rig_mode", ["hierarchy", "flat"])
def test_write_glb_legacy_face_rule_with_blinks(tmp_path, rig, clean_env, rig_mode):
    out = tmp_path / "legacy.glb"
    vg.write_glb(
        rig.parts,
        _long_manifest(rig),
        str(out),
        str(rig.bind_npz),
        face=_blink_face(tmp_path, rig),
        face_rule="legacy",
        rig=rig_mode,
    )
    _check(out, "write_glb_legacy_face_" + rig_mode)


@pytest.mark.parametrize("idle", [None, False])
def test_write_glb_engine_face_rule(tmp_path, rig, clean_env, idle):
    out = tmp_path / "engine_face.glb"
    vg.write_glb(
        rig.parts,
        _long_manifest(rig),
        str(out),
        str(rig.bind_npz),
        face=_blink_face(tmp_path, rig),
        meta=_face_meta(),
        face_idle=idle,
    )
    _check(out, "write_glb_engine_face" + ("_no_idle" if idle is False else ""))


def test_write_glb_engine_face_rule_without_metadata(tmp_path, rig, clean_env):
    out = tmp_path / "engine_face_neutral.glb"
    vg.write_glb(
        rig.parts, _long_manifest(rig), str(out), str(rig.bind_npz), face=_blink_face(tmp_path, rig)
    )
    _check(out, "write_glb_engine_face_neutral")


@pytest.mark.parametrize("attrs", ["1", "0"])
def test_write_glb_vertex_attributes_switch(tmp_path, rig, clean_env, attrs):
    clean_env.setenv("WATCHMEN_VERTEX_ATTRS", attrs)
    out = tmp_path / ("attrs_%s.glb" % attrs)
    parts = [tfr._attr_part(rig, 0.0, "mat_body"), tfr._attr_part(rig, 0.5, "mat_alpha", True)]
    vg.write_glb(parts, rig.manifest, str(out), str(rig.bind_npz))
    _check(out, "write_glb_vertex_attrs_" + attrs)


@pytest.mark.parametrize("normal", [False, True])
def test_write_glb_textures(tmp_path, rig, clean_env, normal):
    tex = {"diffuse": DIFFUSE_RGBA}
    if normal:
        tex["normal"] = NORMAL_RGB
    out = tmp_path / ("tex_%s.glb" % normal)
    vg.write_glb(rig.parts, rig.manifest, str(out), str(rig.bind_npz), textures={"mat_body": tex})
    _check(out, "write_glb_textures_normal" if normal else "write_glb_textures_plain")


@pytest.mark.parametrize("frame", ["true", "mirrored"])
def test_write_glb_everything(tmp_path, rig, clean_env, frame):
    """Face, weapon, hidden alternative, two outfits, pair metadata, ragdoll helpers
    and a normal map in one file (test_frame._full_character)."""
    clean_env.setenv("WATCHMEN_FRAME", frame)
    _full_character(tmp_path, rig, "full.glb", clean_env)
    _check(tmp_path / "full.glb", "write_glb_everything_" + frame)


def test_write_glb_everything_flat(tmp_path, rig, clean_env):
    clean_env.setenv("WATCHMEN_RIG", "flat")
    _full_character(tmp_path, rig, "full_flat.glb", clean_env)
    _check(tmp_path / "full_flat.glb", "write_glb_everything_flat")


@pytest.mark.parametrize("rig_mode", ["hierarchy", "flat"])
def test_write_glb_everything_with_engine_materials(tmp_path, rig, clean_env, rig_mode):
    clean_env.setenv("WATCHMEN_MATERIALS", "engine")
    clean_env.setenv("WATCHMEN_RIG", rig_mode)
    _full_character(tmp_path, rig, "full_engine.glb", clean_env)
    _check(tmp_path / "full_engine.glb", "write_glb_everything_engine_" + rig_mode)


def _engine_layers(render_type, opacity, flag, mr=False, spec=True):
    """The layers and sheet of a texture written as an engine material."""
    lay = {
        "diffuse": DIFFUSE_RGBA,
        "normal": NORMAL_RGB,
        "materials": "engine",
        "texAlphaFlag": flag,
        "texAlpha": True,
        "sheet": {
            "renderType": render_type,
            "opacity": opacity,
            "twoSided": 0,
            "alphaThreshold": 128,
            "normalMapPower": 0.5,
            "specularPower": 20.0,
            "specularIntensity": 0.7,
        },
    }
    if spec:
        lay["spec"] = DIFFUSE_RGBA
    if mr:
        lay["mr"] = NORMAL_RGB
    return lay


@pytest.mark.parametrize("rig_mode", ["hierarchy", "flat"])
@pytest.mark.parametrize("mode", ["engine", "legacy"])
def test_write_glb_materials_first_used_by_an_attachment(tmp_path, rig, clean_env, rig_mode, mode):
    """Weapon, alternative and outfit parts with NORMAL whose textured materials are
    first made there: their images land after the part's attribute views, a body
    part's before them (`VariantGlb.primitive`, material_first)."""
    clean_env.setenv("WATCHMEN_MATERIALS", mode)
    tex = {
        "mat_body": {"diffuse": DIFFUSE_RGBA},
        "w_plain": {"diffuse": DIFFUSE_RGBA, "normal": NORMAL_RGB, "alphaMask": True},
        "w_engine": _engine_layers(1, 0.5, True, mr=True),
        "w_engine_op": _engine_layers(0, 1.0, False),
        "w_spec": {"diffuse": DIFFUSE_RGBA, "spec": NORMAL_RGB, "mr": NORMAL_RGB},
        "alt_mat": {"diffuse": DIFFUSE_RGBA, "normal": NORMAL_RGB, "sheet_name": "s2"},
    }
    out = tmp_path / "att.glb"
    vg.write_glb(
        [tfr._attr_part(rig, 0.0, "mat_body")],
        rig.manifest,
        str(out),
        str(rig.bind_npz),
        textures=tex,
        attachments=[
            ("WPN_A", [tfr._attr_part(rig, 1.0, "w_plain")]),
            ("WPN_B", [tfr._attr_part(rig, 2.0, "w_engine", True)]),
            ("WPN_C", [tfr._attr_part(rig, 2.5, "w_engine_op", True)]),
            ("WPN_D", [tfr._attr_part(rig, 3.0, "w_spec", True)]),
        ],
        alt_parts=[("ALT X", [tfr._attr_part(rig, 4.0, "alt_mat")])],
        outfit_parts=[("OUTFIT 1 X", [tfr._attr_part(rig, 5.0, "unknown_mat", True)], True)],
        parts_record={"mode": "game", "alternatives": [], "weapons": {"shown": ["WPN_A"]}},
        rig=rig_mode,
    )
    _check(out, "write_glb_attachment_materials_%s_%s" % (mode, rig_mode))


@pytest.mark.parametrize("rig_mode", ["hierarchy", "flat"])
def test_write_glb_engine_material_variety(tmp_path, rig, clean_env, rig_mode):
    """36 engine materials over render type, opacity, alpha flag and texture alpha, with
    glow, specular size, blend and mask layers mixed in; a third is first used by the
    body, the rest by attachments, and one of each is used twice."""
    variants = {}
    k = 0
    for rt in (0, 1, 7):
        for op in (1.0, 0.5):
            for flag in (True, False, None):
                for tex_a in (True, False):
                    lay = _engine_layers(rt, op, flag)
                    lay["texAlpha"] = tex_a
                    lay["specsize"] = SPECSIZE_L
                    lay["sheet"]["specularSize"] = 30
                    lay["sheet"]["blendType"] = k % 3
                    if k % 4 == 0:
                        lay["glow"] = DIFFUSE_RGBA
                    if k % 5 == 0:
                        info = texture_sheet.sheet_blend(dict(lay["sheet"], blendType=1 + k % 2))
                        if info:
                            lay["blend_info"] = info
                    if k % 3 == 0:
                        lay["alphaMask"] = True
                    variants["m%d" % k] = lay
                    k += 1
    names = sorted(variants)
    body = [tfr._attr_part(rig, 0.1 * i, nm, i % 2 == 0) for i, nm in enumerate(names[:12])]
    body.append(tfr._attr_part(rig, 9.0, names[0], False))
    att = [
        ("WPN_%d" % i, [tfr._attr_part(rig, 3.0 + i, nm, i % 2 == 1)])
        for i, nm in enumerate(names[12:])
    ]
    att.append(("WPN_reuse", [tfr._attr_part(rig, 7.0, names[1], True)]))
    out = tmp_path / "engine_var.glb"
    vg.write_glb(
        body,
        rig.manifest,
        str(out),
        str(rig.bind_npz),
        textures=variants,
        attachments=att,
        asset_extras={"reconstruction": {"x": 1}},
        rig=rig_mode,
    )
    _check(out, "write_glb_engine_variety_" + rig_mode)


def test_write_glb_attachments_without_a_parts_record(tmp_path, rig, clean_env):
    out = tmp_path / "attach.glb"
    wpn = [("WPN_Bat", [(rig.V + np.float32(3.0),) + rig.parts[0][1:5] + ("bat",)])]
    vg.write_glb(rig.parts, rig.manifest, str(out), str(rig.bind_npz), attachments=wpn)
    _check(out, "write_glb_attachments")


def test_write_glb_ragdoll_helpers_alone(tmp_path, rig, clean_env):
    model = rr.build(trag.build_model())
    names = list(trag.BIND_NAMES)
    np.savez(rig.bind_npz, Rb=rig.Rb, tb=rig.tb, names=np.array(names), par=rig.par)
    out = tmp_path / "ragdoll.glb"
    vg.write_glb(
        rig.parts,
        rig.manifest,
        str(out),
        str(rig.bind_npz),
        ragdoll=rr.glb_helpers(model, names, rig.Rb, rig.tb),
    )
    _check(out, "write_glb_ragdoll")


# ------------------------------------------------------- build_rigged_glb inputs
def _legacy_clips(rig):
    F = rig.F
    locT = np.zeros((F, rig.NB, 3), np.float32)
    locQ = np.zeros((F, rig.NB, 4), np.float32)
    for f in range(F):
        for k in range(rig.NB):
            locT[f, k] = rig.tb[k] + 0.01 * f
            q = np.array([0.1 * k, 0.2, 0.3 + 0.05 * f, 1.0])
            locQ[f, k] = q / np.linalg.norm(q)
    return [
        {
            "name": "clip_test",
            "times": (np.arange(F) / rig.fps).astype(np.float32),
            "locT": locT,
            "locQ": locQ,
            "locS": None,
        }
    ]


def _texture_index(tmp_path, asset):
    """A texture tree with one diffuse layer and its sheet, as `extract` writes it."""
    root = tmp_path / "textures"
    d = root / asset.strip("/")
    d.mkdir(parents=True)
    (d / "0_diffuse_4x4_DXT5.png").write_bytes(DIFFUSE_RGBA)
    (d / "1_normal_4x4_ATI2.png").write_bytes(NORMAL_RGB)
    sheet = {"renderType": 0, "blendType": 0, "opacity": 1.0, "specularPower": 20.0}
    (d / "sheet.json").write_text(json.dumps(dict(sheet, sheets=[dict(sheet, name="default")])))
    return obj_mtl.TextureIndex(root)


def _rigged(path, rig, clips=None, **kw):
    rig_glb.build_rigged_glb(
        path,
        rig.V,
        None,
        rig.UV,
        rig.SI.astype(np.uint8),
        rig.SW,
        rig.T,
        [(0, rig.NV, 0, len(rig.T), 56)],
        kw.pop("materials", ["mat_body"]),
        kw.pop("tex_index", {}),
        rig.tpl(),
        clips,
        None,
        **kw,
    )


# ------------------------------------------------------- build_rigged_glb cases
@pytest.mark.parametrize("clips", [False, True])
def test_rigged_skinned_without_a_node_table(tmp_path, rig, clean_env, clips):
    out = tmp_path / "rigged.glb"
    _rigged(out, rig, _legacy_clips(rig) if clips else None)
    _check(out, "rigged_skinned_clips" if clips else "rigged_skinned")


@pytest.mark.parametrize("rig_mode", ["hierarchy", "flat"])
def test_rigged_skinned_with_the_header_node_table(tmp_path, clean_env, rig_mode):
    nodes, _hdr = trh._nodes()
    out = tmp_path / ("nodes_%s.glb" % rig_mode)
    trh._skinned_glb(out, nodes, rig=rig_mode)
    _check(out, "rigged_nodes_" + rig_mode)


def test_rigged_skinned_with_the_header_node_table_mirrored(tmp_path, clean_env):
    clean_env.setenv("WATCHMEN_FRAME", "mirrored")
    nodes, _hdr = trh._nodes()
    out = tmp_path / "nodes_mirrored.glb"
    trh._skinned_glb(out, nodes)
    _check(out, "rigged_nodes_mirrored")


@pytest.mark.parametrize("engine", [False, True])
def test_rigged_static_materials(tmp_path, rig, clean_env, engine):
    asset = "/art/props/Crate_01.bmp"
    idx = _texture_index(tmp_path, asset)
    out = tmp_path / ("static_%s.glb" % engine)
    _rigged(
        out,
        rig,
        static=True,
        materials=[material_refs.texture_ref(asset)],
        tex_index=idx,
        normals=np.tile(np.array([[0.0, 0.0, 1.0]], np.float32), (rig.NV, 1)),
        has_color=[False],
        has_alpha=[False],
        engine_materials=engine,
    )
    _check(out, "rigged_static_engine" if engine else "rigged_static_plain")


@pytest.mark.parametrize("engine", [False, True])
def test_rigged_skinned_materials(tmp_path, rig, clean_env, engine):
    asset = "/art/characters/c/Body_01.bmp"
    idx = _texture_index(tmp_path, asset)
    out = tmp_path / ("skinned_%s.glb" % engine)
    _rigged(
        out,
        rig,
        materials=[material_refs.texture_ref(asset)],
        tex_index=idx,
        has_color=[False],
        has_alpha=[False],
        engine_materials=engine,
    )
    _check(out, "rigged_skinned_engine" if engine else "rigged_skinned_plain")


GOLDEN = {
    "rigged_nodes_flat": {
        "content": "23c5135faa839cf054a65b04279164a0d01f43fd86fe5495fd8eb753157b402d",
        "sums": [-3.467629666211587, -7.3350981482530395, 3.068107273410224, -3.5146233345717555],
        "scale": 70.36329295055207,
    },
    "rigged_nodes_hierarchy": {
        "content": "ffe74feaf7dbfb2eba4d487f4c525ec7abc747ce4796b05bc38102b3d8928bff",
        "sums": [2.018109359443132, 1.190354400379727, 0.5297329212265331, 0.03844294109634161],
        "scale": 160.04818648116006,
    },
    "rigged_nodes_mirrored": {
        "content": "ae659c4de8b48b25b4c018fef9d626a89562b814891ff84e13cb4d64a6bfc019",
        "sums": [-6.430940036698621, -6.158840526936616, 4.976863569388249, 5.8409758092859345],
        "scale": 160.07687301970734,
    },
    "rigged_skinned": {
        "content": "fa71fc9a705296711041131445b8660b7a7d411c6c90ca90348975917adf3001",
        "sums": [-6.389887933440357, -10.875962694695144, 0.707118923959434, -4.265435023339689],
        "scale": 39.54755830564111,
    },
    "rigged_skinned_clips": {
        "content": "a06de12d67c987f077476514ada813854d4ee00f7b280ad879fb47b5b6cf2b27",
        "sums": [-9.624698146281167, -15.85353626810476, 0.1915793060615647, -3.30850385151677],
        "scale": 92.27008153631775,
    },
    "rigged_skinned_engine": {
        "content": "3485796fa25eba2ba3e32f7ef2a1f1a060fe796e6af2b9526605a7bcdff22ac6",
        "sums": [-0.5129034334403575, -24.255506694695146, 4.850426923959434, -20.918425023339687],
        "scale": 60.258001305641116,
    },
    "rigged_skinned_plain": {
        "content": "20abd72c0569c1fd9cfa0d833058e679d27ab396bb183ee8332077de44344ac5",
        "sums": [-6.392677933440357, -10.884332694695146, 0.4330389239594339, -3.104375023339689],
        "scale": 38.12754830564111,
    },
    "rigged_static_engine": {
        "content": "755d685333e4307cf3b6dd9af6e7fa3f52f0d9ca285127d75f4423e11bced1da",
        "sums": [2.6989578692203473, 11.779100903577714, -8.421646571538867, -3.51544088925767],
        "scale": 42.64775844361793,
    },
    "rigged_static_plain": {
        "content": "b757cdf605ccd858c980792d43382f34cb101ff38a9d0c2ea664e0dc8db249e5",
        "sums": [0.8619908692203468, -2.7413025964222846, 7.375002928461133, 0.2981221107423304],
        "scale": 22.03409894361794,
    },
    "write_glb_attachment_materials_engine_flat": {
        "content": "9f315d3e33fea1138980002ba390ffdcd4bccb7b0c2da87a47101ceaa448dcd1",
        "sums": [-14.187869542439405, 22.490938341427345, -10.612314338581013, -0.9622211843440351],
        "scale": 899.7081703982483,
    },
    "write_glb_attachment_materials_engine_hierarchy": {
        "content": "5e552e13a0be27db29cfd3a353da2a4775970dea9a36d1e5b4693b4af9ac3247",
        "sums": [-15.249305897383536, 22.51005435886056, -12.33342695304142, -1.0154814593390076],
        "scale": 888.8278326175364,
    },
    "write_glb_attachment_materials_legacy_flat": {
        "content": "9f315d3e33fea1138980002ba390ffdcd4bccb7b0c2da87a47101ceaa448dcd1",
        "sums": [-14.187869542439405, 22.490938341427345, -10.612314338581013, -0.9622211843440351],
        "scale": 899.7081703982483,
    },
    "write_glb_attachment_materials_legacy_hierarchy": {
        "content": "5e552e13a0be27db29cfd3a353da2a4775970dea9a36d1e5b4693b4af9ac3247",
        "sums": [-15.249305897383536, 22.51005435886056, -12.33342695304142, -1.0154814593390076],
        "scale": 888.8278326175364,
    },
    "write_glb_attachments": {
        "content": "4f6660e239668447348afa56e65f09fb78718d6961abab02d8e667e01d0cd489",
        "sums": [-2.3474017603311044, 4.368203459906017, 5.545646673367137, -13.533553633171985],
        "scale": 174.91041271770848,
    },
    "write_glb_default": {
        "content": "fe7524f6e3becf5951efd6a78fefdc877f172e60b476a334226ddf1281f4ef13",
        "sums": [0.9743112418322676, -2.226383802676568, -8.127387607311732, -5.257583055503086],
        "scale": 90.63025601252009,
    },
    "write_glb_engine_face": {
        "content": "01b2e90e8fdbc9873219da1ca0cb23009c8e00775f49cebd76fb8f6bf66ad645",
        "sums": [4.831777129233279, -10.88258840587249, 15.00712375590815, 9.781776398304252],
        "scale": 249.57033059009473,
    },
    "write_glb_engine_face_neutral": {
        "content": "a708cbac388b05795a3fb593902e77c4e46ddedf6ff48966289895b9518183c0",
        "sums": [-0.5104112338690242, -28.31709202851956, -2.801216894969954, -5.013680687736366],
        "scale": 176.18261750909994,
    },
    "write_glb_engine_face_no_idle": {
        "content": "ba1dff83ac3eee343a591fe867bb944c3fd29addc87e742762f4ff8607c0f0a4",
        "sums": [8.885582573559212, -22.547339671456335, 15.436011721250603, -5.787718289496505],
        "scale": 211.48029564247207,
    },
    "write_glb_engine_variety_flat": {
        "content": "3ca6f337f424af62b372ec87d14da30fdd7376dca9b8c91d4e58aed78c7f9d19",
        "sums": [201.8096871991603, 204.6948338740467, 136.00478958625447, 774.9890816022211],
        "scale": 11999.555685368054,
    },
    "write_glb_engine_variety_hierarchy": {
        "content": "a8c265040c124dfaa7828db37849af42fccb16364a61ac524d8144712b713a02",
        "sums": [201.27063630657753, 205.49461731983106, 135.6979010756052, 775.0118360169378],
        "scale": 11989.806479303985,
    },
    "write_glb_everything_engine_flat": {
        "content": "5004d835082e3510f1334afd9a071a853b73d8e021a601017290ef9108c10e78",
        "sums": [1059.456577455916, 264.463410996647, 156.78129889857684, -754.459443147332],
        "scale": 3272.410758216925,
    },
    "write_glb_everything_engine_hierarchy": {
        "content": "e124bb37e947c11af9d627116764b6caa161e8fabcd8b01140fb43cfd9fa2583",
        "sums": [61.16907948736021, 73.62694636923155, -235.274877409938, -307.5393491690705],
        "scale": 3790.392784101768,
    },
    "write_glb_everything_flat": {
        "content": "5004d835082e3510f1334afd9a071a853b73d8e021a601017290ef9108c10e78",
        "sums": [1059.456577455916, 264.463410996647, 156.78129889857684, -754.459443147332],
        "scale": 3272.410758216925,
    },
    "write_glb_everything_mirrored": {
        "content": "73248ac27b6781e081b25dd4d6cfdb068b98453d44109567366605b78ba1df91",
        "sums": [135.2280940847665, -155.55467158852957, -300.2093996646346, -71.0164155722572],
        "scale": 3789.9813534581763,
    },
    "write_glb_everything_true": {
        "content": "e124bb37e947c11af9d627116764b6caa161e8fabcd8b01140fb43cfd9fa2583",
        "sums": [61.16907948736021, 73.62694636923155, -235.274877409938, -307.5393491690705],
        "scale": 3790.392784101768,
    },
    "write_glb_flat": {
        "content": "1cb2a593ec3c076e38aaca1501d532540b5f6cfef4865032264475a90f4490e9",
        "sums": [1.1244016118121496, -4.73578010679396, -9.098163232940854, -7.556055842410385],
        "scale": 100.90966916885893,
    },
    "write_glb_legacy_face_flat": {
        "content": "54eccdc94b67d183f633d97ac3221f7e459c5c7e98dd2d696f27078dea605fa0",
        "sums": [-5.807558656017723, -8.454431517696074, -31.613055692811393, 19.25867635574887],
        "scale": 235.92535342030237,
    },
    "write_glb_legacy_face_hierarchy": {
        "content": "02135669d03b5bc7e3bc745dc203d63fda2c4f3c0747c88a1e5ac4179cdffc72",
        "sums": [
            -2.6036014650472343,
            -13.328758669011002,
            -22.822448619318752,
            -2.0542568464873376,
        ],
        "scale": 226.2984945855902,
    },
    "write_glb_mirrored": {
        "content": "2eec4e38a2ab3ae3b5db9afc2a13a5c22ac758b9a649ad0876187a926af902d1",
        "sums": [2.916663461828508, -1.1901925491301737, -9.27998404298126, -4.65195308239612],
        "scale": 90.68894234075238,
    },
    "write_glb_ragdoll": {
        "content": "8fdafdbf2e5dafeaf54173ae603b62a23d8ad9030e3a9efdf5cee9233388b38a",
        "sums": [-64.6909725109081, 424.0617293581257, -1267.451860866182, 19.668198892311466],
        "scale": 2773.501193713213,
    },
    "write_glb_textures_normal": {
        "content": "426bde0b8322242ec5634e0ce7eaf303133950fbb29b77a573f3c32bd21247a7",
        "sums": [1.6491212418322676, -1.7627338026765682, -7.914917607311732, -5.296293055503085],
        "scale": 88.5736060125201,
    },
    "write_glb_textures_plain": {
        "content": "8a3d8be093750c71e9d83cd689ef1e004a28923336ae431b37bc366a50799bce",
        "sums": [1.6491212418322676, -1.7627338026765682, -7.914917607311732, -5.296293055503085],
        "scale": 88.5736060125201,
    },
    "write_glb_vertex_attrs_0": {
        "content": "9ec44f8c8c0a9f1bddf1a4f5ffadb259920586673ef37efc871a2f8a5dac755f",
        "sums": [-4.759902077815236, -2.8692965383952505, -1.5143534231923867, -5.40855382798977],
        "scale": 118.63005625141514,
    },
    "write_glb_vertex_attrs_1": {
        "content": "470c0d47d4a96b42fcdcb2e1a61c3b97ce5dfc3af6d406d6d8c0c8e2da9a30b8",
        "sums": [4.939648325553859, -6.297665747232289, -12.370444041157526, -8.602257192500682],
        "scale": 169.94366564507345,
    },
}
