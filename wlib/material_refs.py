"""What a model says about its materials: the textures of the ModelRes header
material list (`extract_materials`), a texture asset path as a reference
(`texture_ref`) and as the key a TextureIndex files it under
(`texture_key`), and the bare name of a path (`material_stem`).
"""

import os
import re
import sys


# the flat wlib modules import each other by name (`import kapow_props`); one path
# setup for this module, also when it is run as a script or loaded by file path.
# Append, never insert(0): flat module names must not shadow the stdlib.
_WLIB = os.path.dirname(os.path.abspath(__file__))
if _WLIB not in sys.path:
    sys.path.append(_WLIB)
import extract_paths  # noqa: E402


_TEX_RE = re.compile(rb"/[ -~]*?\.(?:bmp|tga|dds|png|jpg)", re.I)


def texture_key(path):
    """Asset path -> the key it has in a TextureIndex: '/'-separated, lower case, no
    leading slash, the same parts `safe()` keeps ('' / '.' / '..' dropped, ':' -> '_')."""
    parts = [p for p in str(path).replace("\\", "/").split("/") if p not in ("", ".", "..")]
    return "/".join(p.replace(":", "_") for p in parts).lower()


class TexRef(str):
    """A material name that remembers the texture ASSET PATH its model stores.

    The model header lists full paths ('/art/characters/bikers/textures/head.bmp',
    ModelRes::Read 0x547006) and the engine loads exactly that asset (0x49b2b2 ->
    AssetManager 0x55243f); the bare name ('head') is not unique in the game data.
    It still reads, prints and compares like the plain name, but two TexRefs with
    different paths are different materials (dict / set keys included)."""

    __slots__ = ("path",)

    def __new__(cls, name, path=None):
        o = str.__new__(cls, name)
        o.path = path or None
        return o

    def __eq__(self, other):
        if not str.__eq__(self, other):
            return False
        po = getattr(other, "path", None)
        return not (self.path and po) or texture_key(self.path) == texture_key(po)

    def __ne__(self, other):
        return not self.__eq__(other)

    __hash__ = str.__hash__

    def __reduce__(self):
        return (TexRef, (str(self), self.path))


def texture_ref(path):
    """Texture asset path -> TexRef(bare name, path).

    With --names canonical (default) the path is first given its canonical
    spelling (canonical_names.canonical: the shipped table, and during an
    `extract` the spelling the texture was written under), so a material is
    named like the texture folder it resolves to whatever letter case the
    referring model stores."""
    path = extract_paths.names_module().canonical(path)
    return TexRef(material_stem(path), path)


def extract_materials(header):
    """Ordered texture names from the ModelRes header material list (one per
    render submesh, in submesh order, for character/prop models).  Each is a
    TexRef: the bare name, with the full asset path in `.path`."""
    out = []
    for m in _TEX_RE.finditer(header):
        out.append(texture_ref(m.group().decode("latin1")))
    return out


def material_stem(path):
    return path.replace("\\", "/").split("/")[-1].rsplit(".", 1)[0]
