"""1.5.0 performance change that must not change a result: the header scan of
texture_sheet (bytes searches instead of a struct.unpack_from at every byte
offset), compared with a frozen copy of its 1.4.0 code."""

import random
import struct
import time


from wlib import texture_sheet
import test_texture_sheets as tts


# ---------------------------------------------------------------------------
# frozen 1.4.0 copies (reference)
# ---------------------------------------------------------------------------
def old_texture_sheet(header, order="<"):
    H = texture_sheet.sheet_hashes()
    n = len(header)
    salt = None
    rt = H["renderType"]
    ti = H["integer"]
    for o in range(0, n - 20):
        s0, lo, hi = struct.unpack_from(order + "III", header, o)
        if lo == rt and hi == ti:
            salt = s0
            start = o
            break
    if salt is None:
        for sh in texture_sheet._untyped_sheets(header, order):
            if "renderType" in sh:
                return {
                    k: (sh[k] & 0xFFFFFFFF)
                    if texture_sheet.TEXTURE_SHEET_PROPS[k] == "integer"
                    else sh[k]
                    for k in texture_sheet.TEXTURE_SHEET_PROPS
                    if k in sh
                }
        return {}
    out = {}
    want = {H[k]: k for k in texture_sheet.TEXTURE_SHEET_PROPS}
    for o in range(start, n - 20):
        s0, lo, hi = struct.unpack_from(order + "III", header, o)
        if s0 != salt or lo not in want:
            continue
        nm = want[lo]
        typ = texture_sheet.TEXTURE_SHEET_PROPS[nm]
        if hi != H[typ] or nm in out:
            continue
        if typ == "number":
            out[nm] = struct.unpack_from(order + "f", header, o + 16)[0]
        elif typ == "truth":
            out[nm] = bool(struct.unpack_from(order + "I", header, o + 16)[0])
        else:
            out[nm] = struct.unpack_from(order + "I", header, o + 16)[0]
    return out


# ---------------------------------------------------------------------------
# inputs: synthetic headers, then the same with random bytes spliced in
# ---------------------------------------------------------------------------
def _noise(rng, n):
    """Random bytes rich in the small words the scans look for."""
    pick = [0, 1, 2, 5, 6, 8, 12, 32, 48, 64, 256, 1024, 4096, 0xFF]
    out = bytearray()
    while len(out) < n:
        if rng.random() < 0.5:
            out += struct.pack(rng.choice("<>") + "I", rng.choice(pick))
        else:
            out += bytes(rng.getrandbits(8) for _ in range(rng.randrange(1, 9)))
    return bytes(out[:n])


def _mutants(base, rng, k=12):
    yield base
    for _ in range(k):
        b = bytearray(base)
        for _ in range(rng.randrange(1, 4)):
            at = rng.randrange(len(b) + 1)
            b[at:at] = _noise(rng, rng.randrange(1, 64))
        if rng.random() < 0.3 and len(b) > 40:
            del b[rng.randrange(len(b) - 20) :][:]
        yield bytes(b)


def _sheet_headers():
    yield tts.SKIN_HDR
    yield tts._header(tts._sheet(0x1111, "a", 5, renderType=1, twoSided=True))
    yield tts._header(
        tts._sheet(0x2222, "a", 5, specularSize=3.5), tts._sheet(0x2222, "b", 6, renderType=2)
    )


def test_texture_sheet_equals_the_1_4_0_scan():
    rng = random.Random(11)
    n = 0
    for base in _sheet_headers():
        for h in _mutants(base, rng):
            for order in "<>":
                assert texture_sheet.texture_sheet(h, order) == old_texture_sheet(h, order)
                n += 1
    for _ in range(150):
        h = _noise(rng, rng.randrange(0, 600))
        assert texture_sheet.texture_sheet(h) == old_texture_sheet(h)
    assert n >= 70


def test_texture_sheet_finds_overlapping_salt_words():
    """A salt whose bytes repeat (a record right after a matching byte run)."""
    h = tts._header(tts._sheet(0x01010101, "a", 5, renderType=1))
    h = b"\x01\x01\x01" + h
    assert texture_sheet.texture_sheet(h) == old_texture_sheet(h) != {}


def test_the_scans_are_faster(capsys):
    """Report the speed-up on a 400 KB header (no assertion on the machine)."""
    rng = random.Random(9)
    big = _noise(rng, 400_000)
    for new, old in ((texture_sheet.texture_sheet, old_texture_sheet),):
        t0 = time.perf_counter()
        a = new(big)
        t1 = time.perf_counter()
        b = old(big)
        t2 = time.perf_counter()
        assert a == b
        print("%s: %.4f s, 1.4.0 %.4f s" % (new.__name__, t1 - t0, t2 - t1))
