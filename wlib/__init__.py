"""wlib -- extraction library for Watchmen: The End Is Nigh (Kapow engine).

A package: its modules import each other relatively (``from . import
kapow_block``) and are imported from outside as ``wlib.<module>``.  Nothing is
added to ``sys.path``; no module has a second, top-level name.

Typical entry points:

    from wlib import watchmenlib as wl      # the facade: one import for everything
    wl.extract_all('game.naz', 'OUT')

or the ``watchmen`` command-line tool (``watchmen --help``; ``python -m wlib``).
"""

__version__ = "1.11.1"
