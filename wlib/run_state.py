"""The state of a run: what its modules have loaded and noted so far.

A module that keeps something between calls (the bind the baker has loaded, a
cache of texture layers, the pieces a loader has dropped, the names an
`extract` has written) keeps it in a class of its own and asks here for the
instance the run holds (`of`).  A run gets a RunState when it starts
(run_options.running) and drops it when it ends, so nothing one run loaded or
noted reaches the next run of the same process.

A run started inside a run (`all` and `extract` run the extractor inside their
own) is the same piece of work with other options: it shares the state of the
run around it.

Outside a run (a module used as a library, a test that calls a function
directly) `of` answers from one state that lives as long as the process, which
is what a module variable did.
"""


class RunState:
    """The state objects of one run, one per class, each made when first asked for."""

    def __init__(self):
        self._held = {}

    def of(self, kind):
        """The instance of `kind` this run holds; `kind()` makes it the first time."""
        held = self._held.get(kind)
        if held is None:
            held = self._held[kind] = kind()
        return held


#: the states of the runs in force, the innermost last; a nested run repeats the
#: entry of the run around it
_STATES = []
#: the state outside a run
_LIBRARY = RunState()


def begin():
    """A run starts: its state is the state of the run around it, or a new one."""
    state = _STATES[-1] if _STATES else RunState()
    _STATES.append(state)
    return state


def end():
    """The innermost run ends."""
    _STATES.pop()


def current():
    """The state in force: the run's, or outside a run the process's."""
    return _STATES[-1] if _STATES else _LIBRARY


def of(kind):
    """The instance of the state class `kind` in force (see RunState.of)."""
    return current().of(kind)
