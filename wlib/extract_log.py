"""The log of an `extract` run: which lines report a problem, the run's `log`
callable, and the WARNING lines written by helpers that take no log argument.

`push(log)` makes `log` the target of `warn` for the run in progress and
`pop()` ends that; without a run `warn` prints to stdout.

`count` / `scan_line` count how often the descriptor scan, the fallback of the
header-driven mesh reader, is reached: `extract`, `characters` and `faces` end
their log with the line.
"""

import collections
import sys

#: the `log` of the extract run in progress (pushed by the extract driver), for
#: the few WARNING lines written by helpers that take no log argument
_RUN_LOG = []


def push(log):
    """Send `warn` lines to `log` until the matching pop()."""
    _RUN_LOG.append(log)


def pop():
    """End the run `push` started."""
    _RUN_LOG.pop()


def warn(line):
    """One WARNING line from a helper that takes no log argument: through the
    running extract's log (to stderr under --quiet), else stdout."""
    (_RUN_LOG[-1] if _RUN_LOG else print)(line)


#: scan counter -> how often it was reached since the last scan_line
_SCANS = collections.Counter()
SCAN_CALL = "find_descriptors"
SCAN_PAIRING = "find_descriptors beside a header that reads"
SCAN_BUFFER = "buffer found by scan"
SCAN_META = "model_meta_scanned"


def count(what):
    """One more use of the scan counter `what` (SCAN_*)."""
    _SCANS[what] += 1


def scan_line():
    """The log line of the scan counters, which start again at 0.  mesh_loader calls
    find_descriptors for every model, to pair the header's buffers with material
    records; those calls are told apart from the ones that stand in for the header."""
    n = collections.Counter(_SCANS)
    _SCANS.clear()
    return (
        "  descriptor scan: find_descriptors %d (%d to pair buffers the header lists, "
        "%d as fallback), buffers found by scan %d, model_meta_scanned %d"
        % (
            n[SCAN_CALL],
            n[SCAN_PAIRING],
            n[SCAN_CALL] - n[SCAN_PAIRING],
            n[SCAN_BUFFER],
            n[SCAN_META],
        )
    )


def is_warning_line(text):
    """True for a log line of `extract` that reports a problem: one whose text
    starts with '!' (an asset or a step that failed) or that carries
    'WARNING:' (content not decoded, or not decoded completely)."""
    for ln in str(text).splitlines():
        t = ln.lstrip()
        if t.startswith("!") or "WARNING:" in t:
            return True
    return False


def extract_logger(quiet=False, out=None, err=None):
    """The `log` of an extract run: every line to stdout (`out`), as print()
    writes it; with `quiet` only the warning lines (is_warning_line), and those
    to stderr (`err`), so --quiet never hides a problem."""

    def log(*x):
        if not quiet:
            print(*x, file=out if out is not None else sys.stdout)
        elif is_warning_line(" ".join(str(v) for v in x)):
            print(*x, file=err if err is not None else sys.stderr)

    return log
