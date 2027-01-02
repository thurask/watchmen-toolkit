"""A level tree of made-up nodes for the tests of `level_meta`'s sections: the nodes
are given with their properties, no fragment file is written or read."""

from wlib import anim_state_machine as asm
from wlib import level_meta as lm

ID = [0.0, 0.0, 0.0, 1.0]


class Tree:
    """`add` nodes, then `level()` is the `level_meta._Level` whose load block is the
    first node added with the native class LoadBlock.  Node ids count up from 1."""

    def __init__(self):
        self.top = asm.Instance(None, "T.scene", {}, None, {"singletons": {}})
        self.top.ctx["top"] = self.top
        self.nodes, self.scope = [], None

    def add(self, typ, name="", parent=None, inst=None, **props):
        """A node of type "Class(Native)" (or a bare native class) below `parent`, in the
        fragment instance `inst` (default: the parent's)."""
        n = asm.Node("%08x" % (len(self.nodes) + 1), typ.split("(")[0], name)
        n.type, n.props = typ, props
        n.inst = inst or (parent.inst if parent is not None else self.top)
        if parent is None:
            self.top.roots.append(n)
        else:
            n.parent = parent
            parent.children.append(n)
        if self.scope is None and typ.endswith("(LoadBlock)"):
            self.scope = n
        self.nodes.append(n)
        return n

    def fragment(self, asset, host):
        """A fragment instance hanging from `host`."""
        inst = asm.Instance(asset, asset, {}, host, self.top.ctx)
        inst.roots = host.children
        return inst

    def level(self):
        return lm._Level(self.top.roots, self.scope)


def ref(n):
    """A reference to node `n` (tag 3); None: the null reference."""
    return {"etag": 1} if n is None else {"etag": 3, "ref": n.id}


LOST = {"etag": 3, "ref": "deadbeef"}  # names no node of the tree
