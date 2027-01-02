"""Outputs that would share a path, binds and navigation data taken from the wrong
source, block textures whose size is no multiple of 4, clip names stored twice, and
the exit code of `extract` after an output that was not written.

Synthetic data only.
"""

import itertools
import os

import numpy as np
import pytest

from wlib import audio_decode
from wlib import build_bind_file
from wlib import characters_export as ce
from wlib import clip_index
from wlib import extract_driver
from wlib import extract_paths
from wlib import kapow_json
from wlib import nav_data as nd
from wlib import texture_carve
from wlib import texture_decode as td
from wlib import cli as watchmen
from wlib import watchmenlib as wl
from conftest import write_bytes

import test_exit_status_and_strict_reads as xs
import test_formats_v2 as tf
import test_nav_data as tn
import test_parser_fields as tp1
import test_extract_end_to_end as e2e


# ------------------------------------------------- one output path per asset (T05)
def _place_all(assets):
    log = []
    names = extract_paths.OutputNames(log.append)
    got = {}
    for name, block, data in assets:
        out, status = names.place(name, block, data, None)
        if status != "repeat":
            got[extract_paths.output_key(out)] = data
    return got, log


@pytest.mark.parametrize("order", list(itertools.permutations(range(3))))
def test_a_literal_name_does_not_take_a_generated_one(order):
    assets = [
        ("x.texture", "a", b"1"),
        ("x.texture", "b", b"2"),
        ("x~b.texture", "c", b"3"),
    ]
    got, log = _place_all([assets[i] for i in order])
    assert sorted(got.values()) == [b"1", b"2", b"3"] and log


@pytest.mark.parametrize(
    "a, b", [("d/a:b.bmp", "d/a_b.bmp"), ("d/Nul.bmp", "D/_NUL.bmp"), ("d/x. ", "d/x__")]
)
@pytest.mark.parametrize("flip", [False, True])
def test_two_names_that_are_written_alike_get_two_files(a, b, flip):
    assets = [(a, "one", b"1"), (b, "two", b"2")]
    got, log = _place_all(assets[::-1] if flip else assets)
    assert sorted(got.values()) == [b"1", b"2"]
    assert len(log) == 1 and "has the output path of" in log[0]


def test_the_second_copy_of_a_moved_name_is_a_repeat():
    names = extract_paths.OutputNames()
    names.place("d/a_b.bmp", "one", b"1", None)
    out, status = names.place("d/a:b.bmp", "two", b"2", None)
    assert status == "variant" and out == "d/a:b~two.bmp"
    assert names.place("d/a:b.bmp", "three", b"2", None) == (out, "repeat")


def test_two_archive_entries_with_one_path_are_both_written(tmp_path, capsys):
    naz = tp1._naz(tmp_path, [("d/a:b.txt", b"1", 0), ("d/a_b.txt", b"2", 0)])
    rc, log = xs._run(naz, tmp_path / "out", capsys)
    files = sorted(p.name for p in (tmp_path / "out" / "files" / "d").iterdir())
    assert rc == 0 and files == ["a_b.txt", "a_b.txt~2"]
    assert "files/d/a_b.txt is another entry's path: written as d/a_b.txt~2" in log


# ------------------------------------------------- binds of another source (T06)
@pytest.fixture
def skeletons(tmp_path, monkeypatch):
    """Two extracts (`p2` with a female skeleton, `p1` without); a skeleton header is one
    byte, which the bind is made from."""
    for part, keys in (("p2", ("female", "medium")), ("p1", ("medium",))):
        for k in keys:
            nm = os.path.basename(wl._SKEL_ASSETS[k])
            write_bytes(tmp_path / part / "extracted" / nm, part[1:].encode())
    built = []

    def build(src, template, out):
        v = float(open(src, "rb").read())
        built.append(out)
        np.savez(
            out,
            Rb=np.full((2, 3, 3), v),
            tb=np.zeros((2, 3)),
            tloc=np.zeros((2, 3)),
            par=np.array([-1, 0]),
            names=np.array(["Bip", "Head"]),
        )
        print("wrote", out)

    monkeypatch.setattr(build_bind_file, "build", build)

    def run(part, **kw):
        return wl.ensure_binds(
            "none.naz", str(tmp_path / "binds"), extract_dir=str(tmp_path / part), **kw
        )

    return run, tmp_path / "binds"


def _rb(path):
    with np.load(path) as z:
        return float(z["Rb"][0, 0, 0])


def test_binds_of_the_same_source_are_kept(skeletons, capsys):
    run, binds = skeletons
    got = run("p2", required=["female"])
    assert sorted(got) == ["female", "medium"]
    assert "wrote %s" % got["female"] in capsys.readouterr().out
    before = {p.name: p.stat().st_mtime_ns for p in binds.iterdir()}
    assert run("p2") == got and "wrote" not in capsys.readouterr().out
    assert {p.name: p.stat().st_mtime_ns for p in binds.iterdir()} == before


def test_a_folder_with_binds_of_the_other_part(skeletons, capsys):
    run, binds = skeletons
    run("p2")
    with pytest.raises(RuntimeError, match="required skeletons not found.*female"):
        run("p1", required=["female"])
    got = run("p1")
    assert sorted(got) == ["medium"] and _rb(got["medium"]) == 1.0
    assert (binds / "bind_female_file_v1.npz").exists()  # left there, not returned
    said = capsys.readouterr()
    assert "was not built from this source: replaced" in said.out
    assert "of skeletons the source does not have, not used: female" in said.err


def test_a_damaged_bind_is_built_again(skeletons):
    run, binds = skeletons
    path = run("p2")["medium"]
    for bad in (b"", b"PK torn", b"text"):
        with open(path, "wb") as fh:
            fh.write(bad)
        assert _rb(run("p2")["medium"]) == 2.0


def test_without_any_source_a_readable_bind_is_returned(skeletons, tmp_path):
    run, binds = skeletons
    got = run("p2")
    (tmp_path / "empty").mkdir()
    with open(got["female"], "wb") as fh:
        fh.write(b"torn")
    assert sorted(run("empty")) == ["medium"]


# ------------------------------------------------- block textures of any size (T07)
def _blocks(n, unit):
    return np.random.default_rng(7).integers(0, 256, n * unit, np.uint8).tobytes()


@pytest.mark.parametrize("w, h", [(2, 2), (5, 4), (4, 7), (1, 1), (6, 9), (8, 4)])
def test_a_layer_is_its_whole_blocks_cut_to_size(w, h):
    W, H = (w + 3) // 4 * 4, (h + 3) // 4 * 4
    n = W * H // 16
    data = _blocks(n, 16)
    for got, whole in zip(
        td.decode_bc5_base(data, w, h), td.decode_bc5_base(data, W, H), strict=True
    ):
        assert got.shape == (h, w) and np.array_equal(got, whole[:h, :w])
    for fmt, unit in (("DXT1", 8), ("DXT3", 16), ("DXT5", 16)):
        got, whole = (td.decode_dxt_base(data, *s, fmt) for s in ((w, h), (W, H)))
        assert got.shape == (h, w, 4) and np.array_equal(got, whole[:h, :w])
        assert td.decode_dxt_base(data[: n * unit - 1], w, h, fmt) is None


def test_a_layer_that_does_not_decode_is_named(tmp_path, monkeypatch):
    header = tf._tex_header([({0: tf._tex_desc(8, 8, 6, 1, alpha=1)}, "/data/art/x/Glass.bmp")])
    monkeypatch.setattr(td, "decode_one_layer", lambda *a, **k: None)
    log = []
    stream = e2e._dxt3(0x8, e2e.BLUE, 4)
    assert not texture_carve.carve_texture(stream, header, tmp_path / "Glass.bmp", log.append)
    assert any("WARNING: texture Glass.bmp: layer 0 (" in x for x in log)


# ------------------------------------------------- navigation data (T16)
@pytest.fixture
def nav_tree(tmp_path, monkeypatch):
    """tree(definitions, files): `.aipathdata` files whose Path is their text."""
    monkeypatch.setattr(nd, "parse_aipathdata", lambda data: data.decode())
    monkeypatch.setattr(nd, "database_path", lambda doc: doc)

    def tree(defs, files):
        for name, want in defs.items():
            write_bytes(tmp_path / "t" / (name + ".aipathdata"), want.encode())
        for f in files:
            write_bytes(tmp_path / "t" / "files" / f, b"")
        got = nd.find_inputs(str(tmp_path / "t"))
        rel = lambda p: p and os.path.relpath(p, tmp_path / "t" / "files").replace(os.sep, "/")
        return {e["level"]: rel(e["hpd"]) for e in got}

    return tree


@pytest.mark.parametrize("first", ["a", "z"])
def test_an_exact_match_is_not_taken_by_another_level(nav_tree, first):
    defs = {first + "1": "data/A/Gameplay/nav.hpd", "m": "data\\B\\GAMEPLAY\\nav.hpd"}
    got = nav_tree(defs, ["data/b/gameplay/Nav.hpd"])
    assert got == {"A": None, "B": "data/b/gameplay/Nav.hpd"}


def test_a_flattened_file_is_found_by_its_name(nav_tree):
    got = nav_tree({"d": "data/A/Gameplay/nav_a.hpd"}, ["nav_a.hpd", "other.hpd"])
    assert got["A"] == "nav_a.hpd"


def test_two_equally_near_files_are_not_guessed(nav_tree, capsys):
    got = nav_tree({"d": "data/A/Gameplay/nav.hpd"}, ["x/nav.hpd", "y/nav.hpd"])
    assert got["A"] is None
    assert "WARNING: nav: d.aipathdata" in capsys.readouterr().out


# ------------------------------------------------- clip names stored twice (T18)
@pytest.fixture
def clips(tmp_path):
    def make(*names):
        for n in names:
            write_bytes(tmp_path / "extracted" / "Animation" / (n + ".animation"), n.encode())
        return str(tmp_path)

    return make


def _rel(ex, path):
    root = os.path.join(ex, "extracted", "Animation")
    return os.path.relpath(path, root).replace(os.sep, "/").removesuffix(".animation")


def test_every_lookup_takes_the_same_file(clips):
    ex = clips(
        "BS2/Pose", "EN1/a/Kick", "EN1/b/kick ", "EN2/KICK", "BS2/FACE/Kick", "EN1/FACE/Pose"
    )
    want = {"kick": "EN1/a/Kick", "pose": "BS2/Pose"}
    from wlib import anim_meta

    assert {k: _rel(ex, f) for k, f in anim_meta.find_clips(ex).items()} == want
    frag = os.path.join(ex, "extracted", "X.fragment.json")
    assert {k.lower(): _rel(ex, f) for k, f in watchmen.char_clip_bank(frag).items()} == want
    assert {k: _rel(ex, f) for k, f in ce.clip_files("large", ex).items()} == {"Kick": "EN1/a/Kick"}


def test_the_first_prefix_of_a_skeleton_wins(clips):
    ex = clips("BS2/Walk", "EN4/Walk", "EN4/Run")
    assert _rel(ex, ce.clip_files("bs2", ex)["Walk"]) == "BS2/Walk"
    assert _rel(ex, ce.clip_files("female", ex)["Walk"]) == "EN4/Walk"


def test_duplicates_are_named_within_a_skeleton_only(clips):
    ex = clips("EN1/a/Kick", "EN1/b/Kick", "EN2/Run", "EN1/Run", "EN1/FACE/Kick")
    got = ce.duplicate_clips({"large", "gimp"}, ex)
    assert {k: [_rel(ex, f) for f in v] for k, v in got.items()} == {
        "kick": ["EN1/a/Kick", "EN1/b/Kick"]
    }
    assert set(clip_index.body_duplicates(clip_index.clip_paths(ex))) == {"kick", "run"}


def test_characters_warns_of_a_clip_stored_twice(export_env, monkeypatch, capsys):
    ex, out, _calls = export_env
    for d in "ab":
        write_bytes(ex / "extracted" / "Animation" / "EN1" / d / "Kick.animation", b"")
    ce.export(str(ex), str(out), naz="none.naz", only="Heavy")
    assert "WARNING: clip kick is stored 2 times, the first is taken: " in capsys.readouterr().out


# ------------------------------------------------- outputs that were not written
def _archive(tmp_path):
    b = e2e._Block()
    b.add("/art/x/A.bmp", "Texture", xs._texture(), e2e._dxt3(0x8, e2e.BLUE, 4))
    b.add("/sfx/Hit.wav", "sound", e2e.ta.sound_header(ch=1, rate=22050, data=bytes(64)))
    h, s = b.halves()
    return tp1._naz(tmp_path, [("L/A.block_h_z", h, 0), ("L/A.block_s_z", s, 0)])


def _boom(*a, **k):
    raise OSError(28, "No space left on device")


@pytest.mark.parametrize(
    "module, name, said",
    [
        (texture_carve, "carve_texture", "/art/x/A.bmp"),
        (audio_decode, "decode_sfx", "/sfx/Hit.wav"),
        (nd, "export", "nav/"),
    ],
)
def test_a_write_that_fails_fails_the_extract(tmp_path, capsys, monkeypatch, module, name, said):
    naz = _archive(tmp_path)
    assert extract_driver.main([str(naz), "-o", str(tmp_path / "ok")]) == 0
    monkeypatch.setattr(module, name, _boom)
    capsys.readouterr()
    outcome = {}
    assert extract_driver.main([str(naz), "-o", str(tmp_path / "out")], outcome=outcome) == 1
    (line,) = xs._summary(capsys.readouterr().out, "outputs")
    assert line.endswith("1 not written (reason logged above; exit code 1): " + said)
    assert outcome == {"failed_blocks": [], "failed_outputs": [said]}  # `all` goes on


def test_text_and_skeletons_that_are_not_written(tmp_path, capsys, monkeypatch):
    from wlib import extract_skeletons
    from wlib import text_assets

    naz = _archive(tmp_path)
    monkeypatch.setattr(text_assets.TextWriter, "write", _boom)
    monkeypatch.setattr(extract_skeletons, "collect", _boom)
    assert extract_driver.main([str(naz), "-o", str(tmp_path / "out"), "--glb"]) == 1
    (line,) = xs._summary(capsys.readouterr().out, "outputs")
    assert line.endswith(": skeletons/, text/")


def test_an_asset_json_fails_the_extract_only_when_it_is_not_written(tmp_path, capsys, monkeypatch):
    b = e2e._Block()
    b.add("/x/P.particle", "Particle", b"junk", None)
    h, s = b.halves()
    naz = tp1._naz(tmp_path, [("L/A.block_h_z", h, 0), ("L/A.block_s_z", s, 0)])

    def undecodable(*a, **k):
        raise ValueError("not this format")

    monkeypatch.setattr(kapow_json, "to_json", undecodable)
    assert xs._run(naz, tmp_path / "a", capsys)[0] == 0
    monkeypatch.setattr(kapow_json, "to_json", _boom)
    rc, log = xs._run(naz, tmp_path / "b", capsys)
    assert rc == 1 and xs._summary(log, "outputs")[0].endswith(": /x/P.particle.json")


def test_an_entry_that_is_no_block_half_and_does_not_read(tmp_path, capsys):
    naz = tp1._naz(
        tmp_path, [("data/readme.txt", xs.GARBAGE, 8), ("music/a.mediastream_s", xs.GARBAGE, 8)]
    )
    rc, log = xs._run(naz, tmp_path / "out", capsys)
    assert rc == 1
    assert xs._summary(log, "outputs")[0].endswith(": data/readme.txt, music/a.mediastream_s")


def test_a_navigation_file_that_does_not_read(tmp_path, capsys):
    root = tn._tree(tmp_path)
    naz = tp1._naz(tmp_path, [("data/L/Gameplay/L.hpd", b"no path data", 0)])
    rc = extract_driver.main([str(naz), "-o", str(tmp_path / "out"), "--no-text"])
    (line,) = xs._summary(capsys.readouterr().out, "outputs")
    assert rc == 1 and line.endswith(": nav/L") and root


def test_a_repeat_without_the_stream_leaves_the_json_alone(tmp_path, capsys, monkeypatch):
    seen = []
    monkeypatch.setattr(
        kapow_json, "export", lambda n, h, s, *a, **k: (seen.append(s) or {"stream": bool(s)}, [])
    )
    a, b = e2e._Block(), e2e._Block()
    a.add("/art/Fonts/F.font", "Font", b"FONT", b"PIXELS")
    b.add("/art/Fonts/F.font", "Font", b"FONT", None)
    entries = []
    for nm, blk in (("A", a), ("B", b)):
        h, s = blk.halves()
        entries += [("L/%s.block_h_z" % nm, h, 0), ("L/%s.block_s_z" % nm, s, 0)]
    out = tmp_path / "out"
    rc, log = xs._run(tp1._naz(tmp_path, entries), out, capsys)
    assert rc == 0 and seen == [b"PIXELS"]
    assert "true" in (out / "extracted" / "art" / "Fonts" / "F.font.json").read_text()


def test_a_block_without_its_stream_half_says_so(tmp_path, capsys):
    b = e2e._Block()
    b.add("/art/x/A.bmp", "Texture", xs._texture(), e2e._dxt3(0x8, e2e.BLUE, 4))
    naz = tp1._naz(tmp_path, [("L/A.block_h_z", b.halves()[0], 0)])
    rc, log = xs._run(naz, tmp_path / "out", capsys)
    assert "header only, its record names a stream, the archive has no stream half" in log
