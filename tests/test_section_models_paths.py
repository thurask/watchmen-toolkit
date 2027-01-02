"""`level_meta._section_models` pinned to its records, key by key in order
(`tests/data/section_models_paths.json`, see `pin_golden`), on a made-up level: model
names as a list and as text, a character, a node without a placement, every flag
stored and not stored, parts overridden at several depths, the two swinging props, a
node below ancestors without a transform, copies at a host's offset with and without
a twin, cube maps by distance and by culling group.
"""

from wlib import level_meta as lm
import pin_golden
from level_tree import ID, Tree

TABLE = pin_golden.Table("section_models_paths")

AT = {"localPos": [1.0, 2.0, 3.0], "localOrient": ID}
TURNED = [0.0, 0.7071068, 0.0, 0.7071068]


def _at(x, y=0.0, z=0.0, quat=ID):
    return {"localPos": [x, y, z], "localOrient": quat}


def _level():
    t = Tree()
    scene = t.add("SceneNode")
    scope = t.add("SceneScope(LoadBlock)", "L", scene, assetName="/L.fragment", **AT)
    frag = t.fragment("/L.fragment", scope)

    def add(typ, name, parent=scope, inst=frag, **props):
        return t.add(typ, name, parent, inst, **props)

    m = "/art/props/%s.model"
    # the names: a list, a list with an empty entry, text with both separators, nothing
    add("PivotNode", "list", modelNames=[m % "crate", m % "lid"], **_at(1))
    add("PivotNode", "list with a gap", modelNames=[m % "crate", "", m % "lid"], **_at(2))
    add("PivotNode", "text", modelNames=(m % "a") + ";" + (m % "b") + ",," + (m % "c"), **_at(3))
    add("PivotNode", "no names", modelNames=[], **_at(4))
    add("PivotNode", "no model", **_at(5))
    # a model node nothing places: neither it nor a node above it has a transform
    add("Folder", "unplaced", scene, t.top, modelNames=[m % "lost"])
    # roles
    add("CharacterRoot(PivotNode)", "a character", modelNames=[m % "hero"], **_at(6))
    add("CharacterSimple(PivotNode)", "a dancer", modelNames=[m % "dancer"], **_at(7))
    # every flag as stored, and as something that is not the type
    add(
        "PivotNode",
        "flags stored",
        modelNames=[m % "flags"],
        opacity=0.25,
        castShadow=False,
        enabled=False,
        visible=False,
        geometryLodOverride=0xFFFFFFFE,
        geometryLodFactor=2.5,
        includeInReflections=True,
        includeInAO=False,
        **_at(8),
    )
    add(
        "PivotNode",
        "flags of another type",
        modelNames=[m % "odd"],
        opacity=True,
        castShadow=None,
        Visible=False,
        geometryLodOverride=True,
        geometryLodFactor="2",
        includeInReflections=1,
        includeInAO=0,
        **_at(9),
    )
    add(
        "PivotNode",
        "whole numbers",
        modelNames=[m % "int"],
        opacity=1,
        geometryLodOverride=2,
        geometryLodFactor=3,
        **_at(10),
    )
    # a disabled ancestor, an invisible PVS root above a visible one
    off = add("Folder", "off", enabled=False)
    add("PivotNode", "below a disabled folder", off, modelNames=[m % "off"], **_at(11))
    outer = add("Area(PVSRootNode)", "a plain root", visible=False)
    group_a = add("CullingVisibilityGroup(PVSRootNode)", "group A", outer)
    group_b = add("CullingVisibilityGroup(PVSRootNode)", "group B", group_a)
    add("PivotNode", "in group A", group_a, modelNames=[m % "area"], **_at(12))
    add("PivotNode", "in groups A and B", group_b, modelNames=[m % "area"], **_at(12, 1))
    shown = add("CullingVisibilityGroup(PVSRootNode)", "group C")
    add("PivotNode", "in group C", shown, modelNames=[m % "area"], **_at(12, 2))
    # parts
    parts = add("PivotNode", "parts", modelNames=[m % "parts"], **_at(13))
    a = add("Part(SubPivot)", "locked", parts, locked=True, pivotID=3, **_at(0, 1))
    add("Part(SubPivot)", "nested hidden", a, visible=False, pivotID=0xFFFFFFFF)
    add("Part(SubPivot)", "nested plain", a, pivotID=4)
    add("Part(SubPivot)", "disabled", parts, enabled=False, pivotID=True)
    add("Part(SubPivot)", "plain", parts, pivotID=5)
    add("Part(SubPivot)", "Locked", parts, Locked=True)
    between = add("PivotNode", "not a part", parts, **_at(0, 2))
    add("Part(SubPivot)", "below a node that is no part", between, locked=True)
    # the swinging props
    add(
        "TriggerOscillateBox(PivotNode)",
        "box",
        modelNames=[m % "box"],
        m_namplitude=0.5,
        m_nfrequency=2.0,
        m_nfalloff=1.5,
        m_namplitudez=0.25,
        m_nfrequencyz=3.0,
        m_nfalloffz=1.0,
        m_neffectquarentinetime=0.75,
        **_at(14),
    )
    add(
        "TriggerFireBarrelEffect(PivotNode)",
        "barrel",
        modelNames=[m % "barrel"],
        m_namplitude=0.1,
        m_namplitudez=9.0,
        **_at(15),
    )
    # ancestors without a transform between the node and the one it hangs from
    f1 = add("Folder", "f1", add("PivotNode", "hanger", **_at(16)))
    f2 = add("Group(Folder)", "f2", f1)
    add("PivotNode", "deep", f2, modelNames=[m % "deep"], **_at(0, 0, 1, TURNED))
    add("Folder", "a folder with a model", f2, modelNames=[m % "folder"])
    # copies at a host's offset: a fragment hanging from a moved host
    host = add("FragmentNode", "host", **_at(100, 0, 50))
    sub = t.fragment("/Sub.fragment", host)
    pair = add("Folder", "pair", host, sub)
    add("PivotNode", "copy", pair, sub, modelNames=[m % "twin"], **_at(120, 0, 60))
    cancel = add("PivotNode", "cancels the host", host, sub, **_at(-101, -2, -53))
    add("PivotNode", "twin", cancel, sub, modelNames=[m % "twin"], **_at(120, 0, 60))
    add("PivotNode", "beside the copies", pair, sub, modelNames=[m % "beside"], **_at(1, 0, 1))
    add("PivotNode", "another class", pair, sub, modelNames=[m % "twin"], **_at(120, 0, 60))
    t.nodes[-1].cls = "Other"
    add("PivotNode", "turned", pair, sub, modelNames=[m % "twin"], **_at(120, 0, 60, TURNED))
    still = add("FragmentNode", "host at the origin", **_at(-1, -2, -3))
    sub0 = t.fragment("/Still.fragment", still)
    add("PivotNode", "still one", still, sub0, modelNames=[m % "still"], **_at(30, 0, 30))
    same = add("PivotNode", "no offset to cancel", still, sub0, **_at(0))
    add("PivotNode", "still two", same, sub0, modelNames=[m % "still"], **_at(30, 0, 30))
    add("PivotNode", "no instance", modelNames=[m % "free"], **_at(17)).inst = None
    return t.level()


def _cubes(lv):
    """A cube_maps section of made-up records, at the places of the level's frame."""

    def cube(uid, pos, fragment="/L.fragment", candidate=True, **kw):
        return {
            "uid": uid,
            "world": {"pos": pos},
            "fragment": fragment,
            "candidate_at_load": candidate,
            **kw,
        }

    return [
        cube("c-near", [2.0, 2.0, 3.0], texture="/near.cube"),
        cube("c-same", [2.0, 2.0, 3.0], texture="/same distance, listed later.cube"),
        cube("c-far", [60.0, 2.0, 3.0], "/Sub.fragment", texture="/far.cube"),
        cube("c-off", [8.5, 2.0, 3.0], candidate=False, texture="/not at load.cube"),
        cube("c-no-texture", [14.0, 2.0, 3.5]),
        {"uid": "c-nowhere", "candidate_at_load": True, "texture": "/no place.cube"},
        cube("c-short", [121.0, 2.0], texture="/two numbers.cube"),
    ]


def _culling(lv):
    """A culling section: groups that show every visibility group, some and none."""
    areas = [lv.uid[id(n)] for n in lv.level if n.cls == lm.VISIBILITY_GROUP]
    return {
        "groups": [
            {"uid": "g-all", "shows": areas + ["x"], "cube_maps": ["c-far", "c-off", "c-near"]},
            {"uid": "g-same", "shows": areas, "cube_maps": ["c-near", "c-off", "c-far"]},
            {"uid": "g-same answer", "shows": areas, "cube_maps": ["c-near", "missing"]},
            {"uid": "g-off only", "shows": areas[:1] + areas, "cube_maps": ["c-off"]},
            {"uid": "g-short", "shows": areas[2:], "cube_maps": ["c-short", "c-nowhere"]},
            {"uid": "g-none", "shows": [], "cube_maps": []},
            {"uid": "g-outer", "shows": areas[:1], "cube_maps": ["c-far"]},
        ]
    }


def _snap(recs):
    # each record as its pairs: the order of the keys is the order in the file
    return {"models": [list(r.items()) for r in recs]}


def test_section_models_is_pinned():
    lv = _level()
    TABLE.check("plain", _snap(lm._section_models(lv)))
    TABLE.check("cubes", _snap(lm._section_models(lv, _cubes(lv))))
    TABLE.check("cubes and culling", _snap(lm._section_models(lv, _cubes(lv), _culling(lv))))
    TABLE.check("culling without cubes", _snap(lm._section_models(lv, None, _culling(lv))))
    TABLE.check("no groups", _snap(lm._section_models(lv, _cubes(lv), {"groups": []})))


def test_section_models_of_a_level_without_models_is_pinned():
    t = Tree()
    top = t.add("SceneScope(LoadBlock)", "alone", **AT)
    t.add("PivotNode", "no model", top, **AT)
    TABLE.check("no models", _snap(lm._section_models(t.level())))
