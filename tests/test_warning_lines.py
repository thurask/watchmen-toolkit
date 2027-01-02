"""Failures that change or drop output are named by a WARNING line (the word the
export batch counts), and the handlers catch only the errors they are meant for.

Synthetic data only.
"""

import json
import os
import struct
import types
import zlib

import pytest

import conftest

from wlib import anim_meta
from wlib import characters_export as ce
from wlib import combat_meta
from wlib import face_export
from wlib import fx_meta
from wlib import gen_data
from wlib import text_assets as ta
from wlib import kapow_props
from wlib import extract_driver
from wlib import extract_log
from wlib import kapow_block
from wlib import obj_mtl
from wlib import sound_meta
from wlib import texture_header
from wlib import texture_sheet

import test_formats_v2 as tf

TEXT_HASH = kapow_props.name_hash("textRes")


@pytest.fixture
def run_log():
    """The lines the extract helpers write through the running extract's log."""
    lines = []
    extract_log._RUN_LOG.append(lines.append)
    yield lines
    extract_log._RUN_LOG.remove(lines.append)


def _warnings(lines):
    return [x for x in lines if "WARNING:" in x]


# ------------------------------------------------------------ kapow_json import
def test_kapow_json_import_failure_keeps_its_reason(monkeypatch):
    conftest.stand_in(monkeypatch, "kapow_json", None)  # import -> ImportError
    extract_driver._kapow_json.cache_clear()
    try:
        assert extract_driver._kapow_json() is None
        assert (
            extract_driver._KAPOW_JSON_ERROR and "kapow_json" in extract_driver._KAPOW_JSON_ERROR[0]
        )
    finally:
        extract_driver._kapow_json.cache_clear()
        extract_driver._KAPOW_JSON_ERROR.clear()


def test_kapow_json_import_failure_names_each_asset_left_raw(tmp_path, monkeypatch, capsys):
    import test_text_assets as tt

    files = tt.loose_tree(tmp_path)
    h, s = tf._block([("/x/a.sequence", kapow_props.name_hash("Sequence"), b"\x00" * 16, None)])
    lv = files / "derived_pc" / "levels"
    (lv / "seq.block_h_z").write_bytes(h)
    (lv / "seq.block_s_z").write_bytes(s)
    conftest.stand_in(monkeypatch, "kapow_json", None)
    extract_driver._kapow_json.cache_clear()
    try:
        extract_driver.main([str(files), "-o", str(tmp_path / "o"), "--no-textures", "--no-models"])
    finally:
        extract_driver._kapow_json.cache_clear()
        extract_driver._KAPOW_JSON_ERROR.clear()
    out = capsys.readouterr()
    assert "WARNING: sequence /x/a.sequence: not decoded: kapow_json not importable" in (
        out.out + out.err
    )


# ------------------------------------------------------- property bag record cap
def _bag(records, rs=20):
    name = b"Sound"
    salt = 0x1234ABCD
    tag_off = 12 if rs == 20 else 8
    out = struct.pack("<I", len(name)) + name + struct.pack("<I", 0x2D)
    for i in range(records):
        rec = bytearray(rs)
        struct.pack_into("<I", rec, 0, salt)
        struct.pack_into("<I", rec, 4, i + 1)
        struct.pack_into("<I", rec, tag_off, 1)
        out += bytes(rec)
    return out + b"\xee" * 8


def test_prop_walk_names_a_bag_longer_than_its_cap(run_log):
    cap = kapow_block._PROP_WALK_CAP
    start = 4 + len(b"Sound") + 4
    # at the cap exactly: nothing to say
    assert kapow_block.prop_walk(_bag(cap)) == (start + cap * 20, 20)
    assert not _warnings(run_log)
    # past it: the same offset as before, and one line per distinct header
    long_bag = _bag(cap + 6)
    assert kapow_block.prop_walk(long_bag) == (start + cap * 20, 20)
    kapow_block.prop_walk(long_bag)
    got = _warnings(run_log)
    assert len(got) == 1 and "Sound header" in got[0] and "more than %d" % cap in got[0]


# ---------------------------------------------------------------- text assets
def _zblock(menus):
    return tf._block(
        [("/main.bmp", tf._TEX, b"MAIN", None)],
        [("/Localize/T_uk.txt", TEXT_HASH, menus, None)],
    )


def test_text_blob_that_does_not_inflate_is_named():
    good = [zlib.compress(ta.build_textres([("K", "v%d" % i)])) for i in range(6)]
    lines = []
    got = ta.block_text_assets(_zblock(good)[0], lines.append)
    assert not lines and ta.parse_textres(got[0][3][2]) == [("K", "v2")]
    bad = list(good)
    bad[3] = b"\x78\x9c" + b"\xff" * 12
    got = ta.block_text_assets(_zblock(bad)[0], lines.append)
    assert got[0][3][3] == bad[3]  # kept as stored, as before
    assert len(lines) == 1 and "WARNING: text /Localize/T_uk.txt (language slot 3)" in lines[0]


def test_text_asset_stored_twice_with_other_bytes_is_named(tmp_path):
    one = [zlib.compress(ta.build_textres([("K", "a")]))] * 6
    two = [zlib.compress(ta.build_textres([("K", "b")]))] * 6
    lines = []
    w = ta.TextWriter(tmp_path, lines.append)
    w.add_block(_zblock(one)[0], "first")
    w.add_block(_zblock(one)[0], "copy")  # the same bytes: nothing to say
    assert not _warnings(lines)
    w.add_block(_zblock(two)[0], "second")
    got = _warnings(lines)
    assert len(got) == 1 and "block second stores other bytes than block copy" in got[0]
    assert ta.parse_textres(w.assets["/Localize/T_uk.txt"]["blobs"][0]) == [("K", "b")]


# --------------------------------------------------------------- face heads
def test_find_heads_names_a_model_it_cannot_parse(tmp_path, capsys):
    d = tmp_path / "extracted" / "art" / "characters" / "x"
    d.mkdir(parents=True)
    (d / "Broken.model").write_bytes(b"\x00" * 40)
    assert face_export.find_heads(str(tmp_path)) == []
    out = capsys.readouterr().out
    assert "WARNING: faces:" in out and "Broken.model not parsed" in out


# ------------------------------------------------------- registered_names.json
def test_registered_names_missing_is_quiet_damaged_is_named(tmp_path, capsys):
    assert gen_data.load_registered_names(str(tmp_path / "none.json"))["names"] == {}
    assert capsys.readouterr().err == ""
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert gen_data.load_registered_names(str(bad))["names"] == {}
    assert "WARNING:" in capsys.readouterr().err
    wrong = tmp_path / "wrong.json"
    h = "%08X" % kapow_props.name_hash("m_good")
    wrong.write_text(
        json.dumps({"names": {h: {"m_good": ["A"], "m_bad": ["A"]}}}), encoding="utf-8"
    )
    got = gen_data.load_registered_names(str(wrong))
    assert list(got["names"].values()) == [{"m_good": ["A"]}]
    assert "1 spelling(s)" in capsys.readouterr().err


def test_shipped_registered_names_drops_nothing(capsys):
    assert gen_data.load_registered_names()["names"]
    assert "WARNING" not in capsys.readouterr().err


# ------------------------------------------------- anim_meta decoration steps
def test_skipped_steps_are_warning_lines_and_still_recorded(monkeypatch):
    def broken(*a, **k):
        raise KeyError("m_broken")

    monkeypatch.setattr(combat_meta, "build", broken)
    said = []
    assert combat_meta.build_or_none("/nonexistent", {}, {}, [], anim_meta, said.append) is None
    assert said and said[-1].startswith(combat_meta.SKIPPED_PREFIX)
    for prefix in (
        combat_meta.SKIPPED_PREFIX,
        fx_meta.SKIPPED_PREFIX,
        anim_meta.FACE_SKIPPED_PREFIX,
    ):
        assert "WARNING:" in prefix
    failed = {}
    anim_meta._block_failed(failed, "combat", "f", said, combat_meta.SKIPPED_PREFIX)
    assert failed["combat"]["status"] == "attempted, failed"
    assert failed["combat"]["reason"] == "KeyError: 'm_broken'"


# ------------------------------------------------------------- sheet.json
def test_read_sheet_json_missing_is_quiet_damaged_is_named(tmp_path, run_log):
    assert texture_sheet.read_sheet_json(tmp_path) == {}
    assert not run_log
    (tmp_path / "sheet.json").write_text("{", encoding="utf-8")
    assert texture_sheet.read_sheet_json(tmp_path) == {}
    assert len(_warnings(run_log)) == 1


def test_texture_alpha_flag_names_a_header_the_reader_refuses(monkeypatch, run_log):
    def refuse(*a, **k):
        raise struct.error("cut")

    monkeypatch.setattr(texture_header, "parse_texture_frames", refuse)
    assert texture_header.texture_alpha_flag(b"\x00" * 64, "<", "T.bmp") is None
    got = _warnings(run_log)
    assert len(got) == 1 and "texture T.bmp: alpha flag not read" in got[0]


def test_alpha_flag_lets_a_code_error_through(monkeypatch):
    def bug(*a, **k):
        raise TypeError("a bug, not bad data")

    monkeypatch.setattr(texture_header, "parse_texture_frames", bug)
    with pytest.raises(TypeError):
        texture_header.texture_alpha_flag(b"\x00" * 64)


# ------------------------------------------------------------- fx particles
def test_particle_facts_names_a_file_it_cannot_read(tmp_path, capsys):
    assert fx_meta.particle_facts(str(tmp_path / "gone.particle")) is None
    assert "WARNING: fx_meta: particle" in capsys.readouterr().out


def test_anim_meta_skip_is_a_warning_line(monkeypatch, tmp_path, capsys):
    def boom(*a, **k):
        raise ValueError("no clips")

    monkeypatch.setattr(anim_meta, "find_class_fragments", lambda extract_out: ["x"])
    monkeypatch.setattr(anim_meta, "build", boom)
    assert ce.animation_meta(str(tmp_path), str(tmp_path / "out")) is None
    out = capsys.readouterr().out
    assert "anim_meta: skipped (ValueError: no clips)" in out
    assert extract_log.is_warning_line(out)


def test_unread_body_classes_are_a_warning_line(monkeypatch):
    def boom(db):
        raise ValueError("no class fragments")

    said = []
    monkeypatch.setattr(sound_meta, "_body_classes", boom)
    sound_meta._characters(types.SimpleNamespace(log=said.append), [], {})
    assert len(said) == 1 and "body classes not read (ValueError: no class fragments)" in said[0]
    assert extract_log.is_warning_line(said[0])


def test_failed_fx_tables_are_recorded_as_a_failed_block():
    failed = {}
    out = {"fx_format": fx_meta.FORMAT, "fx": {"format": fx_meta.FORMAT, "error": "boom"}}
    anim_meta.fx_tables_failed(out, failed, fx_meta.FORMAT)
    assert failed["fx"] == {
        "format": fx_meta.FORMAT,
        "status": "attempted, effect tables failed",
        "reason": "boom",
    }
    assert ce.anim_meta_failures({anim_meta.BUILD_FAILED_KEY: failed}) == [
        "fx: attempted, effect tables failed: boom"
    ]
    fine = {}
    anim_meta.fx_tables_failed({"fx": {"format": fx_meta.FORMAT}}, fine, fx_meta.FORMAT)
    assert fine == {}
    kept = {"fx": {"reason": "skipped whole"}}  # the whole block failed: that entry stays
    anim_meta.fx_tables_failed(out, kept, fx_meta.FORMAT)
    assert kept == {"fx": {"reason": "skipped whole"}}


def test_first_language_rows_of_a_table_outside_the_known_languages():
    rows = [("key", "text")]
    assert ta.first_language_rows({"xx": rows}) is rows
    assert ta.first_language_rows({"xx": [], ta.LANGUAGE_CODES[0]: rows}) is rows
    assert ta.first_language_rows({}) is None


def test_spec_txt_that_does_not_hold_numbers_is_a_warning_line(tmp_path, capsys):
    (tmp_path / "spec.txt").write_text("12.5 0.5")
    assert obj_mtl.read_spec_txt(tmp_path) == (12.5, 0.5)
    (tmp_path / "spec.txt").write_text("7")
    assert obj_mtl.read_spec_txt(tmp_path) == (7.0, None)
    assert capsys.readouterr().out == ""
    (tmp_path / "spec.txt").write_text("abc")
    assert obj_mtl.read_spec_txt(tmp_path) == (None, None)
    assert extract_log.is_warning_line(capsys.readouterr().out)
    (tmp_path / "bare").mkdir()
    assert obj_mtl.read_spec_txt(tmp_path / "bare") == (None, None)
    assert capsys.readouterr().out == ""


def test_a_code_error_while_reading_spec_txt_is_not_swallowed(tmp_path, monkeypatch):
    def boom(self, *a, **k):
        raise RuntimeError("bug")

    (tmp_path / "spec.txt").write_text("1 2")
    monkeypatch.setattr(obj_mtl.Path, "read_text", boom)
    with pytest.raises(RuntimeError):
        obj_mtl.read_spec_txt(tmp_path)


def test_find_heads_takes_a_model_whatever_the_case_of_its_extension(tmp_path, monkeypatch):
    from wlib import parse_model_nodes

    d = tmp_path / "extracted" / "art" / "characters" / "x"
    d.mkdir(parents=True)
    (d / "Head_A.MODEL").write_bytes(b"x")
    (d / "Head_B.model").write_bytes(b"x")
    monkeypatch.setattr(parse_model_nodes, "parse", lambda data: (["Jaw", "LowerLip"], 0, 0, 0))
    heads = face_export.find_heads(str(tmp_path))
    assert sorted(os.path.basename(h) for h in heads) == ["Head_A", "Head_B"]


def test_a_failed_jiggle_is_a_warning_line(monkeypatch, capsys):
    from wlib import jiggle_d6
    import numpy as np

    def boom(*a, **k):
        raise ValueError("bad bind")

    monkeypatch.setattr(jiggle_d6, "apply_jiggle", boom)
    monkeypatch.setattr(ce, "clip_loops", lambda meta, nm: False)
    run = types.SimpleNamespace(jiggle_model=None, meta=None, world=None)
    pal = np.zeros((2, 1, 3, 4), np.float32)
    anims = [("clip_a", pal, 30.0), ("clip_b", pal, 30.0)]
    # the bind pose fails too, so the whole skeleton does: one line, the rest is not tried
    assert ce._jiggle_anims(run, anims, [0, 1], "bind.npz", "", False) == (["clip_a"], True)
    out = capsys.readouterr().out
    assert "jiggle: clip_a failed (ValueError: bad bind)" in out and "clip_b" not in out
    assert extract_log.is_warning_line(out)
    # the bind pose solves, the clips do not: one line per clip, each is tried
    monkeypatch.setattr(ce, "_skeleton_jiggles", lambda run, bind, bones: True)
    want = (["clip_a", "clip_b"], False)
    assert ce._jiggle_anims(run, anims, [0, 1], "bind.npz", "", False) == want
    out = capsys.readouterr().out
    assert out.count("WARNING: jiggle:") == 2 and "clip_b not jiggled" in out
