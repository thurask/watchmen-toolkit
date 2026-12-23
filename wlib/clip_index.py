"""Which `.animation` file a clip name means.  The names are file names without the
folder, and a name can be stored in more than one folder of extracted/Animation
(the shipped Part 2 sets: 8 poses in both BS2/FACE and EN1/FACE, no body clip,
measured), so every lookup takes its winner from here: names are compared stripped
and without regard to letter case, a body clip comes before a FACE pose, the
folders in the order asked for, then the path order.
"""

import glob
import os


def clip_name(path):
    """The clip name of an `.animation` file (some are stored as "X .animation")."""
    return os.path.basename(path).removesuffix(".animation").strip()


def is_face(path):
    """Is the file one of the expression poses (a FACE folder)?"""
    return os.path.basename(os.path.dirname(path)) == "FACE"


def clip_paths(extract_out):
    """{clip name in lower case: [paths]} of the whole extract, the winner first."""
    root = os.path.join(extract_out, "extracted", "Animation")
    files = sorted(glob.glob(os.path.join(root, "**", "*.animation"), recursive=True))
    out = {}
    for f in sorted(files, key=is_face):  # stable: the path order within each half
        out.setdefault(clip_name(f).lower(), []).append(f)
    return out


def body_duplicates(paths):
    """{clip name in lower case: [paths]} of the names more than one body clip has.  A
    list of `paths` (clip_paths) or of one skeleton's files."""
    out = {}
    for k, files in paths.items():
        body = [f for f in files if not is_face(f)]
        if len(body) > 1:
            out[k] = body
    return out
