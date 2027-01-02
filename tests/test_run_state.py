"""The state of a run (wlib/run_state.py): what the modules load and note inside
run_options.running belongs to that run.

    lifetime      a run gets a state of its own; a run inside it shares it; the
                  state outside a run is another one and outlives the runs
    bake_v4       the bind and the gauge one run loads are not the next run's
    char_lib      texture indexes, layer cache, dropped pieces and palette names
    mesh_loader   the once-per-model note is logged again in the next run
    canonical_names  folder spellings and the extract in progress
    characters_export  weapon collections, fragment nodes and texture sheets
    fx_meta       the attachment tables
    kapow_json    the parsed fragment files
    level_meta    the pivot sheets and the reapplyable fragments
    model_mesh    the console set and the consoles detected
    variant_glb   the buffer layouts
    kapow_block   the once-per-header note is logged again in the next run

Synthetic fixtures only."""

import os

import numpy as np
import pytest

from wlib import bake_v4
from wlib import canonical_names as cn
from wlib import char_lib
from wlib import characters_export as ce
from wlib import fx_meta
from wlib import kapow_block
from wlib import kapow_json
from wlib import level_meta as lm
from wlib import mesh_loader as ml
from wlib import model_mesh
from wlib import variant_glb as vg
from wlib import run_options
from wlib import run_state

import skinned_model
import test_bake_pose_and_clip_rules as tpa
import test_engine_rules as te
import test_outfits_integration as toi
import test_skin_slots_and_material_pairing as tv
import test_warning_lines as twl

ID = (0.0, 0.0, 0.0, 1.0)


class _Counter:
    def __init__(self):
        self.n = 0


def test_a_run_has_a_state_of_its_own_and_a_run_inside_it_shares_it():
    outside = run_state.current()
    run_state.of(_Counter).n = 7
    with run_options.running():
        first = run_state.current()
        assert first is not outside and run_state.of(_Counter).n == 0
        run_state.of(_Counter).n = 1
        with run_options.running(run_options.RunOptions(rig="flat")):
            assert run_state.current() is first and run_state.of(_Counter).n == 1
            run_state.of(_Counter).n = 2
        assert run_state.current() is first and run_state.of(_Counter).n == 2
    with run_options.running():
        assert run_state.current() is not first and run_state.of(_Counter).n == 0
    assert run_state.current() is outside and run_state.of(_Counter).n == 7


def test_the_state_of_a_run_is_dropped_when_the_run_fails():
    outside = run_state.current()
    with pytest.raises(RuntimeError), run_options.running():
        run_state.of(_Counter).n = 5
        raise RuntimeError("the command failed")
    assert run_state.current() is outside
    with run_options.running():
        assert run_state.of(_Counter).n == 0


def _one_bone_bind(path, x):
    np.savez(
        path,
        Rb=np.eye(3)[None],
        tb=np.array([[x, 0.0, 0.0]]),
        tloc=np.array([[x, 0.0, 0.0]]),
        par=np.array([-1]),
        names=np.array(["root"]),
    )
    return str(path)


def test_the_bind_and_the_gauge_of_one_run_are_not_the_next_runs(tmp_path):
    clip = tpa._clip([("root", 3, ((0, 0, 0), ID))])
    bank = {"c": clip}
    bind = te._twist_bind(tmp_path)
    before = bake_v4.bind_state()
    with run_options.running():
        first, _ = bake_v4.bake("c", 1, bind=bind, bank=bank, conj=False)
        assert bake_v4.bind_state().path == bind and bake_v4.bind_state().conj is False
        again, _ = bake_v4.bake("c", 1, bank=bank)  # the run keeps its bind and gauge
        assert np.array_equal(first, again)
    with run_options.running():
        state = bake_v4.bind_state()
        assert state.path is None and state.Rb is None and state.conj is True
        with pytest.raises(ValueError, match="no bind loaded"):
            bake_v4.bake("c", 1, bank=bank)
        other = _one_bone_bind(tmp_path / "bind_one_file_v1.npz", 0.0)
        pal, _ = bake_v4.bake("c", 1, bind=other, bank=bank)
        assert pal.shape[1] == 1 and first.shape[1] == 4
    assert bake_v4.bind_state() is before and before.path != other


def test_two_runs_bake_what_each_would_bake_alone(tmp_path):
    """The second run's palettes are those of a process that ran it alone."""
    h = np.radians(30.0) / 2
    qz = (0.0, 0.0, float(np.sin(h)), float(np.cos(h)))
    bank = {"c": tpa._clip([("root", 3, ((0, 0, 0), ID)), ("Arm", 3, ((0, 0, 0), qz))])}
    bind = te._twist_bind(tmp_path)
    with run_options.running():
        alone, _ = bake_v4.bake("c", 1, bind=bind, bank=bank)
    with run_options.running():
        bake_v4.bake("c", 1, bind=bind, bank=bank, conj=False)
    with run_options.running():
        after, _ = bake_v4.bake("c", 1, bind=bind, bank=bank)
    assert np.array_equal(alone, after)


def test_dropped_pieces_and_palette_names_stay_in_their_run():
    outside = char_lib.dropped_pieces(), char_lib.dropped_palette_names()
    with run_options.running():
        char_lib.note_dropped("a.model", 0, 4, 32, 12, "<", char_lib.NO_TRIANGLES, log=None)
        char_lib.note_palette_names("a.model", [{"name": "Dummy01", "where": ml.MID_LIST}])
        assert [d["model"] for d in char_lib.dropped_pieces()] == ["a.model"]
        assert [d["name"] for d in char_lib.dropped_palette_names()] == ["Dummy01"]
    with run_options.running():
        assert char_lib.dropped_pieces() == [] and char_lib.dropped_palette_names() == []
        char_lib.note_model_dropped("b.model", ">", "no header", log=None)
        assert [d["model"] for d in char_lib.dropped_pieces()] == ["b.model"]
    assert (char_lib.dropped_pieces(), char_lib.dropped_palette_names()) == outside


def test_a_texture_index_and_a_layer_of_one_run_are_read_again_in_the_next(tmp_path, monkeypatch):
    from wlib import obj_mtl

    built = []
    real = obj_mtl.build_texture_index

    def counted(root, **kw):
        built.append(root)
        return real(root, **kw)

    monkeypatch.setattr(obj_mtl, "build_texture_index", counted)
    root = str(tmp_path / "textures")
    os.makedirs(root)
    for _ in range(2):
        with run_options.running():
            assert char_lib.find_layers("nothing", [root]) is None
            assert char_lib.find_layers("nothing", [root]) is None  # from the run's cache
            assert len(char_lib.loaded().layers) == 1
            assert list(char_lib.loaded().texture_indexes) == [root]
    assert built == [root, root]  # once per run


def test_the_once_per_model_note_is_logged_again_in_the_next_run(capsys):
    hdr, _ = skinned_model.build("<", [(0, 0, 0, 0)] * 8, names=tv.MESH_NODES)
    for _ in range(2):
        with run_options.running():
            for _ in range(2):
                ml.palette_remap(hdr, "<", tv.PALETTE, "Body")
    assert capsys.readouterr().out.count("note: Body: palette name 'Dummy01'") == 2


def test_folder_spellings_and_the_extract_in_progress_stay_in_their_run(tmp_path, monkeypatch):
    monkeypatch.delenv("WATCHMEN_NAMES", raising=False)
    base = tmp_path / "ex" / "extracted"
    with run_options.running():
        run = cn.begin()
        run.wrote("/art/Props/Crate.model")
        assert cn.canonical("/art/props/crate.model") == "/art/Props/Crate.model"
        assert cn.output_parts(base, ["Made", "x.bmp"]) == ["Made", "x.bmp"]
        assert cn.output_parts(base, ["made", "y.bmp"]) == ["Made", "y.bmp"]
        assert cn.folder_spellings(tmp_path / "ex") == {"extracted/Made": ["made"]}
    with run_options.running():
        assert cn.spellings().extract is None  # the first run never called end()
        assert cn.canonical("/art/props/crate.model") == "/art/props/crate.model"
        assert cn.output_parts(base, ["made", "y.bmp"]) == ["made", "y.bmp"]
        assert cn.folder_spellings(tmp_path / "ex") == {}


def test_a_fragment_read_for_one_run_is_read_again_in_the_next(tmp_path):
    ex = str(tmp_path)
    toi._fragment_json(tmp_path, "Heavies", [("Heavy", ["s", "one"], 1)])
    with run_options.running():
        first = ce.variant_nodes(ex, "Heavies")
        toi._fragment_json(tmp_path, "Heavies", [("Heavy", ["s", "two"], 1)])
        assert ce.variant_nodes(ex, "Heavies") is first  # the run keeps what it read
        assert [n["models"][1] for n in first] == ["one"]
    with run_options.running():
        assert [n["models"][1] for n in ce.variant_nodes(ex, "Heavies")] == ["two"]


def test_weapon_collections_and_texture_sheets_stay_in_their_run(tmp_path):
    ex = str(tmp_path)
    with run_options.running():
        assert ce.char_weapon_colls(ex, "Gimp") == ce.CHAR_WEAPON_COLLS["Gimp"]
        assert ce._texture_sheets(ex, "/Art/none.bmp") == []
        held = ce.loaded()
        assert len(held.weapon_colls) == 1 and len(held.tex_sheets) == 1
    with run_options.running():
        assert ce.loaded() is not held
        assert ce.loaded().weapon_colls == {} and ce.loaded().tex_sheets == {}


def test_an_attachment_table_of_one_run_is_not_the_next_runs(capsys):
    meta = {"fx": {"characters": {"Thug": {"attachments": []}}, "particles": {}}}
    with run_options.running():
        assert fx_meta.character_attachments("/no/such/extract", "Thug", meta=meta) == {}
        assert len(fx_meta.attachments().tables) == 1
    with run_options.running():
        assert fx_meta.attachments().tables == {}
    capsys.readouterr()


def test_a_fragment_file_is_parsed_once_per_run(tmp_path, monkeypatch):
    parsed = []

    def fake(name_lower, data, order=None):
        parsed.append(data)
        return {"nodes_full": [], "data": data}

    monkeypatch.setattr(kapow_json, "to_json", fake)
    frag = tmp_path / "a.fragment"
    frag.write_bytes(b"ONE")
    for _ in range(2):
        with run_options.running():
            got = kapow_json.load_fragment(str(frag))
            assert kapow_json.load_fragment(str(frag)) is got
    assert parsed == [b"ONE", b"ONE"]


def test_pivot_sheets_and_reapplyable_fragments_stay_in_their_run(tmp_path):
    ex = str(tmp_path)
    with run_options.running():
        sheets = lm.pivot_sheets()
        assert lm.pivot_sheets() is sheets
        found = lm.reapplyable_fragments(ex)
        assert found == [] and lm.reapplyable_fragments(ex) is found
        held = lm.tables()
        assert list(held.sheets) == [None] and list(held.reapply) == [ex]
    with run_options.running():
        assert lm.tables() is not held and lm.tables().sheets == {} == lm.tables().reapply
        assert lm.pivot_sheets() is not sheets and lm.pivot_sheets() == sheets


def test_the_console_of_one_run_is_not_the_next_runs(tmp_path, monkeypatch):
    monkeypatch.delenv("WATCHMEN_CONSOLE", raising=False)
    outside = model_mesh.console_platform()
    model = tmp_path / "ex" / "extracted" / "art" / "a.model"
    with run_options.running():
        assert model_mesh.set_console_platform("ps3") is None
        assert model_mesh.console_platform() == "ps3"  # never set back: the run ends so
    with run_options.running():
        assert model_mesh.console_platform() is None
        assert model_mesh.console_platform_for(str(model)) is None
        assert list(model_mesh.console().detected) == [str(tmp_path / "ex")]
    with run_options.running():
        assert model_mesh.console().detected == {}
    assert model_mesh.console_platform() == outside


def test_a_buffer_layout_of_one_run_is_not_the_next_runs():
    with run_options.running():
        assert vg.buffer_vertex_attrs(b"not a header", b"stream", "<", 0, 1, 32) is None
        assert len(vg.layouts().buffers) == 1
    with run_options.running():
        assert vg.layouts().buffers == {}


def test_the_once_per_header_note_is_logged_again_in_the_next_run(capsys):
    bag = twl._bag(kapow_block._PROP_WALK_CAP + 6)
    for _ in range(2):
        with run_options.running():
            for _ in range(2):
                kapow_block.prop_walk(bag)
    assert capsys.readouterr().out.count("property bag has more than") == 2
