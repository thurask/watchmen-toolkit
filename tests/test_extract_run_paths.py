"""`extract` (ExtractRun.blocks and the passes after it) on one synthetic archive,
pinned to its output as it stands (`tests/data/extract_run_paths.json`, see
`pin_golden`): every file written, and the log, under the switches a six-set
export does not use (`--no-extract-all`, `--limit`, `--language`, `--no-files`,
`--smpl-loops`, no textures / models / audio, no `--glb`), the block cache off,
and `kapow_json` missing.

The archive holds, in three block pairs, a broken block, two standalone pairs
and a loose music stream: textures (DXT1 + BC5, DXT3), a skinned model (scan
path) and a rigid one (header path), a model and a texture whose copy in a
second block repeats it under another letter case, a texture whose second copy
has other bytes, a texture with no stream, a model with an empty stream, PCM
and MS-ADPCM sounds, a fragment, a clip, a kind nothing decodes, the misc JSON
kinds (font, scene, terrain, terrain colouring, detail mesh, a broken font),
a standalone model and texture.  Builders are those of test_extract_end_to_end and the
modules it names; no game file is read.
"""

import os
import zlib

import pytest

import extract_driver
import model_mesh
import pin_golden
import skeleton_records
import test_audio_v2 as ta
import test_formats_v2 as tf
import test_fullextract as tfe
import test_parser_fields as tp1
import test_part1_streams_and_records as tpp
import test_part1_model_header as tm
import test_raw_formats as pr
import test_skin_slots_and_material_pairing as tv
import test_adpcm_and_ogg as tva
import test_extract_end_to_end as e2e
from conftest import build_clip_header, class_name_record

TABLE = pin_golden.Table("extract_run_paths")
PC_STANDALONE = (0xEFD1E8BB).to_bytes(4, "little") + (1).to_bytes(4, "little")


def _textures():
    crate = tf._tex_header(
        [({0: tf._tex_desc(8, 8, 5, 1), 1: tf._tex_desc(8, 8, 9, 1)}, "/data/art/x/Crate.bmp")]
    )
    glass = tf._tex_header([({0: tf._tex_desc(8, 8, 6, 1, alpha=1)}, "/data/art/x/Glass.bmp")])
    crate_px = e2e._dxt1(e2e.RED, 4) + e2e._bc5(200, 60, 4)
    return crate, crate_px, glass


def _archive(tmp_path):
    crate, crate_px, glass = _textures()
    mh, ms = tv.skinned_model("<", [(i % 5, 0, 0, 0) for i in range(8)])
    sh, ss = tm.build("<", "part2")

    a = e2e._Block()
    a.add("/art/x/Crate.bmp", "Texture", crate, crate_px)
    a.add("/art/x/Glass.bmp", "Texture", glass, e2e._dxt3(0x8, e2e.BLUE, 4))
    a.add("/art/x/NoStream.bmp", "Texture", glass)
    a.add("/art/chars/Body.model", "modelRes", class_name_record("<") + mh, ms)
    a.add("/art/props/Crate.model", "modelRes", sh, ss)
    a.add("/art/props/Empty.model", "modelRes", sh, b"")
    a.add("/sounds/sfx/Beep.wav", "sound", ta.sound_header(ch=1, rate=22050, data=ta.ramp(64, 1)))
    a.add(
        "/sounds/sfx/Hit.wav", "sound", tva._adpcm_sound(tva._block(0, 16, 10, 5, [1, 2] * 25), 52)
    )
    a.add("/fragments/Crate.fragment", "fragment", tfe._fragment(tfe._inst(0x10, "Crate_01")))
    a.add("/Animation/EN4/EN4_Idle.animation", "animation", build_clip_header(4, 0.1))
    a.add("/art/x/Thing.newkind", "newkind", b"\x01\x02\x03\x04" * 5)

    b = e2e._Block()
    b.add("/art/x/crate.bmp", "Texture", crate, crate_px)  # repeat, other letter case
    b.add("/art/props/crate.model", "modelRes", sh, ss)  # repeat
    b.add("/art/x/Glass.bmp", "Texture", glass, e2e._dxt3(0x4, e2e.GREEN, 4))  # other bytes

    ah, as_ = a.halves()
    bh, bs = b.halves()
    ch_entries, cs = pr._block_parts()
    lh, lh_stream = tf._lod_model()
    music, _packets = ta.pc_stream(1)
    return tp1._naz(
        tmp_path,
        [
            ("Levels/A/A.block_h_z", ah, 0),
            ("Levels/A/A.block_s_z", as_, 0),
            ("Levels/B/B.block_h_z", bh, 0),
            ("Levels/B/B.block_s_z", bs, 0),
            ("Levels/C/C.block_h_z", tpp._block(ch_entries), 0),
            ("Levels/C/C.block_s_z", cs, 0),
            ("Levels/D/D.block_h_z", b"\x00not a block" * 4, 0),
            ("Levels/D/D.block_s_z", b"", 0),
            ("art/unit/unit_box.modelres_h_z", PC_STANDALONE + zlib.compress(lh), 0),
            ("art/unit/unit_box.modelres_s_z", zlib.compress(lh_stream), 0),
            ("art/unit/Flat.texture_h_z", PC_STANDALONE + zlib.compress(glass), 0),
            ("art/unit/Flat.texture_s_z", zlib.compress(e2e._dxt3(0x2, e2e.RED, 4)), 0),
            ("sounds/music/Song_track0.mediastream_s", music, 0),
        ],
    )


#: case -> extra arguments of `extract`
CASES = {
    "default": [],
    "glb": ["--glb"],
    "glb_no_extract_all": ["--glb", "--no-extract-all"],
    "glb_no_files": ["--glb", "--no-files"],
    "limit": ["--limit", "5"],
    "language": ["--language", "1"],
    "smpl_loops": ["--smpl-loops"],
    "no_textures_models_audio": ["--no-textures", "--no-models", "--no-audio"],
}


@pytest.fixture
def clean(monkeypatch):
    for k in [k for k in os.environ if k.startswith("WATCHMEN_")]:
        monkeypatch.delenv(k)
    monkeypatch.setattr(model_mesh, "CONSOLE_PLATFORM", None)
    # a process-wide count, logged at the next skeleton pass: none left from another test
    fresh = {"headers": 0, "nonfinite_windows": 0, "first": None}
    monkeypatch.setattr(skeleton_records, "SCAN_STATS", fresh)
    return monkeypatch


def _run(tmp_path, capsys, case, args):
    naz = _archive(tmp_path)
    out = tmp_path / "out"
    rc = extract_driver.main([str(naz), "-o", str(out)] + args)
    io_ = capsys.readouterr()
    snap = {"return": rc, "log": io_.out.splitlines(), "stderr": io_.err.splitlines()}
    # the log names output folders: one separator on every platform
    snap = pin_golden.scrub(snap, tmp_path)
    snap = {k: [x.replace("\\", "/") for x in v] if k != "return" else v for k, v in snap.items()}
    # files/ holds the archive entries as stored: the zlib build that made the
    # synthetic archive decides their bytes, so only their names are pinned
    snap["files"] = pin_golden.files(out, names_only=("files",))
    TABLE.check(case, snap)


@pytest.mark.parametrize("case", sorted(CASES))
def test_extract_output_is_pinned(case, tmp_path, capsys, clean):
    _run(tmp_path, capsys, case, CASES[case])


def test_extract_output_without_the_block_cache_is_pinned(tmp_path, capsys, clean):
    clean.setattr(extract_driver, "BLOCK_CACHE_BYTES", 0)
    _run(tmp_path, capsys, "glb_block_cache_off", ["--glb"])


def test_extract_output_without_kapow_json_is_pinned(tmp_path, capsys, clean):
    clean.setattr(extract_driver, "_kapow_json", lambda: None)
    clean.setattr(extract_driver, "_KAPOW_JSON_ERROR", ["ImportError: not importable here"])
    _run(tmp_path, capsys, "kapow_json_missing", [])


def test_the_archive_reaches_every_branch(tmp_path, capsys, clean):
    """The fixture is what the pinned cases rely on: the broken block, both
    standalone pairs, the repeats, the variant and the stream-less copies show
    in the log."""
    extract_driver.main([str(_archive(tmp_path)), "-o", str(tmp_path / "out"), "--glb"])
    log = capsys.readouterr().out
    assert "D.block" in log and "parse failed" in log
    assert "unit_box" in log and "Flat.texture" in log
    assert "NoStream.bmp" in log and "Empty.model" in log
    assert "raw only" in log and ".newkind 1" in log
