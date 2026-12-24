"""`model_export.decode_model` through the paths a six-set export does not take,
and the main ones it does, pinned to the output as it stands
(`tests/data/model_export_paths.json`, see `pin_golden`): the descriptor scan
(strict and planar), the single-buffer scan and each of its skip reasons, the
three material pairings, the scanned sidecar, the console colour note, the
eyelash restore and its switch, `--no-vertex-attrs`, legacy materials, no
`--glb`, the LOD choice, the stored name and both GLB failure branches.

Every input is built by the builders of other test modules; no game file is
read.  The WATCHMEN_* switches are cleared first and the console is unset, so
each case sets only what it names.
"""

import dataclasses
import os
import struct

import pytest

import model_export
import model_mesh
import rig_glb
import pin_golden
import test_formats_v2 as tf
import test_output_names_and_sidecars as ps
import test_part1_model_header as pm
import test_console_vertex_colour as tcc
import test_skin_slots_and_material_pairing as tv
from conftest import class_name_record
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


def _palm(mp, nv=9, idx=(0, 1, 2, 3, 4, 5)):
    """A big-endian header listing three textures and no descriptor; the
    single-buffer scan is fixed to one buffer of `nv` vertices and `idx`."""
    hdr = ps._cls("ModelRes") + b"".join(
        struct.pack(">I", len(p) + 1) + p + b"\0"
        for p in (b"/art/t/bananatree.bmp", b"/art/t/banana_leaf_02.bmp", b"/art/t/leaf_03.bmp")
    )
    verts = [(float(i), 0.0, float(i % 3)) for i in range(nv)]
    mp.setattr(model_mesh, "pick_vertex_buffer", lambda s: (0, 32, True, nv, list(idx)))
    mp.setattr(
        model_mesh, "decode_mesh_vertices", lambda s, off, n, stride, be, *a: (verts, None, None)
    )
    return hdr, b"\1" * 400


def _planar(order):
    """One skinned submesh flat in x: only the planar-decal scan finds it."""
    nv, stride = 6, tv.STRIDE[order]
    tris = [(i, i + 1, i + 2) for i in range(nv - 2)]
    ib = len(tris) * 6
    hdr = class_name_record(order) + tv.build_model_header(tv.synthetic_nodes(tv.MESH_NODES), order)
    hdr += b"\xff" * 4 + struct.pack(order + "6I", 0, nv, 6, 0, ib, 1) + b"\xff" * 8
    vb = bytearray()
    for i in range(nv):
        rec = bytearray(stride)
        struct.pack_into(order + "3f", rec, 0, 0.0988, 0.43 + 0.01 * i, 0.02 * (i % 3) - 0.02)
        vb += rec
    return hdr, bytes(vb) + b"".join(struct.pack(order + "3H", *t) for t in tris)


def _console_scan(mp, keep=None):
    """The console model read by the descriptor scan ($WATCHMEN_CONSOLE_MODELS=scan),
    the scan cut to its first `keep` descriptors."""
    h, s = pm.build(">", "part2", console="x360")
    if keep is not None:
        full = model_mesh.find_descriptors(h, ">")
        mp.setattr(model_mesh, "find_descriptors", lambda hd, o: full[:keep] if o == ">" else [])
    return h, s


def _skinned(order="<", **kw):
    return tv.skinned_model(order, JOINTS, **kw)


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
    "scan_skinned_le_glb": (lambda mp: _skinned("<"), {"glb": "on"}, {}),
    "scan_skinned_be_glb": (lambda mp: _skinned(">"), {"glb": "on"}, {}),
    "scan_skinned_no_glb_option": (lambda mp: _skinned("<"), {}, {}),
    "scan_material_records": (
        lambda mp: _skinned(nsub=2, materials=["coat_a", "coat_b"], piece_mats=[1, 1]),
        {"glb": "on"},
        {},
    ),
    "scan_materials_by_position": (
        lambda mp: _skinned(nsub=2, materials=["coat_a", "coat_b"]),
        {"glb": "on"},
        {},
    ),
    "scan_fewer_materials_than_submeshes": (
        lambda mp: _skinned(nsub=3, materials=["coat_a", "coat_b"]),
        {},
        {},
    ),
    "scan_more_materials_than_submeshes": (
        lambda mp: _skinned(nsub=1, materials=["coat_a", "coat_b", "coat_c"]),
        {"glb": "on"},
        {},
    ),
    "scan_planar_le_glb": (lambda mp: _planar("<"), {"glb": "on"}, {}),
    "scan_planar_be_glb": (lambda mp: _planar(">"), {"glb": "on"}, {}),
    "scan_console_complete_glb": (
        lambda mp: _console_scan(mp),
        {"glb": "on"},
        {"WATCHMEN_CONSOLE_MODELS": "scan"},
    ),
    "scan_console_missing_a_submesh_glb": (
        lambda mp: _console_scan(mp, keep=1),
        {"glb": "on"},
        {"WATCHMEN_CONSOLE_MODELS": "scan"},
    ),
    "single_buffer_glb": (lambda mp: _palm(mp), {"glb": "on", "order": ">"}, {}),
    "skip_empty_stream": (lambda mp: (ps._cls("ModelRes"), b""), {}, {}),
    "skip_no_vertex_buffer": (lambda mp: (ps._cls("ModelRes"), b"\0" * 64), {"order": ">"}, {}),
    "skip_few_vertices": (lambda mp: _palm(mp, nv=4), {"order": ">"}, {}),
    "skip_no_triangles": (lambda mp: _palm(mp, idx=()), {"order": ">"}, {}),
    "skip_degenerate_triangles": (lambda mp: _palm(mp, idx=(0, 0, 1, 2, 2, 2)), {"order": ">"}, {}),
}


@pytest.fixture
def clean(monkeypatch):
    for k in [k for k in os.environ if k.startswith("WATCHMEN_")]:
        monkeypatch.delenv(k)
    monkeypatch.setattr(model_mesh, "CONSOLE_PLATFORM", None)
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
