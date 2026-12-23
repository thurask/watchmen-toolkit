#!/usr/bin/env python3
"""watchmenlib -- one import for everything this project has reverse-engineered.

Facade over the modules in wlib/ (each remains the
authority for its domain; this module only organizes access). Works from a
fresh install: only game files + these modules + the solved-constant npz/pkl
files shipped next to them are needed.

Sections: archive / assets / fragments / anim / data (solved binds, key tables)

Quick start:
    import watchmenlib as wl
    j = wl.fragment_json_file('X.fragment')     # lossless fragment JSON
    wl.build_variant_glb('Gimp.fragment.json','Gimp2','out.glb')
"""

import os
import sys

import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.append(_HERE)  # append, never insert: must not shadow stdlib

import extract_driver  # noqa: E402
import kapow_block  # noqa: E402
import material_refs  # noqa: E402
import model_mesh  # noqa: E402
import naz_archive  # noqa: E402
import extract_skeletons as _es  # skeleton .model record parsing  # noqa: E402
import rig_glb as _rig  # skin indices/weights decode  # noqa: E402
import kapow_props as _kp  # property hash + prop-bag JSON  # noqa: E402
import kapow_json as _kj  # per-asset-type JSON emitters  # noqa: E402
import kapow_fragment as _kf  # LOSSLESS fragment parser  # noqa: E402

import bake_v4 as _bake_mod  # engine-exact clip -> palette baker  # noqa: E402
import variant_glb as _vg  # character-variant GLB builder  # noqa: E402

# ---- data: solved constants ------------------------------------------------
# Binds are FILE-ONLY + engine-exact, built straight from each
# skeleton's ModelRes node array (wlib/build_bind_file.py):
#   Rb = FK of the node quats CONJUGATED (palette gauge; == capture-solved v14b
#        to 0.00deg on all non-twist bones, and engine-exact on twists too),
#   tloc = verbatim node locals, tb = FK(Rb, tloc)  (palette joint invariant
#   med 0.0000 on female + gimp captures; rsh == v10 quality).
# Capture-solved binds (bind_v14b_final / bind_gimp_v9 / bind_rsh_v10) are kept
# as validation references only -- see docs/ENGINE_CONSTANTS.md.
# There is no module-level table of bind paths: the binds are built -- one call,
# from the game files, engine-exact:
#     binds = wl.ensure_binds('game.naz', 'OUT/binds')   # {'female': path, ...}


from wutil import default_naz, load_npz, read_bytes as _read_bytes  # one copy, in wlib/wutil.py  # noqa: E402


def bind_from_skeleton_header(header_bytes_or_path, template_npz=None, out_npz="bind_file.npz"):
    """ENGINE-EXACT file-only bind from any skeleton/mesh ModelRes header (bytes or a
    path), written to `out_npz` (default: bind_file.npz in the current directory)."""
    import build_bind_file as _bbf
    import tempfile

    if not isinstance(header_bytes_or_path, (bytes, bytearray)):
        return _bbf.build(header_bytes_or_path, template_npz, out_npz)
    fd, pth = tempfile.mkstemp(suffix=".header")
    try:
        os.write(fd, header_bytes_or_path)
        os.close(fd)
        return _bbf.build(pth, template_npz, out_npz)
    finally:
        os.unlink(pth)


FRAGMENT_KEYS = os.path.join(_HERE, "kapow_fragment_keys.pkl")


# ---- archive ----------------------------------------------------------------
def extract_all(naz, out, *extra, outcome=None):
    """Full asset extraction (files/textures/models/audio/JSON) from game.naz.
    Extra args are passed through to extract_driver.main (e.g. '--vgmstream-cli',
    '/path/to/vgmstream-cli' for console X360/PS3 audio -> wav), `outcome` as is."""
    return extract_driver.main(
        [str(naz), "-o", str(out)] + [str(x) for x in extra], outcome=outcome
    )


_SKEL_ASSETS = {  # skeleton source per bind (block asset name endswith)
    "female": "Female_Skeleton.model",
    "gimp": "Large_Gimp_Skeleton.model",
    "medium": "Medium_Skeleton.model",
    "large": "/Large_Skeleton.model",
    "small": "Small_Skeleton.model",
    "rsh": "Rorschach_Dry.model",
    "nto": "NightOwl_No_MaskDry.model",
}


def _read_bind(path):
    """The arrays of bind npz `path`, or None when it does not read as one."""
    try:
        with load_npz(path) as z:
            return {k: z[k] for k in ("Rb", "tb", "tloc", "par", "names")}
    except Exception:  # torn, foreign or not there
        return None


def _build_bind(header_path, dst):
    """build_bind_file.build into `dst`, atomically; a bind there that holds the same
    skeleton is left alone (its rest pose to 1e-6: the last bits are the platform's)."""
    import contextlib
    import io

    import build_bind_file

    tmp = dst + ".tmp.npz"
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        build_bind_file.build(header_path, None, tmp)
    new, old = _read_bind(tmp), _read_bind(dst)
    if old is not None and all(
        (
            np.allclose(old[k], new[k], rtol=0, atol=1e-6)
            if new[k].dtype.kind == "f" and old[k].dtype.kind == "f"
            else np.array_equal(old[k], new[k])
        )
        if old[k].shape == new[k].shape
        else False
        for k in new
    ):
        os.remove(tmp)
        return
    if os.path.exists(dst):
        print("note: %s was not built from this source: replaced" % dst)
    os.replace(tmp, dst)
    print(said.getvalue().replace(tmp, dst), end="")


def ensure_binds(naz=None, outdir=None, required=None, extract_dir=None):
    """FILE-ONLY bind bootstrap: build engine-exact binds straight from the naz
    (or a loose Part 1 directory) for whatever skeletons are present, and return
    ``{key: npz_path}`` for the skeletons the source has.  A bind that is on disk is
    built again to compare it: one that equals the source's is kept as it is, any other
    (damaged, or built from another game part) is replaced with a note, and the bind of
    a skeleton the source lacks stays on disk but is not returned.

    ``extract_dir``: a watchmen.py-extract output dir. When given, binds are
    built from the skeleton .model headers already sitting in
    ``<extract_dir>/extracted`` -- the same header bytes the naz block would
    yield -- so a completed extract needs NO naz to make binds. The naz is only
    read for skeletons whose .model isn't on disk (last resort); with neither
    a model nor an archive to read, a readable bind on disk is returned as it is.

    Part 1 ships only 5 of the 7 skeletons (no Female_Skeleton / Large_Gimp_
    Skeleton -- those are the Part 2 bordello cast), so skeletons that aren't in
    the source are **warned, not fatal**.  Pass ``required=[keys]`` to force a
    hard error when specific skeletons are absent (e.g. a Part 2 caller that
    truly needs 'female')."""
    if naz is None:
        naz = default_naz()  # 01_game.naz, else game.naz
    import tempfile
    import sys as _sys
    import glob as _glob

    if not outdir:
        raise ValueError(
            "ensure_binds(naz, outdir): outdir is required -- it is where the built "
            "bind npz files go, e.g. wl.ensure_binds('game.naz', 'OUT/binds')"
        )
    os.makedirs(outdir, exist_ok=True)
    want = {k: os.path.join(outdir, "bind_%s_file_v1.npz" % k) for k in _SKEL_ASSETS}
    have = {}
    missing = dict(want)
    _mindex = {}  # skeleton models of the extract
    # Prefer the skeleton .model headers already extracted to disk (no naz needed).
    if missing and extract_dir:
        exroot = os.path.join(extract_dir, "extracted")
        _hits = _glob.glob(os.path.join(exroot, "**", "*.model"), recursive=True)
        # sorted (case-folded, '/'-separated): with two models of one name the pick
        # must not depend on the order the file system lists them in
        for _p in sorted(_hits, key=lambda x: (x.replace(os.sep, "/").lower(), x)):
            _mindex.setdefault(os.path.basename(_p), _p)  # e.g. Female_Skeleton.model
        for k in list(missing):
            asset = os.path.basename(_SKEL_ASSETS[k])  # strip any leading '/'
            src = _mindex.get(asset)
            if src:
                _build_bind(src, missing[k])
                have[k] = missing.pop(k)
    no_archive = bool(missing and extract_dir and not os.path.exists(str(naz)))
    if missing and not no_archive:
        # skeleton headers only, one block at a time, until every one is found
        for bk, b in iter_blocks(naz, streams=False):
            if not missing:
                break
            for e, h, st in extract_block(b["h"]):
                for k in list(missing):
                    if (e.name or "").endswith(_SKEL_ASSETS[k]):
                        fd, pth = tempfile.mkstemp(suffix=".header")
                        os.write(fd, h)
                        os.close(fd)
                        _build_bind(pth, missing[k])
                        os.unlink(pth)
                        have[k] = missing.pop(k)
    if no_archive and not _mindex:  # nothing to compare with
        for k in [k for k, p in missing.items() if _read_bind(p) is not None]:
            have[k] = missing.pop(k)
    foreign = sorted(k for k, p in missing.items() if os.path.exists(p))
    if foreign:
        print(
            "note: %s: bind(s) of skeletons the source does not have, not used: %s"
            % (outdir, ", ".join(foreign)),
            file=_sys.stderr,
        )
    if missing:
        print(
            "note: %d skeleton(s) not present in %s (expected for Part 1): %s"
            % (
                len(missing),
                ("the extract (archive %s not found, not read)" % naz if no_archive else naz),
                ", ".join(sorted(missing)),
            ),
            file=_sys.stderr,
        )
    absent_req = set(required or ()) - set(have)
    if absent_req:
        raise RuntimeError("required skeletons not found in %s: %s" % (naz, sorted(absent_req)))
    if not have:
        raise RuntimeError("no skeletons found in %s" % (naz,))
    return have


def grab_blocks(naz=None):
    """Every block of the archive in memory: {stem: {"h", "s"}} (iter_blocks
    reads one at a time)."""
    if naz is None:
        naz = default_naz()  # 01_game.naz, else game.naz
    return dict(naz_archive.iter_blocks(naz))


def iter_blocks(naz=None, streams=True):
    """(stem, {"h": header, "s": stream}) one block at a time
    (naz_archive.iter_blocks; streams=False reads the headers only)."""
    if naz is None:
        naz = default_naz()  # 01_game.naz, else game.naz
    return naz_archive.iter_blocks(naz, streams)


def block_order(naz=None):
    """'<' little-endian (PC) / '>' big-endian (X360/PS3), auto-detected from the
    first real block header. Used to gate the PC-only rig pipeline off consoles."""
    if naz is None:
        naz = default_naz()  # 01_game.naz, else game.naz
    for _stem, _hs in iter_blocks(naz, streams=False):
        return kapow_block.detect_block_order(_hs["h"])
    return "<"


def extract_block(header, stream=None):
    return kapow_block.extract_block(header, stream)


# ---- assets -----------------------------------------------------------------
def model_descriptors(mb):
    return model_mesh.find_descriptors(mb)


def model_materials(mb):
    return material_refs.extract_materials(mb)


def model_bone_names(mb):
    return [n for _, n in _es._ordered_names(mb)]


def decode_skin(stream, vbo, nv, stride, order="<"):
    # order '<' PC / '>' X360+PS3 (console skinned stride is 44, not 56)
    return _rig.decode_skin(stream, vbo, nv, stride, order)


def skeleton_records(mb):
    import skeleton_records as _sr

    return _sr.parse(mb)


def palette_order(mb, bind_names):
    """Render palette slot order: bind-filtered mesh name list, rotate-by-one.
    Engine uploads first N-1 slots when the last (GamePivot) is unused."""
    pf = [n for n in model_bone_names(mb) if n in set(bind_names)]
    return [pf[(k - 1) % len(pf)] for k in range(len(pf))]


# ---- fragments --------------------------------------------------------------
def parse_fragment(data):
    return _kf.parse(data)


def fragment_json(data):
    return _kj.to_json(".fragment", data)


def fragment_json_file(path):
    return _kj.to_json(path.lower(), _read_bytes(path))


def asset_json(nm, data):
    return _kj.to_json(nm, data)


def kapow_hash(name):
    """Engine hash of a NAME (property key, type, command signature, asset name):
    bit-CRC 0x04C11DB7 over bytes & 0xDF (FUN_00423ce8).  Case-insensitive; digits
    and punctuation are folded too, so this is not ``hash(name.upper())``."""
    return _kp.name_hash(name)


# ---- anim ---------------------------------------------------------------------
def decode_clip(anim_bytes):
    return _bake_mod.walk(anim_bytes)


def bake_track_names(clipname, bank=None, naz=None):
    """(track_names, clip bytes or None) for a bake of `clipname` outside the character
    export: the rule characters_export.track_names_for gives, "exact" for every set (the
    engine binds tracks by exact name in both parts).  The clip bytes are returned when the
    archive was read for them (not when the clip comes from `bank`)."""
    if bank is not None and bank.get(clipname) is not None:
        return "exact", None
    _naz = naz or _bake_mod.default_naz()
    if not os.path.exists(_naz):
        return "exact", None  # bake() reports the missing archive
    return "exact", _bake_mod.archive_clip(clipname, _naz)


def bake(clipname, bind=None, upsample=2, bank=None, naz=None, track_names=None):
    """Engine-exact palettes: conjugate convention, absolute root.

    bind: path to a bind npz, e.g. wl.ensure_binds(naz, outdir)['female'].
    naz: the archive the clip is read from when `bank` does not have it (None:
    `01_game.naz`, else `game.naz`, in the current directory).
    track_names: bake_v4.bake's track lookup, "exact" or "prefix".  None (default): the
    rule of the character export (bake_track_names), "exact".
    Returns (palettes (F,NB,3,4), duration_s)."""
    if track_names is None:
        track_names, clip = bake_track_names(clipname, bank, naz)
        if clip is not None:
            bank = dict(bank or {})
            bank[clipname] = clip
    return _bake_mod.bake(
        clipname, upsample, bind=bind, conj=True, bank=bank, naz=naz, track_names=track_names
    )


def build_variant_glb(fragment_json_path, variant, out_glb, **kw):
    return _vg.build(fragment_json_path, variant, out_glb, **kw)


def write_glb(parts, manifest, out, bind_npz):
    return _vg.write_glb(parts, manifest, out, bind_npz)


__all__ = [n for n in dir() if not n.startswith("_")]
