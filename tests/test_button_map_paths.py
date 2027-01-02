"""`level_meta.button_map` pinned to the whole record it returns, key by key in
order (`tests/data/button_map_paths.json`, see `pin_golden`), on made-up values:
what is not four lists deep, empty levels, ragged counts, devices, players and
buttons without a code, buttons and devices without a name, codes with and without
a name on a pad and on the keyboard and mouse.
"""

from wlib import level_meta as lm
import pin_golden

TABLE = pin_golden.Table("button_map_paths")

NONE = [-1, -1, -1]


def _pairs(x):
    """`x` with every dict as its pairs: the order of the keys is the order in the file."""
    if isinstance(x, dict):
        return [[k, _pairs(v)] for k, v in x.items()]
    if isinstance(x, list):
        return [_pairs(v) for v in x]
    return x


CASES = {
    "none": None,
    "no list": 3,
    "empty": [],
    "one deep": [1, 2],
    "two deep": [[1, 2], [3]],
    "three deep": [[[1, 2]]],
    "a player that is no list": [[[[1]]], 5],
    "a button that is no list": [[[[1]], 7]],
    "a code that is no integer": [[[[1, "x"]]]],
    "a truth among the codes": [[[[True, 0]]]],
    "devices without players": [[], []],
    "players without buttons": [[[], []]],
    "buttons without codes": [[[[], []]]],
    "no code set": [[[NONE, NONE], [NONE]]],
    "one pad": [[[[0, -1, -1]] + [NONE] * 8 + [[9, 99, -1]], []]],
    "pad and keys": [
        [[[0, -1, -1], NONE, [12, 13, -1]], []],
        [[[200, -1, -1], [33, 257, -1], [259, 260, 300]], [NONE, [57, -1, -1]]],
    ],
    "the second player only": [[[], [[-1, 3, -1]]]],
    "ragged": [[[[1], [2, 3, 4, 5]], [[6, 7]]], [[[-1]]], []],
    "a button without a name": [[[NONE] * 9 + [[1, -1, -1]] + [NONE] * 30 + [[2, -1, -1]]]],
    "a device without a name": [[], [], [], [], [], [], [[[4, -1, -1]]]],
    "the same code twice": [[[[5, 5, -1], [5, -1, 6]]]],
    "every device": [[[[d, -1, -1]]] for d in range(6)],
}


def test_button_map_is_pinned():
    for name, value in CASES.items():
        TABLE.check(name, {"map": _pairs(lm.button_map(value))})
