"""The clip a slot plays, the partner's height in a pair, and the scan counters.

    slot      AnimSlot targetAnimation against the editor caption, in every reader
    height    placement.partner_height_offset_m: marker, default offset, a partner keyed at
              another height, both frames, no dependence on t, the Blender placer
    sidecar   sound_meta.json follows a rebuilt anim_meta.json
    counters  the descriptor-scan line of extract / characters / faces

Synthetic fragments and clips only."""

import json
import os
import types

import pytest

import anim_meta as am
import anim_state_machine as asm
import blender_place_pair as bpp
import extract_log
import face_rule
import model_mesh
import test_anim_meta as ta

BLEND_CAPTION = "{pos %s, %s.animation}"


def _slot(caption, **props):
    n = asm.Node("s", asm.CLS_SLOT, caption)
    n.props = props
    return n


def _target(clip):
    return "/Animation/%s/COM/%s.animation" % (clip.split("_")[0], clip)


# ------------------------------------------------------------------ the slot
@pytest.mark.parametrize(
    "caption,props,clip,caption_says",
    [
        ("{RSH_a.animation}", {"targetAnimation": _target("RSH_b")}, "RSH_b", (None, "RSH_a")),
        ("{RSH_a.animation}", {}, "RSH_a", (None, "RSH_a")),
        ("{RSH_a.animation}", {"targetAnimation": ""}, "RSH_a", (None, "RSH_a")),
        ("{pos 0.75, RSH_a.animation}", {}, "RSH_a", (0.75, "RSH_a")),
        ("{pos 1, RSH_a.animation}", {"targetAnimation": _target("RSH_b")}, "RSH_b", (1, "RSH_a")),
        ("{pos -1e-1, RSH_a}", {"targetAnimation": "RSH_b"}, "RSH_b", (-0.1, "RSH_a")),
        ("", {"targetAnimation": "\\Animation\\RSH\\RSH_b.Animation"}, "RSH_b", (None, "")),
        (None, {}, "", (None, "")),
    ],
)
def test_the_clip_of_a_slot_is_its_target_animation(caption, props, clip, caption_says):
    s = _slot(caption, **props)
    assert asm.slot_clip(s) == clip
    assert asm.slot_caption(s) == caption_says


def _one_state(*slots, **props):
    """A state with one blend that holds `slots`."""
    st = asm.Node("st", asm.CLS_STATE, "State")
    st.props = props
    b = asm.Node("b", asm.CLS_BLEND, "{MOTION_LAYER_1}")
    b.parent = st
    st.children.append(b)
    for s in slots:
        s.parent = b
        b.children.append(s)
    return st


def test_every_reader_takes_the_same_clip():
    st = _one_state(_slot("{RSH_a.animation}", targetAnimation=_target("RSH_b")))
    (row,) = am.state_record(st)["clips"]
    assert row["clip"] == "RSH_b" and am.state_record(st)["main_clip"] == "RSH_b"
    assert face_rule.state_clips(st) == ["RSH_b"]
    # the interpreter keys its weights by the asset, here through its page stack
    it = asm.Interpreter.__new__(asm.Interpreter)
    it._slot_pos_weights = lambda blend, slots: [1.0]
    it._layer_weight = lambda blend: 1.0
    page = types.SimpleNamespace(blend=1.0, slots=lambda: [(st.children[0], x) for x in slots])
    slots = st.children[0].children
    assert it._stack_weights([page], {}) == {_target("RSH_b"): 1.0}
    slots = [_slot("{RSH_a.animation}")]
    assert it._stack_weights([page], {}) == {"RSH_a": 1.0}


def test_a_caption_that_differs_is_kept_and_one_that_agrees_is_not():
    st = _one_state(
        _slot("{RSH_a.animation}", targetAnimation=_target("RSH_b")),
        _slot("{RSH_C.animation}", targetAnimation=_target("RSH_c")),  # letter case only
        _slot("{RSH_d.animation}"),
    )
    a, c, d = am.state_record(st)["clips"]
    assert (a["clip"], a["caption_clip"]) == ("RSH_b", "RSH_a")
    assert c["clip"] == "RSH_c" and "caption_clip" not in c
    assert d["clip"] == "RSH_d" and "caption_clip" not in d


def test_a_blend_slot_keeps_its_position():
    st = _one_state(
        _slot(BLEND_CAPTION % (0, "RSH_a"), m_nparentblendposition=0.0),
        _slot(
            BLEND_CAPTION % (1, "RSH_a"),
            m_nparentblendposition=1.0,
            targetAnimation=_target("RSH_2H_a"),
        ),
        _slot(BLEND_CAPTION % (0.5, "RSH_a"), targetAnimation=_target("RSH_a")),
    )
    rows = am.state_record(st)["clips"]
    assert [(r["clip"], r["blend_position"]) for r in rows] == [
        ("RSH_a", 0.0),
        ("RSH_2H_a", 1.0),
        ("RSH_a", 0.5),  # no stored position: the caption's
    ]
    assert [r.get("caption_clip") for r in rows] == [None, "RSH_a", None]


@pytest.fixture
def stale(tmp_path):
    """`ta.extract` in short: a master whose caption names another shipped clip."""
    h = ta.Frag()
    g = h.add("AnimationStateGroupWM", "FinishingMovesGroup")
    h.state("Finish_move_G", g, "NTO_COM_ATT_finish_EN1_B", m_imasterof=8, m_tislooping=False)
    slot = next(n for n in h.nodes if h.cls["str_" + n["id"]] == ["AnimationSlotWM(Node)"])
    slot["props"].append(["targetAnimation", "x", _target("NTO_COM_ATT_finish_EN4_G")])
    h.write(tmp_path, "NiteOwl")
    e = ta.Frag()
    root = e.add("AnimationClassWM", "Enemy04AnimationClass", m_ianimationmodeltype=ta.ENEMY_04)
    sl = e.add("Folder", "SlaveStates", root)
    grp = e.add("AnimationStateGroupWM", "Victim_08", sl, m_istategroupid=8)
    e.state("Finished_G", grp, "EN4_COM_DMG_finish_NTO_G")
    e.write(tmp_path, "Enemy04")
    marker = ((0.1, -0.042, 1.5), (0.1, -0.042, 1.0))
    ta.write_clip(tmp_path, "NTO_COM_ATT_finish_EN1_B", ((0, 1, 0), (0, 1, 1)), marker)
    ta.write_clip(
        tmp_path, "NTO_COM_ATT_finish_EN4_G", ((0, 1, 0), (0, 1, 1)), marker, duration=1.2
    )
    ta.write_clip(
        tmp_path, "EN4_COM_DMG_finish_NTO_G", ((-0.1, 0.981, -1), (0, 0.981, -2)), duration=1.2
    )
    return tmp_path


@pytest.mark.parametrize("frame,x", [("true", -0.1), ("mirrored", 0.1)])
def test_the_table_follows_the_target_in_both_frames(stale, frame, x):
    m = am.build(str(stale), frame=frame)
    (p,) = m["pairs"]
    assert p["master_clip"] == "NTO_COM_ATT_finish_EN4_G" and p["same_duration"] is True
    assert [u["state"] for u in m["clips"]["NTO_COM_ATT_finish_EN4_G"]["used_by"]] == [
        "Finish_move_G"
    ]
    assert m["clips"]["NTO_COM_ATT_finish_EN1_B"]["used_by"] == []
    # the height is up in either frame: x is reflected, y is not
    assert p["placement"]["partner_start_xz"] == [pytest.approx(x), 1.5]
    assert p["placement"]["partner_height_offset_m"] == pytest.approx(-0.042 + 1.0 - 0.981)


# ---------------------------------------------------------------- the height
@pytest.mark.parametrize(
    "interact,partner_y,want",
    [
        ((0.0, 0.0, 1.5), 1.0, 0.0),
        ((0.0, -0.042, 1.35), 1.0, -0.042),  # an offset marker
        ((0.0, 0.0, 0.0), 1.0, 0.04),  # exactly zero: the engine's default offset
        (None, 1.0, 0.04),  # no interact track
        ((0.0, 0.0, 1.4), 0.981, 0.019),  # the partner keyed at another height
        ((0.0, 0.0, 0.0), 0.981, 0.059),
    ],
)
def test_partner_height_offset(interact, partner_y, want):
    m, v = ta._facts((0, 1, 0), interact), ta._facts((0, partner_y, -1.4))
    pl = am.placement(m, v)
    assert pl["partner_height_offset_m"] == pytest.approx(want, abs=1e-9)
    # reflecting x leaves it alone
    assert (
        am.reflect_placement(dict(pl))["partner_height_offset_m"] == pl["partner_height_offset_m"]
    )


def test_the_height_offset_is_never_minus_zero():
    pl = am.placement(ta._facts((0, 1, 0), (0, -0.0, 1.5)), ta._facts((0, 1.0, -1.5)))
    assert json.dumps(pl["partner_height_offset_m"]) == "0.0"


def test_the_height_offset_does_not_depend_on_t():
    """The engine's node height against "own height" while both tracks climb:
    node_m(t) + I0.y - (GP_m(t) - GP_m(0)) + (GP_p(t) - GP_p(0)), node_m(t) = GP_m(t)."""
    gm, gp, i0 = [1.0, 1.3, 0.7], [0.981, 1.1, 1.6], -0.042
    pl = am.placement(ta._facts((0, gm[0], 0), (0, i0, 1.5)), ta._facts((0, gp[0], -1.5)))
    for m, p in zip(gm, gp, strict=True):
        engine = m + i0 - (m - gm[0]) + (p - gp[0])
        assert engine - p == pytest.approx(pl["partner_height_offset_m"], abs=1e-9)


def test_the_contact_check_uses_the_height():
    seen = []

    def contact(*a):
        seen.append(a[2:])
        return {"closest_m": 0.1, "closest_playpos": 0.5}

    m, v = ta._facts((0, 1, 0), (0, -0.042, 1.5)), ta._facts((0, 1, -1.5))
    m["file"], v["file"] = "m", "v"
    pl, _ct = am._pair_placement(contact, m, v, "M", print)
    assert seen == [(pl["partner_origin_shift_xz"], pl["partner_yaw_deg"], -0.042)]


def test_the_blender_placer_applies_the_height():
    keys = ([0.0, 1.0], [(0.0, 0.981, -1.4), (0.0, 1.181, -1.0)], "LINEAR")
    tr = bpp.Track({"translation": keys}, ((0, 0, 0), (0, 0, 0, 1)))
    plc = {"partner_start_xz": [0.0, 1.4], "partner_yaw_deg": 180.0}
    for g in (0.0, 0.5, 1.0):
        own = bpp.partner_node(plc, tr, g, tr.first())
        up = bpp.partner_node(plc | {"partner_height_offset_m": 0.019}, tr, g, tr.first())
        assert up[0][1] - own[0][1] == pytest.approx(0.019)
        assert (up[0][0], up[0][2], up[1]) == (own[0][0], own[0][2], own[1])


# --------------------------------------------------------------- the sidecar
def test_sound_meta_is_written_again_after_the_animation_table(tmp_path, monkeypatch):
    import sound_meta
    import watchmen

    built = []

    def build(ex, anim=None):
        built.append(anim)
        return {"format": sound_meta.FORMAT, "definitions": {"a": 1}}

    monkeypatch.setattr(sound_meta, "build", build)
    monkeypatch.setattr(sound_meta, "summary", lambda m: "")
    am_path, path = tmp_path / "anim_meta.json", tmp_path / "sound_meta.json"
    am_path.write_text("{}")
    watchmen.write_sound_meta("ex", str(tmp_path))
    t = os.path.getmtime(path)
    os.utime(am_path, (t - 5, t - 5))
    watchmen.write_sound_meta("ex", str(tmp_path))
    assert len(built) == 1  # newer than the table: kept
    os.utime(am_path, (t + 5, t + 5))
    watchmen.write_sound_meta("ex", str(tmp_path))
    assert len(built) == 2


# -------------------------------------------------------------- the counters
def test_scan_line_counts_and_starts_again():
    extract_log.scan_line()
    model_mesh.find_descriptors(b"\0" * 64)
    model_mesh.find_descriptors(b"\0" * 64)
    extract_log.count(extract_log.SCAN_PAIRING)
    extract_log.count(extract_log.SCAN_META)
    line = extract_log.scan_line()
    assert "find_descriptors 2 (1 to pair buffers the header lists, 1 as fallback)" in line
    assert "buffers found by scan 0, model_meta_scanned 1" in line
    assert "find_descriptors 0 (0 to pair" in extract_log.scan_line()
