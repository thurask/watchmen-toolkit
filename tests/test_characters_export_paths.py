"""`characters_export.export` (its body `_export_run`) pinned to what it hands
its collaborators, in order, and what it prints
(`tests/data/characters_export_paths.json`, see `pin_golden`), over the paths a
six-set export does not take: `only`, a skeleton whose bakes are pending, a GLB
kept as current, the jiggle memo read back, a clip whose jiggle fails and a
skeleton whose first one does, a head swap, an extra head, the NiteOwl cowl, the
game's own head with the body's eye model dropped, outfits, alternatives,
the synthetic hair, a texture override, attachments, and the switches
(`face_rule`, `parts`, `ragdoll`, `WATCHMEN_NO_SYNTH`, `WATCHMEN_NO_RESTORE`,
the jiggle model).

The archive-reading collaborators are replaced by recorders that return fixed
values; the recorded trace is every call they receive with its arguments
(arrays as shape, dtype and hash), so a change in what `_export_run` passes on,
or in which order, shows here.
"""

import hashlib
import os

import numpy as np
import pytest

from wlib import char_lib
from wlib import characters_export as ce
from wlib import face_rule
from wlib import fx_meta
from wlib import jiggle_d6
from wlib import parts_rule
from wlib import variant_glb as vg
import pin_golden

TABLE = pin_golden.Table("characters_export_paths")

MODELS = [
    "Dom2_Body",
    "Dom2_Hair",
    "Dom2_Mask",
    "BS2_WithoutWeapon",
    "Girl_Head_White",
    "Girl_Body",
    "FemaleHead_White1",
    "TwilightLady_Body",
    "TwilightLady_Head",
    "NiteOwl_Body",
    "NiteOwl_Mask2",
    "NiteOwl_MaskDry2",
    "Thug_Body",
    "Thug_Head_Static",
    "Thug_Eyes",
    "Thug_Head_Rigged",
    "Kept_Body",
    "Stiff_Body",
    "Pend_Body",
]

CAST = {
    "Dominatrices": {
        "Dominatrix_3": ("large", ["/m/Dom2_Body", "/m/Dom2_Hair", "/m/Dom2_Mask"]),
    },
    "Girls": {"Girl_A": ("large", ["/m/Girl_Body", "/m/Girl_Head_White"])},
    "TwilightLady": {"TwilightLady": ("large", ["/m/TwilightLady_Body"])},
    "NiteOwl": {
        "NiteOwl_A": ("large", ["/m/NiteOwl_Body"]),
        "NiteOwl_Dry": ("large", ["/m/NiteOwl_Body"]),
    },
    "Thug": {
        "Thug_A": ("large", ["/m/Thug_Body", "/m/Thug_Head_Static", "/m/Thug_Eyes"]),
    },
    "Kept": {"Kept_A": ("large", ["/m/Kept_Body"])},
    "Stiff": {"Stiff_A": ("nojig", ["/m/Stiff_Body"])},
    "Pending": {"Pending_A": ("pending", ["/m/Pend_Body"])},
}


def _s(x):
    """A JSON-safe summary of an argument; a float array is hashed at 6 decimals,
    since the rig fixture's float math can end in other last bits elsewhere."""
    if isinstance(x, np.ndarray):
        v = np.round(x.astype(np.float64), 6) + 0.0 if x.dtype.kind == "f" else x
        h = hashlib.sha256(np.ascontiguousarray(v).tobytes()).hexdigest()[:16]
        return "array %s %s %s" % (list(x.shape), x.dtype, h)
    if isinstance(x, (np.integer, np.floating, np.bool_)):
        return x.item()
    if x is None or isinstance(x, (str, int, float, bool)):
        return x
    if isinstance(x, os.PathLike):
        return os.fspath(x)
    if isinstance(x, dict):
        return {str(k): _s(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, set, frozenset)):
        items = sorted(x, key=repr) if isinstance(x, (set, frozenset)) else x
        return [_s(v) for v in items]
    return type(x).__name__


@pytest.fixture
def harness(tmp_path, monkeypatch, rig):
    for k in [k for k in os.environ if k.startswith("WATCHMEN_")]:
        monkeypatch.delenv(k)
    ex = tmp_path / "ex"
    (ex / "extracted").mkdir(parents=True)
    trace = []

    def rec(name, value=None, fn=None):
        def f(*a, **k):
            trace.append([name, _s(list(a)), _s(k)])
            return fn(*a, **k) if fn else value

        return f

    # a skeleton without jiggle bones: the rig's bind under other bone names
    stiff = tmp_path / "stiff.npz"
    with np.load(rig.bind_npz) as z:
        np.savez(
            stiff,
            **{k: z[k] for k in z.files if k != "names"},
            names=np.array(["stiff%d" % i for i in range(len(z["names"]))]),
        )
    binds = {"large": str(rig.bind_npz), "nojig": str(stiff), "pending": str(rig.bind_npz)}

    def bake_cache(key, bind, e, o, budget=None):
        if key == "pending":
            return 0, 3
        cdir = os.path.join(o, "_bake", key)
        os.makedirs(cdir, exist_ok=True)
        for clip, k in (("clip_a", 1.0), ("clip_bad", 2.0), ("clip_c", 3.0)):
            f = os.path.join(cdir, clip + ".npz")
            if not os.path.exists(f):
                np.savez(f, pal=rig.palette * np.float32(k), fps=np.float32(rig.fps))
        open(os.path.join(cdir, "torn.tmp.npz"), "wb").close()
        return 3, 0

    def apply_jiggle(pal, fps, bind, model=None, loop=False, props=None):
        bad = pal.shape == rig.palette.shape and np.allclose(pal, rig.palette * np.float32(2.0))
        if bad or bind == binds["nojig"]:
            raise ValueError("no jiggle here")
        return np.asarray(pal, np.float32) * np.float32(0.5)

    def load_parts(models, bn, sheets=None):
        out = []
        for i, m in enumerate(models):
            b = os.path.basename(m)
            mats = {
                "BS2_WithoutWeapon": ["TwilightLadyHair", "BS2_Coat"],
                "Thug_Eyes": ["EnemyEye"],
            }.get(b, ["mat_" + b])
            for j, mat in enumerate(mats):
                out.append((rig.V + np.float32(i + j), rig.SI, rig.SW, rig.T, rig.UV, mat))
        return out

    def face_attach(model_base, bone, bind, bn, cname, e, o, align_ref=None):
        return {
            "head": os.path.basename(model_base),
            "bone": bone,
            "parts": [
                (rig.V, rig.SI, rig.SW, rig.T, rig.UV, "EnemyEye"),
                (rig.V, rig.SI, rig.SW, rig.T, rig.UV, "face_" + os.path.basename(model_base)),
            ],
        }

    def members(e, variant):
        if variant == "Dominatrix_3":
            return [{"index": 1, "name": "Dom_1"}, {"index": 2, "name": "Dom_2"}]
        if variant == "Thug_A":
            return [{"index": 1, "name": "Thug_1"}]
        return []

    def split(names, member_list):
        keep = [n for n in names if not n.endswith("_Mask")]
        return keep, [n for n in names if n not in keep]

    def outfits(names, member_list, sheets, skip=()):
        return [n for n in names if n != "Dom2_Hair"], [("Outfit_2", 2, "Dom2_Hair", {"s": 2})]

    def game_head(e, variant, models):
        if variant == "Thug_A":
            return {"head": "Thug_Head_Rigged", "static": "Thug_Head_Static"}
        return None

    def ragdoll(e, key, models, bind, out, rag, why=None, joint_names=None, world=None):
        if rag is False:
            why.append("ragdoll switched off")
            return None
        return {"ragdoll": key}

    def write_glb(parts, anims, out, bind, **kw):
        trace.append(["write_glb", _s([parts, anims, out, bind]), _s(kw)])

    p = monkeypatch.setattr
    p(ce, "discover", rec("discover", CAST))
    p(ce, "bind_mismatches", rec("bind_mismatches", {"large": "other bone list than X.model"}))
    p(ce, "ensure_all_binds", rec("ensure_all_binds", {"pending": "no skeleton"}))
    p(ce, "ensure_bind", rec("ensure_bind", fn=lambda key, e, naz: binds[key]))
    p(ce, "animation_meta", rec("animation_meta", None))
    p(ce, "characters_options", rec("characters_options", fn=lambda *a: {"n": len(a)}))
    p(ce, "bake_cache", rec("bake_cache", fn=bake_cache))
    p(ce, "clip_files", lambda key, e: dict.fromkeys(("clip_a", "clip_bad", "clip_c")))
    p(ce, "duplicate_clips", lambda keys, e: {})
    p(ce, "newest_bake_time", rec("newest_bake_time", 0.0))
    p(ce, "glb_is_current", rec("glb_is_current", fn=lambda out, *a: "Kept_A" in out))
    p(ce, "jiggle_memo_is_current", lambda memo, bake, clip, fps: os.path.exists(memo))
    p(ce, "_model_index", lambda e: {m: "/m/" + m for m in MODELS})
    p(ce, "face_attach", rec("face_attach", fn=face_attach))
    p(
        ce,
        "variant_sheets",
        rec("variant_sheets", fn=lambda e, c, v, node=None: {"v": v, "n": node}),
    )
    p(ce, "_brown_hair_layers", rec("_brown_hair_layers", {"diffuse": "brown"}))
    p(ce, "TEX_OVERRIDES", {("Girls", "Girl_A"): {"mat_Girl_Body": "Girl_Body_Restored"}})
    p(ce, "_face_textures", rec("_face_textures", fn=lambda f, t, e: {"face_" + f["head"]: {}}))
    p(
        ce,
        "char_attachments",
        rec(
            "char_attachments",
            fn=lambda c, b, bn, e: (
                [("Weapon_Whip", [(rig.V, rig.SI, rig.SW, rig.T, rig.UV, "whip")])]
                if c == "TwilightLady"
                else []
            ),
        ),
    )
    p(ce, "weapon_sets", rec("weapon_sets", {"set": ["Weapon_Whip"]}))
    p(ce, "char_weapon_colls", rec("char_weapon_colls", ["coll"]))
    p(ce, "grip_anims", rec("grip_anims", []))
    p(ce, "ragdoll_helpers", rec("ragdoll_helpers", fn=ragdoll))
    p(ce, "drop_glb_options", rec("drop_glb_options"))
    p(ce, "record_glb_options", rec("record_glb_options"))
    p(jiggle_d6, "apply_jiggle", rec("apply_jiggle", fn=apply_jiggle))
    p(jiggle_d6, "jiggle_bones", lambda names: [n for n in names if not str(n).startswith("stiff")])
    p(char_lib, "load_parts", rec("load_parts", fn=load_parts))
    p(
        char_lib,
        "find_textures",
        rec(
            "find_textures",
            fn=lambda parts, roots: {str(pt[5]): {"diffuse": "tex_" + str(pt[5])} for pt in parts},
        ),
    )
    p(char_lib, "find_layers", rec("find_layers", fn=lambda m, roots: {"diffuse": m}))
    p(parts_rule, "members", rec("members", fn=members))
    p(parts_rule, "split", rec("split", fn=split))
    p(parts_rule, "outfits", rec("outfits", fn=outfits))
    p(parts_rule, "record", rec("record", fn=lambda *a, **k: {"record": len(a)}))
    p(parts_rule, "outfit_record", rec("outfit_record", fn=lambda rec_, *a: dict(rec_, outfit=1)))
    p(parts_rule, "weapon_record", rec("weapon_record", ["weapon"]))
    p(face_rule, "game_head", rec("game_head", fn=game_head))
    p(fx_meta, "with_attachments", rec("with_attachments", fn=lambda x, *a, **k: x))
    p(vg, "write_glb", write_glb)
    p(vg, "glb_joint_names", rec("glb_joint_names", fn=lambda bn, par, reserved=(): list(bn)))

    # one clip's jiggle memo is already on disk (the solver memo of "large")
    cdir = os.path.join(tmp_path / "chars", "_bake", "large")
    jdir = ce.jiggle_cache_dir(cdir, None, jiggle_d6.load_world_props(str(ex)))
    os.makedirs(jdir, exist_ok=True)
    np.savez(
        os.path.join(jdir, jiggle_d6.cache_file("clip_c", None, False)),
        pal=rig.palette * np.float32(7.0),
        fps=np.float32(rig.fps),
    )
    return ex, tmp_path / "chars", trace, monkeypatch


#: case -> export keywords, environment
CASES = {
    "default": ({}, {}),
    "only_thug": ({"only": "Thug"}, {}),
    "face_rule_legacy": ({"face_rule": "legacy"}, {}),
    "parts_all": ({"parts": "all"}, {}),
    "ragdoll_off": ({"ragdoll": False}, {}),
    "no_synth_no_restore": ({}, {"WATCHMEN_NO_SYNTH": "1", "WATCHMEN_NO_RESTORE": "1"}),
    "jiggle_pinned": ({"jiggle_model": "pinned"}, {}),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_export_run_is_pinned(case, harness, tmp_path, capsys):
    ex, out, trace, mp = harness
    kw, env = CASES[case]
    for k, v in env.items():
        mp.setenv(k, v)
    pending = ce.export(str(ex), str(out), naz="none.naz", **kw)
    snap = {"return": pending, "stdout": capsys.readouterr().out.splitlines(), "trace": trace}
    snap = pin_golden.scrub(snap, tmp_path)
    # paths: one separator on every platform
    snap = pin_golden.scrub(snap, tmp_path.as_posix())
    snap["stdout"] = [x.replace("\\", "/") for x in snap["stdout"]]
    snap["trace"] = _slashes(snap["trace"])
    # the bake caches and jiggle memos are npz files (zip entries carry the time
    # they were written): their names only
    snap["files"] = pin_golden.files(out, names_only=("_bake",))
    TABLE.check(case, snap)


def _slashes(x):
    if isinstance(x, str):
        return x.replace("\\", "/")
    if isinstance(x, list):
        return [_slashes(v) for v in x]
    if isinstance(x, dict):
        return {k: _slashes(v) for k, v in x.items()}
    return x
