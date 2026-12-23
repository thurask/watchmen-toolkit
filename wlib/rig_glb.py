"""rig_glb.py  -- rigged + textured + animated glTF (.glb) export for Watchmen Kapow
character models, designed to be called from model_export.decode_model.

Given the per-submesh geometry the master script already carves (positions / normals /
UVs / triangles / per-submesh material names) plus the SKIN channel read from the same
stride-56 vertices, this builds a single .glb containing:
  - per-submesh primitives, each with its own PBR material + embedded textures (full
    size; `tex_size` / extract --glb-texture-size shrinks them)
  - bind-pose geometry, skin weights and the skeleton: one joint node per node of
    the MODEL's own embedded skeleton header (names, parents, rest transforms built
    as build_bind_file builds a bind), real inverse bind matrices -- no animation.
    rig "flat" (--rig flat, or a header whose node table does not cover the joints)
    writes the flat armature instead: joints without a transform, all children of
    `Armature`, identity inverse binds.  The mesh renders the same in both.
  - Y-up orientation so it stands in Blender on import
Engine-exact ANIMATED per-character glbs are produced by the `watchmen.py characters`
pipeline (file-only binds + baked clips), not here.

Skin channel (verified): BLENDINDICES = D3DCOLOR ubyte4 @ +44 read BGRA (bytes 2,1,0,3);
BLENDWEIGHT = float16 x4 @ +48.  Clips are not decoded here: engine-exact clips come
from bake_v4; this module has no clip decoder.
"""

import dataclasses
import io
import numpy as np

import gltf_build
from wutil import glb_bytes


# ---------------- skin read ----------------
def decode_skin(stream, vbo, nv, stride, order="<"):
    """Return (idx uint8 Nx4, weight f32 Nx4) from skinned vertices, or (None,None).
    PC (stride 56): BLENDINDICES D3DCOLOR ubyte4 @+44 read BGRA, BLENDWEIGHT
    float16x4 @+48 (LE).  Console (stride 44, X360/PS3 BE): joint idx u8x4 @+32,
    weights BE half4 @+36 (verified against PC skin on the bordello curtain)."""
    if order == ">":
        if stride < 44:
            return None, None
        rec = np.frombuffer(stream[vbo : vbo + nv * stride], np.uint8).reshape(nv, stride)
        # BLENDINDICES: D3DCOLOR u32 @+32 big-endian -> [R,G,B,A] joint quad =
        # bytes [33,34,35,32] (verified 1148/1148 skin sets == PC Rorschach).
        I = np.ascontiguousarray(rec[:, [33, 34, 35, 32]]).astype(np.uint8)
        # BLENDWEIGHT: BE float16 x4 @+36 -> swap each half's 2 bytes to LE.
        wraw = np.ascontiguousarray(rec[:, 36:44]).astype(np.uint8)
        wraw = wraw.reshape(nv, 4, 2)[:, :, ::-1].reshape(nv, 8)
        W = np.frombuffer(wraw.tobytes(), "<f2").reshape(nv, 4).astype(np.float32)
        s = W.sum(1, keepdims=True)
        s[s < 1e-6] = 1.0
        return I, (W / s).astype(np.float32)
    if stride < 56:
        return None, None
    rec = np.frombuffer(stream[vbo : vbo + nv * stride], np.uint8).reshape(nv, stride)
    I = np.ascontiguousarray(rec[:, [46, 45, 44, 47]]).astype(np.uint8)  # D3DCOLOR BGRA
    W = (
        np.frombuffer(np.ascontiguousarray(rec[:, 48:56]).tobytes(), "<f2")
        .reshape(nv, 4)
        .astype(np.float32)
    )
    s = W.sum(1, keepdims=True)
    s[s < 1e-6] = 1.0
    return I, (W / s).astype(np.float32)


# ---------------- coordinate convention (engine <-> glb) ----------------
# AXIS: the Kapow engine is already Y-up, so glTF needs no axis conversion.
# This module applies no Z-up->Y-up rotation to POSITION or to the FK world
# matrices; such a rotation would turn every model 90 degrees about X (static
# props/heads flat on their back; rigged bodies likewise).  Measured on shipped
# character output: skinned frame-0 bbox 1.75 m tall along Y.  See variant_glb.py
# for the full evidence.


# ---------------- optional vertex attributes ----------------
def unit_normals(N, tol=1e-6):
    """(n,3) float32 unit normals, or None when any is non-finite or has no
    length (glTF NORMAL must be unit length; nothing is invented for a bad one)."""
    if N is None:
        return None
    n = np.asarray(N, np.float64).reshape(-1, 3)
    ln = np.linalg.norm(n, axis=1)
    if n.size == 0 or not np.isfinite(n).all() or (ln < tol).any():
        return None
    return np.ascontiguousarray(n / ln[:, None], np.float32)


def well_formed_tangents(T4, tol=1e-3):
    """(n,4) float32 glTF TANGENT (xyz unit, w = +-1), or None when any entry is
    non-finite, not unit length or has another handedness value."""
    if T4 is None:
        return None
    t = np.asarray(T4, np.float32).reshape(-1, 4)
    if t.size == 0 or not np.isfinite(t).all():
        return None
    if (np.abs(np.linalg.norm(t[:, :3].astype(np.float64), axis=1) - 1.0) > tol).any():
        return None
    if not np.isin(t[:, 3], (-1.0, 1.0)).all():
        return None
    return np.ascontiguousarray(t)


def orthogonal_tangents(N, T4, tol=1e-6):
    """Gram-Schmidt of TANGENT xyz against unit normals (w unchanged: the sign of
    cross(n, t) . b does not depend on t's component along n).  None when a
    tangent is parallel to its normal.  The game's tangents are raw dP/du, not
    orthogonalised: |n.t| > 0.1 on 29 % of the skinned corpus's vertices."""
    n = np.asarray(N, np.float64)
    t = np.asarray(T4, np.float64)
    x = t[:, :3] - n * (n * t[:, :3]).sum(1, keepdims=True)
    ln = np.linalg.norm(x, axis=1)
    if (ln < tol).any():
        return None
    return np.concatenate([x / ln[:, None], t[:, 3:4]], 1).astype(np.float32)


def winding_reversed(P, N, tri):
    """Do the triangles wind against their vertex normals?  True when, for most
    triangles, cross(p1 - p0, p2 - p0) points away from the summed vertex normals.
    The engine's triangles do (Direct3D: clockwise is the front face), and glTF's
    front face is the counter-clockwise one, so a primitive that carries NORMAL
    has to be written with its winding flipped or double-sided materials light it
    from the inside (the back face's normal is reversed before lighting)."""
    t = np.asarray(tri, np.int64).reshape(-1, 3)
    if not len(t):
        return False
    p = np.asarray(P, np.float64)
    n = np.asarray(N, np.float64)
    fn = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    s = (fn * (n[t[:, 0]] + n[t[:, 1]] + n[t[:, 2]])).sum(1)
    return int((s < 0).sum()) > int((s > 0).sum())


def srgb_to_linear(c):
    """sRGB-encoded 0..1 -> linear (IEC 61966-2-1)."""
    c = np.asarray(c, np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_vertex_colors(rgba_u8):
    """(n,4) uint8 RGBA vertex colours -> (n,4) float32 glTF COLOR_0.

    The engine multiplies the lit, display-encoded colour by rgb and the texture
    alpha by a (DeferredMain2PS: `mul r1.xyz, r0, v0` / `mul oC0.w, r2.w, v0.w`;
    no sRGB read or write state in the D3D9 capture).  glTF multiplies the LINEAR
    base colour, so rgb is converted sRGB -> linear to give the same displayed
    factor; alpha is linear in both."""
    c = np.asarray(rgba_u8, np.float64) / 255.0
    out = np.empty(c.shape, np.float32)
    out[:, :3] = srgb_to_linear(c[:, :3])
    out[:, 3] = c[:, 3]
    return out


def gltf_normal_png(png_bytes):
    """Extracted normal-map PNG (R = X along +u, G = Y along +v, the engine's
    stored bitangent) -> glTF normal texture bytes (G inverted: glTF's +Y is the
    -v direction).  None if Pillow cannot read it."""
    try:
        from PIL import Image, ImageChops

        im = Image.open(io.BytesIO(png_bytes)).convert("RGB")
        r, g, b = im.split()
        buf = io.BytesIO()
        Image.merge("RGB", (r, ImageChops.invert(g), b)).save(buf, "PNG")
        return buf.getvalue()
    except Exception:
        return None


def material_alpha(sheet, tex_has_alpha, vertex_alpha, legacy=False):
    """glTF alpha mode of a material -> (alphaMode or None, alphaCutoff or None).

    The engine picks the render list from the sheet alone (0x5739d0): BLEND iff
    the sheet is "Standard with blending" (renderType 1) or its opacity is below
    0.99; otherwise MASK when the diffuse layer has alpha, at the sheet's
    alpha-test reference (alphaThreshold / 255; the capture shows D3DRS_ALPHAREF
    95) or 0.5 when the sheet is unknown; otherwise opaque.  Vertex alpha
    multiplies the texture alpha but does not choose the list, so on its own it
    never gives BLEND (materials.alpha is the same rule, with the opacity factor)
    -- except for SkyBox / Sprite sheets and where no sheet is known, which use
    the `legacy` rule below.

    legacy=True is the rule of the `legacy` materials mode: BLEND when
    the vertex alpha varies, or for renderType 1 with a diffuse that has alpha."""
    sheet = sheet or {}
    if legacy:
        if vertex_alpha or (sheet.get("renderType") == 1 and tex_has_alpha):
            return "BLEND", None
    else:
        op = sheet.get("opacity")
        fade = op is not None and float(op) < 0.99
        if vertex_alpha and sheet.get("renderType") in (None, 7, 9):
            # SkyBox / Sprite: passes of their own, which blend; None: sheet not known
            return "BLEND", None
        if sheet.get("renderType") == 1 or fade:
            return ("BLEND", None) if (tex_has_alpha or vertex_alpha or fade) else (None, None)
    if tex_has_alpha:
        thr = sheet.get("alphaThreshold")
        if thr is None:
            return "MASK", 0.5
        if thr > 0:
            return "MASK", round(min(int(thr), 255) / 255.0, 6)
    return None, None


def mesh_vertex_attributes(header, stream, subs, lod=0):
    """NORMAL / COLOR_0 / TANGENT source data for build_rigged_glb, in the vertex
    order of decode_model's `subs` [(base, nverts, tstart, ntris, stride)].

    -> {"normals": (N,3) f32, "colors": (N,4) u8 RGBA | None, "tangents": (N,4)
    f32 | None, "has_color": [bool per submesh]} or None when the model is not
    decoded header-driven (the scan fallback: a header of neither layout, or a
    stream its buffers do not tile) or its render buffers do not line up with
    `subs`.

    Colour is the vertex's D3DCOLOR (stored B,G,R,A); a submesh whose mesh buffer
    has the has_color flag clear holds the writer's default (opaque white), so
    `colors` is None unless at least one submesh is flagged.  TANGENT xyz is the
    stored tangent (dP/du) normalised, w = -sign(dot(cross(normal, tangent),
    stored bitangent)): the handedness for the green-inverted glTF normal texture
    (model_mesh.gltf_tangents); a vertex whose stored tangent has no length
    makes `tangents` None for the whole model."""
    try:
        import model_header
        import model_mesh
    except ImportError:
        import os
        import sys

        here = os.path.dirname(os.path.abspath(__file__))
        if here not in sys.path:
            sys.path.append(here)  # append, never insert(0)
        import model_header
        import model_mesh

    mesh = model_mesh.decode_model_mesh(header, stream, lod)
    if mesh is None:
        return None
    bufs = [
        b for b in model_header.select_model_buffers(mesh["model"], lod) if b["format"] in (5, 6)
    ]
    sm = [m for m in mesh["submeshes"] if m["format"] in (5, 6)]
    if len(sm) != len(subs) or len(bufs) != len(sm):
        return None
    if any(len(m["positions"]) != s[1] for m, s in zip(sm, subs)):
        return None
    if not sm or any("tangent" not in m or m["normals"] is None for m in sm):
        return None
    normals = np.concatenate([np.asarray(m["normals"], np.float32).reshape(-1, 3) for m in sm])
    has_color = [bool(b.get("has_color")) for b in bufs]
    has_alpha = [bool(b.get("has_alpha")) for b in bufs]
    colors = np.concatenate([m["color"] for m in sm]) if any(has_color) else None
    raw_t = np.concatenate([m["tangent"] for m in sm])
    raw_b = np.concatenate([m["bitangent"] for m in sm])
    tangents = None
    if np.isfinite(raw_t).all() and (np.linalg.norm(raw_t, axis=1) > 1e-6).all():
        un = unit_normals(normals)
        if un is not None:
            tangents = model_mesh.gltf_tangents(un, raw_t, raw_b)
    return {
        "normals": normals,
        "colors": colors,
        "tangents": tangents,
        "has_color": has_color,
        "has_alpha": has_alpha,
    }


# ---------------- glb assembly ----------------
def header_rig(tpl, nodes, rig=None):
    """The skeleton build_rigged_glb writes for the joint table `tpl` -> (record,
    W, parents): W (n, 4, 4) the joints' rest world transforms and parents their
    parent joint indices for the hierarchy; (None, None, None) for the flat rig
    asked for; ({"mode": "flat", "reason": ...}, None, None) when the hierarchy
    cannot be built from `nodes` (parse_model_nodes.parse's names, pos, quat xyzw,
    parent; joint k = node k).

    W follows build_bind_file exactly: node 0 (the unnamed root) at the origin,
    rotations by fk_conj (conjugated locals, parent then child), positions
    t_k = t_p + R_p pos_k -- the conventions the binds of `watchmen binds` use, so
    a model whose header carries a bind's skeleton gets that bind's Rb / tb."""
    import variant_glb as _vg
    import build_bind_file as _bbf

    if _vg.rig_mode(rig) == "flat":
        return None, None, None
    n = int(tpl["bone_count"])

    def flat(reason):
        return {"mode": "flat", "reason": reason}, None, None

    if nodes is None:
        return flat("no node table for the model's skeleton")
    names, pos, quat, parent = nodes
    if len(names) < n:
        return flat(
            "the header's node table has %d nodes, the skin uses %d joints" % (len(names), n)
        )
    if [str(b["name"]) for b in tpl["bones"][:n]] != [str(x) for x in names[:n]]:
        return flat("the joint names are not the header's node names")
    par = [int(p) for p in parent[:n]]
    par[0] = -1
    if not _vg.parent_table_ok(par):
        return flat("the header's parent table is not a tree over the joints")
    pos = np.array(pos[:n], np.float64).reshape(n, 3)
    quat = np.array(quat[:n], np.float64).reshape(n, 4)
    pos[0] = 0.0
    quat[0] = [0.0, 0.0, 0.0, 1.0]
    if (
        not (np.isfinite(pos).all() and np.isfinite(quat).all())
        or (np.linalg.norm(quat, axis=1) < 1e-6).any()
    ):
        return flat("the header's rest transforms are not valid")
    Wq = _bbf.fk_conj(names[:n], pos, quat, par)
    W = np.tile(np.eye(4), (n, 1, 1))
    for k in range(n):
        W[k, :3, :3] = _bbf.q2m(Wq[k])
    done = [False] * n

    def place(k):
        if done[k]:
            return
        p = par[k]
        if p >= 0:
            place(p)
            W[k, :3, 3] = W[p, :3, 3] + W[p, :3, :3] @ pos[k]
        else:
            W[k, :3, 3] = pos[k]
        done[k] = True

    for k in range(n):
        place(k)
    return {"mode": "hierarchy", "source": "the model header's node table"}, W, par


@dataclasses.dataclass
class _MaterialSource:
    """What a texture name gives a material: its folder, the diffuse PNG, the first
    sheet, the folders single layers come from, the sheet's blend when it is not the
    plain alpha one (texture_sheet.sheet_blend)."""

    folder: object
    diffuse: object
    sheet: dict
    layer_dirs: dict
    blend: object

    @property
    def two_sided(self):
        return bool(self.sheet["twoSided"]) if "twoSided" in self.sheet else True

    def rewritten(self):
        """Is the diffuse layer rewritten for an additive / subtractive blend?"""
        return bool(self.blend and self.blend.get("gltf") in ("ink", "glow"))

    def layer(self, label):
        """The first PNG of layer `label`, or None."""
        g = sorted(self.layer_dirs.get(label, self.folder).glob("*_%s_*.png" % label))
        return g[0] if g else None


class _Materials:
    """The materials of one build_rigged_glb file, each made once per texture (and, with
    engine materials, per vertex alpha and normal map)."""

    def __init__(self, doc, tex_index, engine_materials, tex_size, log):
        import materials as _mt

        self.doc = doc
        self.tex_index = tex_index
        self.engine = engine_materials
        self.pbr = bool(engine_materials) and _mt.mode() == "engine"
        self.tex_size = tex_size
        self.log = log
        self.index_of = {}  # key -> material index
        self.base_mode = {}  # key -> (alphaMode, alphaCutoff) the texture has without vertex alpha

    def get(self, texname, blend=False, with_normal=False):
        """The index of the material of `texname` in the document."""
        # the model's own texture path tells same-named textures apart
        tpath = getattr(texname, "path", None)
        key = (str(texname).lower(), tpath.replace("\\", "/").lower() if tpath else None)
        if self.engine:
            key = (key, bool(blend), bool(with_normal))
        if key in self.index_of:
            return self.index_of[key]
        src = self._source(texname)
        mi = None
        if src.diffuse and src.diffuse.exists():
            try:
                mi = self._textured(texname, key, src, blend, with_normal)
            except Exception as ex:
                self.log and self.log("        (tex %s failed: %s)" % (texname, ex))
        if mi is None:
            mi = self._plain(texname, key, src, blend)
        self.index_of[key] = mi
        if self.pbr and blend:
            # the same material serves the texture's submeshes without vertex alpha
            # when their alpha mode would be the same
            m = self.doc.j["materials"][mi]
            base_mode = self.base_mode.get(key)
            if base_mode is not None and base_mode == (m.get("alphaMode"), m.get("alphaCutoff")):
                self.index_of.setdefault((key[0], False, key[2]), mi)
        return mi

    def _source(self, texname):
        log = self.log if callable(self.log) else None
        if hasattr(self.tex_index, "resolve"):  # obj_mtl.TextureIndex: by path, then name
            td = self.tex_index.resolve(texname, log)
        else:
            td = self.tex_index.get(str(texname).lower()) if self.tex_index else None
        sheet, over, sblend = {}, {}, None
        if self.engine and td:
            import texture_sheet

            sheet = texture_sheet.first_sheet(td)  # in full, as the MTL writer reads it
        # the sheet may take single layers from another texture, and may not be
        # a plain alpha blend (texture_sheet.sheet_blend)
        if self.engine and sheet:
            import obj_mtl

            over = obj_mtl.sheet_layer_dirs(self.tex_index, sheet, log)
            sblend = texture_sheet.sheet_blend(sheet)
        src = _MaterialSource(td, None, sheet, over, sblend)
        # a type 0 / 10 sheet that is drawn blended only for its opacity is written
        # by materials.alpha (BLEND + opacity factor) with its engine material; only
        # an additive / subtractive one needs the rewritten layer (engine mode)
        if sblend and sblend.get("cause") == "opacity" and not (self.pbr and src.rewritten()):
            src.blend = None
        if td:
            try:
                src.diffuse = src.layer("diffuse")
            except Exception:
                pass
        return src

    def _mark_vertex_alpha(self, mat, sheet):
        if sheet and sheet.get("renderType") is not None:  # a sheet the rule was read from
            mat.setdefault("extras", {}).setdefault("watchmen", {})["vertex_alpha"] = True

    def _alpha_mode(self, sheet, tex_alpha, vertex_alpha, pixel_alpha):
        """-> (alphaMode, alphaCutoff, alpha factor), each None when not written."""
        if not self.engine:
            return None, None, None
        if self.pbr and sheet:
            import materials as _mt

            return _mt.alpha(sheet, tex_alpha, vertex_alpha, pixel_alpha)
        legacy = not self.pbr
        return material_alpha(sheet or None, tex_alpha, vertex_alpha, legacy=legacy) + (None,)

    def _shared(self, key, sheet):
        """The material the texture has without vertex alpha, marked as serving vertex
        alpha too, or None when there is none yet."""
        mi = self.index_of.get((key[0], False, key[2]))
        if mi is not None:
            self._mark_vertex_alpha(self.doc.j["materials"][mi], sheet)
        return mi

    def _add(self, mat):
        self.doc.j["materials"].append(mat)
        return len(self.doc.j["materials"]) - 1

    def _add_texture(self, data, name):
        """PNG bytes -> the index of their texture."""
        j = self.doc.j
        j["images"].append(
            {"bufferView": self.doc.view(data), "mimeType": "image/png", "name": name}
        )
        j["textures"].append({"source": len(j["images"]) - 1, "sampler": 0})
        return len(j["textures"]) - 1

    def _shrink(self, img):
        if self.tex_size:
            img.thumbnail((self.tex_size, self.tex_size))
        return img

    def _diffuse(self, src):
        """-> (the diffuse image, its RGBA form when it has an alpha channel, whether the
        texture has alpha by the rule in force, whether its pixels have)."""
        from PIL import Image
        import texture_sheet

        img, rgba, pix_alpha = Image.open(src.diffuse), None, False
        if src.rewritten():
            img = texture_sheet.blend_layer_image(img, src.blend)
        if self.engine and img.mode in ("RGBA", "LA", "PA"):
            rgba = img.convert("RGBA")
            pix_alpha = rgba.getextrema()[3][0] < 255
        tex_alpha = pix_alpha
        if self.pbr and src.sheet and not src.rewritten():
            # the engine's alpha test follows the texture header's alpha
            # flag (0x429e77 -> 0x571d5d), not the pixels
            import materials as _mt

            folder = src.layer_dirs.get("diffuse", src.folder)
            tex_alpha, _hdr = _mt.texture_has_alpha(
                texture_sheet.read_sheet_json(folder), pix_alpha
            )
        return img, rgba, tex_alpha, pix_alpha

    def _sheet_switches(self, mat, src, blend, alpha):
        """The alpha mode (`alpha`: _alpha_mode) and the sheet's blend in material `mat`."""
        mode, cutoff, factor = alpha
        if blend and self.pbr:
            self._mark_vertex_alpha(mat, src.sheet)
        if mode:
            mat["alphaMode"] = mode
        if cutoff is not None:
            mat["alphaCutoff"] = cutoff
        if factor is not None:
            mat["pbrMetallicRoughness"]["baseColorFactor"] = [1.0, 1.0, 1.0, factor]
        if src.blend:
            import texture_sheet

            base = mat["pbrMetallicRoughness"]["baseColorTexture"]["index"]
            texture_sheet.blend_material(mat, src.blend, base, src.sheet.get("opacity"))

    def _textured(self, texname, key, src, blend, with_normal):
        """The material of a texture that has a diffuse PNG."""
        sheet, sblend = src.sheet, src.blend
        img, rgba, tex_alpha, pix_alpha = self._diffuse(src)
        mode, cutoff, factor = self._alpha_mode(sheet, tex_alpha, blend, pix_alpha)
        if self.pbr and blend:
            # vertex alpha that does not change the alpha mode: one material
            # for the texture, marked extras.watchmen.vertex_alpha
            # blend_material makes these BLEND whatever the vertex alpha
            forced = bool(sblend and sblend["type"] != "standard" and sblend.get("gltf"))
            self.base_mode[key] = (
                ("BLEND", None)
                if forced
                else self._alpha_mode(sheet, tex_alpha, False, pix_alpha)[:2]
            )
            if forced or self.base_mode[key] == (mode, cutoff):
                mi = self._shared(key, sheet)
                if mi is not None:
                    return mi
        # the alpha channel is kept where it is used (always in legacy mode)
        keep_a = pix_alpha and (bool(mode) or bool(sblend) or not self.pbr)
        img = self._shrink(rgba if keep_a else img.convert("RGB"))
        mat = {
            "name": str(texname),
            "pbrMetallicRoughness": {
                "baseColorTexture": {"index": self._add_texture(_png_bytes(img), str(texname))},
                "metallicFactor": 0.0,
                "roughnessFactor": 0.85,
            },
            "doubleSided": src.two_sided,
        }
        if self.engine:
            self._sheet_switches(mat, src, blend, (mode, cutoff, factor))
            if with_normal and sheet.get("enableNormalMapping", True):
                self._normal_map(mat, texname, src)
            if self.pbr and sheet and not sblend:
                self._engine_layers(mat, texname, src, img)
        return self._add(mat)

    def _normal_map(self, mat, texname, src):
        """`normalTexture` of a material whose sheet has a normal layer."""
        from PIL import Image

        path = src.layer("normal")
        if path is None:
            return
        data = gltf_normal_png(_png_bytes(self._shrink(Image.open(path).convert("RGB"))))
        if data is None:
            return
        mat["normalTexture"] = {"index": self._add_texture(data, str(texname) + "_normal")}
        power = src.sheet.get("normalMapPower")
        if power is not None and abs(float(power) - 1.0) > 1e-6:
            mat["normalTexture"]["scale"] = round(float(power), 6)

    def _engine_layers(self, mat, texname, src, diffuse):
        """Roughness / specular / emission from the sheet (materials.py)."""
        from PIL import Image
        import materials as _mt

        def layer(label):
            path = src.layer(label)
            if path is None:
                return None
            im = Image.open(path)
            im.load()  # read now: the file is closed, not left to the collector
            return self._shrink(im)

        _mt.apply(
            self.doc.j,
            mat,
            _mt.engine_material(
                src.sheet, diffuse, layer("specMap"), layer("specSize"), layer("glow")
            ),
            lambda data, label: self._add_texture(data, "%s_%s" % (texname, label)),
        )

    def _plain(self, texname, key, src, blend):
        """The grey material of a texture without a readable diffuse PNG."""
        mat = {
            "name": str(texname),
            "pbrMetallicRoughness": {
                "baseColorFactor": [0.72, 0.72, 0.74, 1],
                "metallicFactor": 0.0,
                "roughnessFactor": 0.85,
            },
            "doubleSided": src.two_sided,
        }
        if self.engine and blend:
            if self.pbr:  # vertex alpha alone does not blend (material_alpha)
                sheet = src.sheet or None
                amode = material_alpha(sheet, False, True)[0]
                self.base_mode[key] = (material_alpha(sheet, False, False)[0], None)
                mi = None if amode else self._shared(key, src.sheet)
                if mi is not None:
                    return mi
                self._mark_vertex_alpha(mat, src.sheet)
                if amode:
                    mat["alphaMode"] = "BLEND"
            else:
                mat["alphaMode"] = "BLEND"
        return self._add(mat)


def _png_bytes(img):
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


@dataclasses.dataclass
class _VertexData:
    """The per-vertex arrays of build_rigged_glb, None for what is not written (a switch
    that is off counts as no data), and how the triangles are written."""

    positions: object
    uv: object
    skin_indices: object
    skin_weights: object
    normals: object
    tangents: object
    colors: object
    has_color: object
    has_alpha: object
    orthogonalize_tangents: bool
    fix_winding: bool
    true_frame: bool

    def colored(self, si):
        """Does submesh `si` carry vertex colours?"""
        return self.colors is not None and (
            self.has_color is None or (si < len(self.has_color) and bool(self.has_color[si]))
        )

    def blended(self, si):
        """Does the vertex alpha of submesh `si` vary?"""
        ha = self.has_alpha
        return bool(self.colored(si) and ha is not None and si < len(ha) and ha[si])


def _primitive(doc, vd, mats, si, sub, T, mat_name):
    """One submesh as a glTF primitive; its accessors and material go into `doc`."""
    base, nverts, tstart, ntris, _stride = sub
    vidx = slice(base, base + nverts)
    Pp = vd.positions[vidx]

    def attribute(a, ct, kind, *bounds):
        return doc.accessor(doc.view(a.tobytes(), 34962), ct, nverts, kind, *bounds)

    attrs = {
        "POSITION": attribute(Pp, 5126, "VEC3", Pp.min(0).tolist(), Pp.max(0).tolist()),
    }
    Np = None if vd.normals is None else unit_normals(vd.normals[vidx])
    if Np is not None and len(Np) != nverts:
        Np = None
    mat_index = None
    if mats.engine:  # resolved first: TANGENT is only written for a normal map
        mat_index = mats.get(mat_name, vd.blended(si), Np is not None)
    if Np is not None:
        attrs["NORMAL"] = attribute(Np, 5126, "VEC3")
        # TANGENT only serves a normal map: only engine materials get one (a
        # material resolved without engine_materials never has normalTexture)
        if mat_index is not None and "normalTexture" in doc.j["materials"][mat_index]:
            Tp = _tangents(vd, vidx, Np)
            if Tp is not None and len(Tp) == nverts:
                attrs["TANGENT"] = attribute(Tp, 5126, "VEC4")
    if vd.uv is not None:
        UVp = np.ascontiguousarray(np.asarray(vd.uv[vidx], np.float32))
        attrs["TEXCOORD_0"] = attribute(UVp, 5126, "VEC2")
    if vd.colored(si):
        Cp = np.ascontiguousarray(np.asarray(vd.colors[vidx]))
        if Cp.dtype == np.uint8 and Cp.shape == (nverts, 4):
            Cf = np.ascontiguousarray(linear_vertex_colors(Cp))
            attrs["COLOR_0"] = attribute(Cf, 5126, "VEC4")
    if vd.skin_indices is not None:
        import variant_glb as _vg

        Wp = np.ascontiguousarray(vd.skin_weights[vidx]).astype(np.float32)
        # JOINTS_0 of a zero-weight influence is 0 (glTF 3.7.3.3; skinning unchanged)
        Ip = _vg.used_joints(vd.skin_indices[vidx], Wp)
        attrs["JOINTS_0"] = attribute(Ip, 5121, "VEC4")
        attrs["WEIGHTS_0"] = attribute(Wp, 5126, "VEC4")
    tri = _triangles(vd, T[tstart : tstart + ntris] - base, Pp, Np)
    ia = doc.accessor(
        doc.view(np.ascontiguousarray(tri).tobytes(), 34963), 5125, tri.size, "SCALAR"
    )
    return {
        "attributes": attrs,
        "indices": ia,
        "material": mats.get(mat_name) if mat_index is None else mat_index,
        "mode": 4,
    }


def _tangents(vd, vidx, normals):
    """TANGENT of the vertices `vidx`, or None when not present or not well-formed."""
    if vd.tangents is None:
        return None
    out = well_formed_tangents(vd.tangents[vidx])
    if out is not None and vd.orthogonalize_tangents:
        out = well_formed_tangents(orthogonal_tangents(normals, out))
    return out


def _triangles(vd, tri, positions, normals):
    """The triangles in the order they are written before finish_gltf."""
    if vd.fix_winding and normals is not None:
        flip = winding_reversed(positions, normals, tri)
        # nothing decided against the normals: the file order is the front face
        # in the true frame, so cancel the reversal finish_gltf applies
    else:
        flip = vd.true_frame
    return np.asarray(tri).reshape(-1, 3)[:, [0, 2, 1]] if flip else tri


def _joint_nodes(j, tpl, rig_W, rig_par, stem):
    """The joint nodes of the rig -> their node indices.  Flat skeleton (`rig_W` None): bones
    at rest = identity.  Hierarchy: the header's skeleton (header_rig), as TRS local to
    the parent joint."""
    n = tpl["bone_count"]
    names = [tpl["bones"][b]["name"] for b in range(n)]
    bn = list(range(len(j["nodes"]), len(j["nodes"]) + n))
    if rig_W is None:
        j["nodes"] += [{"name": nm} for nm in names]
        return bn
    import variant_glb as _vg

    joint_names = _vg.joint_node_names(names, ("Armature", stem + "_mesh"))
    L = _vg.local_from_world(rig_W, rig_par)
    for b in range(n):
        q = _vg.batch_m2q(np.ascontiguousarray(L[b, :3, :3])[None])[0]
        j["nodes"].append(
            {
                "name": joint_names[b],
                "rotation": [float(x) for x in q],
                "translation": [float(x) for x in L[b, :3, 3]],
                "extras": {"bone": str(names[b]), "parent": int(rig_par[b]), "index": b},
            }
        )
    for b in range(n):
        if rig_par[b] >= 0:
            j["nodes"][bn[rig_par[b]]].setdefault("children", []).append(bn[b])
    return bn


def _rigged_scene(doc, bn, rig_W, rig_par, stem, have_skin):
    """The mesh node, the skin and the armature over the joint nodes `bn`."""
    j = doc.j
    n = len(bn)
    if rig_W is not None:
        ibm = np.array([np.linalg.inv(m).T.reshape(16) for m in rig_W], np.float32)
    else:
        ibm = np.tile(np.eye(4, dtype=np.float32).reshape(16), (n, 1))
    ibmacc = doc.accessor(doc.view(ibm.tobytes()), 5126, n, "MAT4")
    mnode = len(j["nodes"])
    mn = {"name": stem + "_mesh", "mesh": 0}
    if have_skin:
        mn["skin"] = 0
    j["nodes"].append(mn)
    arm = len(j["nodes"])
    if rig_W is not None:
        # the skinned mesh at the scene root; the joints alone under Armature
        j["nodes"].append(
            {"name": "Armature", "children": [bn[b] for b in range(n) if rig_par[b] < 0]}
        )
        j["scenes"][0]["nodes"] = [arm, mnode]
    else:
        j["nodes"].append({"name": "Armature", "children": bn + [mnode]})
        j["scenes"][0]["nodes"] = [arm]
    if have_skin:
        j["skins"].append({"joints": bn, "inverseBindMatrices": ibmacc, "skeleton": arm})


def _add_clip(doc, clip, bn):
    """A LEGACY clip dict (build_rigged_glb `clips`) as an animation over the joints `bn`."""
    j = doc.j
    times = np.asarray(clip["times"], np.float32)
    F = len(times)
    ta = doc.accessor(
        doc.view(times.tobytes()),
        5126,
        F,
        "SCALAR",
        [float(times.min())],
        [float(times.max())],
    )
    sm = []
    chn = []
    for b in range(len(bn)):
        chans = [
            (np.asarray(clip["locT"][:, b], np.float32), "translation"),
            (np.asarray(clip["locQ"][:, b], np.float32), "rotation"),
        ]
        if clip.get("locS") is not None:
            chans.append((np.asarray(clip["locS"][:, b], np.float32), "scale"))
        j["nodes"][bn[b]]["translation"] = [float(x) for x in clip["locT"][0, b]]
        j["nodes"][bn[b]]["rotation"] = [float(x) for x in clip["locQ"][0, b]]
        if clip.get("locS") is not None:
            j["nodes"][bn[b]]["scale"] = [float(x) for x in clip["locS"][0, b]]
        for arr, path in chans:
            vo = doc.accessor(
                doc.view(np.ascontiguousarray(arr).tobytes()),
                5126,
                F,
                "VEC3" if path != "rotation" else "VEC4",
            )
            sm.append({"input": ta, "output": vo, "interpolation": "LINEAR"})
            chn.append({"sampler": len(sm) - 1, "target": {"node": bn[b], "path": path}})
    j["animations"].append({"name": clip["name"], "samplers": sm, "channels": chn})


def build_rigged_glb(
    out_path,
    V,
    N,
    U,
    SKIN_I,
    SKIN_W,
    T,
    subs,
    materials,
    tex_index,
    tpl,
    clips,
    log,
    tex_size=None,
    static=False,
    normals=None,
    colors=None,
    tangents=None,
    write_normals=True,
    write_colors=True,
    write_tangents=True,
    fix_winding=True,
    orthogonalize_tangents=False,
    has_color=None,
    has_alpha=None,
    engine_materials=False,
    nodes=None,
    rig=None,
):
    """Carved submeshes -> one rigged + textured .glb in bind pose. subs = list of
    (base, nverts, tstart, ntris, stride); materials[i] = texture basename; tpl =
    {'bone_count', 'bones': [{'name'}]} in joint (palette) order; clips = list of
    dicts with times / locT / locQ (LEGACY, the extractor passes None). Needs Pillow
    for textures.

    tex_size: None (default) embeds every texture at the size of its PNG; N
    shrinks each to fit N x N (aspect kept; 512 = the size of the 1.4.0 files).

    nodes: the model header's node table, (names, pos, quat xyzw, parent) as
    parse_model_nodes.parse gives it, joint k = node k.  rig: "hierarchy" / "flat"
    (None = variant_glb.rig_mode(), $WATCHMEN_RIG).  In the hierarchy the joints
    get the header's rest pose -- world W_k built as build_bind_file builds a bind
    (rotation: fk_conj, position: t_k = t_p + R_p pos_k; node 0 at the origin) --
    as TRS local to the parent joint, and IBM_k = inverse(W_k), so the skinned
    rest pose is the mesh as stored.  Without `nodes`, when the table has fewer
    nodes than the joints the skin uses, or when its parents are not a tree, the
    file gets the flat rig and asset.extras.watchmen.rig says why; "flat" asked
    for writes the flat armature with no record.

    `N` is accepted and ignored (callers that pass normals there get none
    written).

    Optional per-vertex attributes, each written per primitive only when its data
    is present and well-formed (mesh_vertex_attributes supplies all three):
      normals   -> NORMAL   VEC3 float, normalised (skipped if any normal is bad)
      tangents  -> TANGENT  VEC4 float, xyz unit + w = +-1; needs NORMAL (glTF
                   ignores tangents without normals) and, with engine_materials,
                   a material that has a normal map.  Written as stored;
                   orthogonalize_tangents=True makes them perpendicular to the
                   normal first (orthogonal_tangents)
      colors    -> COLOR_0  VEC4 float, rgb sRGB -> linear, alpha as stored
                   (linear_vertex_colors); only for the submeshes flagged in
                   `has_color` (all of them when it is None)
    `has_alpha` (per submesh: the buffer's vertex alpha varies) is recorded in
    that submesh's material (extras.watchmen.vertex_alpha) and makes it alphaMode
    BLEND only where the sheet blends (renderType 1 / opacity < 0.99), or in the
    `legacy` materials mode.  engine_materials=True also takes the
    material switches from the texture's sheet.json (doubleSided = twoSided,
    alpha test / blend, see material_alpha) and adds the normal map when the
    primitive carries NORMAL; without it every material is the `legacy` one
    (diffuse only, opaque, doubleSided).
    A primitive that gets NORMAL is written with its triangle winding flipped when
    the triangles wind against the normals (winding_reversed; fix_winding=False
    keeps the file order).  Primitives without NORMAL keep their indices.
    Frame (frame.mode(), --frame): the above describes the engine numbers, which
    is the file in the "mirrored" frame; in the "true" frame (default) the
    finished document is reflected (x -> -x, winding reversed, TANGENT w
    negated), so there the file order is the front face and a primitive without
    NORMAL is written in file order as well.
    write_normals / write_colors / write_tangents = False switch one off; with
    all three off (or no data passed) the file is byte-identical to what this
    function wrote before these attributes existed."""
    import frame as _frame

    # the arrays below are engine numbers; _frame.finish_gltf reflects the finished
    # document when the output frame is "true" (default)
    rig_rec, rig_W, rig_par = None, None, None
    if not static and tpl["bone_count"]:
        rig_rec, rig_W, rig_par = header_rig(tpl, nodes, rig)
    doc = gltf_build.GltfDoc(
        {"version": "2.0", "generator": "watchmen_extract"},
        (
            "nodes",
            "meshes",
            "skins",
            "accessors",
            "bufferViews",
            "buffers",
            "animations",
            "images",
            "textures",
            "materials",
        ),
        {"wrapS": 10497, "wrapT": 10497},
    )
    j = doc.j
    stem = out_path.stem
    mats = _Materials(doc, tex_index, engine_materials, tex_size, log)
    # static=True (head/accessory models with their own non-body palette): emit mesh +
    # materials only, no skin/armature/anim, so it lands at its authored position.
    bn = [] if static else _joint_nodes(j, tpl, rig_W, rig_par, stem)
    have_skin = (SKIN_I is not None) and (not static)
    vd = _VertexData(
        positions=np.ascontiguousarray(np.asarray(V, np.float64), np.float32),
        uv=U,
        skin_indices=SKIN_I if have_skin else None,
        skin_weights=SKIN_W,
        normals=normals if write_normals else None,
        tangents=tangents if write_tangents else None,
        colors=colors if write_colors else None,
        has_color=has_color,
        has_alpha=has_alpha,
        orthogonalize_tangents=orthogonalize_tangents,
        fix_winding=fix_winding,
        true_frame=_frame.is_true(),
    )
    Tn = np.asarray(T, np.uint32)
    prims = []
    for si, sub in enumerate(subs):
        mat_name = materials[si] if si < len(materials) else "submesh_%d" % si
        prims.append(_primitive(doc, vd, mats, si, sub, Tn, mat_name))
    j["meshes"].append({"name": stem, "primitives": prims})
    if static:
        j["scenes"][0]["nodes"] = [len(j["nodes"])]
        j["nodes"].append({"name": stem + "_mesh", "mesh": 0})
    else:
        _rigged_scene(doc, bn, rig_W, rig_par, stem, have_skin)
        if rig_rec is not None:
            j["asset"].setdefault("extras", {}).setdefault("watchmen", {})["rig"] = rig_rec
        for clip in clips or []:
            _add_clip(doc, clip, bn)
    for _k in ("animations", "skins", "images", "textures", "materials", "samplers"):
        if not j.get(_k):
            j.pop(_k, None)
    _frame.finish_gltf(j, doc.bin)
    j["buffers"].append({"byteLength": len(doc.bin)})
    out_path.write_bytes(glb_bytes(j, doc.bin))
    return True
