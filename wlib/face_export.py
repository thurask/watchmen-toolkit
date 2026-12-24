#!/usr/bin/env python3
"""face_export.py -- cutscene-head glbs (face-POSE libraries) from the
ENGINE-EXACT face binds.

Every FACE clip is 100%% type-3 (constant) tracks --
the game has NO keyframed facial animation; faces are a library of expression
POSES (MouthTalk/MouthClosed/EyesAnger/...) blended procedurally at runtime
(audio-driven talk, blinks).  Each glb therefore carries 24 named poses as
2-frame hold animations.

Every face-rigged head (standard 19-node rig: Jaw/UpperLip/LowerLip/eyebrows/
EyeLid/cheeks/eyes/mouth-sides under Bip01>Neck>Head) gets its bind built
straight from its own ModelRes node array (build_bind_file recipe) and every
FACE clip baked onto it (BS2/EN1/NTO FACE dirs; rig is shared, per-head node
locals differ slightly so bakes are per-head).
"""

import os
import struct
import sys
import glob
import extract_log
from wutil import load_npz

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.append(_HERE)  # append, never insert(0): flat module names must not shadow the stdlib


from wutil import read_bytes as _read_bytes  # one copy, in wlib/wutil.py  # noqa: E402


def find_heads(extract_out):
    """Every Jaw-rigged model in the archive.  Full art/characters tree scan
    (a common/models/head glob misses NiteOwl_Mask2/NiteOwl_MaskDry2 --
    NiteOwl's 'head' is his cowl, mouth-only rig, no eye/brow bones -- and
    GimpHead1-3 and Heavies_Head_1).  A model that does not parse is left
    out with a WARNING line."""
    ex = os.path.join(extract_out, "extracted")
    from parse_model_nodes import parse

    heads = []
    cands = []
    for dp, _, fns in os.walk(os.path.join(ex, "art", "characters")):
        cands += [os.path.join(dp, f) for f in fns if f.lower().endswith(".model")]
    for m in sorted(cands):
        try:
            names, _, _, _ = parse(_read_bytes(m))
        except (OSError, ValueError, struct.error, IndexError) as err:
            print(
                "WARNING: faces: %s not parsed, not considered as a head (%s: %s)"
                % (os.path.relpath(m, ex), type(err).__name__, err)
            )
            continue
        if "Jaw" in names and "LowerLip" in names:
            heads.append(m[: -len(".model")])
    return heads


def face_clips(extract_out):
    out = {}
    for d in sorted(glob.glob(os.path.join(extract_out, "extracted", "Animation", "*", "FACE"))):
        pref = d.split(os.sep)[-2]
        for f in sorted(glob.glob(os.path.join(d, "*.animation"))):
            out["%s/%s" % (pref, os.path.basename(f)[:-10])] = f
    return out


# head -> FACE-clip family.  BS2 poses serve the female-skeleton family
# (BS2 + EN4 -- there is no EN4/FACE dir); EN1 poses serve the male
# Medium/Large/Small family (incl. GimpHead1-3 / Heavies_Head_1 -- no
# EN2/FACE dir exists); NTO = NiteOwl's masks (NiteOwl_Mask2/MaskDry2: the 4
# NTO poses track exactly their 17-node mouth-only rig).
def head_family(head):
    h = head.lower()
    if "female" in h or "twilight" in h:
        return "BS2"
    if "niteowl" in h or "nightowl" in h or "owl" in h:
        return "NTO"
    return "EN1"


def export(extract_out, outdir, budget=None):
    """One <outdir>/<head>.glb per face-rigged head of the extract.  Resumable: a GLB is
    kept when characters_export.glb_is_current finds it recorded (<outdir>/
    _glb_options.json) as written with this run's options (writer_options); files are
    written atomically, and the record of a GLB is removed before the file is replaced.
    The folders are made once a head is found.  A GLB with a clip that failed to bake is
    written without it, names it under asset extras `watchmen.not_baked`, and is not
    recorded, so the next run writes it again.  Returns 1 when a GLB lacks a clip or the
    budget ran out, else 0."""
    import bake_v4
    import char_lib
    import variant_glb as vg
    import build_bind_file as bbf
    import characters_export as ce
    import extract_out as _xo

    _xo.require(extract_out)  # a mistyped folder is an error, not an empty export
    clips = face_clips(extract_out)
    print(len(clips), "face clips")
    texroots = [os.path.join(extract_out, "textures")]
    bdir = os.path.join(extract_out, "binds", "face")
    opts = ce.writer_options()
    import time

    t0 = time.time()
    rc = 0
    for mbase in find_heads(extract_out):
        head = os.path.basename(mbase)
        out = os.path.join(outdir, head + ".glb")
        if ce.glb_is_current(out, None, opts, outdir):
            continue
        if budget and time.time() - t0 > budget:
            print("budget reached -- rerun to continue")
            return 1
        os.makedirs(bdir, exist_ok=True)
        os.makedirs(outdir, exist_ok=True)
        bind = os.path.join(bdir, "bind_face_%s.npz" % head)
        if not os.path.exists(bind):
            bbf.build(mbase + ".model", None, bind)
        bake_v4._load_bind(bind)
        fam = head_family(head)
        anims = []
        failed = []
        for nm in sorted(clips):
            if not nm.startswith(fam + "/"):
                continue
            try:
                # a head model's own node list: its roots keep their bind position
                pal, dur = bake_v4.bake(
                    nm, 2, bank=clips, root_rest="bind", twist_align=False, track_names="prefix"
                )
                if len(pal) == 1:  # FACE clips are static POSES (all t3
                    import numpy as _np  # tracks); hold 2 frames for viewers

                    pal = _np.repeat(pal, 2, axis=0)
                fps = 2.0 if len(pal) <= 3 else bake_v4.fps_for(len(pal), dur)  # header-exact
                anims.append((nm, pal, fps))
            except Exception as e:
                print("  bake fail %s %s: %s" % (head, nm, e))
                failed.append(nm)
        bv = load_npz(bind)
        bn = [str(x) for x in bv["names"]]
        parts = char_lib.load_parts([mbase], bn)
        tex = char_lib.find_textures(parts, texroots)
        # write_glb writes <out>.tmp and renames it: a killed run leaves no
        # partial GLB behind, and the log names the final file
        extra = {"asset_extras": {"not_baked": failed}} if failed else {}
        ce.drop_glb_options(out, outdir)
        vg.write_glb(parts, anims, out, bind, textures=tex, **extra)
        if failed:
            print(
                "  WARNING: %s: %d face clip(s) not baked (%s); the GLB is not recorded as"
                " current, a rerun writes it again" % (head, len(failed), ", ".join(failed))
            )
            rc = 1
            continue
        ce.record_glb_options(out, outdir, opts)
    print(extract_log.scan_line())
    return rc
