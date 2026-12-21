"""tools/blender_place_pair.py: the parts that need no Blender.

    GLB         reading float accessors (packed and strided), channels, rest TRS, time range
    maths       quaternions, the yaw sense of the pair conventions, composition
    placement   the partner's node: start, yaw, horizontal-only first-key subtraction, own rotation
    timing      the master's clock, the strips' GLB times, markers, the phases' weights
    pairs       which pairs two GLBs can play, choosing one, refusing mirrored inputs
    joints      the hierarchy composed for the check

Synthetic fixtures only; bpy is not imported."""

import json
import math
import struct

import pytest

import blender_place_pair as bpp

FRAME = "right-handed-true"


# --------------------------------------------------------------------------------------
# Fixtures
# --------------------------------------------------------------------------------------


class _Bin:
    def __init__(self):
        self.data = bytearray()
        self.views = []
        self.accs = []

    def add(self, rows, kind, stride=None):
        nc = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[kind]
        while len(self.data) % 4:
            self.data += b"\0"
        off = len(self.data)
        step = stride or 4 * nc
        for r in rows:
            r = (r,) if nc == 1 else tuple(r)
            chunk = struct.pack("<%df" % nc, *r)
            self.data += chunk + b"\0" * (step - len(chunk))
        view = {"buffer": 0, "byteOffset": off, "byteLength": len(self.data) - off}
        if stride:
            view["byteStride"] = stride
        self.views.append(view)
        acc = {
            "bufferView": len(self.views) - 1,
            "componentType": 5126,
            "count": len(rows),
            "type": kind,
        }
        if nc == 1:
            acc["min"], acc["max"] = [min(rows)], [max(rows)]
        self.accs.append(acc)
        return len(self.accs) - 1


def quat_y(deg):
    h = math.radians(deg) / 2
    return (0.0, math.sin(h), 0.0, math.cos(h))


def write_char(path, clips, frame=FRAME, stride=None, interp="LINEAR"):
    """A character GLB: joints [interact, Bip, Pelvis, GamePivot] (GamePivot is joint 3,
    not 0), Pelvis under Bip.  `clips`: {name: {"times": [...], "gp_t": [...], "gp_r":
    [...], "pelvis_t": [...] (optional), "written": s (optional)}}."""
    b = _Bin()
    nodes = [
        {"name": "interact", "translation": [0, 0, 1.0]},
        {"name": "Bip", "translation": [0, 0.0, 0], "children": [2]},
        {"name": "Pelvis", "translation": [0, 0.1, 0]},
        {"name": "GamePivot"},
        {"name": "root", "children": [0, 1, 3]},
        {"name": "mesh", "mesh": 0, "skin": 0},
    ]
    anims = []
    for name, c in clips.items():
        ti = b.add(c["times"], "SCALAR")
        samplers, chans = [], []
        for node, prop, key, kind in (
            (3, "translation", "gp_t", "VEC3"),
            (3, "rotation", "gp_r", "VEC4"),
            (2, "translation", "pelvis_t", "VEC3"),
        ):
            if key in c:
                samplers.append(
                    {"input": ti, "output": b.add(c[key], kind, stride), "interpolation": interp}
                )
                chans.append({"sampler": len(samplers) - 1, "target": {"node": node, "path": prop}})
        ex = {"watchmen": {"clip": name, "duration_s": c["times"][-1]}}
        if "written" in c:
            ex["watchmen"]["written_duration_s"] = c["written"]
        anims.append({"name": name, "samplers": samplers, "channels": chans, "extras": ex})
    doc = {
        "asset": {"version": "2.0"},
        "nodes": nodes,
        "scenes": [{"nodes": [4, 5]}],
        "skins": [
            {
                "joints": [0, 1, 2, 3],
                "skeleton": 4,
                "extras": {
                    "watchmen": {
                        "motion_root_joint": 3,
                        "joint_parents": [-1, -1, 1, -1],
                        "joint_nodes": ["interact", "Bip", "Pelvis", "GamePivot"],
                    }
                },
            }
        ],
        "meshes": [{"primitives": []}],
        "animations": anims,
        "accessors": b.accs,
        "bufferViews": b.views,
        "buffers": [{"byteLength": len(b.data)}],
    }
    if frame:
        doc["asset"]["extras"] = {"watchmen": {"coordinate_frame": frame}}
    js = json.dumps(doc).encode()
    js += b" " * (-len(js) % 4)
    blob = bytes(b.data) + b"\0" * (-len(b.data) % 4)
    body = (
        struct.pack("<I4s", len(js), b"JSON")
        + js
        + struct.pack("<I4s", len(blob), b"BIN\x00")
        + blob
    )
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body)
    return str(path)


def pair_rec(**kw):
    p = {
        "master_class": "A",
        "partner_class": "B",
        "master_clip": "M_clip",
        "partner_clip": "P_clip",
        "master_duration_s": 2.0,
        "partner_duration_s": 2.0,
        "primary": True,
        "confidence": "verified",
        "placement": {"partner_start_xz": [0.5, 1.5], "partner_yaw_deg": -180.0},
        "timeline": {
            "master": {"speed": 1.0, "duration_s": 2.0, "start_playpos": 0.0},
            "partner": {
                "absolute": True,
                "anchored_from_start": False,
                "goto_target": {"time_s": 0.5},
                "blend_s": 0.5,
                "anchored_from_s": 1.0,
                "release": {"time_s": 1.5},
            },
            "start_playpos": 0.0,
            "playpos_per_second": 0.5,
            "anchor_rotation_unverified": False,
        },
    }
    p.update(kw)
    return p


@pytest.fixture
def chars(tmp_path):
    folder = tmp_path / "characters_v9"
    (folder / "A").mkdir(parents=True)
    (folder / "B").mkdir()
    m = write_char(
        folder / "A" / "A.glb",
        {
            "M_clip": {
                "times": [0.0, 1.0, 2.0],
                "gp_t": [(1.0, 1.0, 0.0), (1.0, 1.0, 1.0), (1.0, 1.0, 2.0)],
                "gp_r": [quat_y(0), quat_y(90), quat_y(180)],
            },
            "Other": {"times": [0.0, 1.0], "gp_t": [(0, 1, 0), (0, 1, 0)]},
        },
    )
    p = write_char(
        folder / "B" / "B.glb",
        {
            "P_clip": {
                "times": [0.0, 1.0, 2.0],
                "gp_t": [(-1.0, 0.98, -2.0), (-1.0, 1.0, -3.0), (-2.0, 1.0, -3.0)],
                "gp_r": [quat_y(0), quat_y(0), quat_y(-90)],
            }
        },
        stride=32,
    )
    meta = {"coordinate_frame": FRAME, "pairs": [pair_rec(), pair_rec(master_clip="Other")]}
    (folder / "anim_meta.json").write_text(json.dumps(meta))
    return m, p, str(folder / "anim_meta.json")


def close(a, b, tol=1e-6):
    return all(abs(x - y) <= tol for x, y in zip(a, b, strict=True))


# --------------------------------------------------------------------------------------
# GLB
# --------------------------------------------------------------------------------------


def test_reader_packed_and_strided(chars):
    m, p, _ = chars
    rm, rp = bpp.GlbReader(m), bpp.GlbReader(p)
    tr = bpp.motion_track(rm, rm.animation_index("M_clip"))
    assert close(tr.at(1.0)[0], (1.0, 1.0, 1.0))
    tp = bpp.motion_track(rp, rp.animation_index("P_clip"))  # byteStride 32 on the outputs
    assert close(tp.at(2.0)[0], (-2.0, 1.0, -3.0))
    assert close(tp.first()[0], (-1.0, 0.98, -2.0))
    assert rm.time_range(rm.animation_index("M_clip")) == (0.0, 2.0)
    assert rm.motion_root_node() == 3


def test_sampling_lerp_slerp_and_clamp(chars):
    rm = bpp.GlbReader(chars[0])
    tr = bpp.motion_track(rm, rm.animation_index("M_clip"))
    loc, q = tr.at(0.5)
    assert close(loc, (1.0, 1.0, 0.5))
    assert close(q, quat_y(45))
    assert close(tr.at(-1.0)[0], (1.0, 1.0, 0.0))
    assert close(tr.at(9.0)[1], quat_y(180))


def test_missing_rotation_channel_uses_rest(chars):
    rm = bpp.GlbReader(chars[0])
    tr = bpp.motion_track(rm, rm.animation_index("Other"))
    assert tr.at(0.5)[1] == (0.0, 0.0, 0.0, 1.0)


def test_cubic_spline_is_refused(tmp_path):
    g = write_char(
        tmp_path / "c.glb",
        {"X": {"times": [0.0, 1.0], "gp_t": [(0, 0, 0)] * 2}},
        interp="CUBICSPLINE",
    )
    r = bpp.GlbReader(g)
    with pytest.raises(bpp.PairError, match="CUBICSPLINE"):
        bpp.motion_track(r, 0)


def test_not_a_glb(tmp_path):
    f = tmp_path / "x.glb"
    f.write_bytes(b"nope" * 4)
    with pytest.raises(bpp.PairError, match="not a GLB"):
        bpp.GlbReader(str(f))


def test_written_duration(tmp_path):
    g = write_char(
        tmp_path / "w.glb", {"X": {"times": [0.0, 3.0], "gp_t": [(0, 0, 0)] * 2, "written": 3.0}}
    )
    r = bpp.GlbReader(g)
    assert bpp.written_duration(r, 0, 2.0) == 3.0
    g2 = write_char(tmp_path / "w2.glb", {"X": {"times": [0.0, 2.0], "gp_t": [(0, 0, 0)] * 2}})
    assert bpp.written_duration(bpp.GlbReader(g2), 0, 2.0) == 2.0


# --------------------------------------------------------------------------------------
# Maths
# --------------------------------------------------------------------------------------


def test_yaw_sense():
    # a positive yaw turns the facing direction (+Z) towards -X (R6.4)
    assert close(bpp.qrot(bpp.yaw_quat(90.0), (0, 0, 1)), (-1.0, 0.0, 0.0))
    assert close(bpp.qrot(bpp.yaw_quat(-180.0), (1, 0, 2)), (-1.0, 0.0, -2.0))


def test_compose_matches_sequential_application():
    a = ((1.0, 2.0, 3.0), quat_y(90))
    b = ((0.0, 0.0, 1.0), quat_y(30))
    t, q = bpp.compose(a, b)
    v = (0.3, -0.2, 0.7)
    once = bpp.qrot(q, v)
    once = tuple(x + y for x, y in zip(once, t, strict=True))
    inner = tuple(x + y for x, y in zip(bpp.qrot(b[1], v), b[0], strict=True))
    twice = tuple(x + y for x, y in zip(bpp.qrot(a[1], inner), a[0], strict=True))
    assert close(once, twice)


def test_slerp_short_way():
    q = bpp.slerp(quat_y(10), tuple(-c for c in quat_y(30)), 0.5)
    assert close(bpp.qrot(q, (0, 0, 1)), bpp.qrot(quat_y(20), (0, 0, 1)))


def test_continuous_signs():
    out = bpp.continuous([(1.0, 0, 0, 0), (-0.99, 0.1, 0, 0), (-0.98, 0.2, 0, 0)])
    assert all(q[0] > 0 for q in out)


def test_to_blender_axes():
    loc, q = bpp.to_blender((1.0, 2.0, 3.0), (0.0, 0.0, 0.0, 1.0))
    assert loc == (1.0, -3.0, 2.0) and q == (1.0, 0.0, -0.0, 0.0)


# --------------------------------------------------------------------------------------
# Placement
# --------------------------------------------------------------------------------------


def test_partner_node_formula(chars):
    rp = bpp.GlbReader(chars[1])
    tr = bpp.motion_track(rp, rp.animation_index("P_clip"))
    first = tr.first()
    plc = {"partner_start_xz": [0.5, 1.5], "partner_yaw_deg": -180.0}
    loc, q = bpp.partner_node(plc, tr, 0.0, first)
    # first key: on the start, at the track's own height (only x and z are subtracted)
    assert close(loc, (0.5, 0.98, 1.5))
    loc, q = bpp.partner_node(plc, tr, 2.0, first)
    # GP(2) - GP(0)|xz = (-1, 1.0, -1), turned by 180 deg about +Y -> (1, 1.0, 1)
    assert close(loc, (1.5, 1.0, 2.5))
    # the clip's own rotation comes on top of the half turn
    assert close(bpp.qrot(q, (0, 0, 1)), bpp.qrot(quat_y(180 - 90), (0, 0, 1)))


def test_partner_start_from_master_interact_marker():
    # placement is in master clip space: with a master at GP_m(0) = (1, 1, 0) and its interact
    # marker 1 m ahead, partner_start is (1, 1); the partner's node lands there at its first key
    tr = bpp.Track({"translation": ([0.0], [(3.0, 1.0, 4.0)], "LINEAR")}, ((0, 0, 0), (0, 0, 0, 1)))
    plc = {"partner_start_xz": [1.0, 1.0], "partner_yaw_deg": 180.0}
    loc, _ = bpp.partner_node(plc, tr, 0.0, tr.first())
    assert close(loc, (1.0, 1.0, 1.0))


# --------------------------------------------------------------------------------------
# Timing
# --------------------------------------------------------------------------------------


def actors(chars, pair):
    _i, _p, am, ap, _m = bpp.prepare(chars[0], chars[1], chars[2], 0 if pair is None else pair)
    return am, ap


def test_clock():
    p = pair_rec()
    p["timeline"]["start_playpos"] = 0.2
    p["timeline"]["playpos_per_second"] = 0.4
    sp, pps, length = bpp.pair_clock(p)
    assert (sp, pps) == (0.2, 0.4) and math.isclose(length, 2.0)
    del p["timeline"]["playpos_per_second"]
    p["timeline"]["master"].update(speed=1.1, duration_s=2.2)
    assert math.isclose(bpp.pair_clock(p)[1], 0.5)


def test_plan_frames_and_strips(chars):
    am, ap = actors(chars, 0)
    p = pair_rec()
    p["timeline"]["start_playpos"] = 0.25
    p["timeline"]["playpos_per_second"] = 0.5  # 1.5 s to playpos 1
    plan = bpp.build_plan(p, am, ap, 10.0, frame_start=5)
    assert plan["frame_start"] == 5 and math.isclose(plan["frame_end"], 20.0)
    assert len(plan["frames"]) == 16
    assert plan["strips"] == {"master": (0.5, 2.0), "partner": (0.5, 2.0)}
    f, t, pp, poses = plan["frames"][0]
    assert (f, t, pp) == (5, 0.0, 0.25)
    assert close(poses["master"][0], (1.0, 1.0, 0.5))  # master plays its own GamePivot
    f, t, pp, poses = plan["frames"][-1]
    assert f == 20 and math.isclose(pp, 1.0)
    assert [n for n, _ in plan["markers"]] == ["goto", "anchored", "release"]
    assert plan["markers"][0][1] == 5 + 0.5 * 10


def test_plan_uses_written_duration(chars):
    am, ap = actors(chars, 0)
    ap = dict(ap, written_s=4.0)  # a retimed partner clip: twice as long on the GLB's axis
    plan = bpp.build_plan(pair_rec(), am, ap, 10.0)
    assert plan["strips"]["partner"] == (0.0, 4.0)
    _f, _t, pp, _ = plan["frames"][10]
    assert math.isclose(pp, 0.5)


def test_plan_without_placement(chars):
    am, ap = actors(chars, 0)
    p = pair_rec()
    p["placement"] = {}
    with pytest.raises(bpp.PairError, match="no placement"):
        bpp.build_plan(p, am, ap, 30.0)


def test_anchor_weight():
    p = pair_rec()
    assert bpp.anchor_weight(p, 0.4) == 0.0
    assert math.isclose(bpp.anchor_weight(p, 0.75), 0.5)
    assert bpp.anchor_weight(p, 1.2) == 1.0
    p["timeline"]["partner"]["blend_s"] = 0.0
    assert bpp.anchor_weight(p, 0.5) == 1.0
    p["timeline"]["partner"]["anchored_from_start"] = True
    assert bpp.anchor_weight(p, 0.0) == 1.0
    p = pair_rec()
    p["timeline"]["partner"]["goto_target"] = None
    assert bpp.anchor_weight(p, 9.0) == 0.0


def test_phases_hold_then_blend(chars):
    am, ap = actors(chars, 0)
    p = pair_rec()
    on = bpp.build_plan(p, am, ap, 10.0, phases=True)["frames"]
    off = bpp.build_plan(p, am, ap, 10.0, phases=False)["frames"]
    entry = off[0][3]["partner"]
    # held on the entry pose until the go-to event (0.5 s = frame index 5)
    for k in range(6):
        assert close(on[k][3]["partner"][0], entry[0])
    # inside the 0.5 s blend: at 0.7 s the anchored weight is 0.4
    w = bpp.anchor_weight(p, 0.7)
    assert math.isclose(w, 0.4)
    want = tuple(a + (b - a) * w for a, b in zip(entry[0], off[7][3]["partner"][0], strict=True))
    assert close(on[7][3]["partner"][0], want)
    # anchored from 1.0 s on: the same as without phases
    for k in range(10, len(on)):
        assert close(on[k][3]["partner"][0], off[k][3]["partner"][0])
    # the master is never affected
    assert all(close(a[3]["master"][0], b[3]["master"][0]) for a, b in zip(on, off, strict=True))


# --------------------------------------------------------------------------------------
# Pairs and inputs
# --------------------------------------------------------------------------------------


def test_candidates_and_choice(chars):
    m, p, meta = chars
    rm, rp, mt, mp = bpp.open_inputs(m, p)
    assert mp.endswith("anim_meta.json")
    cands = bpp.candidate_pairs(mt, rm.animation_names(), rp.animation_names())
    assert [i for i, _ in cands] == [0, 1]
    assert bpp.choose_pair(cands, pair=1)[0] == 1
    assert bpp.choose_pair(cands, master_clip="Other")[0] == 1
    with pytest.raises(bpp.PairError, match="not one these two GLBs"):
        bpp.choose_pair(cands, pair=7)
    with pytest.raises(bpp.PairError, match="no pair"):
        bpp.choose_pair(cands, master_clip="Nope")
    with pytest.raises(bpp.PairError, match="name a pair"):
        bpp.choose_pair(cands)
    two = cands + [(5, dict(cands[0][1]))]
    with pytest.raises(bpp.PairError, match="2 partners"):
        bpp.choose_pair(two, master_clip="M_clip")


def test_mirrored_glb_refused(chars, tmp_path):
    g = write_char(
        tmp_path / "old.glb", {"M_clip": {"times": [0.0], "gp_t": [(0, 0, 0)]}}, frame=None
    )
    with pytest.raises(bpp.PairError, match="mirrored"):
        bpp.open_inputs(g, chars[1], chars[2])


def test_mirrored_meta_refused(chars, tmp_path):
    f = tmp_path / "meta.json"
    f.write_text(json.dumps({"pairs": []}))
    with pytest.raises(bpp.PairError, match="coordinate_frame"):
        bpp.open_inputs(chars[0], chars[1], str(f))


def test_no_meta(tmp_path):
    g = write_char(tmp_path / "a.glb", {"X": {"times": [0.0], "gp_t": [(0, 0, 0)]}})
    assert bpp.find_meta(g) is None
    with pytest.raises(bpp.PairError, match="no anim_meta.json"):
        bpp.open_inputs(g, g)


def test_glb_without_motion_root(tmp_path):
    g = write_char(tmp_path / "a.glb", {"X": {"times": [0.0], "gp_t": [(0, 0, 0)]}})
    r = bpp.GlbReader(g)
    del r.doc["skins"][0]["extras"]["watchmen"]["motion_root_joint"]
    with pytest.raises(bpp.PairError, match="motion_root_joint"):
        r.motion_root_node()


# --------------------------------------------------------------------------------------
# Joints (the check) and the command line
# --------------------------------------------------------------------------------------


def test_skeleton_composes_the_hierarchy(tmp_path):
    g = write_char(
        tmp_path / "s.glb",
        {
            "X": {
                "times": [0.0, 1.0],
                "gp_t": [(0, 1, 0)] * 2,
                "pelvis_t": [(0, 0.1, 0), (0, 0.3, 0)],
            }
        },
    )
    r = bpp.GlbReader(g)
    r.doc["nodes"][1]["rotation"] = list(quat_y(90))  # Bip turned: Pelvis rides on it
    r.doc["nodes"][1]["translation"] = [0.0, 0.0, 1.0]
    r.doc["nodes"][2]["translation"] = [1.0, 0.0, 0.0]
    sk = bpp.Skeleton(r, 0)
    assert sk.motion_root == 3
    w = sk.world(1.0)
    # Pelvis channel (0, 0.3, 0) under Bip at (0, 0, 1) turned 90 deg
    assert close(w[2][0], (0.0, 0.3, 1.0))
    r.doc["animations"][0]["channels"] = r.doc["animations"][0]["channels"][:1]  # rest Pelvis
    w = bpp.Skeleton(r, 0).world(1.0)
    assert close(
        w[2][0], (0.0, 0.0, 0.0), 1e-6
    )  # (1, 0, 0) turned 90 deg -> (0, 0, -1), + (0, 0, 1)


def test_main_lists_and_plans(chars, capsys):
    m, p, meta = chars
    assert bpp.main([m, p]) == 0
    out = capsys.readouterr().out
    assert "2 pairs" in out and "M_clip" in out and "primary" in out
    assert bpp.main([m, p, "--pair", "0", "--fps", "10", "--phases"]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["pair"] == 0 and plan["frame_end"] == 21.0
    assert plan["strips_glb_s"] == {"master": [0.0, 2.0], "partner": [0.0, 2.0]}


def test_main_reports_errors(chars, capsys):
    m, p, _ = chars
    assert bpp.main([m, p, "--pair", "9"]) == 1
    assert "not one these two GLBs" in capsys.readouterr().out
