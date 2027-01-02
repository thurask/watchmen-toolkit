"""What `extract`, `all` and `text` return when something could not be read or
written, the strict reads of a block directory and of an archive entry, the
WARNING of a fragment scan, and three small command-line fixes.

Synthetic data only.
"""

import os
import struct
import types
import zlib

import pytest

import blender_place_pair as bpp
from wlib import combat_meta
from wlib import extract_driver
from wlib import fx_meta
from wlib import kapow_block
from wlib import model_export
from wlib import naz_archive
from wlib import rig_glb
from wlib import script_database as sd
from wlib import sound_meta
from wlib import text_assets
from wlib import cli as watchmen

import test_formats_v2 as tf
import test_parser_fields as tp1
import test_part1_streams_and_records as tpp
import test_part1_model_header as tm
import test_script_database as tsd
import test_text_assets as tt
import test_extract_end_to_end as e2e
from wlib import run_options

PC_STANDALONE = (0xEFD1E8BB).to_bytes(4, "little") + (1).to_bytes(4, "little")
GARBAGE = b"\xff\xfe\xfd\xfc not deflate"
QUIET = ["--no-text", "--no-nav"]


def _texture():
    return tf._tex_header([({0: tf._tex_desc(8, 8, 6, 1, alpha=1)}, "/data/art/x/Glass.bmp")])


def _run(naz, out, capsys, *args):
    """-> (exit code, stdout + stderr) of one `extract`."""
    capsys.readouterr()
    rc = extract_driver.main([str(naz), "-o", str(out), *QUIET, *args])
    got = capsys.readouterr()
    return rc, got.out + got.err


def _summary(log, tag):
    return [x for x in log.splitlines() if x.startswith("  ! %-10s:" % tag)]


# ------------------------------------------------------------ halves not read (T01)
def _halves():
    a, b = e2e._Block(), e2e._Block()
    a.add("/art/x/A.bmp", "Texture", _texture(), e2e._dxt3(0x8, e2e.BLUE, 4))
    b.add("/art/x/B.bmp", "Texture", _texture(), e2e._dxt3(0x4, e2e.RED, 4))
    lh, ls = tf._lod_model()
    return {
        "Levels/A/A.block_h_z": a.halves()[0],
        "Levels/A/A.block_s_z": a.halves()[1],
        "Levels/B/B.block_h_z": b.halves()[0],
        "Levels/B/B.block_s_z": b.halves()[1],
        "art/unit/Box.modelres_h_z": PC_STANDALONE + zlib.compress(lh),
        "art/unit/Box.modelres_s_z": zlib.compress(ls),
        "art/unit/Flat.texture_h_z": PC_STANDALONE + zlib.compress(_texture()),
        "art/unit/Flat.texture_s_z": zlib.compress(e2e._dxt3(0x2, e2e.RED, 4)),
    }


@pytest.mark.parametrize("files", [[], ["--no-files"]], ids=["files", "no_files"])
@pytest.mark.parametrize("bad", [None] + [n for n in _halves() if "/A/" not in n])
def test_a_half_that_does_not_read_fails_the_extract(tmp_path, capsys, bad, files):
    naz = tp1._naz(
        tmp_path,
        [(n, GARBAGE if n == bad else d, 8 if n == bad else 0) for n, d in _halves().items()],
    )
    out = tmp_path / "out"
    rc, log = _run(naz, out, capsys, *files)
    assert (out / "extracted" / "art" / "x" / "A.bmp.stream").is_file()  # the run goes on
    if bad is None:
        assert rc == 0 and not _summary(log, "blocks")
        return
    stem = bad[: -len("_h_z")]
    assert rc == 1
    assert _summary(log, "blocks") == [
        "  ! blocks    : 1 not extracted (reason logged above; exit code 1): " + stem
    ]
    if "/B/" in bad:  # nothing of the block, also when only its streams are missing
        assert not list((out / "extracted").rglob("B.bmp*"))


@pytest.mark.parametrize("files", [[], ["--no-files"]], ids=["files", "no_files"])
def test_a_stream_only_file_that_does_not_read_fails_the_extract(tmp_path, capsys, files):
    h, a, _room = tpp._prison()
    naz = tp1._naz(
        tmp_path,
        [
            ("Levels/Prison/Prison.block_h_z", h, 0),
            ("Levels/Prison/Prison.block_s_z", a, 0),
            ("Levels/Prison/Art/PrisonYard.block_s_z", GARBAGE, 8),
        ],
    )
    rc, log = _run(naz, tmp_path / "out", capsys, "--no-textures", "--no-models", *files)
    assert rc == 1
    (line,) = _summary(log, "blocks")
    assert line.endswith("1): Levels/Prison/Art/PrisonYard.block")


# ------------------------------------------------------------------- `text` (T20)
def test_text_returns_1_when_a_block_failed_and_writes_the_rest(tmp_path, capsys):
    h, s = tt.text_block()
    naz = tp1._naz(
        tmp_path,
        [("L/A.block_h_z", h, 0), ("L/A.block_s_z", s, 0), ("L/B.block_h_z", GARBAGE, 8)],
    )
    out = tmp_path / "out"
    assert watchmen.main(["w", "text", str(naz), str(out)]) == 1
    got = capsys.readouterr()
    assert "3 text assets" in got.out and (out / "text" / "index.json").is_file()
    assert "L/B.block_h_z" in got.err
    # every block failed: the failure, not "no text assets"
    naz = tp1._naz(tmp_path, [("L/B.block_h_z", GARBAGE, 8)])
    assert watchmen.main(["w", "text", str(naz), str(tmp_path / "none")]) == 1
    # an archive with no text at all
    h, s = tf._block([("/main.bmp", tf._TEX, b"MAIN", None)])
    naz = tp1._naz(tmp_path, [("L/A.block_h_z", h, 0)])
    assert watchmen.main(["w", "text", str(naz), str(tmp_path / "none")]) == 2
    assert text_assets.extract_text(str(naz), str(tmp_path / "none"), log=lambda *a: None) is None


# -------------------------------------------------------- outputs not written (T09)
def _model_naz(tmp_path):
    b = e2e._Block()
    sh, ss = tm.build("<", "part2")
    b.add("/art/props/Crate.model", "modelRes", sh, ss)
    h, s = b.halves()
    return tp1._naz(tmp_path, [("L/A.block_h_z", h, 0), ("L/A.block_s_z", s, 0)])


def _fail(*a, **k):
    raise OSError(28, "No space left on device")


@pytest.mark.parametrize("what", ["nothing", "glb", "model.json", "names", "rig_glb"])
def test_an_output_not_written_fails_the_extract(tmp_path, capsys, monkeypatch, what):
    naz, out = _model_naz(tmp_path), tmp_path / "out"
    want = None
    if what == "glb":
        monkeypatch.setattr(rig_glb, "build_rigged_glb", _fail)
        want = "Crate.model.glb"
    elif what == "model.json":  # a folder stands where the file goes
        (out / "models" / "art" / "props" / "Crate.model.model.json").mkdir(parents=True)
        want = "Crate.model.model.json"
    elif what == "names":
        (out / "_canonical_names.json").mkdir(parents=True)
        want = "_canonical_names.json"
    elif what == "rig_glb":

        def no_module(*a):
            raise ImportError("no rig_glb")

        monkeypatch.setattr(model_export, "glb_options", no_module)
        want = "model GLBs (rig_glb not importable)"
    rc, log = _run(naz, out, capsys, "--glb")
    lines = _summary(log, "outputs")
    if want is None:
        assert rc == 0 and not lines
        assert list((out / "models").rglob("Crate.model.glb"))
    else:
        assert rc == 1 and not _summary(log, "blocks")
        assert lines == [
            "  ! outputs   : 1 not written (reason logged above; exit code 1): " + want
        ]


def test_a_model_without_a_glb_by_design_is_not_a_failure(tmp_path, capsys):
    rc, log = _run(_model_naz(tmp_path), tmp_path / "out", capsys, "--glb", "--no-vertex-attrs")
    assert rc == 0 and "note: no GLB for 1 model(s)" in log


@pytest.mark.parametrize("what", ["nothing", "output", "block"])
def test_all_goes_on_after_an_output_and_stops_after_a_block(tmp_path, capsys, monkeypatch, what):
    if what == "block":
        naz = tp1._naz(tmp_path, [("L/B.block_h_z", GARBAGE, 8)])
    else:
        naz = _model_naz(tmp_path)
    if what == "output":
        monkeypatch.setattr(rig_glb, "build_rigged_glb", _fail)
    ran = []
    monkeypatch.setattr(watchmen._wl(), "ensure_binds", lambda *a, **k: ran.append("binds"))
    monkeypatch.setattr(watchmen, "run_characters", lambda *a: ran.append("characters") or 0)
    rc = watchmen.main(["w", "all", str(naz), str(tmp_path / "out"), "--glb"])
    capsys.readouterr()
    assert (rc, ran) == {
        "nothing": (0, ["binds", "characters"]),
        "output": (1, ["binds", "characters"]),
        "block": (1, []),
    }[what]


# --------------------------------------------------------- the block directory (T02)
def _directory():
    """-> (block header file, directory size, [end of each record])."""
    main = [("/a.bmp", tf._TEX, b"HDR-A", b"stream-a"), ("/b.pb", 0xA048CB21, b"HDR-B", None)]
    loc = [("/c_uk.bmp", tf._TEX, [b"C%d" % i for i in range(6)], b"stream-c")]
    h, _s = tf._block(main, loc)
    size = struct.unpack_from("<I", h, 332)[0]
    ends, p = [], 0
    for name, _th, _b, stream in main + loc:
        p += 24 + 4 + 4 + len(name) + 1 + 1 + (48 if stream is not None else 0)
        ends.append(p)
    assert ends[-1] == size
    return h, size, ends


def test_a_directory_cut_anywhere_names_the_record():
    h, size, ends = _directory()
    assert len(kapow_block.parse_block_toc(h)[0]) == 3
    for cut in range(size):
        k = next(i for i, e in enumerate(ends) if cut < e)
        at = 400 + ([0] + ends)[k]
        short = bytearray(h)
        struct.pack_into("<I", short, 332, cut)  # the table ends early, the file goes on
        for blob in (bytes(short), h[: 400 + cut]):  # ... or the file ends early
            with pytest.raises(kapow_block.BlockError, match="record %d of 3 at 0x%X" % (k, at)):
                kapow_block.parse_block_toc(blob, order="<")


def test_a_directory_keeps_its_legitimate_shapes():
    h, size, _ends = _directory()
    longer = bytearray(h[: 400 + size] + b"\0" * 32 + h[400 + size :])
    struct.pack_into("<I", longer, 332, size + 32)  # bytes after the last record
    got, start = kapow_block.parse_block_toc(bytes(longer))
    assert [e.name for e in got] == ["/a.bmp", "/b.pb", "/c_uk.bmp"] and start == 400 + size + 32
    assert kapow_block.parse_block_toc(bytes(400), order="<") == ([], 400)  # an empty block


def test_a_localized_count_out_of_range_is_an_error():
    h, _size, _ends = _directory()
    bad = bytearray(h)
    struct.pack_into("<I", bad, 356, 4097)
    with pytest.raises(kapow_block.BlockError, match="4097 localized records .* 0x164"):
        kapow_block.parse_block_toc(bytes(bad))


# --------------------------------------------------------------- archive entries (T03)
def test_a_short_read_of_a_stored_entry_is_an_error(tmp_path):
    p = tmp_path / "x.naz"
    p.write_bytes(b"\0" * 16 + b"abc")
    e = naz_archive.NazEntry("/levels/x.bin", 0, 12, 12, 16)
    with pytest.raises(naz_archive.ArchiveError, match="12 bytes at 0x10, 3 read"):
        naz_archive.naz_read(p, e)


def test_a_payload_that_runs_into_the_directory_is_an_error(tmp_path):
    p = tp1._naz(tmp_path, [("A.bin", b"AAAA", 0), ("B.bin", b"BBBB", 0)])
    a, b = naz_archive.naz_entries(p)
    assert naz_archive.naz_read(p, a) == b"AAAA"
    assert naz_archive.naz_read(p, b) == b"BBBB"  # ends exactly at the directory
    raw = bytearray(p.read_bytes())
    second = raw.index(struct.pack("<I", naz_archive.NAZ_LIST)) + naz_archive._CD + len("A.bin")
    struct.pack_into("<2I", raw, second + 12, 5, 5)  # stored and inflated size: one byte more
    p.write_bytes(raw)
    a, b = naz_archive.naz_entries(p)
    assert naz_archive.naz_read(p, a) == b"AAAA"
    with pytest.raises(naz_archive.ArchiveError, match="B.bin.*past the central directory"):
        naz_archive.naz_read(p, b)


# ---------------------------------------------------------------- direct streams (T04)
def test_a_direct_stream_past_its_file_is_reported_with_its_range(tmp_path, capsys):
    z = zlib.compress(e2e._dxt3(0x8, e2e.BLUE, 4))
    n = len(z)
    h, s = tf._block([("/art/x/A.bmp", tf._TEX, zlib.compress(_texture()), z)])
    one = s[:n]  # language 0 is read: its range ends exactly at the end of the file
    msgs, where, left = [], "0+%d" % n, "%d bytes" % (n - 1)
    ((e, _hd, st),) = kapow_block.extract_block(h, one, report=msgs.append)
    assert st == zlib.decompress(z) and not msgs and e.stream_note is None
    ((e, _hd, st),) = kapow_block.extract_block(h, one[:-1], report=msgs.append)
    assert st is None and len(msgs) == 1
    assert "/art/x/A.bmp" in msgs[0] and where in msgs[0] and left in msgs[0]
    naz = tp1._naz(tmp_path, [("L/A.block_h_z", h, 0), ("L/A.block_s_z", one[:-1], 0)])
    _rc, log = _run(naz, tmp_path / "out", capsys)
    (note,) = [x for x in log.splitlines() if "note: no stream: /art/x/A.bmp" in x]
    assert where in note and left in note and "stream set" not in note
    _rc, log = _run(naz, tmp_path / "quiet", capsys, "--quiet")
    assert where in log


# ---------------------------------------------------------------- fragment scans (T15)
@pytest.mark.parametrize(
    "scan",
    [
        lambda ex: sound_meta.SoundDB(ex).sound_fragments(),
        lambda ex: fx_meta.FxDB(ex).fragments(["EffectBase"]),
        lambda ex: combat_meta.CombatData(ex)._fragments(),
    ],
    ids=["sound_meta", "fx_meta", "combat_meta"],
)
def test_a_fragment_a_scan_cannot_read_is_named(tmp_path, monkeypatch, capsys, scan):
    ex = tmp_path / "extracted" / "TNT"
    ex.mkdir(parents=True)
    (ex / "Fine.fragment").write_bytes(b"nothing of interest" * 2)
    scan(str(tmp_path))
    assert "WARNING" not in capsys.readouterr().out
    real = sound_meta.SoundDB.files

    def files(self):
        out = dict(real(self))
        out["tnt/gone.fragment"] = (str(ex / "Gone.fragment"), "TNT/Gone.fragment")
        return out

    monkeypatch.setattr(sound_meta.SoundDB, "files", files)
    scan(str(tmp_path))
    lines = [x for x in capsys.readouterr().out.splitlines() if "WARNING:" in x]
    assert lines and all("TNT/Gone.fragment" in x for x in lines)


# ------------------------------------------------------------- pair markers (T17)
class _Markers(list):
    def new(self, name, frame):
        self.append(types.SimpleNamespace(name=name, frame=frame))


def test_a_placement_removes_only_its_own_markers():
    m = _Markers()
    for name in ("pair camera", "lighting", "pair goto", "pair anchored", "pair release"):
        m.new(name, frame=1)
    bpp.replace_markers(m, [("goto", 10.4), ("anchored", 20.0)])
    assert [(x.name, x.frame) for x in m] == [
        ("pair camera", 1),
        ("lighting", 1),
        ("pair goto", 10),
        ("pair anchored", 20),
    ]
    bpp.replace_markers(m, [("release", 5)])
    assert [x.name for x in m] == ["pair camera", "lighting", "pair release"]


# ------------------------------------------------------------------- --find (T21)
@pytest.mark.parametrize(
    "tail, rc",
    [
        (["--find"], 2),
        (["--find", "--find", "_ecamera"], 2),
        (["--find", "_ecamera", "--find"], 2),
        (["--find", "_ecamera", "--find", "nothere", "key_40cb4063"], 0),
    ],
)
def test_find_needs_a_value_in_every_group(tmp_path, capsys, tail, rc):
    src = tmp_path / "database.bin"
    src.write_bytes(sd.build(tsd.PROPS, tsd.MSGS))
    assert watchmen.main(["w", "scriptdb", str(src)] + tail) == rc
    assert ("--find needs a hash or a name" in capsys.readouterr().err) == (rc == 2)


# -------------------------------------------------------------- WATCHMEN_* (T08)
@pytest.mark.parametrize("raises", [False, True])
def test_extract_leaves_the_environment_alone(tmp_path, monkeypatch, raises):
    names = ("WATCHMEN_RIG", "WATCHMEN_FRAME", "WATCHMEN_NAMES", "WATCHMEN_JSON_FLOATS")
    for k in names:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("WATCHMEN_FRAME", "true")
    seen = {}

    def run(self):
        seen.update({k: run_options.raw(k) for k in names})
        if raises:
            raise OSError("stop here")
        return 0

    monkeypatch.setattr(extract_driver.ExtractRun, "run", run)
    args = [str(tmp_path), "-o", str(tmp_path / "o"), "--rig", "flat", "--frame", "mirrored"]
    args += ["--names", "stored", "--json-floats", "rounded"]
    if raises:
        with pytest.raises(OSError, match="stop here"):
            extract_driver.main(args)
    else:
        assert extract_driver.main(args) == 0
    assert list(seen.values()) == ["flat", "mirrored", "stored", "rounded"]
    assert [os.environ.get(k) for k in names] == [None, "true", None, None]
