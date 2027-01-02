"""`level_meta._section_graph` pinned to its nodes and edges, in order, and to the
references it leaves resolved and unresolved (`tests/data/level_graph_paths.json`, see
`pin_golden`), on a made-up level: every kind of node and of edge, a target outside
the level, a node of no fragment instance, disabled ancestors, sequences with and
without actions, a camera tour and a camera that is none.
"""

from wlib import level_meta as lm
import pin_golden
from level_tree import ID, LOST, Tree, ref

TABLE = pin_golden.Table("level_graph_paths")

AT = {"localPos": [1.0, 2.0, 3.0], "localOrient": ID}


def _level():
    t = Tree()
    scene = t.add("SceneNode")
    outside = t.add("PivotNode", "outside", scene, **AT)
    far = t.add("TriggerActionDelay(Node)", "outside action", scene, m_etarget1=ref(outside))
    scope = t.add("SceneScope(LoadBlock)", "L", scene, assetName="/L.fragment", **AT)
    frag = t.fragment("/L.fragment", scope)

    def add(typ, name, parent=scope, **props):
        return t.add(typ, name, parent, frag, **props)

    door = add("PivotNode", "door", **AT)
    # conditions: the volume by default (parent), by reference, a condition's input
    box = add("CollisionBoxNode", "box", enabled=False, **AT)
    hit = add("TriggerConditionCollision(Node)", "in box", box, m_itrueon=1, m_iactivator=1)
    add("TriggerActionBase(Node)", "first", hit)
    add("PivotNode", "not an action", hit)
    add("TriggerActionGeneral(Node)", "second", hit, m_iactiontype=0, m_etarget1=ref(door))
    add("TriggerConditionCollision(Node)", "by reference", m_etriggerentity=ref(box))
    add("TriggerConditionCollision(Node)", "lost volume", box, m_etriggerentity=LOST)
    both = add("TriggerConditionLogical(Node)", "both", m_iconditiontype=2)
    add("TriggerConditionCollision(Node)", "input", both)
    add("TriggerConditionTrue(Node)", "input too", both)
    # actions and the way their children are fired
    delay = add("TriggerActionDelay(Node)", "delay", m_ndelaynumber0=0.5)
    add("TriggerActionCheckpoint(Node)", "cp", delay)
    add("TriggerActionBase(Node)", "no delay stored", delay)
    for i, kind in enumerate((0, 1, 4, 0xFFFFFFFF, None, "text")):
        props = {} if kind is None else {"m_iactiontype": kind}
        s = add("TriggerActionSound(Node)", "sound %d" % i, _tchildrenafter=True, **props)
        add("TriggerActionBase(Node)", "after", s)
    s = add("TriggerActionSound(Node)", "sound at once", m_iactiontype=1)
    add("TriggerActionBase(Node)", "with", s)
    add(
        "TriggerActionCharacter(PivotNode)",
        "forced",
        m_iactiontype=28,
        m_iinteger2=3,
        m_etarget1=ref(outside),
        m_etarget2=LOST,
        m_etarget3=ref(None),
        _eauxaction=ref(far),
        m_esomething=ref(door),
        **AT,
    )
    # a group: its characters at any depth
    group = add("CharacterGroup(Folder)", "group", _ealldeadaction=ref(delay))
    folder = add("Folder", "folder", group)
    add("CharacterRoot(PivotNode)", "one", folder, **AT)
    add("CharacterRoot(PivotNode)", "two", group)
    # the kinds without edges of their own
    use = add("TriggerUseFragment(FragmentNode)", "use fragment")
    add("TriggerUse(Node)", "TriggerUse", use, m_iusetype=3, m_etarget1=ref(door))
    add("TriggerThreshold(Node)", "threshold")
    add("TriggerCharacter(Node)", "trigger")
    add("Trigger", "a bare native class")
    # sequences: a tour's first and second, another camera's, a free one, an empty one
    for k in (0, 1):
        cam = add("TriggerActionCamera(Node)", "camera %d" % k, _iaction=k)
        for name in ("cuts", "more cuts"):
            seq = add("PropertySequenceNode", name, cam)
            add("TriggerActionBase(Node)", "cut", seq, _ndelay=1.5)
    free = add("PropertySequenceNode", "free")
    add("DelayedEmitterActivator(Node)", "emitter", free)
    add("PivotNode", "not fired", free)
    add("PropertySequenceNode", "empty")
    # a node of no fragment instance
    add("TriggerActionBase(Node)", "no instance").inst = None
    return t.level()


def _snap(lv):
    graph = lm._section_graph(lv)
    # each record as its pairs: the order of the keys is the order in the file
    rows = {k: [list(r.items()) for r in v] for k, v in graph.items()}
    return {"sections": list(graph), **rows, "resolved": lv.resolved, "unresolved": lv.unresolved}


def test_section_graph_is_pinned():
    TABLE.check("level", _snap(_level()))


def test_section_graph_of_a_tree_without_a_parent_is_pinned():
    t = Tree()
    top = t.add("TriggerConditionCollision(LoadBlock)", "alone")
    t.add("TriggerActionDelay(Node)", "d", top)
    t.add("PropertySequenceNode", "s", top)
    TABLE.check("alone", _snap(t.level()))
