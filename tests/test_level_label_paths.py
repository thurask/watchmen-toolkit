"""`level_meta._label` pinned to the line it gives for a node of every class it names
and for the values its lines leave out (`tests/data/level_label_paths.json`, see
`pin_golden`): an unknown action type, a target without a name, no target, a movie
node without a file, an enum value without a name.
"""

from wlib import level_meta as lm
import pin_golden
from level_tree import LOST, Tree, ref

TABLE = pin_golden.Table("level_label_paths")


def _nodes():
    t = Tree()
    scope = t.add("SceneScope(LoadBlock)", "L", assetName="/L.fragment")
    door = ref(t.add("PivotNode", "door", scope))
    plain = ref(t.add("PivotNode", "", scope))
    film = ref(t.add("MovieNode", "film", scope, movie="/m/film.bik"))
    reel = ref(t.add("MovieNode", "reel", scope))
    first = len(t.nodes)

    def add(cls, name="n", parent=scope, **props):
        return t.add(cls + "(Node)", name, parent, **props)

    for props in (
        {"m_iactiontype": 5, "m_itargettype": 1, "m_etarget1": door},
        {"m_iactiontype": 5, "m_itargettype": 2, "m_etarget1": door},
        {"m_iactiontype": 5, "m_etarget1": plain},
        {"m_iactiontype": 99},
        {},
    ):
        add("TriggerActionCharacter", **props)
    for props in (
        {"m_iactiontype": 0, "m_etarget1": door},
        {"m_iactiontype": 10, "m_etarget1": plain},
        {"m_iactiontype": 11},
        {"m_iactiontype": 12, "m_etarget1": LOST},
        {"m_iactiontype": 0xFFFFFFFE, "m_etarget1": door},
        {},
    ):
        for cls in ("General", "Sound", "Particle"):
            add("TriggerAction" + cls, **props)
    add(
        "TriggerActionCharacterForceMove",
        m_iactiontype=1,
        m_eactivatorgroup=door,
        m_emovetotargetgroup1=plain,
    )
    add("TriggerActionCharacterForceMove")
    add("TriggerActionDelay")
    add("TriggerActionCheckpoint", _icheckpointid=910)
    add("TriggerActionCheckpoint")
    add("TriggerActionCamera", "tour", _iaction=0, _ecamera=door)
    add("TriggerActionCamera", "tour", _iaction=1)
    add("TriggerActionCamera", "tour", _iaction=77)
    for m in (film, reel, None, LOST):
        add("TriggerActionMovie", m_emovie=m or ref(None))
    for v in (100, 12345):
        add("TriggerActionGameEvent", m_iactioneventtype=v)
        add("TriggerConditionGameEvent", m_itrueon=v)
    for cls in ("TriggerActionGameMode", "TriggerConditionGameMode"):
        add(cls)
        add(cls, _igamemodetype=0)
        add(cls, _igamemodetype=3)
    add("TriggerActionBase")
    box = t.add("CollisionBoxNode", "", scope)
    add("TriggerConditionCollision", m_etriggerentity=door, m_itrueon=1, m_iactivator=1)
    add("TriggerConditionCollision", parent=box, m_itrueon=0, m_iactivator=3)
    for k in (1, 3, 9):
        add("TriggerConditionLogical", m_iconditiontype=k, m_icount=2)
    add("TriggerConditionToggle", _tfireon=True)
    add("TriggerConditionToggle")
    add("TriggerConditionCharacter", _iconditiontype=1, _nvalue1=25.0, _echaracter=door)
    add("TriggerConditionCharacter")
    add("TriggerConditionTrue")
    add("TriggerConditionTrue", m_treactivatable=True, m_treactivationdelay=2.5)
    add("TriggerUse", m_iusetype=3, _iactivatortype=4)
    add("TriggerUseFragment")
    host = add("TriggerUseFragment")
    add("TriggerUse", "TriggerUse", host, m_iusetype=9, _iactivatortype=0)
    add("TriggerConditionVisibility", _icharacter=1, _nmaxdist=4.0)
    add("TriggerThreshold")
    add("")
    return t, t.nodes[first:]


def _case(n):
    return [n.cls, n.name, {k: v for k, v in n.props.items()}]


def test_label_is_pinned():
    t, nodes = _nodes()
    lv = t.level()
    rows = [[*_case(n), lm._label(lv, n, lm._params(lv, n)[1])] for n in nodes]
    # a condition at the top of the tree has no volume
    top = Tree()
    n = top.add("TriggerConditionCollision(LoadBlock)", "alone")
    lv = top.level()
    rows.append([*_case(n), lm._label(lv, n, lm._params(lv, n)[1])])
    TABLE.check("labels", {"rows": rows})
