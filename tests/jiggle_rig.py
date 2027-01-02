"""The three-joint jiggle rig of test_jiggle_solver and test_jiggle_default: a root, a
parent and one jiggle bone LEVER away from it.  test_phys_v2 turns the same rig about
one axis and a pivot of its choice and keeps its own palettes."""

import numpy as np

from wlib import jiggle_d6
from conftest import rot_vector

LEVER = np.array([0.0, 0.05, 0.1225])  # parent -> bone, in the parent frame (|r| = 0.1323)
PARENT_ORIGIN = np.array([0.0, 1.0, 0.0])
PROPS = dict(jiggle_d6.FILE_DEFAULTS)


def palettes(rotvecs, shift=None):
    """Parent (and the rigid jiggle bone) rotated by rotvecs[f] about PARENT_ORIGIN."""
    F = len(rotvecs)
    P = np.zeros((F, 3, 3, 4))
    P[:, 0, :, :3] = np.eye(3)
    for f in range(F):
        R = jiggle_d6.rotvec_to_mat(np.asarray(rotvecs[f], float))
        t = PARENT_ORIGIN - R @ PARENT_ORIGIN + (shift[f] if shift is not None else 0.0)
        for k in (1, 2):
            P[f, k, :, :3] = R
            P[f, k, :, 3] = t
    return P


def dev(out, f):
    """Deviation of the jiggle bone from its parent at frame f, parent frame, degrees."""
    Rp = out[f, 1, :, :3].astype(np.float64)
    Rk = out[f, 2, :, :3].astype(np.float64)
    return np.degrees(rot_vector(Rp.T @ Rk))


def solver(P, fps, bind, **kw):
    kw.setdefault("props", PROPS)
    return jiggle_d6.apply_jiggle(P, fps, bind, model="solver", **kw)
