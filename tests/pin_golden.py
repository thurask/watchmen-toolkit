"""Golden snapshots of what a function writes: every file under an output
folder (its bytes as SHA-256; a .glb by `test_glb_golden.fingerprint`, which
tolerates the last bits of float64 transforms between platforms; a .png as its
pixels, since Pillow and zlib builds compress the same pixels to other bytes;
a file under a folder named in `names_only` by its name alone) together with
whatever else the test records (return value, status dict, log lines), checked
against the table `tests/data/<name>.json`.

A change meant to leave the output as it is leaves every case passing.  A
change meant to alter it records the table again on purpose:
`WM_PIN_RECORD=1` in the environment writes each case from the code as it
stands instead of checking it.
"""

import hashlib
import json
import os
from pathlib import Path

from PIL import Image

import test_glb_golden as tgg

DATA = Path(__file__).resolve().parent / "data"
RECORD = os.environ.get("WM_PIN_RECORD") == "1"


def files(root, names_only=()):
    """{relative path: SHA-256 | GLB fingerprint | None} for every file under
    `root`; None for a file under one of the top folders `names_only`."""
    root = Path(root)
    out = {}
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        if rel.split("/", 1)[0] in names_only:
            out[rel] = None
        elif p.suffix == ".png":
            with Image.open(p) as im:
                px = ("%s %dx%d " % (im.mode, *im.size)).encode() + im.tobytes()
            out[rel] = "pixels " + hashlib.sha256(px).hexdigest()
        elif p.suffix == ".glb":
            sha, content, sums, scale = tgg.fingerprint(p)
            out[rel] = {"sha256": sha, "content": content, "sums": sums, "scale": scale}
        else:
            out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def scrub(obj, root):
    """`obj` with the text of the folder `root` replaced by "<tmp>" in every string."""
    texts = sorted({str(root), Path(root).as_posix()}, key=len, reverse=True)

    def go(x):
        if isinstance(x, str):
            for t in texts:
                x = x.replace(t, "<tmp>")
            return x
        if isinstance(x, dict):
            return {k: go(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [go(v) for v in x]
        return x

    return go(obj)


class Table:
    """The recorded cases of one test module."""

    def __init__(self, name):
        self.path = DATA / (name + ".json")

    def _load(self):
        if not self.path.exists():
            return {}
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def check(self, case, snap):
        snap = json.loads(json.dumps(snap))
        if RECORD:
            table = self._load()
            table[case] = snap
            with open(self.path, "w", encoding="utf-8", newline="\n") as f:
                json.dump(dict(sorted(table.items())), f, indent=1, sort_keys=True)
                f.write("\n")
            return
        ref = self._load().get(case)
        assert ref is not None, "%s: no recorded case (WM_PIN_RECORD=1 records it)" % case
        _same(case, ref, snap)


def _same(case, ref, new):
    assert set(ref) == set(new), "%s: recorded %s, now %s" % (case, sorted(ref), sorted(new))
    for key in ref:
        if key != "files":
            assert new[key] == ref[key], "%s: %s changed; now %r" % (case, key, new[key])
            continue
        rf, nf = ref["files"], new["files"]
        assert sorted(rf) == sorted(nf), "%s: files %s, now %s" % (case, sorted(rf), sorted(nf))
        for rel, r in rf.items():
            n = nf[rel]
            msg = "%s: %s changed; now %r" % (case, rel, n)
            if not isinstance(r, dict):
                assert n == r, msg
                continue
            if n["sha256"] == r["sha256"]:
                continue
            assert not tgg.STRICT, msg
            assert n["content"] == r["content"], msg
            tol = tgg.TOLERANCE * max(r["scale"], 1.0)
            assert all(abs(a - b) <= tol for a, b in zip(n["sums"], r["sums"])), msg
