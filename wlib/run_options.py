"""The options of a run: every `WATCHMEN_*` setting, read once.

A command builds one RunOptions when it starts, from its switches and the
environment variables (a switch wins over its variable), and keeps it in force
for as long as it runs (`running`).  Every module that follows an option asks
here (`raw`, by the name of the option's variable) and gets the text the run
holds, so a command sees one set of options from start to end and leaves the
environment as it found it.

Outside a run (a module used as a library, a test that calls a function
directly) `raw` reads the environment at the call.  VARIABLES lists every
option; a name that is not in the list is a spelling mistake and raises.
"""

import contextlib
import dataclasses
import os

from . import run_state

#: option (a field of RunOptions) -> the environment variable that carries it
VARIABLES = {
    "frame": "WATCHMEN_FRAME",
    "names": "WATCHMEN_NAMES",
    "json_floats": "WATCHMEN_JSON_FLOATS",
    "rig": "WATCHMEN_RIG",
    "materials": "WATCHMEN_MATERIALS",
    "material_opts": "WATCHMEN_MATERIAL_OPTS",
    "normals": "WATCHMEN_NORMALS",
    "vertex_attrs": "WATCHMEN_VERTEX_ATTRS",
    "parts": "WATCHMEN_PARTS",
    "face_rule": "WATCHMEN_FACE_RULE",
    "face_idle": "WATCHMEN_FACE_IDLE",
    "ragdoll": "WATCHMEN_RAGDOLL",
    "no_synth": "WATCHMEN_NO_SYNTH",
    "no_restore": "WATCHMEN_NO_RESTORE",
    "console": "WATCHMEN_CONSOLE",
    "max_inflate": "WATCHMEN_MAX_INFLATE",
    "debug": "WATCHMEN_DEBUG",
}
_FIELD = {var: name for name, var in VARIABLES.items()}


@dataclasses.dataclass(frozen=True)
class RunOptions:
    """The options of one run: the text of each as the run found it, None when
    it is not set (the module that reads the option has the default and checks
    the value, as it does for the variable)."""

    frame: str | None = None
    names: str | None = None
    json_floats: str | None = None
    rig: str | None = None
    materials: str | None = None
    material_opts: str | None = None
    normals: str | None = None
    vertex_attrs: str | None = None
    parts: str | None = None
    face_rule: str | None = None
    face_idle: str | None = None
    ragdoll: str | None = None
    no_synth: str | None = None
    no_restore: str | None = None
    console: str | None = None
    max_inflate: str | None = None
    debug: str | None = None

    @classmethod
    def read(cls, env=None):
        """The options `env` holds (default: the environment).  A command passes
        a copy of the environment that its switches have been written into
        (watchmen.parse_options), which is how a switch wins over its variable."""
        env = os.environ if env is None else env
        return cls(**{name: env.get(var) for name, var in VARIABLES.items()})

    def text(self, var):
        """The text of option variable `var`, or None."""
        return getattr(self, _FIELD[var])


#: the runs in force, the innermost last (`all` runs the extractor inside its own)
_RUNS = []


def current():
    """The options of the run in force, or None outside a run."""
    return _RUNS[-1] if _RUNS else None


@contextlib.contextmanager
def running(options=None):
    """`options` (default: read from the environment now) are in force inside the
    block; the run that was in force before it, or none, is back after it.  The
    block is a run: what the modules load and note inside it is the run's own
    (run_state), shared with a run around it and gone when the outermost ends."""
    options = RunOptions.read() if options is None else options
    _RUNS.append(options)
    run_state.begin()
    try:
        yield options
    finally:
        run_state.end()
        _RUNS.pop()


def raw(var, default=None):
    """The text of option variable `var` (`WATCHMEN_...`): what the run in force
    holds, or outside a run what the environment holds now; `default` when it is
    not set."""
    if var not in _FIELD:
        raise KeyError("%s is not an option variable (run_options.VARIABLES)" % var)
    run = current()
    v = os.environ.get(var) if run is None else run.text(var)
    return default if v is None else v
