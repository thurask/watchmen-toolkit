"""`characters_export.face_attach` pinned to what it returns and prints
(`tests/data/face_attach_paths.json`, see `pin_golden`), on made-up heads: a face
bind built and one kept, the name-proxy ride (an aligned bone, a bone off by
position, one off by rotation, the names that never ride, each fallback of the
torso bone), a head with nothing to ride, the weight transfer from a static head
(more vertices than one block of the search, unweighted vertices, a static vertex
without weights, more than four influences) and the pose clips (one, three and
more keys, a clip that fails, both spellings of the poses, the poses missing).

The binds, the meshes, the clip list and the bake are replaced.  Numbers are
compared after rounding: OpenBLAS picks its kernels by CPU and they write other
last bits.
"""

import os

import numpy as np
import pytest

from wlib import bake_v4
from wlib import build_bind_file
from wlib import char_lib
from wlib import characters_export as ce
from wlib import face_export
from wlib import parse_model_nodes
import pin_golden
from wlib import variant_glb as vg

TABLE = pin_golden.Table("face_attach_paths")

BODY = ["GamePivot", "Bip", "Spine", "Spine1", "Spine2", "Neck", "L Clavicle", "Head"]
FACE = ["GamePivot", "Bip01", "Neck", "L Clavicle", "Extra", "Head", "Jaw", "Lip"]
FACE_PAR = [-1, 0, 1, 2, 2, 2, 5, 6]


def _rot(axis, deg):
    a = np.radians(deg)
    c, s = np.cos(a), np.sin(a)
    i, j = [(1, 2), (2, 0), (0, 1)][axis]
    R = np.eye(3)
    R[i, i] = R[j, j] = c
    R[i, j], R[j, i] = -s, s
    return R


#: the head-frame alignment the fixture is built around: body = M @ face + t
M0 = _rot(2, 35.0) @ _rot(0, -12.0)
T0 = np.array([0.03, 1.55, -0.07])


def _save_bind(path, names, R, t, par):
    np.savez(path, Rb=np.array(R), tb=np.array(t), names=np.array(names), par=np.array(par))
    return str(path)


def _body_bind(path, names):
    R = [_rot(k % 3, 7.0 * k) for k in range(len(names))]
    t = [[0.01 * k, 0.9 + 0.1 * k, 0.02 * k] for k in range(len(names))]
    return _save_bind(path, names, R, t, range(-1, len(names) - 1))


def _face_bind(path, body, names, par):
    """The face bones placed so that M0, T0 carries each onto its body bone, but for
    Bip01 (0.4 m off) and L Clavicle (9 degrees off)."""
    with np.load(body) as z:
        bn, Rb, tb = [str(x) for x in z["names"]], z["Rb"], z["tb"]
    R, t = [], []
    for k, n in enumerate(names):
        b = {"Bip01": "Bip"}.get(n, n)
        Rk, tk = (Rb[bn.index(b)], tb[bn.index(b)]) if b in bn else (np.eye(3), np.full(3, 1.0 + k))
        if n == "Bip01":
            tk = tk + [0.0, 0.4, 0.0]
        if n == "L Clavicle":
            Rk = Rk @ _rot(1, 9.0)
        R.append(M0.T @ Rk)
        t.append(M0.T @ (tk - T0))
    return _save_bind(path, names, R, t, par)


def _vertices(rng, n):
    return rng.uniform([-0.1, -0.15, -0.1], [0.1, 0.12, 0.1], (n, 3)).astype(np.float32)


def _part(rng, n, joints, name):
    """n vertices with one to four influences drawn from the joints 0..joints-1."""
    SI = np.stack([rng.permutation(joints)[:4] for _ in range(n)]).astype(np.uint16)
    SW = rng.uniform(0.1, 1.0, (n, 4))
    SW[np.arange(4)[None, :] > rng.integers(0, 4, n)[:, None]] = 0.0
    SW = (SW / SW.sum(1, keepdims=True)).astype(np.float32)
    T = np.arange(n - n % 3, dtype=np.uint32).reshape(-1, 3)
    return (_vertices(rng, n), SI, SW, T, rng.uniform(0, 1, (n, 2)).astype(np.float32), name)


def _palette(angle, keys=1):
    P = np.zeros((keys, 2, 3, 4), np.float32)
    for f in range(keys):
        for k in range(2):
            P[f, k, :, :3] = _rot(k, angle + 3.0 * f)
            P[f, k, :, 3] = [0.1 * k, 0.01 * angle, 0.2 * f]
    return P


#: clip -> (keys, duration) of the bake; "bad" fails
FEMALE = {
    "Fam/MouthClosed_EyesOpen": (1, 30.0),
    "Fam/MouthClosed_EyesClosed": (1, 30.0),
    "Fam/MouthTalk_EyesAnger": (3, 30.0),
    "Fam/Broken": "bad",
    "Fam/Moving": (5, 0.5),
    "Family/NotThisHead": (1, 30.0),
}
NITE_OWL = {"Fam/NiteOwl_MouthClosed": (1, 30.0), "Fam/NiteOwl_Talk": (1, 30.0)}
NO_NEUTRAL = {"Fam/MouthClosed_EyesClosed": (1, 30.0), "Fam/NiteOwl_Talk": (1, 30.0)}


def _without(*names):
    return [n for n in BODY if n not in names]


#: case -> what differs from the default head
CASES = {
    "ride": {},
    "ride_spine1": {"body": _without("Spine2"), "clips": NITE_OWL},
    "ride_spine": {"body": _without("Spine2", "Spine1"), "clips": NO_NEUTRAL},
    "ride_no_spine": {"body": _without("Spine2", "Spine1", "Spine"), "clips": {}},
    "nothing_to_ride": {"face": ["Extra", "Head", "Jaw", "Lip"], "par": [-1, 0, 1, 2]},
    "kept_bind": {"kept": True, "clips": NITE_OWL},
    "static_head": {"static": True},
    "static_head_two_parts": {"static": True, "ref_parts": 2, "clips": NITE_OWL},
}


@pytest.fixture
def head(tmp_path, monkeypatch):
    """head(case) -> the arguments of face_attach for the made-up head of a case."""
    built = []

    def make(
        body=BODY, face=FACE, par=FACE_PAR, clips=FEMALE, kept=False, static=False, ref_parts=1
    ):
        rng = np.random.default_rng(5)
        ex = tmp_path / "ex"
        bind = _body_bind(tmp_path / "body.npz", body)
        if kept:
            (ex / "binds" / "face").mkdir(parents=True)
            _face_bind(ex / "binds" / "face" / "bind_face_HeadTwin.npz", bind, face, par)

        def build(model, template, dst):
            built.append([model, template])
            return _face_bind(dst, bind, face, par)

        parts = [_part(rng, 560, len(face), "face_a"), _part(rng, 9, len(face), "face_b")]
        for i, k in enumerate((2, 5)):  # vertices without any weight
            parts[1][2][k] = 0.0
        n = len(parts[0][0])
        attrs = {k: np.zeros((n, 3), np.float32) for k in ("normal", "tangent", "bitangent")}
        parts[0] = vg.with_attrs(parts[0], attrs)
        refs = []
        for i in range(ref_parts):
            # the static head: the twin's vertices in body space, turned a little
            V = parts[0][0][i::ref_parts].astype(float) @ (_rot(1, 2.5) @ M0).T + T0
            r = _part(rng, len(V), len(body), "static_%d" % i)
            r[2][::50] = 0.0
            refs.append((V.astype(np.float32), *r[1:]))

        def load_parts(models, names, sheets=None):
            assert names == (body if models == ["/m/StaticHead"] else face)
            return refs if models == ["/m/StaticHead"] else parts

        def bake(name, up, bank=None, **kw):
            keys = clips[name]
            if keys == "bad":
                raise ValueError("no such track")
            assert up == 2 and kw == {
                "root_rest": "bind",
                "twist_align": False,
                "track_names": "prefix",
            }
            return _palette(10.0 * (1 + sorted(clips).index(name)), keys[0]), keys[1]

        nodes = (["", "x"], np.ones((2, 3)), np.ones((2, 4)), np.array([5, 0]))
        monkeypatch.setattr(ce, "_read_bytes", lambda p: b"")
        monkeypatch.setattr(parse_model_nodes, "parse", lambda b: nodes)
        monkeypatch.setattr(build_bind_file, "build", build)
        monkeypatch.setattr(char_lib, "load_parts", load_parts)
        monkeypatch.setattr(face_export, "head_family", lambda h: "Fam")
        monkeypatch.setattr(face_export, "face_clips", lambda e: dict.fromkeys(clips, b""))
        monkeypatch.setattr(bake_v4, "_load_bind", lambda p: built.append(["_load_bind", p]))
        monkeypatch.setattr(bake_v4, "bake", bake)
        args = ("/m/HeadTwin", "Head", bind, body, "Someone", str(ex), "out")
        return args, {"align_ref": "/m/StaticHead"} if static else {}

    return make, built


def _numbers(a):
    """An array as shape, dtype and rounded values; one of more than 64 numbers as its
    integers' or rounded column sums, plain and weighted by position."""
    a = np.asarray(a)
    out = {"shape": list(a.shape), "dtype": str(a.dtype)}
    if a.size <= 64:
        out["values"] = (np.round(a.astype(float), 6) + 0.0).tolist()
        return out
    rows = a.reshape(len(a), -1).astype(float)
    at = np.arange(1, len(rows) + 1) / len(rows)
    out["sums"] = (np.round([rows.sum(0), (rows * at[:, None]).sum(0)], 4) + 0.0).tolist()
    return out


def _plain(x):
    if isinstance(x, np.ndarray):
        return _numbers(x)
    if isinstance(x, vg.Part):
        return {"part": [_plain(v) for v in x], "attrs": sorted(x.attrs)}
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    if isinstance(x, str):
        return x.replace(os.sep, "/")
    return x


@pytest.mark.parametrize("case", sorted(CASES))
def test_face_attach_is_pinned(case, head, tmp_path, capsys):
    make, built = head
    args, kw = make(**CASES[case])
    face = ce.face_attach(*args, **kw)
    snap = {
        "face": face,
        "order": list(face),
        "built": built,
        "stdout": capsys.readouterr().out.splitlines(),
    }
    TABLE.check(case, pin_golden.scrub(_plain(snap), tmp_path.as_posix()))
