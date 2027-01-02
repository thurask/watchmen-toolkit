"""What a command sees of every switch and every `WATCHMEN_*` variable, pinned
(`tests/data/run_options_paths.json`, see `pin_golden`).

For every command of `watchmen.py`, and for `extract_driver.main`: no option, each
variable alone, each switch of the option table alone, and each switch against its
own variable holding the other value.  Recorded where the command's work starts
(`watchmen._dispatch`, `ExtractRun.run`): the arguments and options handed on, the
text of every variable as the toolkit reads it (`run_options.raw`) and what every
reader of an option answers.  A case lists what differs from the command's
`plain` case; a command line that is refused lists its exit code.

Below the table: a command reads its options once and leaves the environment as
it found it, and a run inside another has its own.
"""

import dataclasses
import os

import pytest

from wlib import canonical_names
from wlib import characters_export
from wlib import extract_driver
from wlib import f32json
from wlib import face_rule
from wlib import frame
from wlib import materials
from wlib import model_mesh
from wlib import naz_archive
from wlib import parts_rule
import pin_golden
from wlib import run_options
from wlib import variant_glb
from wlib import cli as watchmen

TABLE = pin_golden.Table("run_options_paths")

VARS = tuple(run_options.VARIABLES.values())
#: a value other than the default, per variable
ALT = {
    "WATCHMEN_FRAME": "mirrored",
    "WATCHMEN_NAMES": "stored",
    "WATCHMEN_JSON_FLOATS": "rounded",
    "WATCHMEN_RIG": "flat",
    "WATCHMEN_MATERIALS": "legacy",
    "WATCHMEN_MATERIAL_OPTS": "sheen=1,sheen_scale=0.25",
    "WATCHMEN_NORMALS": "dx",
    "WATCHMEN_VERTEX_ATTRS": "0",
    "WATCHMEN_PARTS": "all",
    "WATCHMEN_FACE_RULE": "legacy",
    "WATCHMEN_FACE_IDLE": "0",
    "WATCHMEN_RAGDOLL": "0",
    "WATCHMEN_NO_SYNTH": "1",
    "WATCHMEN_NO_RESTORE": "1",
    "WATCHMEN_CONSOLE": "ps3",
    "WATCHMEN_MAX_INFLATE": "4096",
    "WATCHMEN_DEBUG": "1",
}
READERS = {
    "frame.mode": frame.mode,
    "canonical_names.mode": canonical_names.mode,
    "canonical_names.export_mode": canonical_names.export_mode,
    "f32json.mode": f32json.mode,
    "variant_glb.rig_mode": variant_glb.rig_mode,
    "variant_glb.vertex_attrs_enabled": variant_glb.vertex_attrs_enabled,
    "materials.mode": materials.mode,
    "materials.options": materials.options,
    "parts_rule.mode": parts_rule.mode,
    "face_rule.rule": face_rule.rule,
    "face_rule.idle_enabled": face_rule.idle_enabled,
    "characters_export.ragdoll_enabled": characters_export.ragdoll_enabled,
    "model_mesh.synth_enabled": model_mesh.synth_enabled,
    "model_mesh.console_platform": model_mesh.console_platform,
    "naz_archive.max_inflate": naz_archive.max_inflate,
}


def test_the_table_of_variables_is_whole():
    assert set(ALT) == set(VARS)
    assert {o.env for o in watchmen.OPTIONS if o.env} <= set(VARS)
    assert set(extract_driver.ENV_OPTIONS.values()) <= set(VARS)
    assert [f.name for f in dataclasses.fields(run_options.RunOptions)] == list(
        run_options.VARIABLES
    )
    with pytest.raises(KeyError):
        run_options.raw("WATCHMEN_FRAMES")


def seen():
    out = {v: run_options.raw(v) for v in VARS}
    for name, reader in READERS.items():
        try:
            out[name] = reader()
        except ValueError:
            out[name] = "ValueError"
    return out


def under(monkeypatch, env, call):
    """call() with exactly the variables of `env` set; every variable is put back
    afterwards, also one the command set."""
    with monkeypatch.context() as m:
        for v in VARS:
            m.setenv(v, "x")
            m.delenv(v)
        for k, val in env.items():
            m.setenv(k, val)
        return call(m)


def other(opt):
    """A value for the option that is not its default, and its default."""
    if opt.values is None:
        return [], []
    if isinstance(opt.values, tuple):
        return [opt.values[-1]], [opt.values[0]]
    return ["256"], ["256"]


def cases():
    """{case: (environment, switches)}"""
    out = {"plain": ({}, [])}
    for v in VARS:
        out["env " + v] = ({v: ALT[v]}, [])
    for o in watchmen.OPTIONS:
        alt, default = other(o)
        out["switch " + o.flag] = ({}, [o.flag] + alt)
        if o.env:
            # the variable says one thing, the switch the other
            held = "1" if o.values is None else ALT[o.env]
            out["switch %s over %s" % (o.flag, o.env)] = ({o.env: held}, [o.flag] + default)
    return out


def table(run, monkeypatch):
    got = {
        name: under(monkeypatch, env, lambda m, s=switches: run(m, s))
        for name, (env, switches) in cases().items()
    }
    plain = got["plain"]
    snap = {"plain": plain}
    for name, res in got.items():
        if name == "plain" or res == plain:
            continue
        if "seen" not in res or "seen" not in plain:
            snap[name] = res
            continue
        diff = {k: v for k, v in res.items() if k != "seen" and v != plain.get(k)}
        diff["seen"] = {k: v for k, v in res["seen"].items() if v != plain["seen"][k]}
        snap[name] = diff
    return snap


@pytest.mark.parametrize("cmd", sorted(watchmen.USAGE))
def test_what_a_command_sees(cmd, monkeypatch, capsys):
    def run(m, switches):
        got = {}

        def probe(c, args, opts):
            got.update(args=list(args), opts=dict(opts), seen=seen())
            return 0

        m.setattr(watchmen, "_dispatch", probe)
        rc = watchmen.main(["watchmen.py", cmd, "A", "B", "C"] + switches)
        return got or {"rc": rc}

    TABLE.check(cmd, table(run, monkeypatch))


def test_what_the_extractor_sees(tmp_path, monkeypatch, capsys):
    naz = tmp_path / "game.naz"
    naz.write_bytes(b"x")
    own = [o for o in watchmen.OPTIONS if o.env in extract_driver.ENV_OPTIONS.values()]
    assert len(own) == len(extract_driver.ENV_OPTIONS)

    def run(m, switches):
        if switches and switches[0] not in [o.flag for o in own]:
            return {"rc": "not an option of the extractor"}
        got = {}

        def probe(self):
            got.update(seen=seen())
            return 0

        m.setattr(extract_driver.ExtractRun, "run", probe)
        before = {v: run_options.raw(v) for v in VARS}
        rc = extract_driver.main([str(naz), "-o", str(tmp_path / "out")] + switches)
        assert {v: run_options.raw(v) for v in VARS} == before  # nothing left behind
        return got or {"rc": rc}

    TABLE.check("extract_driver.main", table(run, monkeypatch))


def test_a_command_reads_its_options_once_and_leaves_the_environment(monkeypatch):
    monkeypatch.delenv("WATCHMEN_FRAME", raising=False)
    monkeypatch.setenv("WATCHMEN_RIG", "flat")
    got = []

    def probe(cmd, args, opts):
        got.append((frame.mode(), variant_glb.rig_mode(), os.environ.get("WATCHMEN_FRAME")))
        # a variable changed while the command runs is not an option of this run
        monkeypatch.setenv("WATCHMEN_RIG", "hierarchy")
        monkeypatch.setenv("WATCHMEN_FRAME", "true")
        got.append((frame.mode(), variant_glb.rig_mode()))
        return 0

    monkeypatch.setattr(watchmen, "_dispatch", probe)
    assert watchmen.main(["watchmen.py", "characters", "A", "B", "--frame", "mirrored"]) == 0
    # the switch and the variable are both seen; the switch is not written to the environment
    assert got == [("mirrored", "flat", None), ("mirrored", "flat")]
    assert run_options.current() is None
    assert (frame.mode(), variant_glb.rig_mode()) == ("true", "hierarchy")  # outside: as set now


def test_a_run_inside_another_has_its_own_options(monkeypatch):
    monkeypatch.setenv("WATCHMEN_FRAME", "mirrored")
    monkeypatch.delenv("WATCHMEN_NAMES", raising=False)
    outer = run_options.RunOptions(names="stored")
    with run_options.running(outer) as o:
        assert o is outer is run_options.current()
        assert (frame.mode(), canonical_names.mode()) == ("true", "stored")  # not the environment's
        with run_options.running() as inner:  # read from the environment now
            assert inner.frame == "mirrored" and inner.names is None
            assert (frame.mode(), canonical_names.mode()) == ("mirrored", "canonical")
        with pytest.raises(RuntimeError), run_options.running(run_options.RunOptions(rig="flat")):
            assert variant_glb.rig_mode() == "flat"
            raise RuntimeError("a run that fails")
        assert run_options.current() is outer and variant_glb.rig_mode() == "hierarchy"
    assert run_options.current() is None and frame.mode() == "mirrored"


def test_the_extractor_puts_its_switches_over_the_options_in_force(tmp_path, monkeypatch):
    naz = tmp_path / "game.naz"
    naz.write_bytes(b"x")
    got = []
    monkeypatch.setattr(
        extract_driver.ExtractRun,
        "run",
        lambda self: got.append((frame.mode(), variant_glb.rig_mode(), f32json.mode())) or 0,
    )
    monkeypatch.setenv("WATCHMEN_JSON_FLOATS", "rounded")
    with run_options.running(run_options.RunOptions(frame="mirrored", rig="flat")):
        args = [str(naz), "-o", str(tmp_path / "o"), "--rig", "hierarchy"]
        assert extract_driver.main(args) == 0
        assert variant_glb.rig_mode() == "flat"  # the outer run is back
    # the command's frame, the extractor's own rig; the variable is not read inside a run
    assert got == [("mirrored", "hierarchy", "exact")]
    assert extract_driver.main(args[:3]) == 0  # alone: the environment's options
    assert got[1] == ("true", "hierarchy", "rounded")
