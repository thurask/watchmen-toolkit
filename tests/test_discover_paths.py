"""`characters_export.discover` pinned to the cast it returns and what it prints
(`tests/data/discover_paths.json`, see `pin_golden`), on two made-up extracts:
Part 2 (a skeleton reference, a skeleton read off the mesh names, a node that names
neither, the choice of one head, a mesh that is missing, a node without references,
the preamble, two nodes of one name, the players, the synthetic variant with and
without `WATCHMEN_NO_SYNTH`) and Part 1 (its further fragments, no players).
"""

import json

import pytest

from wlib import characters_export as ce
import pin_golden

TABLE = pin_golden.Table("discover_paths")

CHARS = "/art/characters/"


def _node(name, *models):
    return {"name": name, "model_ref": [CHARS + m + ".model" for m in models]}


HAIR = "GoGoWhite_HairLayered2"
PART2 = {
    "Dominatrices": [
        _node("Dominatrix_1", "Female_Skeleton", "Dom_Body", "Dom_Head", "Dom_Head_NoSKL"),
        _node("Dominatrix_2", "Female_Skeleton", "Dom_Body", HAIR),
        _node("Dominatrix_4", "Dom_Body", "Dom_Legs"),  # no skeleton named, none known
    ],
    "Gimp": [
        _node("(preamble)", "Large_Gimp_Skeleton", "Gimp_Body"),
        {"name": "no references"},
        {"name": "empty references", "model_ref": []},
        _node(None, "Medium_Skeleton", "Gimp_Body", "Gimp_Head_A", "Gimp_Head_B", "Gimp_Head_A"),
    ],
    "GimpGagBall": [_node("OnlySkeleton", "Large_Gimp_Skeleton")],
    "TwilightLady": [
        _node("TL", "BS2_Body", "BS2_Head"),
        _node("Owl", "Night_Owl_Body", "Rorschach_Hat"),  # the first pattern of the table
        _node("Lost", "BS2_Body", "Not_Extracted"),
        _node("AllLost", "BS2_Gone"),
    ],
    "Heavies": [],
    "Thug": [
        _node("Thug_A", "Small_Skeleton", "Thug_Body"),
        _node("Thug_A", "Large_Skeleton", "Medium_Skeleton", "Thug_Body"),  # the later one stays
    ],
}
MODELS2 = [
    "Dom_Body",
    "Dom_Head",
    "Dom_Head_NoSKL",
    HAIR,
    "Gimp_Body",
    "Gimp_Head_A",
    "Gimp_Head_B",
    "BS2_Body",
    "BS2_Head",
    "Night_Owl_Body",
    "Rorschach_Hat",
    "Thug_Body",
    "Rorschach",
    "NightOwl_No_Mask",
    "NightOwl_No_MaskDry",
]
PART1 = {
    "Biker": [_node("Biker_1", "Medium_Skeleton", "Biker_Body")],
    "ThugLeader": [_node("Leader", "Large_Skeleton", "Biker_Body")],
    "Dominatrices": [_node("Dominatrix_3", "Medium_Skeleton", "Biker_Body")],
}

#: case -> fragments, models, environment
CASES = {
    "part2": (PART2, MODELS2, {}),
    "part2_no_synth": (PART2, MODELS2, {"WATCHMEN_NO_SYNTH": "1"}),
    "part2_synth_there": (
        dict(PART2, Dominatrices=PART2["Dominatrices"] + PART1["Dominatrices"]),
        [*MODELS2, "Biker_Body"],
        {},
    ),
    "part1": (PART1, ["Biker_Body"], {}),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_discover_is_pinned(case, tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("WATCHMEN_NO_SYNTH", raising=False)
    fragments, models, env = CASES[case]
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    base = tmp_path / "extracted"
    enemy = base / "TNT" / "Production" / "Fragments" / "Enemy"
    enemy.mkdir(parents=True)
    for stem, nodes in fragments.items():
        doc = {"instances": nodes} if nodes else {}
        (enemy / (stem + ".fragment.json")).write_text(json.dumps(doc), encoding="utf-8")
    for i, m in enumerate(models):
        # every other model lies beside the path its fragments name: found by name
        d = base / "art" / ("characters" if i % 2 else "moved")
        d.mkdir(parents=True, exist_ok=True)
        (d / (m + ".model")).write_bytes(b"")
    chars = ce.discover(str(tmp_path))
    snap = {
        # pairs, not objects: the order of characters and variants counts
        "cast": [
            [c, [[v, key, [m.replace("\\", "/") for m in mdl]] for v, (key, mdl) in vs.items()]]
            for c, vs in chars.items()
        ],
        "stdout": capsys.readouterr().out.splitlines(),
    }
    TABLE.check(case, pin_golden.scrub(snap, tmp_path.as_posix()))
