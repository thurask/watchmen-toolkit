#!/usr/bin/env python3
"""watchmen -- `python watchmen.py <command>` from a checkout.

The command line is wlib/cli.py (`watchmen --help`); this file only calls it.
"""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    # the folder that holds the wlib package: Python puts it first itself unless
    # it runs isolated (-I, -P), and the checkout wins over an installed copy
    sys.path.insert(0, _HERE)

from wlib.cli import cli  # noqa: E402

if __name__ == "__main__":
    cli()
