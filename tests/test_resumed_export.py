"""What a resumed `characters` / `faces` run keeps and what it writes again: a GLB
whose replacement did not finish, a damaged file under a matching record, a clip
removed from or renamed in the extract, and a clip whose jiggle failed."""

import json
import os
import struct

import numpy as np
import pytest

from wlib import bake_v4
from wlib import characters_export as ce
from wlib import frame
from wlib import jiggle_d6
from wlib import variant_glb as vg
from conftest import minimal_glb, parse_glb, run_frame_glb

_clip_files = ce.clip_files  # the real one: export_env replaces it


@pytest.fixture
def clips_env(export_env, monkeypatch, rig):
    """export_env with the clips of `EN1` as files; the bakes are made from them, one
    palette per clip (`level[name]` times the rig's)."""
    ex, out, calls = export_env
    root = ex / "extracted" / "Animation" / "EN1"
    root.mkdir(parents=True)
    level = {"a": 1.0, "b": 2.0, "c": 3.0}
    for nm in level:
        (root / (nm + ".animation")).write_bytes(nm.encode())
    monkeypatch.setattr(ce, "clip_files", _clip_files)

    def bake_cache(key, bind, e, o, budget=None):
        cdir = os.path.join(o, "_bake", key)
        os.makedirs(cdir, exist_ok=True)
        names = ce.clip_files(key, e)
        for nm in names:
            f = os.path.join(cdir, nm + ".npz")
            if not os.path.exists(f):
                pal = rig.palette * np.float32(level.get(nm, 9.0))
                np.savez(f, pal=pal, fps=np.float32(rig.fps))
        return len(names), 0

    monkeypatch.setattr(ce, "bake_cache", bake_cache)

    class Env:
        glb = out / "Heavy" / "Heavy.glb"
        cache = out / "_bake" / "large"
        solved = calls["jiggle_kw"]

        @staticmethod
        def run(**kw):
            return ce.export(str(ex), str(out), naz="none.naz", only="Heavy", **kw)

        @staticmethod
        def record():
            return ce.read_glb_options(str(out)).get("Heavy/Heavy.glb")

        @classmethod
        def names(cls):
            return [a["name"] for a in parse_glb(cls.glb).j["animations"]]

        @staticmethod
        def memo(nm):
            (d,) = [p for p in (out / "_bake").iterdir() if p.name.startswith("large_j_")]
            return d / (nm + ".npz")

    Env.root, Env.out, Env.level, Env.ex = root, out, level, ex
    return Env


def _stamp(path):
    """Set the file's time to a value a rewrite cannot leave; -> that it is unchanged."""
    t = os.path.getmtime(path) + 100
    os.utime(path, (t, t))
    return lambda: os.path.getmtime(path) == t


# ------------------------------------------------- the record and the replacement
def test_faces_complete_then_partial_then_the_first_options(faces_env, monkeypatch, capsys):
    from wlib import face_export

    ex, out = str(faces_env["ex"]), str(faces_env["out"])
    faces_env["clips"].update({"EN1/Good": "g", "EN1/Bad": "b"})
    written = faces_env["written"]
    monkeypatch.delenv("WATCHMEN_MATERIALS", raising=False)
    assert face_export.export(ex, out) == 0 and len(written) == 1
    good = bake_v4.bake

    def one_fails(nm, *a, **k):
        if nm == "EN1/Bad":
            raise ValueError("no track")
        return good(nm, *a, **k)

    monkeypatch.setattr(bake_v4, "bake", one_fails)
    monkeypatch.setenv("WATCHMEN_MATERIALS", "legacy")
    assert face_export.export(ex, out) == 1 and len(written) == 2
    assert ce.read_glb_options(out) == {}  # the first record does not stand for this file
    assert face_export.export(ex, out) == 1 and len(written) == 3  # the same options again
    monkeypatch.setattr(bake_v4, "bake", good)
    monkeypatch.delenv("WATCHMEN_MATERIALS")
    assert face_export.export(ex, out) == 0 and len(written) == 4
    assert "no record of its options" in capsys.readouterr().out
    assert face_export.export(ex, out) == 0 and len(written) == 4  # complete: kept


@pytest.mark.parametrize("replaced", [False, True])
def test_characters_stopped_around_the_replacement(clips_env, monkeypatch, replaced):
    env = clips_env
    env.run(jiggle_model="solver")
    assert env.record()["jiggle"].startswith("solver")
    write = vg.write_glb

    def stopped(*a, **k):
        if replaced:
            write(*a, **k)
        raise KeyboardInterrupt

    monkeypatch.setattr(vg, "write_glb", stopped)
    with pytest.raises(KeyboardInterrupt):
        env.run(jiggle_model="pinned")
    assert env.record() is None
    monkeypatch.setattr(vg, "write_glb", write)
    kept = _stamp(env.glb)
    env.run(jiggle_model="solver")
    assert not kept() and env.record()["jiggle"].startswith("solver")


def test_dropping_a_record_leaves_the_others(tmp_path):
    a, b = str(tmp_path / "a.glb"), str(tmp_path / "b.glb")
    ce.drop_glb_options(a, str(tmp_path))
    assert not (tmp_path / ce.OPTIONS_FILE).exists()  # nothing to drop: nothing written
    ce.record_glb_options(a, str(tmp_path), {"x": 1})
    ce.record_glb_options(b, str(tmp_path), {"x": 2})
    ce.drop_glb_options(a, str(tmp_path))
    assert ce.read_glb_options(str(tmp_path)) == {"b.glb": {"x": 2}}


def test_the_faces_command_returns_the_status_of_the_export(monkeypatch):
    from wlib import face_export
    from wlib import cli as watchmen

    monkeypatch.setattr(watchmen, "_wl", lambda: None)
    for rc in (0, 1):
        monkeypatch.setattr(face_export, "export", lambda e, o, rc=rc: rc)
        assert watchmen.main(["w", "faces", "EX", "OUT"]) == rc


# ------------------------------------------------- damaged files
def _damaged():
    whole = run_frame_glb()
    json_end = 20 + struct.unpack_from("<I", whole, 12)[0]
    return {
        "empty": b"",
        "text": b"not a glb, but longer than a header",
        "header only": whole[:12],
        "cut in the JSON chunk": whole[: json_end - 4],
        "without its BIN chunk": whole[:json_end],
        "cut by one byte": whole[:-1],
        "with bytes after it": whole + b"\0",
        "version 1": whole[:4] + struct.pack("<I", 1) + whole[8:],
        "a chunk past the end": whole[:12] + struct.pack("<I", len(whole)) + whole[16:],
        "BIN chunk first": struct.pack("<4sIII4s4x", b"glTF", 2, 24, 4, b"BIN\0"),
        "no chunk": struct.pack("<4sII", b"glTF", 2, 12),
    }


@pytest.mark.parametrize("what", sorted(_damaged()))
def test_a_damaged_glb_is_rewritten_under_a_matching_record(tmp_path, capsys, what):
    glb, root = tmp_path / "A.glb", str(tmp_path)
    glb.write_bytes(run_frame_glb())
    ce.record_glb_options(str(glb), root, {"x": 1})
    assert ce.glb_is_current(str(glb), None, {"x": 1}, root)
    glb.write_bytes(_damaged()[what])
    assert not ce.glb_is_current(str(glb), None, {"x": 1}, root)
    assert "is not a complete GLB: rewriting" in capsys.readouterr().out


def test_a_whole_glb_without_the_marker_is_a_mirrored_one(tmp_path, monkeypatch):
    glb = tmp_path / "A.glb"
    glb.write_bytes(minimal_glb())
    assert frame.glb_is_complete(str(glb)) and frame.glb_frame(str(glb)) == "mirrored"
    monkeypatch.setenv("WATCHMEN_FRAME", "mirrored")
    assert ce.glb_is_current(str(glb))
    monkeypatch.setenv("WATCHMEN_FRAME", "true")
    assert not ce.glb_is_current(str(glb))
    assert not frame.glb_is_complete(str(tmp_path / "missing.glb"))
    assert not frame.glb_is_complete(str(tmp_path))  # a folder: not readable as a file


def _bad(whole):
    return {"empty": b"", "text": b"text " * 9, "cut": whole[: len(whole) // 2]}


@pytest.mark.parametrize("damage", ["empty", "text", "cut"])
def test_characters_write_a_damaged_glb_again(clips_env, damage):
    clips_env.run()
    whole = clips_env.glb.read_bytes()
    clips_env.glb.write_bytes(_bad(whole)[damage])
    _stamp(clips_env.glb)
    clips_env.run()
    assert clips_env.glb.read_bytes() == whole


@pytest.mark.parametrize("damage", ["empty", "text", "cut"])
def test_faces_write_a_damaged_glb_again(faces_env, damage):
    from wlib import face_export

    ex, out = str(faces_env["ex"]), faces_env["out"]
    face_export.export(ex, str(out))
    (out / "Head1.glb").write_bytes(_bad(run_frame_glb())[damage])
    face_export.export(ex, str(out))
    assert (out / "Head1.glb").read_bytes() == run_frame_glb()


# ------------------------------------------------- the clip list
def test_a_removed_clip_leaves_the_glb_and_its_cache_stays(clips_env, capsys):
    env = clips_env
    env.run()
    assert env.names() == ["a", "b", "c"]
    kept = _stamp(env.glb)
    env.run()
    assert kept()
    (env.root / "b.animation").unlink()
    capsys.readouterr()
    env.run()
    assert "written with other clips: rewriting" in capsys.readouterr().out
    assert env.names() == ["a", "c"]
    assert (env.cache / "b.npz").exists()
    kept = _stamp(env.glb)
    env.run()
    assert kept()  # the cache that was left does not force another write
    env.run(jiggle_model="pinned")  # nor does it come back with the next one
    assert env.names() == ["a", "c"]


def test_a_renamed_clip_is_in_the_glb_once(clips_env):
    env = clips_env
    env.run()
    _stamp(env.glb)  # newer than the bake of the renamed clip: the clip list decides
    (env.root / "b.animation").rename(env.root / "d.animation")
    env.run()
    assert env.names() == ["a", "c", "d"] and (env.cache / "b.npz").exists()


def test_a_record_without_a_clip_list(clips_env):
    """It is kept while the cache folder holds only bakes of the extract's clips (the GLB
    was written from all of them), and written again when one of another clip is there."""
    env = clips_env
    env.run()
    path = env.out / ce.OPTIONS_FILE
    doc = json.loads(path.read_text())
    assert doc["files"]["Heavy/Heavy.glb"].pop("clips").startswith("3 ")
    path.write_text(json.dumps(doc))
    kept = _stamp(env.glb)
    env.run()
    assert kept() and "clips" not in env.record()
    (env.root / "b.animation").unlink()
    env.run()
    assert env.names() == ["a", "c"] and env.record()["clips"].startswith("2 ")


def test_a_clip_folder_that_cannot_be_listed_is_an_error(clips_env, monkeypatch):
    env = clips_env
    scandir = os.scandir

    def denied(p):
        if str(p).endswith("EN1"):
            raise PermissionError(13, "denied", str(p))
        return scandir(p)

    monkeypatch.setattr(os, "scandir", denied)
    with pytest.raises(PermissionError):
        ce.clip_files("large", str(env.ex))
    assert ce.clip_files("rsh", str(env.ex)) == {}  # no such folder: no clips


# ------------------------------------------------- a failed jiggle
@pytest.fixture
def jiggle_env(clips_env, monkeypatch, rig):
    """clips_env with a jiggle that halves a palette and fails for the clips in `bad`
    (for everything, the bind pose too, when `bad` holds "skeleton")."""
    env = clips_env
    env.bad, env.tried, env.got = set(), [], []

    def apply_jiggle(pal, fps, bind, model=None, loop=False, props=None):
        nm = "rest"
        for k, v in env.level.items():
            if np.shape(pal) == rig.palette.shape and np.allclose(pal, rig.palette * v):
                nm = k
        env.tried.append(nm)
        if nm in env.bad or "skeleton" in env.bad:
            raise ValueError("no jiggle for " + nm)
        return np.asarray(pal, np.float32) * np.float32(0.5)

    monkeypatch.setattr(jiggle_d6, "apply_jiggle", apply_jiggle)
    write = vg.write_glb

    def write_glb(parts, anims, *a, **k):
        env.got.append({nm: pal.tobytes() for nm, pal, *_r in anims})
        return write(parts, anims, *a, **k)

    monkeypatch.setattr(vg, "write_glb", write_glb)
    env.raw = {k: (rig.palette * np.float32(v)).tobytes() for k, v in env.level.items()}
    env.half = {
        k: (rig.palette * np.float32(v) * np.float32(0.5)).tobytes() for k, v in env.level.items()
    }
    return env


@pytest.mark.parametrize("bad", ["a", "b", "c"])
@pytest.mark.parametrize("warm", [False, True])
def test_one_failing_clip_does_not_change_the_others(jiggle_env, capsys, bad, warm):
    env = jiggle_env
    if warm:  # every memo but the failing clip's
        env.run()
        env.memo(bad).unlink()
        env.glb.unlink()
        env.got.clear()
    env.bad.add(bad)
    env.run()
    want = {k: env.raw[k] if k == bad else env.half[k] for k in env.level}
    assert env.got == [want] and env.record() is None
    log = capsys.readouterr().out
    assert "WARNING: jiggle: %s not jiggled" % bad in log
    assert "WARNING: Heavy/Heavy: 1 clip(s) without jiggle; the GLB is not recorded" in log
    env.tried.clear()
    env.run()  # tried again, and only that clip (the bind pose tells what failed)
    assert env.tried == [bad, "rest"] and len(env.got) == 2
    env.bad.clear()
    env.run()
    assert env.got[2] == env.half and env.record() is not None
    env.run()
    assert len(env.got) == 3  # kept


@pytest.mark.parametrize("warm", [False, True])
def test_a_failing_skeleton_is_not_jiggled_whatever_the_memo_holds(jiggle_env, capsys, warm):
    env = jiggle_env
    if warm:
        env.run()
        env.memo("b").unlink()
        env.glb.unlink()
        env.got.clear()
        env.tried.clear()
    env.bad.add("skeleton")
    env.run()
    assert env.got == [env.raw] and env.record() is None
    assert env.tried == ["b" if warm else "a", "rest"]  # no other clip is tried
    log = capsys.readouterr().out
    assert log.count("no clip of this skeleton is jiggled") == 1
    env.bad.clear()
    env.run()
    assert env.got[1] == env.half and env.record() is not None


@pytest.mark.parametrize("what", ["no palette", "other frames", "other bones", "integers", "torn"])
def test_a_memo_without_a_usable_palette_is_solved_again(jiggle_env, rig, what):
    env = jiggle_env
    env.run()
    env.glb.unlink()
    env.tried.clear()
    f, pal = env.memo("b"), rig.palette
    arrays = {
        "no palette": {},
        "other frames": {"pal": pal[:-1]},
        "other bones": {"pal": pal[:, :-1]},
        "integers": {"pal": pal.astype(np.int32)},
        "torn": {},
    }[what]
    np.savez(f, fps=np.float32(rig.fps), **arrays)
    if what == "torn":
        f.write_bytes(f.read_bytes()[:40])
    env.run()
    assert env.tried == ["b"] and env.got[1] == env.half and env.record() is not None
    with np.load(f) as z:
        assert z["pal"].tobytes() == env.half["b"]


def test_the_bind_pose_tells_a_skeleton_from_a_clip(rig):
    """The real solver takes the held bind pose, and fails on a bind it cannot use."""
    import types

    run = types.SimpleNamespace(jiggle_model=None, world=dict(jiggle_d6.FILE_DEFAULTS))
    bones = len(rig.palette[0])
    assert ce._skeleton_jiggles(run, str(rig.bind_npz), bones)
    assert not ce._skeleton_jiggles(run, str(rig.bind_npz) + ".missing", bones)
