"""A made-up skinned ModelRes, header and stream, in the Part 2 layout and either
byte order: a node table with real transforms, a texture list and any number of
vertex-format-6 pieces on the unnamed root node."""

import struct

import numpy as np

import test_part1_model_header as tm
from conftest import synthetic_nodes

#: vertex stride of format 6: PC, console
STRIDE = {"<": 56, ">": 44}


def positions(nv):
    """`nv` points spread over all three axes."""
    return [(0.1 + 0.05 * i, 0.2 + 0.07 * (i % 3), 0.3 + 0.11 * (i % 5)) for i in range(nv)]


def vertex(order, pos, joints):
    """One format-6 vertex: normal +Z, white, uv from x and y, tangent +X, bitangent
    +Y, bound to joints[0] with weight 1."""
    j0, j1, j2, j3 = joints
    if order == ">":
        b = struct.pack(">3f", *pos) + tm._packed(0, 0, 1) + b"\xff" * 4
        b += np.array(pos[:2], ">f2").tobytes() + tm._packed(1, 0, 0) + tm._packed(0, 1, 0)
        return b + bytes([j3, j0, j1, j2]) + struct.pack(">4e", 1, 0, 0, 0)
    b = tm._vertex(*pos, pos[0], pos[1])
    b = b[:20] + b"\xff" * 4 + b[24:]
    return b + bytes([j2, j1, j0, j3]) + struct.pack("<4e", 1, 0, 0, 0)


def build(
    order,
    joints,
    names=None,
    nv=8,
    nsub=1,
    materials=None,
    piece_mats=None,
    piece_names=None,
    points=None,
):
    """-> (header, stream).

    joints       vertex i of every piece is bound to joints[i][0]
    names        the node names (None: conftest.NODE_NAMES)
    materials    texture stems, or whole paths (with a '/'); None: no texture list
    piece_mats   index into `materials` per piece (None: piece k takes texture k,
                 one past the list none)
    piece_names  None: Piece0, Piece1, ...
    points       positions of the vertices (None: positions(nv))"""
    console = "x360" if order == ">" else None
    tris = [(i, i + 1, i + 2) for i in range(nv - 2)]
    ib = b"".join(struct.pack(order + "3H", *t) for t in tris)
    vb = b"".join(vertex(order, p, j) for p, j in zip(points or positions(nv), joints))
    paths = [m if "/" in m else "/textures/%s.dds" % m for m in materials or ()]
    h = tm._str("ModelRes", order) + tm._bag(order, True)
    h += struct.pack(order + "IBIB", 0, 1, 0xFFFFFFFF, 0) + struct.pack(order + "II", 0, 0)
    h += struct.pack(order + "6f", 0, 0, 0, 1, 1, 1)
    h += struct.pack(order + "I", len(paths))
    h += b"".join(b"\x01" + tm._str(p, order) for p in paths)
    h += struct.pack(order + "I", 0)  # no pivot books
    nodes = synthetic_nodes(names)
    h += struct.pack(order + "I", len(nodes))
    for i, (name, pos, quat, parent) in enumerate(nodes):
        h += struct.pack(order + "7f", *(float(x) for x in (*pos, *quat))) + tm._str(name, order)
        h += struct.pack(order + "IiI", 0, parent, 0 if i else 1)
        if i == 0:
            h += struct.pack(order + "I", nsub)
            for k in range(nsub):
                tex = piece_mats[k] if piece_mats is not None else k
                h += tm._str(piece_names[k] if piece_names else "Piece%d" % k, order)
                h += struct.pack(order + "2I", 1, tex) if tex < len(paths) else bytes(4)
                h += bytes(2) + struct.pack(order + "I", 0) + bytes(2)
                h += tm._meshbuffer(order, 6, nv, len(ib)) + bytes(4)
        # no shadow hull, no occluder, no volumes, no particle surfaces
        h += bytes(4) + b"\0" + bytes(12)
    return h + bytes(24), tm._bulk(vb, ib, console) * nsub
