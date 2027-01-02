"""characters_export.export: the model index is walked once per run, and a skeleton
without jiggle bones gets no jiggle memo (its palettes equal the raw bakes).  The
weapon lookups read that index too, and a clip is hashed once per run."""

import glob
import os

from wlib import characters_export as ce
from wlib import jiggle_d6
import numpy as np
import test_clip_rate_and_exit_codes as tcr


def test_model_index_is_walked_once_per_export(export_env, monkeypatch, tmp_path):
    ex, out, _calls = export_env
    walks = []
    scan = ce._scan_model_index

    def counted(e):
        walks.append(e)
        return scan(e)

    monkeypatch.setattr(ce, "_scan_model_index", counted)
    real_discover = ce.discover
    seen = []

    def discover(e):
        seen.append(ce._model_index(e) is ce._model_index(e))  # one shared index
        return real_discover(e)

    monkeypatch.setattr(ce, "discover", discover)
    ce.export(str(ex), str(out), naz="none.naz", only="Heavy")
    assert seen == [True] and len(walks) == 1
    assert ce._MODEL_INDEX_RUN is None  # released after the run
    # outside a run every call walks the tree (nothing stale is served)
    ce._model_index(str(ex))
    ce._model_index(str(ex))
    assert len(walks) == 3


def test_model_index_cache_is_released_when_the_export_fails(export_env, monkeypatch):
    ex, out, _calls = export_env

    def boom(e, o):
        raise RuntimeError("stop")

    monkeypatch.setattr(ce, "animation_meta", boom)
    try:
        ce.export(str(ex), str(out), naz="none.naz", only="Heavy")
    except RuntimeError:
        pass
    assert ce._MODEL_INDEX_RUN is None


def test_jiggle_bones_lists_the_bones_a_model_moves():
    names = np.array(["Bip01", "BreastL", "BreastR", "JiggleBelly", "Hair_01", "Head"])
    assert jiggle_d6.jiggle_bones(names) == ["BreastL", "BreastR", "JiggleBelly", "Hair_01"]
    assert jiggle_d6.jiggle_bones(np.array(["Bip01", "Spine", "Head"])) == []


def test_no_memo_for_a_skeleton_without_jiggle_bones(export_env, monkeypatch, capsys):
    """The palettes are still passed through apply_jiggle (the GLB gets exactly what it
    got with a memo), but no `<key>_j_*` folder is written and nothing is logged."""
    ex, out, calls = export_env
    monkeypatch.setattr(jiggle_d6, "jiggle_bones", lambda names: [])
    glb = out / "Heavy" / "Heavy.glb"
    ce.export(str(ex), str(out), naz="none.naz", only="Heavy", jiggle_model="solver")
    assert glb.exists()
    assert not [p for p in (out / "_bake").iterdir() if "_j_" in p.name]
    assert len(calls["jiggle_kw"]) == 1
    assert "jiggle_d6:" not in capsys.readouterr().out
    first = glb.read_bytes()
    glb.unlink()
    ce.export(str(ex), str(out), naz="none.naz", only="Heavy", jiggle_model="solver")
    assert len(calls["jiggle_kw"]) == 2  # no memo to read back: solved again
    assert glb.read_bytes() == first
    assert not [p for p in (out / "_bake").iterdir() if "_j_" in p.name]


# ------------------------------------------------------- weapon models by file name
def _models(ex, *rels):
    for rel in rels:
        p = ex / "extracted" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"")


def test_a_model_named_twice_is_the_one_a_recursive_glob_sorts_first(tmp_path):
    """The weapon lookups take the path that sorts first by its characters; the model
    index sorts without regard to letter case and takes another one here."""
    _models(tmp_path, "a/Gun.model", "B/Gun.model", "c/deep/Gun.model", "c/Other.model")
    found = glob.glob(os.path.join(str(tmp_path), "extracted", "**", "Gun.model"), recursive=True)
    base = ce._model_named(str(tmp_path), "Gun.model")
    assert base == min(found)[:-6] == os.path.join(str(tmp_path), "extracted", "B", "Gun")
    assert ce._model_index(str(tmp_path))["Gun"] == os.path.join(
        str(tmp_path), "extracted", "a", "Gun"
    )
    assert ce._model_named(str(tmp_path), "Absent.model") is None


def test_a_model_named_in_other_letter_case_follows_the_file_system(tmp_path):
    _models(tmp_path, "props/WPN_Bat.model")
    asked = os.path.join(str(tmp_path), "extracted", "props", "wpn_bat")
    ignores_case = os.path.exists(asked + ".model")
    # the name as it was asked for, where the file system takes it at all
    assert ce._model_named(str(tmp_path), "wpn_bat.model") == (asked if ignores_case else None)


def test_weapon_lookups_share_the_walk_of_the_run(export_env, monkeypatch):
    ex, out, _calls = export_env
    _models(ex, "props/WPN_Bat.model", "props/TW_weapon.model", "props/GrappringGun.model")
    nodes = [
        {"id": 1, "props": [("name", "string", "HandWeapons")]},
        {
            "id": 2,
            "props": [
                ("logicalParent", "ref", {"ref": 1}),
                ("modelNames", "strings", ["/elsewhere/WPN_Bat.model"]),
            ],
        },
        {"id": 3, "props": [("modelNames", "strings", ["/elsewhere/TW_weapon.model"])]},
    ]
    monkeypatch.setattr(ce, "_find_fragment", lambda root, stem: stem)
    monkeypatch.setattr(ce, "_load_fragment", lambda path: {"nodes_full": nodes})
    monkeypatch.setattr(ce, "char_weapon_colls", lambda e, c: "*")
    monkeypatch.setattr(ce, "_weapon_attach_parts", lambda base, *a, **k: [base])
    walks, got = [], []
    scan = ce._scan_model_index
    monkeypatch.setattr(ce, "_scan_model_index", lambda e: walks.append(e) or scan(e))

    def variant(run, *a):
        for who in ("NiteOwl", "TwilightLady"):
            for name, (base,) in ce.char_attachments(who, None, ["Attach RHand"], run.extract_out):
                got.append((who, name, os.path.relpath(base, str(ex)).replace(os.sep, "/")))

    monkeypatch.setattr(ce, "_export_variant", variant)
    monkeypatch.setattr(ce, "record_glb_options", lambda *a: None)
    ce.export(str(ex), str(out), naz="none.naz", only="Heavy")
    assert got == [
        ("NiteOwl", "WPN_WPN_Bat", "extracted/props/WPN_Bat"),
        ("NiteOwl", "WPN_GrappringGun", "extracted/props/GrappringGun"),
        ("TwilightLady", "WPN_TW_weapon", "extracted/props/TW_weapon"),
    ]
    assert len(walks) == 1


# -------------------------------------------------------------------- cached bakes
def test_a_shared_clip_is_hashed_once_per_run_and_again_in_the_next(tmp_path, monkeypatch):
    """Two characters on one skeleton: a run hashes each clip and tests its bake once, and
    a clip changed before the next run is baked again."""
    ex, out = tmp_path / "ex", tmp_path / "out"
    folder = ex / "extracted" / "Animation" / "T"
    folder.mkdir(parents=True)
    for nm, y in (("T_a", 0.5), ("T_b", 0.6)):
        (folder / (nm + ".animation")).write_bytes(_clip_bytes(y))
    bind = tcr._bind(tmp_path)
    monkeypatch.setitem(ce.CLIP_PREFIX, "t", ("T",))
    cast = {"One": {"One_1": ("t", ["/m/One"])}, "Two": {"Two_1": ("t", ["/m/Two"])}}
    for name, stand_in in (
        ("discover", lambda e: cast),
        ("bind_mismatches", lambda e: {}),
        ("ensure_all_binds", lambda keys, e, naz: {}),
        ("ensure_bind", lambda key, e, naz: bind),
        ("animation_meta", lambda e, o: None),
        ("_load_anims", lambda *a: ([], [])),
        ("_export_variant", lambda *a: None),
        ("record_glb_options", lambda *a: None),
    ):
        monkeypatch.setattr(ce, name, stand_in)
    hashed = []

    def opened(path, *a, **k):
        if str(path).endswith(".animation"):
            hashed.append(os.path.basename(path))
        return open(path, *a, **k)

    monkeypatch.setattr(ce, "open", opened, raising=False)
    tested = []
    real = ce.bake_is_current
    monkeypatch.setattr(
        ce, "bake_is_current", lambda p, *a: tested.append(os.path.basename(p)) or real(p, *a)
    )

    def run():
        hashed.clear()
        tested.clear()
        assert ce.export(str(ex), str(out), naz="none.naz") == 0
        return sorted(hashed)

    assert run() == ["T_a.animation", "T_b.animation"]  # the bakes store the digests
    assert tested == []
    cached = out / "_bake" / "t" / "T_a.npz"
    before = cached.read_bytes()
    assert run() == ["T_a.animation", "T_b.animation"] and cached.read_bytes() == before
    assert tested == ["T_a.npz", "T_b.npz"]
    clip = folder / "T_a.animation"
    was = clip.stat()
    clip.write_bytes(_clip_bytes(0.7))
    os.utime(clip, ns=(was.st_atime_ns, was.st_mtime_ns))  # the bytes tell, not the time
    assert run() == ["T_a.animation", "T_a.animation", "T_b.animation"]  # tested, then baked
    assert cached.read_bytes() != before
    with np.load(cached) as z:
        assert str(z["clip_sha"]) == ce.clip_digest(str(clip))
    assert ce._CURRENT_BAKES_RUN is None


def _clip_bytes(y):
    return tcr._clip([("Bip", 3, ((0, y, 0), tcr.I4)), ("Hand", 3, ((0, 0, 0), tcr.I4))])
