"""`model_export.decode_model` through the paths a six-set export does not take,
and the main ones it does, pinned to the output as it stands
(`tests/data/model_export_paths.json`, see `pin_golden`): both header layouts and
byte orders, skinned and planar pieces, the material of each record, the reasons
a model is not decoded, the console colour note, the
eyelash restore and its switch, `--no-vertex-attrs`, legacy materials, no
`--glb`, the LOD choice, the stored name and both GLB failure branches.

Every input is built by the builders of other test modules; no game file is
read.  The WATCHMEN_* switches are cleared first and the console is unset, so
each case sets only what it names.
"""

import dataclasses
import os

import pytest

from wlib import model_export
from wlib import model_header
from wlib import model_mesh
from wlib import rig_glb
import pin_golden
import skinned_model
import test_formats_v2 as tf
import test_output_names_and_sidecars as ps
import test_part1_model_header as pm
import test_console_vertex_colour as tcc
from test_lash_restore import lash_model  # noqa: F401  (fixture)

TABLE = pin_golden.Table("model_export_paths")
JOINTS = [(i % 5, 0, 0, 0) for i in range(8)]


class _BrokenRig:
    """rig_glb with one function that raises."""

    def __init__(self, broken):
        self.broken = broken

    def __getattr__(self, name):
        if name == self.broken:

            def fail(*a, **k):
                raise ValueError("%s fails here" % name)

            return fail
        return getattr(rig_glb, name)


def _glb(kind):
    if kind is None:
        return None
    g = model_export.glb_options()
    if kind == "on":
        return g
    if kind == "noattrs":
        return dataclasses.replace(g, attrs=False)
    return dataclasses.replace(g, rig=_BrokenRig(kind))


def _skinned(order="<", **kw):
    return skinned_model.build(order, JOINTS, **kw)


def _planar(order):
    """One skinned submesh flat in x, like the eye card of Large_Head_2."""
    points = [(0.0988, 0.43 + 0.01 * i, 0.02 * (i % 3) - 0.02) for i in range(8)]
    return _skinned(order, points=points)


def _longer(model):
    return model[0], model[1] + b"\0"


def _degenerate():
    """A model of one LOD-0 buffer with every index 0."""
    h, s = _skinned()
    M = model_header.parse_model_header(h, "<")
    (b,) = model_header.model_stream_layout(M, s, "<")
    return h, s[: b["ib"]] + bytes(b["index_bytes"]) + s[b["ib"] + b["index_bytes"] :]


#: case -> (mp -> (header, stream)), decode_model keywords, environment
CASES = {
    "header_lod0": (lambda mp: tf._lod_model(), {}, {}),
    "header_lod1": (lambda mp: tf._lod_model(), {"lod": 1}, {}),
    "header_lod_all": (lambda mp: tf._lod_model(), {"lod": "all"}, {}),
    "header_lod0_glb": (lambda mp: tf._lod_model(), {"glb": "on"}, {}),
    "header_part2_glb": (lambda mp: pm.build("<", "part2"), {"glb": "on"}, {}),
    "header_part2_no_vertex_attrs": (lambda mp: pm.build("<", "part2"), {"glb": "noattrs"}, {}),
    "header_part2_legacy_materials": (
        lambda mp: pm.build("<", "part2"),
        {"glb": "on"},
        {"WATCHMEN_MATERIALS": "legacy"},
    ),
    "header_part2_stored_name": (
        lambda mp: pm.build("<", "part2"),
        {"stored_name": "Stored_Name.model"},
        {},
    ),
    "header_part2_attributes_fail": (
        lambda mp: pm.build("<", "part2"),
        {"glb": "mesh_vertex_attributes"},
        {},
    ),
    "header_part2_glb_writer_fails": (
        lambda mp: pm.build("<", "part2"),
        {"glb": "build_rigged_glb"},
        {},
    ),
    "header_part1_glb": (lambda mp: pm.build("<", "part1"), {"glb": "on"}, {}),
    "header_x360_part1_glb": (
        lambda mp: pm.build(">", "part1", console="x360"),
        {"glb": "on"},
        {"WATCHMEN_CONSOLE": "x360"},
    ),
    "console_colour_unknown": (lambda mp: tcc.open_model("ps3"), {"glb": "on"}, {}),
    "console_colour_ps3": (
        lambda mp: tcc.open_model("ps3"),
        {"glb": "on"},
        {"WATCHMEN_CONSOLE": "ps3"},
    ),
    "skinned_pc_glb": (lambda mp: _skinned("<"), {"glb": "on"}, {}),
    "skinned_console_glb": (lambda mp: _skinned(">"), {"glb": "on"}, {"WATCHMEN_CONSOLE": "ps3"}),
    "skinned_no_glb_option": (lambda mp: _skinned("<"), {}, {}),
    "shared_material": (
        lambda mp: _skinned(nsub=2, materials=["coat_a", "coat_b"], piece_mats=[1, 1]),
        {"glb": "on"},
        {},
    ),
    "fewer_materials_than_submeshes": (
        lambda mp: _skinned(nsub=3, materials=["coat_a", "coat_b"]),
        {},
        {},
    ),
    "planar_pc_glb": (lambda mp: _planar("<"), {"glb": "on"}, {}),
    "planar_console_glb": (lambda mp: _planar(">"), {"glb": "on"}, {"WATCHMEN_CONSOLE": "x360"}),
    "skip_empty_stream": (lambda mp: (ps._cls("ModelRes"), b""), {}, {}),
    "skip_header_not_read": (lambda mp: (ps._cls("ModelRes"), b"\0" * 64), {"order": ">"}, {}),
    "skip_stream_not_tiled": (lambda mp: _longer(pm.build("<", "part2")), {}, {}),
    "skip_degenerate_triangles": (lambda mp: _degenerate(), {}, {}),
}


@pytest.fixture
def clean(monkeypatch):
    for k in [k for k in os.environ if k.startswith("WATCHMEN_")]:
        monkeypatch.delenv(k)
    monkeypatch.setattr(model_mesh.console(), "platform", None)
    return monkeypatch


def _run(tmp_path, case, header, stream, kw):
    out = tmp_path / "out"
    lines = []
    status = {}
    kw = dict(kw)
    kw["glb"] = _glb(kw.get("glb"))
    ok = model_export.decode_model(
        header, stream, out / "m.model.obj", {}, lines.append, status=status, **kw
    )
    snap = {"return": ok, "status": status, "log": lines, "files": pin_golden.files(out)}
    TABLE.check(case, pin_golden.scrub(snap, tmp_path))


@pytest.mark.parametrize("case", sorted(CASES))
def test_decode_model_output_is_pinned(case, tmp_path, clean):
    build, kw, env = CASES[case]
    for k, v in env.items():
        clean.setenv(k, v)
    header, stream = build(clean)
    _run(tmp_path, case, header, stream, kw)


@pytest.mark.parametrize("no_synth", [False, True])
def test_decode_model_eyelash_output_is_pinned(no_synth, request, tmp_path, clean):
    if no_synth:
        clean.setenv("WATCHMEN_NO_SYNTH", "1")
    header, stream = request.getfixturevalue(lash_model.__name__)
    _run(tmp_path, "eyelash_no_synth" if no_synth else "eyelash_restored", header, stream, {})
