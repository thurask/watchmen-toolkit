"""Where the wlib modules come from, and the extractor's entry point.

wlib is a package: every module of it is imported as `wlib.<name>` and from the
wlib folder, and none has a top-level name (the folder is not on sys.path), so
no module can be loaded twice under two names.  The extractor lives in the
modules below and is run as `python -m wlib.extract_driver`; the old single-file
name no longer imports.
"""

import importlib
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

WLIB = Path(__file__).resolve().parent.parent / "wlib"

#: the modules the extractor is made of
EXTRACTOR_MODULES = {
    "extract_log",
    "byte_reader",
    "extract_paths",
    "naz_archive",
    "kapow_block",
    "texture_header",
    "texture_sheet",
    "texture_decode",
    "texture_carve",
    "material_refs",
    "model_header",
    "model_mesh",
    "obj_mtl",
    "model_export",
    "sound_header",
    "audio_decode",
    "extract_driver",
}


def _wlib_modules():
    return sorted(p.stem for p in WLIB.glob("*.py") if p.stem not in ("__init__", "__main__"))


@pytest.mark.parametrize("name", _wlib_modules())
def test_every_wlib_module_is_imported_from_wlib(name):
    mod = importlib.import_module("wlib." + name)
    assert Path(mod.__file__).resolve().parent == WLIB


def test_no_wlib_module_has_a_top_level_name():
    """The wlib folder is not on sys.path, and a module name without `wlib.` finds
    nothing of wlib (a name the standard library or an installed package also uses
    finds that one, and not a second copy of the wlib module)."""
    assert not [p for p in sys.path if p and Path(p).resolve() == WLIB]
    flat = {}
    for name in _wlib_modules():
        spec = importlib.util.find_spec(name)
        if spec is not None and spec.origin and Path(spec.origin).resolve().parent == WLIB:
            flat[name] = spec.origin
    assert flat == {}
    twice = [n for n in _wlib_modules() if n in sys.modules and "wlib." + n in sys.modules]
    assert [n for n in twice if sys.modules[n] is not sys.modules["wlib." + n]] == []
    assert [
        n
        for n in twice
        if Path(getattr(sys.modules[n], "__file__", "") or ".").resolve().parent == WLIB
    ] == []


def test_the_extractor_modules_are_in_wlib():
    assert EXTRACTOR_MODULES <= set(_wlib_modules())


def test_the_old_single_file_module_is_gone():
    assert "watchmen_extract" not in _wlib_modules()
    for name in ("watchmen_extract", "wlib.watchmen_extract"):
        sys.modules.pop(name, None)
        with pytest.raises(ModuleNotFoundError):
            importlib.import_module(name)


def test_the_script_entry_point_runs():
    r = subprocess.run(
        [sys.executable, "-m", "wlib.extract_driver", "--help"],
        cwd=str(WLIB.parent),
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=120,
    )
    assert r.returncode == 0, r.stderr
    assert "Extract Watchmen Part 2" in r.stdout and "--no-textures" in r.stdout
