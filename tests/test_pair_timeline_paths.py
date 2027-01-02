"""`anim_meta.pair_timeline` pinned to the whole record it returns, key by key in
order (`tests/data/pair_timeline_paths.json`, see `pin_golden`), on made-up state
records: a partner that is no absolute animation, one anchored from the start, one
anchored by its event, one never anchored and one released before, while and after
the blend; with and without clip durations; a master that starts late, by its state
and by a given start; a master that turns, with and without positions.
"""

from wlib import anim_meta as am
from wlib import anim_state_machine as asm
import pin_golden
from test_anim_meta_v2 import _rec, event

TABLE = pin_golden.Table("pair_timeline_paths")

GOTO, LEAVE = am.EV_ABSOLUTE_GOTO_TARGET_POS, am.EV_LEAVE_ABSOLUTE_MODE
#: trigger ids: play position, entering the state, leaving it, total play time
POS, ENTER, LEAVING, TIME = am.TRIG_PLAY_POS, am.TRIG_ENTER_STATE, 1, am.TRIG_TOTAL_PLAY_TIME


def _pairs(x):
    """`x` with every dict as its pairs: the order of the keys is the order in the file."""
    if isinstance(x, dict):
        return [[k, _pairs(v)] for k, v in x.items()]
    if isinstance(x, list):
        return [_pairs(v) for v in x]
    return x


def _master(**kw):
    return _rec(False, 6, m_imasterof=10, **kw)


def _cases():
    clip4, clip2 = {"duration_s": 4.0}, {"duration_s": 2.0}
    held = [event(GOTO, TIME, 0.2), event(LEAVE, POS, 0.5)]
    pl = {"partner_offset_xz": [0.0, 1.0]}
    turn = {"duration_s": 2.0, "_gp_yaw_deg": [0.0, 45.0, 90.0, 135.0, 180.0]}
    walk = dict(turn, _gp_pos=[[0.5 * i, 1.0, 0.25 * i] for i in range(5)])
    started = dict(walk, game_pivot={"yaw_start_deg": 30.0})
    yield "not absolute", (_master(), _rec(False, 2))
    yield "not absolute, released", (_master(), _rec(False, 2, events=[event(LEAVE, POS, 0.5)]))
    yield "anchored from the start", (_master(), _rec(True, 0, ease=0.1))
    yield "anchored from the start, clips", (_master(), _rec(True, 0, ease=0.1), clip4, clip2)
    yield "no event", (_master(), _rec(True, 3))
    yield "no event, released", (_master(), _rec(True, 3, events=[event(LEAVE, TIME, 1.0)]))
    yield "event, no clip", (_master(), _rec(True, 3, events=held))
    yield "event, partner clip", (_master(), _rec(True, 3, events=held), None, clip4)
    yield "event, both clips", (_master(), _rec(True, 3, events=held), clip2, clip4)
    yield "event, master speed", (_master(m_nspeed=2.0), _rec(True, 3, events=held), clip4, clip4)
    yield (
        "released before the event",
        (_master(), _rec(True, 3, events=[event(GOTO, TIME, 1.0), event(LEAVE, TIME, 0.5)]), clip4),
    )
    yield (
        "released in the blend",
        (_master(), _rec(True, 3, events=[event(GOTO, TIME, 0.2), event(LEAVE, TIME, 0.3)]), clip4),
    )
    yield (
        "two of each, the earliest counts",
        (
            _master(),
            _rec(
                True,
                3,
                events=[
                    event(GOTO, POS, 0.5),
                    event(GOTO, POS, 0.25),
                    event(LEAVE, POS, 0.9),
                    event(LEAVE, TIME, 3.0),
                ],
            ),
            clip4,
            clip4,
        ),
    )
    yield (
        "events on entering and leaving the state",
        (_master(), _rec(True, 3, events=[event(GOTO, ENTER, 0.0), event(LEAVE, LEAVING, 0.0)])),
    )
    late = _master(m_nstartplaypos=0.25)
    yield "master starts late", (late, _rec(True, 3, events=held), clip4, clip4)
    yield (
        "partner starts late",
        (_master(), _rec(True, 3, events=held, m_nstartplaypos=0.5), clip4, clip4),
    )
    yield (
        "a given start",
        (late, _rec(True, 3, events=held), clip4, clip4),
        {"start": 0.5, "alternatives": [{"playpos": 0.5, "rule": "override_playpos"}]},
    )
    yield "a given start equal to the state's", (late, _rec(True, 3), clip4), {"start": 0.25}
    yield "master turns", (_master(), _rec(True, 3, ease=0.2, events=held), turn, clip2, pl)
    yield (
        "master turns and walks",
        (_master(), _rec(True, 3, ease=0.2, events=held), walk, clip2, pl),
    )
    yield "master walks, no offset", (_master(), _rec(True, 3, ease=0.2, events=held), walk, clip2)
    yield (
        "master turns from a turned start",
        (_master(), _rec(True, 0, ease=0.2), started, clip2, pl),
    )
    yield (
        "master turns, never released",
        (_master(), _rec(True, 3, ease=0.2, events=[event(GOTO, TIME, 0.2)]), walk, clip2, pl),
    )
    yield (
        "master clip without a pivot",
        (_master(), _rec(True, 3, ease=0.2, events=held), clip2, clip2, pl),
    )
    yield (
        "released after the master's clip",
        (
            _master(),
            _rec(True, 3, ease=0.2, events=[event(GOTO, TIME, 0.2), event(LEAVE, TIME, 9.0)]),
            walk,
            clip2,
            pl,
        ),
    )
    yield (
        "anchored after the master's clip",
        (_master(), _rec(True, 3, events=[event(GOTO, TIME, 5.0)]), walk, clip2, pl),
    )
    counter = asm.Node("c", asm.CLS_CRIT, "c")
    counter.props = {"m_ianimationcriteria": 1, "m_ianimationaction": 12}
    yield (
        "an absolute master of a computed type",
        (_rec(True, 1, events=[counter], m_imasterof=3), _rec(True, 0), clip2, clip2),
    )


def test_pair_timeline_is_pinned():
    names = []
    for name, args, *kw in _cases():
        names.append(name)
        TABLE.check(name, {"timeline": _pairs(am.pair_timeline(*args, **(kw[0] if kw else {})))})
    assert len(set(names)) == len(names) == 27
