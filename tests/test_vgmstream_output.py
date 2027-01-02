"""`--vgmstream-cli`: which file a console sound or music track is said to be in,
with a stand-in decoder that succeeds, fails, writes nothing or hangs.

Synthetic data only; no vgmstream is run.
"""

import json
import os
import sys
import wave

import pytest

from wlib import audio_decode
import test_audio_v2 as au
import test_console_sound_headers as p2

DECODER = r"""
import os, struct, sys, time, wave
mode = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "mode")).read()
out = sys.argv[sys.argv.index("-o") + 1]
if mode in ("ok", "partial"):
    with wave.open(out, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
        w.writeframes(b"\1\0" * 4800)
if mode == "partial":
    sys.exit(3)
if mode == "fail":
    sys.exit(1)
if mode == "garbage":
    open(out, "wb").write(b"RIFF")
if mode == "empty":
    with wave.open(out, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
if mode == "hang":
    time.sleep(4)
"""
FAILURES = ("partial", "fail", "nothing", "garbage", "empty", "hang", "missing")
OLD = b"an older conversion"


@pytest.fixture
def decoder(tmp_path, monkeypatch):
    """set(mode) -> the path of an executable that behaves so."""
    d = tmp_path / "bin"
    d.mkdir()
    (d / "decoder.py").write_text(DECODER, encoding="utf-8")
    if os.name == "nt":
        exe = d / "decoder.bat"
        exe.write_text('@"%s" "%%~dp0decoder.py" %%*\n' % sys.executable, encoding="utf-8")
    else:
        exe = d / "decoder"
        exe.write_text(
            '#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, d / "decoder.py"),
            encoding="utf-8",
        )
        exe.chmod(0o755)

    def make(mode):
        (d / "mode").write_text(mode, encoding="utf-8")
        if mode == "hang":
            monkeypatch.setattr(audio_decode, "VGMSTREAM_TIMEOUT", 0.5, raising=False)
        return d / "none.exe" if mode == "missing" else exe

    return make


def _files(root):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


def _sound(out, exe, log):
    h, data = p2.x360_sound(counts=(17, 15))
    rec = audio_decode.decode_sfx_console(h, ">", "sounds/a.wav", out, exe, log.append)
    return rec, data


def _music(out, exe, log):
    """The two-track PS3 stream of test_audio_v2 -> the track records."""
    pay = [[b"\xff\xfb" + bytes([16 * k + g]) * (700 + 16 * k) for g in range(3)] for k in (0, 1)]
    g0 = [au.ps3_seg(pay[k][0]) for k in (0, 1)]
    g1 = [au.ps3_seg(pay[k][1]) + au.ps3_seg(pay[k][2]) for k in (0, 1)]
    raw = b"".join(g0) + au.link([len(c) for c in g1], ">") + b"".join(g1)
    raw += au.link([len(c) for c in g0], ">")
    return audio_decode.decode_console_audio(
        "m/S_track0.mediastream_s", raw, out, None, exe, log.append, tracks=True
    )


def test_success_is_the_wav(tmp_path, decoder):
    out, log = tmp_path / "out", []
    (out / "sounds").mkdir(parents=True)
    (out / "sounds" / "a.wav.wav").write_bytes(OLD)  # replaced
    exe = decoder("ok")
    rec, _data = _sound(out, exe, log)
    assert rec["file"] == "sounds/a.wav.wav"
    assert (rec["decoded_samples"], rec["decoded_duration_s"]) == (4800, 0.2)
    with wave.open(str(out / rec["file"]), "rb") as w:
        assert w.getnframes() == 4800
    tracks = _music(out, exe, log)
    assert [t["file"] for t in tracks] == [
        "m/S_track0.mediastream_s.wav",
        "m/S_track1.mediastream_s.wav",
    ]
    assert _files(out) == [
        "m/S_track0.mediastream_s.wav",
        "m/S_track1.mediastream_s.wav",
        "sounds/a.wav.wav",
        "sounds/a.wav.xma",  # XMA is always kept
    ]
    assert not [x for x in log if "!" in x or "WARNING" in x]


@pytest.mark.parametrize("old", [False, True], ids=["fresh", "older_wav"])
@pytest.mark.parametrize("mode", FAILURES)
def test_failure_is_the_container_written_now(tmp_path, decoder, mode, old):
    out, log = tmp_path / "out", []
    wavs = ["m/S_track0.mediastream_s.wav", "m/S_track1.mediastream_s.wav", "sounds/a.wav.wav"]
    if old:
        for n in wavs:
            (out / n).parent.mkdir(parents=True, exist_ok=True)
            (out / n).write_bytes(OLD)
    exe = decoder(mode)
    rec, data = _sound(out, exe, log)
    assert rec["file"] == "sounds/a.wav.xma" and "decoded_samples" not in rec
    assert (out / rec["file"]).read_bytes().endswith(data)
    assert rec["duration_source"] == "header"
    tracks = _music(out, exe, log)
    made = ["m/S_track0.mediastream_s.mp3", "m/S_track1.mediastream_s.mp3"]
    assert [t["file"] for t in tracks] == made
    # no partial .wav, no temporary file; an older .wav is left as it was
    assert _files(out) == sorted(made + ["sounds/a.wav.xma"] + (wavs if old else []))
    assert all((out / n).read_bytes() == OLD for n in wavs if old)
    assert len([x for x in log if "! vgmstream failed on" in x]) == 3
    warned = [x for x in log if "WARNING:" in x and "earlier run" in x]
    assert len(warned) == (3 if old else 0)
    for n in wavs if old else ():
        assert any(n.rsplit("/", 1)[1] in x for x in warned)


def test_the_index_of_an_extract_names_the_container(tmp_path, decoder, capsys, monkeypatch):
    from wlib import extract_driver

    src = tmp_path / "files" / "levels"
    src.mkdir(parents=True)
    h, _data = p2.x360_sound(counts=(17, 15))
    (src / "x.block_h_z").write_bytes(p2.be_block([("sounds/a.wav", h)]))
    out = tmp_path / "out"
    (out / "audio" / "sounds").mkdir(parents=True)
    (out / "audio" / "sounds" / "a.wav.wav").write_bytes(OLD)
    exe = decoder("partial")
    args = [str(tmp_path / "files"), "-o", str(out), "--no-text", "--vgmstream-cli", str(exe)]
    assert extract_driver.main(args) == 0
    doc = json.loads((out / "audio" / "sound_info.json").read_text(encoding="utf-8"))
    assert doc["sounds"]["sounds/a.wav"]["file"] == "sounds/a.wav.xma"
    assert "1 of 1 sounds written as .mp3 / .xma containers" in capsys.readouterr().out
