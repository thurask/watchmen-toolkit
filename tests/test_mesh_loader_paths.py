"""`mesh_loader.load_submeshes` on made-up models, pinned to what it returns as it
stands (`tests/data/mesh_loader_paths.json`, see `pin_golden`): every array of
every piece bit for bit, the material name with its texture path, the counts of
the report, the log lines and the pieces noted as not decoded.

The models have real ModelRes headers in both layouts and byte orders; no game
file is read.  The WATCHMEN_* switches are cleared and the console is unset, so
each case sets only what it names.
"""

import hashlib
import os
import struct

import numpy as np
import pytest

from wlib import char_lib
from wlib import material_refs
from wlib import mesh_loader
from wlib import model_header
from wlib import model_mesh
import pin_golden
import skinned_model
import test_formats_v2 as tf
import test_part1_model_header as tm
from test_lash_restore import lash_model  # noqa: F401  (fixture)

TABLE = pin_golden.Table("mesh_loader_paths")
JOINTS = [(i % 5, 0, 0, 0) for i in range(8)]
REPORT = ("submeshes", "strips", "degenerate_triangles", "not_decoded")


def _index(h, s, order, buffer, at, value):
    """The stream with index `at` of buffer `buffer` replaced."""
    M = model_header.parse_model_header(h, order)
    model_header.model_stream_layout(M, s, order)
    o = M["buffers"][buffer]["ib"] + 2 * at
    return h, s[:o] + struct.pack(order + "H", value) + s[o + 2 :]


def _infinite_uv():
    h, s = tm.build("<", "part2")
    return h, s[: 44 + 24] + struct.pack("<H", 0x7C00) + s[44 + 26 :]


def _shared_textures(order):
    """Five pieces on three textures: no piece has the texture of its own number."""
    return skinned_model.build(
        order, JOINTS, nsub=5, materials=["coat", "skin", "eye"], piece_mats=[2, 0, 0, 1, 2]
    )


def _lods():
    """Two LODs, a strip and a shadow hull."""
    lods = [
        [("Body", 1, 5, 0.0, 1), ("Leaf", 2, 5, 1.0, 0)],
        [("BodyLow", 1, 5, 2.0, 1)],
    ]
    return tf._model([{"lods": lods, "shadow": [5.0]}], tf._TEXTURES)


def _mixed_formats():
    """A strip, a list of the same size after it, and a render buffer of format 9."""
    lod = [("Rope", 2, 5, 0.0, 0), ("Hull", 0, 9, 1.0, 1), ("Box", 1, 5, 2.0, 1)]
    return tf._model([{"lods": [lod]}], tf._TEXTURES)


#: case -> (() -> (header, stream), load_submeshes keywords, environment)
CASES = {
    "pc_part2": (lambda: tm.build("<", "part2"), {}, {}),
    "pc_part1": (lambda: tm.build("<", "part1"), {}, {}),
    "x360_part1": (lambda: tm.build(">", "part1", console="x360"), {"platform": "x360"}, {}),
    "ps3_part2": (lambda: tm.build(">", "part2", console="ps3"), {"platform": "ps3"}, {}),
    "order_given": (lambda: tm.build("<", "part2"), {"order": "<"}, {}),
    "lods_strip_shadow": (_lods, {}, {}),
    "strip_and_other_format": (_mixed_formats, {}, {}),
    "skinned_pc": (lambda: skinned_model.build("<", JOINTS, materials=["coat"]), {}, {}),
    "skinned_console": (
        lambda: skinned_model.build(">", JOINTS, materials=["coat"]),
        {"platform": "x360"},
        {},
    ),
    "shared_textures_pc": (lambda: _shared_textures("<"), {}, {}),
    "shared_textures_console": (lambda: _shared_textures(">"), {"platform": "ps3"}, {}),
    "no_skin_no_attributes": (lambda: _shared_textures("<"), {"skin": False, "attrs": False}, {}),
    "no_textures": (lambda: skinned_model.build("<", JOINTS, nsub=2), {}, {}),
    "no_textures_model_in_the_name": (
        lambda: skinned_model.build("<", JOINTS, nsub=2),
        {"fallback_name": "%s_sub%d"},
        {},
    ),
    "degenerate_triangle": (
        lambda: _index(*tm.build("<", "part2"), "<", 0, 5, 2),
        {},
        {},
    ),
    "missing_vertex": (lambda: _index(*tm.build("<", "part2"), "<", 0, 2, 9), {}, {}),
    "infinite_uv": (_infinite_uv, {}, {}),
    "no_mesh": (lambda: tm.build("<", "part2", meshes=False), {}, {}),
}


@pytest.fixture
def clean(monkeypatch):
    for k in [k for k in os.environ if k.startswith("WATCHMEN_")]:
        monkeypatch.delenv(k)
    monkeypatch.setattr(model_mesh.console(), "platform", None)
    char_lib.dropped_pieces(reset=True)
    yield monkeypatch
    char_lib.dropped_pieces(reset=True)


def _plain(x):
    """`x` with every array as "dtype shape SHA-256" and a TexRef as [name, path]."""
    if isinstance(x, np.ndarray):
        a = np.ascontiguousarray(x)
        return "%s %s %s" % (a.dtype, a.shape, hashlib.sha256(a.tobytes()).hexdigest())
    if isinstance(x, material_refs.TexRef):
        return [str(x), x.path]
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    return x


def _check(case, header, stream, kw):
    lines = []
    subs, rep = mesh_loader.load_submeshes(header, stream, "M", log=lines.append, **kw)
    snap = {
        "pieces": [{k: _plain(v) for k, v in sb.items()} for sb in subs],
        "report": {k: rep[k] for k in REPORT},
        "log": lines,
        "not_decoded": char_lib.dropped_pieces(),
    }
    TABLE.check(case, snap)


@pytest.mark.parametrize("case", sorted(CASES))
def test_load_submeshes_is_pinned(case, clean):
    build, kw, env = CASES[case]
    for k, v in env.items():
        clean.setenv(k, v)
    _check(case, *build(), kw)


@pytest.mark.parametrize("no_synth", [False, True])
def test_load_submeshes_of_an_eyelash_piece_is_pinned(no_synth, request, clean):
    if no_synth:
        clean.setenv("WATCHMEN_NO_SYNTH", "1")
    header, stream = request.getfixturevalue(lash_model.__name__)
    _check("eyelash_no_synth" if no_synth else "eyelash_restored", header, stream, {})
