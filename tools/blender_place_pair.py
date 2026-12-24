#!/usr/bin/env python3
"""Place a paired animation of the watchmen character exports in Blender: a master and a
partner GLB, one pair of ``anim_meta.json`` ``pairs[]``, both clips playing on the master's
clock with each actor carried by its own ``GamePivot`` track.

Why the stock import is not enough: ``GamePivot`` and ``Bip`` are sibling root bones and
GamePivot is not an ancestor of any body joint, so an imported character plays its clip in
place, 1 m below the floor (its origin is the GamePivot).  This script applies the
GamePivot track itself, per the engine rule (docs/ANIMATION_META.md, "Pair placement")::

    master:  world(t) = GP_m(t) + R(q_m(t)) * joint_m(t)
    partner: world(t) = partner_start + (0, height, 0) + R(partner_yaw) *
                        (GP_p(t) - GP_p(0)|xz + R(q_p(t)) * joint_p(t))

``joint`` is the joint's armature-space transform, which in the imported armature already
is GamePivot-relative.  So each actor's objects (armature, meshes, face) go under a new
Empty, and the Empty carries the bracketed transform, keyed on every frame from the GLB's
own GamePivot channel (sampled from the file, not from Blender).  The bones and the
imported action stay as they are.  ``GP_p(0)|xz`` is the horizontal part of the partner
track's first key: the partner keeps the height of its own track, plus ``height`` =
``placement.partner_height_offset_m``, how far the engine puts it above that (0 on most
pairs; a table without the key counts as 0, and the script says so).  ``R(partner_yaw)`` is a
rotation of minus ``partner_yaw_deg`` about glTF +Y (R6.4 of the pose-packer note).
GamePivot is found by ``skins[0].extras.watchmen.motion_root_joint``, never by index.

Timing (docs/ANIMATION_META.md, "Pair timeline"): the pair is locked in play position and
runs at the master's rate from the master's start position, ``playpos(t) = start_playpos +
t * playpos_per_second``, until the master's play position reaches 1.  Each clip plays as
one NLA strip on its armature, scaled so that clip time = playpos * clip duration.  Scene
frame ``frame_start`` is t = 0.  The scene's fps is kept unless ``fps`` is given.  Timeline
markers ``pair goto``, ``pair anchored`` and ``pair release`` mark the partner's events.

``phases`` (off by default) applies ``timeline.partner.phases``: before its
ABSOLUTE_GOTO_TARGET_POS event the partner's node holds its entry pose, then eases onto
the anchored trajectory over ``blend_s`` (position lerp, rotation slerp), then follows it.
The game's entry pose is wherever the partner stood when the state began; this script takes
the anchored pose at t = 0 for it (inferred: the two halves were authored in one scene).
After the release the partner keeps following its clip's root motion from where it is,
which is the anchored formula continued (inferred; the game hands it to physics there).

Not applied: the anchor's swing with a turning master (``timeline.anchor_frame`` "master
node").  Pairs with ``anchor_rotation_unverified`` use the fixed marker of ``placement`` and
the script says so.  The ``GamePivot`` bone itself is moved twice (by the Empty and by its
own channel); it is not a body joint.

Two ways to run it:

* inside Blender (Scripting workspace)::

      import sys; sys.path.insert(0, r"<toolkit>/tools")
      import blender_place_pair as bpp
      bpp.list_pairs(r"<...>/Heavy.glb", r"<...>/NiteOwl.glb")
      bpp.place_pair(bpy.context, r"<...>/Heavy.glb", r"<...>/NiteOwl.glb", pair=17)

* from a shell::

      blender [-b] --python tools/blender_place_pair.py -- MASTER.glb PARTNER.glb
          [--pair N | --master-clip CLIP [--partner-clip CLIP]] [--list]
          [--meta anim_meta.json] [--phases] [--fps N] [--frame-start N]
          [--check] [--save OUT.blend]

``--pair`` is the index into ``anim_meta.json`` ``pairs[]`` (the ``pair`` of a clip's
``pairs`` entry).  ``--list`` prints the pairs the two GLBs can play.  ``anim_meta.json`` is
taken from the GLBs' characters folder (``characters_v<ver>/anim_meta.json``) unless
``--meta`` names it.  ``--check`` compares, on sampled frames, every body joint's head in the
Blender scene with the same formula composed from the GLB's own joint channels, and prints
the largest distance.  Without Blender, ``python blender_place_pair.py MASTER PARTNER
[--pair N]`` lists the pairs or prints the plan.

Only true-handed files (``coordinate_frame`` "right-handed-true") are accepted, and the two
GLBs and ``anim_meta.json`` must all carry it.  The functions above the "Blender side" line
need no ``bpy`` and are tested in ``tests/test_blender_place_pair.py``.

Checked with Blender 5.3 on nine PC Part 2 pairs, five of them with a height offset or a
turning master and one with ``phases`` (``--check``): every body joint's head is within
3.0 mm of the formula on the sampled frames, median under 9e-6 m; the larger
distances fall between keys, where Blender interpolates each rotation component.  No mesh
of those characters is weighted to the GamePivot bone.  Written for Blender 3.6 as well;
not run there.
"""

import bisect
import json
import math
import os
import shutil
import struct
import sys

try:
    import blender_import_level as bil
except ImportError:  # run as a script from another directory
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import blender_import_level as bil

FRAME_TRUE = bil.FRAME_TRUE
META_NAME = "anim_meta.json"
#: markers this script adds to the scene (removed again by a later placement):
#: plan event -> marker name
MARKER_NAMES = {k: "pair " + k for k in ("goto", "anchored", "release")}


class PairError(Exception):
    """The pair cannot be placed as asked; the message says why."""


# --------------------------------------------------------------------------------------
# GLB data
# --------------------------------------------------------------------------------------

_NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


class GlbReader:
    """The JSON chunk of a GLB and its float accessors, read from the file on demand (a
    character GLB is large; only the channels asked for are read)."""

    def __init__(self, path):
        self.path = path
        with open(path, "rb") as fh:
            head = fh.read(12)
            if len(head) < 12 or head[:4] != b"glTF":
                raise PairError("%s is not a GLB file" % path)
            self.doc = None
            self.bin_off = None
            while True:
                ch = fh.read(8)
                if len(ch) < 8:
                    break
                n, kind = struct.unpack("<I4s", ch)
                if kind == b"JSON":
                    self.doc = json.loads(fh.read(n).decode("utf-8"))
                    continue
                if kind == b"BIN\x00" and self.bin_off is None:
                    self.bin_off = fh.tell()
                fh.seek(n, 1)
        if self.doc is None:
            raise PairError("%s has no JSON chunk" % path)

    def accessor(self, index):
        """Accessor `index` as a list of tuples of floats (componentType FLOAT only)."""
        a = self.doc["accessors"][index]
        if a.get("componentType") != 5126:
            raise PairError("%s: accessor %d is not FLOAT" % (self.path, index))
        nc = _NCOMP[a["type"]]
        count = a["count"]
        if "bufferView" not in a:
            return [(0.0,) * nc for _ in range(count)]
        bv = self.doc["bufferViews"][a["bufferView"]]
        if bv.get("buffer", 0) != 0 or self.bin_off is None:
            raise PairError("%s: accessor %d is not in the GLB's BIN chunk" % (self.path, index))
        stride = bv.get("byteStride") or 4 * nc
        start = self.bin_off + bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        with open(self.path, "rb") as fh:
            fh.seek(start)
            raw = fh.read(stride * (count - 1) + 4 * nc if count else 0)
        fmt = "<%df" % nc
        return [struct.unpack_from(fmt, raw, i * stride) for i in range(count)]

    # -- the parts this script uses ---------------------------------------------------

    def frame(self):
        try:
            return bil.glb_frame(self.doc)
        except bil.LevelError as e:
            raise PairError("%s: %s" % (self.path, e)) from None

    def animation_names(self):
        return [a.get("name") for a in self.doc.get("animations") or []]

    def animation_index(self, name):
        for i, a in enumerate(self.doc.get("animations") or []):
            if a.get("name") == name:
                return i
        raise PairError("%s has no animation %r" % (self.path, name))

    def skin_record(self):
        skins = self.doc.get("skins") or []
        if not skins:
            raise PairError("%s has no skin" % self.path)
        rec = (skins[0].get("extras") or {}).get("watchmen") or {}
        if "motion_root_joint" not in rec:
            raise PairError(
                "%s: skins[0].extras.watchmen has no motion_root_joint (not a toolkit "
                "character GLB?)" % self.path
            )
        return skins[0], rec

    def motion_root_node(self):
        skin, rec = self.skin_record()
        return skin["joints"][rec["motion_root_joint"]]

    def clip_record(self, anim):
        """The animation's ``extras.watchmen`` (empty dict when absent)."""
        a = self.doc["animations"][anim]
        return (a.get("extras") or {}).get("watchmen") or {}

    def node_tracks(self, anim, nodes):
        """{node: {"translation": (times, values), "rotation": (times, values)}} of the
        channels animation `anim` has for `nodes` (a path without a channel is absent)."""
        a = self.doc["animations"][anim]
        want = set(nodes)
        out = {}
        for c in a.get("channels") or []:
            tgt = c.get("target") or {}
            node, path = tgt.get("node"), tgt.get("path")
            if node not in want or path not in ("translation", "rotation"):
                continue
            s = a["samplers"][c["sampler"]]
            interp = s.get("interpolation", "LINEAR")
            if interp not in ("LINEAR", "STEP"):
                raise PairError(
                    "%s: %s channel of node %d is %s; only LINEAR and STEP are read"
                    % (self.path, path, node, interp)
                )
            times = [t[0] for t in self.accessor(s["input"])]
            vals = self.accessor(s["output"])
            out.setdefault(node, {})[path] = (times, vals, interp)
        return out

    def node_rest(self, node):
        n = self.doc["nodes"][node]
        if "matrix" in n:
            raise PairError("%s: node %d has a matrix, not TRS" % (self.path, node))
        return tuple(n.get("translation", (0.0, 0.0, 0.0))), tuple(
            n.get("rotation", (0.0, 0.0, 0.0, 1.0))
        )

    def time_range(self, anim):
        """(first, last) key time over every sampler of animation `anim`."""
        a = self.doc["animations"][anim]
        lo, hi = None, None
        for s in a.get("samplers") or []:
            acc = self.doc["accessors"][s["input"]]
            mn, mx = (acc.get("min") or [None])[0], (acc.get("max") or [None])[0]
            if mn is None or mx is None:
                ts = [t[0] for t in self.accessor(s["input"])]
                mn, mx = min(ts), max(ts)
            lo = mn if lo is None else min(lo, mn)
            hi = mx if hi is None else max(hi, mx)
        return lo, hi


# --------------------------------------------------------------------------------------
# Quaternions (glTF order x, y, z, w) and transforms (translation, quaternion)
# --------------------------------------------------------------------------------------


def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def qnorm(q):
    n = math.sqrt(sum(c * c for c in q))
    if n == 0.0:
        return (0.0, 0.0, 0.0, 1.0)
    return tuple(c / n for c in q)


def qrot(q, v):
    """v turned by the unit quaternion q."""
    x, y, z, w = q
    vx, vy, vz = v
    # t = 2 * cross(q.xyz, v); v' = v + w * t + cross(q.xyz, t)
    tx = 2.0 * (y * vz - z * vy)
    ty = 2.0 * (z * vx - x * vz)
    tz = 2.0 * (x * vy - y * vx)
    return (
        vx + w * tx + (y * tz - z * ty),
        vy + w * ty + (z * tx - x * tz),
        vz + w * tz + (x * ty - y * tx),
    )


def slerp(a, b, u):
    d = sum(x * y for x, y in zip(a, b, strict=True))
    if d < 0.0:
        b, d = tuple(-c for c in b), -d
    if d > 0.9995:
        return qnorm(tuple(x + (y - x) * u for x, y in zip(a, b, strict=True)))
    th = math.acos(min(1.0, d))
    s = math.sin(th)
    wa, wb = math.sin((1.0 - u) * th) / s, math.sin(u * th) / s
    return tuple(wa * x + wb * y for x, y in zip(a, b, strict=True))


def lerp(a, b, u):
    return tuple(x + (y - x) * u for x, y in zip(a, b, strict=True))


def yaw_quat(yaw_deg):
    """R(yaw) of the pair conventions: a right-handed rotation of MINUS `yaw_deg` degrees
    about glTF +Y."""
    h = math.radians(-yaw_deg) / 2.0
    return (0.0, math.sin(h), 0.0, math.cos(h))


def compose(a, b):
    """The transform a * b (apply b, then a) of two (translation, quaternion) pairs."""
    ta, qa = a
    tb, qb = b
    r = qrot(qa, tb)
    return (ta[0] + r[0], ta[1] + r[1], ta[2] + r[2]), qnorm(qmul(qa, qb))


def sample_channel(chan, t, is_rot):
    """A (times, values, interpolation) channel at time t, clamped to its keys."""
    times, vals, interp = chan
    if t <= times[0]:
        return tuple(vals[0])
    if t >= times[-1]:
        return tuple(vals[-1])
    i = bisect.bisect_right(times, t) - 1
    if interp == "STEP":
        return tuple(vals[i])
    t0, t1 = times[i], times[i + 1]
    u = 0.0 if t1 <= t0 else (t - t0) / (t1 - t0)
    if is_rot:
        return slerp(qnorm(vals[i]), qnorm(vals[i + 1]), u)
    return lerp(vals[i], vals[i + 1], u)


class Track:
    """One node's transform over an animation: its channels, the node's rest TRS where a
    path has no channel."""

    def __init__(self, chans, rest):
        self.t = chans.get("translation")
        self.r = chans.get("rotation")
        self.rest = rest

    def at(self, g):
        tr = sample_channel(self.t, g, False) if self.t else self.rest[0]
        q = sample_channel(self.r, g, True) if self.r else self.rest[1]
        return tuple(float(c) for c in tr), qnorm(q)

    def first(self):
        """The transform at the track's first key (the first translation key)."""
        g = self.t[0][0] if self.t else (self.r[0][0] if self.r else 0.0)
        return self.at(g)


def motion_track(reader, anim):
    node = reader.motion_root_node()
    return Track(reader.node_tracks(anim, [node]).get(node, {}), reader.node_rest(node))


def written_duration(reader, anim, duration_s):
    """The clip's duration on the GLB's own time axis: ``written_duration_s`` of the
    animation's extras (a retimed clip differs from the game's duration), else
    `duration_s`."""
    rec = reader.clip_record(anim)
    w = rec.get("written_duration_s")
    return float(w) if w else float(duration_s)


# --------------------------------------------------------------------------------------
# anim_meta.json and the pair
# --------------------------------------------------------------------------------------


def find_meta(glb_path):
    """``anim_meta.json`` of the characters folder a GLB lies in
    (``characters_v<ver>/<folder>/<variant>.glb``), or None."""
    d = os.path.dirname(os.path.abspath(glb_path))
    for cand in (os.path.join(os.path.dirname(d), META_NAME), os.path.join(d, META_NAME)):
        if os.path.isfile(cand):
            return cand
    return None


def load_meta(path):
    with open(path, encoding="utf-8") as fh:
        meta = json.load(fh)
    cf = meta.get("coordinate_frame")
    if cf != FRAME_TRUE:
        raise PairError(
            "%s has coordinate_frame %r; this script reads %r files only" % (path, cf, FRAME_TRUE)
        )
    if not isinstance(meta.get("pairs"), list):
        raise PairError("%s has no pairs[]" % path)
    return meta


def candidate_pairs(meta, master_names, partner_names):
    """[(index into pairs[], pair)] whose master clip is in `master_names` and partner
    clip in `partner_names`."""
    ms, ps = set(master_names), set(partner_names)
    return [
        (i, p)
        for i, p in enumerate(meta["pairs"])
        if p.get("master_clip") in ms and p.get("partner_clip") in ps
    ]


def choose_pair(cands, pair=None, master_clip=None, partner_clip=None):
    """(index, pair) of `cands` picked by index `pair`, or by master clip (and partner
    clip when the master clip has several partners)."""
    if pair is not None:
        for i, p in cands:
            if i == pair:
                return i, p
        raise PairError("pair %d is not one these two GLBs can play" % pair)
    if master_clip is None:
        raise PairError("name a pair (an index of pairs[]) or a master clip")
    hits = [
        (i, p)
        for i, p in cands
        if p["master_clip"] == master_clip
        and (partner_clip is None or p["partner_clip"] == partner_clip)
    ]
    if not hits:
        raise PairError(
            "no pair of these two GLBs has master clip %r%s"
            % (master_clip, "" if partner_clip is None else " and partner clip %r" % partner_clip)
        )
    if len(hits) > 1:
        raise PairError(
            "master clip %r has %d partners in this GLB: %s; give the partner clip or the "
            "pair index"
            % (master_clip, len(hits), ", ".join("%d %s" % (i, p["partner_clip"]) for i, p in hits))
        )
    return hits[0]


def pair_line(i, p):
    tl = p.get("timeline") or {}
    flags = []
    if p.get("primary"):
        flags.append("primary")
    if tl.get("anchor_rotation_unverified"):
        flags.append("anchor_rotation_unverified")
    return "%4d  %-34s %-34s %-10s %s" % (
        i,
        p["master_clip"],
        p["partner_clip"],
        p.get("confidence") or "-",
        " ".join(flags),
    )


# --------------------------------------------------------------------------------------
# The plan: timing and the two actors' node transforms
# --------------------------------------------------------------------------------------


def pair_clock(pair):
    """(start_playpos, playpos_per_second, seconds until the master's play position
    reaches 1) of the pair's timeline."""
    tl = pair.get("timeline") or {}
    m = tl.get("master") or {}
    sp = tl.get("start_playpos", m.get("start_playpos", 0.0)) or 0.0
    pps = tl.get("playpos_per_second")
    if not pps:
        dur = m.get("duration_s") or pair["master_duration_s"]
        pps = (m.get("speed") or 1.0) / dur
    if pps <= 0:
        raise PairError("pair has no positive play rate")
    return float(sp), float(pps), (1.0 - float(sp)) / float(pps)


def anchor_weight(pair, t):
    """How far the partner is on its anchored trajectory at play time t (0 = holds its
    entry pose, 1 = anchored), from ``timeline.partner``."""
    pt = (pair.get("timeline") or {}).get("partner") or {}
    if pt.get("anchored_from_start") or pt.get("absolute") is False:
        return 1.0
    goto = pt.get("goto_target")
    if not goto or goto.get("time_s") is None:
        return 0.0
    tg = float(goto["time_s"])
    blend = float(pt.get("blend_s") or 0.0)
    if t < tg:
        return 0.0
    if blend <= 0.0:
        return 1.0
    return min(1.0, (t - tg) / blend)


def partner_node(placement, track, g, first):
    """The partner's node transform (glTF, master clip space) at GLB time g, anchored:
    T(partner_start) * T(0, partner_height_offset_m, 0) * R(partner_yaw) *
    T(GP(g) - GP(0)|xz) * R(q(g))."""
    sx, sz = placement["partner_start_xz"]
    sy = float(placement.get("partner_height_offset_m") or 0.0)
    gp, q = track.at(g)
    d = (gp[0] - first[0][0], gp[1], gp[2] - first[0][2])
    return compose(((float(sx), sy, float(sz)), yaw_quat(placement["partner_yaw_deg"])), (d, q))


def build_plan(pair, master, partner, fps, frame_start=1, phases=False):
    """Timing and per-frame node transforms of a pair.

    `master` / `partner`: dicts with ``track`` (the GamePivot Track), ``written_s`` (the
    clip's duration on the GLB's time axis) and ``duration_s`` (the game's).  Returns a dict:
    ``strips`` {role: (glb_time_start, glb_time_end)} played over scene frames
    ``frame_start`` .. ``frame_end``; ``frames`` [(frame, t, playpos, {role: (loc, quat)})]
    in glTF space, one per integer frame; ``markers`` [(name, frame)]."""
    if fps <= 0:
        raise PairError("fps must be positive")
    sp, pps, length = pair_clock(pair)
    placement = pair["placement"]
    if placement.get("partner_start_xz") is None or placement.get("partner_yaw_deg") is None:
        raise PairError("pair has no placement")
    frame_end = frame_start + length * fps
    strips = {
        "master": (sp * master["written_s"], master["written_s"]),
        "partner": (sp * partner["written_s"], partner["written_s"]),
    }
    p_first = partner["track"].first()
    entry = partner_node(placement, partner["track"], strips["partner"][0], p_first)
    frames = []
    n = int(math.ceil(length * fps - 1e-9))
    for k in range(n + 1):
        t = min(k / fps, length)
        pp = sp + t * pps
        gm = pp * master["written_s"]
        gpn = pp * partner["written_s"]
        m = master["track"].at(gm)
        p = partner_node(placement, partner["track"], gpn, p_first)
        if phases:
            w = anchor_weight(pair, t)
            if w < 1.0:
                p = (lerp(entry[0], p[0], w), slerp(entry[1], p[1], w))
        frames.append((frame_start + k, t, pp, {"master": m, "partner": p}))
    markers = []
    pt = (pair.get("timeline") or {}).get("partner") or {}
    goto = pt.get("goto_target")
    if goto and goto.get("time_s") is not None:
        markers.append(("goto", frame_start + float(goto["time_s"]) * fps))
    if pt.get("anchored_from_s") is not None:
        markers.append(("anchored", frame_start + float(pt["anchored_from_s"]) * fps))
    rel = pt.get("release")
    if rel and rel.get("time_s") is not None:
        markers.append(("release", frame_start + float(rel["time_s"]) * fps))
    return {
        "start_playpos": sp,
        "playpos_per_second": pps,
        "length_s": length,
        "frame_start": frame_start,
        "frame_end": frame_end,
        "fps": fps,
        "strips": strips,
        "frames": frames,
        "markers": markers,
    }


def replace_markers(markers, events):
    """Put the plan's `events` [(event, frame)] into the scene's `markers`, in place of
    those of an earlier placement (the three MARKER_NAMES); every other marker stays."""
    for m in [m for m in markers if m.name in MARKER_NAMES.values()]:
        markers.remove(m)
    for event, frame in events:
        markers.new(MARKER_NAMES[event], frame=int(round(frame)))


def to_blender(loc, quat):
    """glTF (translation, xyzw) -> Blender (location, wxyz)."""
    return bil.gltf_to_blender(loc, quat)


def continuous(quats):
    """Blender wxyz quaternions with the sign of each chosen next to the previous one."""
    out = []
    for q in quats:
        if out and sum(a * b for a, b in zip(out[-1], q, strict=True)) < 0.0:
            q = tuple(-c for c in q)
        out.append(q)
    return out


# --------------------------------------------------------------------------------------
# Joints, for the check: the GLB's own joint channels composed down the hierarchy
# --------------------------------------------------------------------------------------


class Skeleton:
    """The body skin's joints of a GLB with their channels in one animation."""

    def __init__(self, reader, anim):
        skin, rec = reader.skin_record()
        self.nodes = list(skin["joints"])
        self.parents = list(rec.get("joint_parents") or [])
        if len(self.parents) != len(self.nodes):
            raise PairError("%s: joint_parents does not match the skin" % reader.path)
        self.names = list(
            rec.get("joint_nodes") or [reader.doc["nodes"][n].get("name") for n in self.nodes]
        )
        self.motion_root = rec["motion_root_joint"]
        chans = reader.node_tracks(anim, self.nodes)
        self.tracks = [Track(chans.get(n, {}), reader.node_rest(n)) for n in self.nodes]

    def world(self, g):
        """[(translation, quaternion)] of every joint at GLB time g, relative to the
        armature's origin (the joints' parent chain composed; GamePivot-relative)."""
        out = [None] * len(self.nodes)

        def go(k):
            if out[k] is None:
                loc = self.tracks[k].at(g)
                p = self.parents[k]
                out[k] = loc if p < 0 else compose(go(p), loc)
            return out[k]

        for k in range(len(self.nodes)):
            go(k)
        return out


# --------------------------------------------------------------------------------------
# Opening the inputs
# --------------------------------------------------------------------------------------


def open_inputs(master_glb, partner_glb, meta_path=None):
    """(master reader, partner reader, anim_meta dict, meta path), frames checked."""
    rm, rp = GlbReader(master_glb), GlbReader(partner_glb)
    for r in (rm, rp):
        if r.frame() != FRAME_TRUE:
            raise PairError(
                "%s has no coordinate_frame %r (a mirrored export); this script reads "
                "true-handed files only" % (r.path, FRAME_TRUE)
            )
    meta_path = meta_path or find_meta(master_glb) or find_meta(partner_glb)
    if not meta_path:
        raise PairError("no %s beside the GLBs; give its path" % META_NAME)
    return rm, rp, load_meta(meta_path), meta_path


def actor(reader, clip, duration_s):
    anim = reader.animation_index(clip)
    return {
        "reader": reader,
        "clip": clip,
        "anim": anim,
        "duration_s": float(duration_s),
        "written_s": written_duration(reader, anim, duration_s),
        "track": motion_track(reader, anim),
    }


def prepare(
    master_glb, partner_glb, meta_path=None, pair=None, master_clip=None, partner_clip=None
):
    """(pair index, pair, master actor, partner actor, meta path)."""
    rm, rp, meta, meta_path = open_inputs(master_glb, partner_glb, meta_path)
    cands = candidate_pairs(meta, rm.animation_names(), rp.animation_names())
    if not cands:
        raise PairError(
            "no pair of %s has its master clip in %s and its partner clip in %s"
            % (meta_path, os.path.basename(master_glb), os.path.basename(partner_glb))
        )
    idx, p = choose_pair(cands, pair, master_clip, partner_clip)
    return (
        idx,
        p,
        actor(rm, p["master_clip"], p["master_duration_s"]),
        actor(rp, p["partner_clip"], p["partner_duration_s"]),
        meta_path,
    )


# --------------------------------------------------------------------------------------
# Blender side
# --------------------------------------------------------------------------------------

try:
    import bpy
except ImportError:  # the functions above work without Blender
    bpy = None


def _log(msg):
    print("[watchmen pair] " + msg)
    sys.stdout.flush()


def _new_actions(before):
    return [a for a in bpy.data.actions if a.name not in before]


def _import_actor(context, act, coll, tmpdir, role):
    """Import an actor's GLB pruned to its scene and its one clip into `coll`; parent
    its top-level objects to a new Empty.  Returns (empty, armature, action)."""
    r = act["reader"]
    doc = bil.prune_gltf(r.doc, keep_animation=act["clip"])
    path = os.path.join(tmpdir, "%s.glb" % role)
    bil.write_glb(path, doc, r.path)
    acts_before = set(bpy.data.actions.keys())
    try:
        objs, colls = bil._import_glb(context, path)
    except bil.LevelError as e:
        raise PairError(str(e).replace(path, r.path)) from None
    bil._move(objs, coll)
    bil._drop_empty(colls)
    stem = os.path.splitext(os.path.basename(r.path))[0]
    empty = bpy.data.objects.new(("%s %s" % (role, stem))[:63], None)
    empty.rotation_mode = "QUATERNION"
    empty.empty_display_size = 0.3
    coll.objects.link(empty)
    for o in objs:
        if o.parent is None:
            o.parent = empty
    arms = [o for o in objs if o.type == "ARMATURE"]
    if len(arms) != 1:
        raise PairError("%s: expected one armature, the import made %d" % (r.path, len(arms)))
    arm = arms[0]
    new = _new_actions(acts_before)
    clip = act["clip"]
    pick = [a for a in new if a.name == clip or a.name.startswith(clip + "_")] or new
    if len(pick) != 1:
        raise PairError(
            "%s: cannot tell which imported action is %r (%s)"
            % (r.path, clip, ", ".join(a.name for a in new) or "none")
        )
    return empty, arm, pick[0]


def _action_frame(reader, anim, action):
    """f(g): the action frame of GLB time g, measured from the action's frame range
    against the animation's key-time range (the importer's fps is not assumed)."""
    g0, g1 = reader.time_range(anim)
    a0, a1 = action.frame_range
    if g1 is None or g1 <= g0 or a1 <= a0:
        return lambda g: a0
    k = (a1 - a0) / (g1 - g0)
    return lambda g: a0 + (g - g0) * k


def _play_strip(arm, action, f_of_g, g_start, g_end, frame_start, frame_end, name):
    ad = arm.animation_data or arm.animation_data_create()
    ad.action = None
    for tr in ad.nla_tracks:
        tr.mute = True
    track = ad.nla_tracks.new()
    track.name = "watchmen pair"
    strip = track.strips.new(name[:63], int(frame_start), action)
    if hasattr(strip, "action_slot") and getattr(strip, "action_slot", None) is None:
        slots = getattr(action, "slots", None)
        if slots:
            strip.action_slot = slots[0]
    a_start, a_end = f_of_g(g_start), f_of_g(g_end)
    strip.action_frame_start = a_start
    strip.action_frame_end = a_end
    strip.scale = (frame_end - frame_start) / max(a_end - a_start, 1e-6)
    strip.extrapolation = "HOLD"
    strip.blend_type = "REPLACE"
    return strip


def _key_empty(empty, frames, role):
    prefs = bpy.context.preferences.edit
    keep = prefs.keyframe_new_interpolation_type
    prefs.keyframe_new_interpolation_type = "LINEAR"
    try:
        locs, quats = [], []
        for _f, _t, _pp, poses in frames:
            loc, q = to_blender(*poses[role])
            locs.append(loc)
            quats.append(q)
        quats = continuous(quats)
        for (f, _t, _pp, _poses), loc, q in zip(frames, locs, quats, strict=True):
            empty.location = loc
            empty.rotation_quaternion = q
            empty.keyframe_insert(data_path="location", frame=f)
            empty.keyframe_insert(data_path="rotation_quaternion", frame=f)
    finally:
        prefs.keyframe_new_interpolation_type = keep


def place_pair(
    context,
    master_glb,
    partner_glb,
    pair=None,
    master_clip=None,
    partner_clip=None,
    meta=None,
    phases=False,
    fps=None,
    frame_start=1,
    check=False,
):
    """Import the two GLBs and place pair `pair` (or the pair of `master_clip` /
    `partner_clip`).  Returns a summary dict (also stored as JSON in the collection's
    ``watchmen_pair`` property); with `check`, it holds the check's figures."""
    import tempfile

    if getattr(context, "mode", "OBJECT") != "OBJECT":
        raise PairError("switch to Object Mode first")
    idx, p, am, ap, meta_path = prepare(
        master_glb, partner_glb, meta, pair, master_clip, partner_clip
    )
    scene = context.scene
    if fps:
        scene.render.fps, scene.render.fps_base = int(fps), 1.0
    rate = scene.render.fps / scene.render.fps_base
    plan = build_plan(p, am, ap, rate, int(frame_start), phases)
    tl = p.get("timeline") or {}
    _log(
        "pair %d: %s (master) + %s (partner), %.3f s at playpos %.3f..1, %s"
        % (
            idx,
            p["master_clip"],
            p["partner_clip"],
            plan["length_s"],
            plan["start_playpos"],
            p.get("confidence"),
        )
    )
    if tl.get("anchor_rotation_unverified"):
        _log(
            "the master turns %.1f deg while the partner is anchored: the engine swings the "
            "partner with it (up to %.2f m from the marker); placed on the fixed marker"
            % (
                tl.get("master_yaw_change_deg") or 0.0,
                tl.get("anchor_drift_if_master_turns_m") or 0.0,
            )
        )
    height = p["placement"].get("partner_height_offset_m")
    if height is None:
        _log("anim_meta.json has no partner_height_offset_m (toolkit before 1.10.0): taken as 0")
    coll = bpy.data.collections.new(("Pair %d %s" % (idx, p["master_clip"]))[:63])
    scene.collection.children.link(coll)
    tmpdir = tempfile.mkdtemp(prefix="watchmen_pair_")
    actors = {}
    try:
        for role, act in (("master", am), ("partner", ap)):
            empty, arm, action = _import_actor(context, act, coll, tmpdir, role)
            f_of_g = _action_frame(act["reader"], act["anim"], action)
            g0, g1 = plan["strips"][role]
            _play_strip(
                arm, action, f_of_g, g0, g1, plan["frame_start"], plan["frame_end"], act["clip"]
            )
            _key_empty(empty, plan["frames"], role)
            empty["watchmen_pair"] = idx
            empty["watchmen_role"] = role
            empty["watchmen_clip"] = act["clip"]
            empty["watchmen_glb"] = os.path.abspath(act["reader"].path)
            actors[role] = (empty, arm)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    scene.frame_start = plan["frame_start"]
    scene.frame_end = int(math.ceil(plan["frame_end"] - 1e-9))
    replace_markers(scene.timeline_markers, plan["markers"])
    scene.frame_set(plan["frame_start"])
    summary = {
        "pair": idx,
        "master_clip": p["master_clip"],
        "partner_clip": p["partner_clip"],
        "master_glb": os.path.abspath(master_glb),
        "partner_glb": os.path.abspath(partner_glb),
        "anim_meta": os.path.abspath(meta_path),
        "confidence": p.get("confidence"),
        "partner_height_offset_m": height,
        "anchor_rotation_unverified": bool(tl.get("anchor_rotation_unverified")),
        "phases": bool(phases),
        "fps": rate,
        "frame_start": plan["frame_start"],
        "frame_end": plan["frame_end"],
        "start_playpos": plan["start_playpos"],
        "playpos_per_second": plan["playpos_per_second"],
        "blender": bpy.app.version_string,
    }
    if check:
        summary["check"] = check_pair(context, plan, {"master": am, "partner": ap}, actors)
    coll["watchmen_pair"] = json.dumps(summary, sort_keys=True)
    return summary


def check_pair(context, plan, acts, actors, samples=40):
    """Largest and median distance between every body joint's head in the scene and the
    same joint by the formula from the GLB's own channels, over up to `samples` frames.
    The GamePivot joint is left out (the Empty moves it a second time)."""
    scene = context.scene
    frames = plan["frames"]
    step = max(1, len(frames) // samples)
    picked = frames[::step]
    if frames[-1] not in picked:
        picked.append(frames[-1])
    skels = {role: Skeleton(a["reader"], a["anim"]) for role, a in acts.items()}
    out = {}
    errs_all = []
    for role, (_empty, arm) in actors.items():
        sk = skels[role]
        written = acts[role]["written_s"]
        errs = []
        missing = set()
        for f, _t, pp, poses in picked:
            scene.frame_set(f)
            dg = context.evaluated_depsgraph_get()
            ev = arm.evaluated_get(dg)
            mw = ev.matrix_world
            joints = sk.world(pp * written)
            node = poses[role]
            for k, j in enumerate(joints):
                if k == sk.motion_root:
                    continue
                pb = ev.pose.bones.get(sk.names[k])
                if pb is None:
                    missing.add(sk.names[k])
                    continue
                want_gl = compose(node, j)[0]
                want = to_blender(want_gl, (0.0, 0.0, 0.0, 1.0))[0]
                got = mw @ pb.head
                errs.append(math.dist(want, tuple(got)))
        errs.sort()
        out[role] = {
            "frames": len(picked),
            "joint_samples": len(errs),
            "max_m": errs[-1] if errs else None,
            "median_m": errs[len(errs) // 2] if errs else None,
            "bones_not_found": sorted(missing),
        }
        errs_all += errs
        _log(
            "check %s: %d joint samples on %d frames, max %.2e m, median %.2e m"
            % (
                role,
                len(errs),
                len(picked),
                out[role]["max_m"] or 0.0,
                out[role]["median_m"] or 0.0,
            )
        )
    scene.frame_set(plan["frame_start"])
    return out


def list_pairs(master_glb, partner_glb, meta=None):
    """The pairs the two GLBs can play, one line each (also printed)."""
    rm, rp, m, meta_path = open_inputs(master_glb, partner_glb, meta)
    cands = candidate_pairs(m, rm.animation_names(), rp.animation_names())
    lines = [pair_line(i, p) for i, p in cands]
    print("%d pairs (%s)" % (len(lines), meta_path))
    for ln in lines:
        print(ln)
    return lines


def parse_args(argv):
    import argparse

    ap = argparse.ArgumentParser(
        prog="blender --python blender_place_pair.py --",
        description="Place a watchmen paired animation (master + partner GLB) in Blender.",
    )
    ap.add_argument("master", help="the master's character GLB")
    ap.add_argument("partner", help="the partner's character GLB")
    ap.add_argument("--pair", type=int, help="index into anim_meta.json pairs[]")
    ap.add_argument("--master-clip", help="the master clip (instead of --pair)")
    ap.add_argument("--partner-clip", help="the partner clip, when the master clip has several")
    ap.add_argument("--meta", help="anim_meta.json (default: the GLBs' characters folder)")
    ap.add_argument("--list", action="store_true", help="list the pairs the two GLBs can play")
    ap.add_argument(
        "--phases",
        action="store_true",
        help="hold the partner's entry pose until its go-to event, then blend (timeline phases)",
    )
    ap.add_argument("--fps", type=int, help="set the scene's frame rate first")
    ap.add_argument("--frame-start", type=int, default=1, help="scene frame of t = 0 (default 1)")
    ap.add_argument("--check", action="store_true", help="compare the scene with the formula")
    ap.add_argument("--save", metavar="OUT.blend", help="save the scene to this file")
    return ap.parse_args(argv)


def _plan_text(args):
    idx, p, am, ap, meta_path = prepare(
        args.master, args.partner, args.meta, args.pair, args.master_clip, args.partner_clip
    )
    plan = build_plan(p, am, ap, float(args.fps or 30), args.frame_start, args.phases)
    first, last = plan["frames"][0], plan["frames"][-1]

    def pose(fr, role):
        loc, q = fr[3][role]
        return {"translation": [round(c, 4) for c in loc], "rotation": [round(c, 4) for c in q]}

    return {
        "pair": idx,
        "master_clip": p["master_clip"],
        "partner_clip": p["partner_clip"],
        "anim_meta": meta_path,
        "fps": plan["fps"],
        "frame_start": plan["frame_start"],
        "frame_end": round(plan["frame_end"], 3),
        "strips_glb_s": {k: [round(v, 4) for v in s] for k, s in plan["strips"].items()},
        "markers": [[n, round(f, 2)] for n, f in plan["markers"]],
        "first_frame_gltf": {r: pose(first, r) for r in ("master", "partner")},
        "last_frame_gltf": {r: pose(last, r) for r in ("master", "partner")},
    }


def main(argv):
    """Command line: list the pairs, or place one (and save).  Without Blender, list the
    pairs or print the plan."""
    if not argv:
        print(__doc__)
        return 0
    args = parse_args(argv)
    try:
        if args.list or (args.pair is None and args.master_clip is None):
            list_pairs(args.master, args.partner, args.meta)
            return 0
        if bpy is None:
            print(json.dumps(_plan_text(args), indent=1))
            return 0
        if (
            bpy.app.background
            and not bpy.data.filepath
            and sorted(o.name for o in bpy.data.objects) == ["Camera", "Cube", "Light"]
        ):
            bpy.data.objects.remove(bpy.data.objects["Cube"])  # the start-up cube
        summary = place_pair(
            bpy.context,
            args.master,
            args.partner,
            pair=args.pair,
            master_clip=args.master_clip,
            partner_clip=args.partner_clip,
            meta=args.meta,
            phases=args.phases,
            fps=args.fps,
            frame_start=args.frame_start,
            check=args.check,
        )
    except (PairError, OSError, ValueError) as e:
        _log("error: %s" % e)
        return 1
    _log(json.dumps(summary, sort_keys=True))
    if args.save:
        out = os.path.abspath(args.save)
        bpy.ops.wm.save_as_mainfile(filepath=out)
        _log("saved %s" % out)
    return 0


if __name__ == "__main__":
    _argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    if bpy is None or (
        "--" not in sys.argv and os.path.abspath(sys.argv[0]) == os.path.abspath(__file__)
    ):
        _argv = sys.argv[1:]
    _rc = main(_argv)
    if _rc and (bpy is None or bpy.app.background):
        sys.exit(_rc)
