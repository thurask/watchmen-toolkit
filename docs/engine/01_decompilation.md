# Engine constants, section 1

One of the sixteen sections of [`../ENGINE_CONSTANTS.md`](../ENGINE_CONSTANTS.md), which says which
image an address belongs to and what the evidence tags mean. § numbers are its section numbers;
document names such as `re/placement.md` are relative to `docs/`.

## 1. Decompilation sources and tooling

### The Ghidra dump (`tools/ghidra/`)

- `ghidra_kapow_out` covers the whole executable: 38 shards, 0x401000–0x9e4400, plus four
  deep re-passes (`deep2`, `deep3`). The raw dump had 14,910 functions and was not complete.
- `__EH_prolog` is at 0x991850 (the property registration FUN_0047fde4 = 0x47fde4, the
  PhysicsWorld ctor 0x7eba0e and the CharacterAddonCtrl code 0x6563a0-0x657d54 were among
  the casualties) and ends in `push eax; ret`; Ghidra took it as no-return and cut
  every caller at the call (`mov eax,imm32; call 0x991850`), leaving 10-byte stubs.
  `tools/ghidra/FixEHProlog.java` re-bodies 2,000 functions (0x47fde4 decompiles to 175 bytes,
  0x7eba0e to 694).
- 1,191 of the 4,516 registered handler addresses were not functions at all (reached only
  through the registration table). `tools/ghidra/DefineKapowHandlers.java` creates and names
  them. SetupNewPage 0x5b7788 (9479 bytes), UpdatePagePlayPos 0x5b56a9 (8415 bytes),
  CharacterRoot.StateActive 0x6b367a and the CharacterAddonCtrl setup / update are of this
  kind.
- Functions 16,369 → 17,225 after the two scripts; functions of 12 bytes or less 2,473 → 622.
  After the later repair run the dump has 19,233 functions (`tools/ghidra/README.md`).
- A sweep of the 407,682 bytes of `.text` between those functions (measured) found
  324,616 bytes of code: tails of 21 existing functions (93,444 bytes) and 16,318 functions the dump
  never had (229,983 bytes), of which 13,576 are C++ unwind funclets, 1,219 frame-handler
  stubs and 28 registered command handlers (156 registrations). Those 28 have no function in
  the dump; they are in `wlib/reg_dump.json` and `tools/ghidra/handlers.tsv` all the same,
  because both tables are read from the registration calls. Where the recovered text lives and
  what it does not establish: `tools/ghidra/README.md`, "Further tooling".
- 0x5a0dfd (`Vec20_PushBack`) has 13,205 call sites in 392 functions, all `*__register`; 441
  is the number of `*__register` functions, the callers of 0x47eccc (measured). The functions
  still cut short in the dump (9 registration functions and 12 others) are not cut by a
  no-return flag: a 4-byte string tail or table entry was taken for a code pointer and a bogus
  instruction blocks the real one (read from the Ghidra bookmarks). For 19 of the 21 the
  decompiled C is the same as in the dump but for 0 to 13 lines (measured; the two largest
  were not compared); what was wrong is the size, the callee list and the callers of
  everything called from the tails. The nine register-function tails hold 548 handler variable
  records (225, 116, 68, 40, 34, 21, 20, 12, 12) and 9 command registrations (7
  `GFXPackageCtrl`, 2 `CharacterDef`); all are in the layout extraction and in
  `reg_dump.json` (measured).
- Shard references used below: `part_0019.c` (animation.cpp), `part_0021.c` (TransitToState
  at line 11791, EvaluateTransitions at 19256/19263), `part_0029.c` (enum registration).

### Byte-scan workflow

Caption strings and property hashes are pushed as code immediates (`PUSH imm32`). Scanning
`.text` for string VAs or hash immediates with Python + capstone finds them; a grep of the
decompiled `.c` files misses them. `wlib/gen_data.py` (CLI `watchmen gendata regdump EXE`) is
the registration scanner that regenerates `wlib/reg_dump.json` (format 2: a register-tracking
sweep, 5,090 props, the real classId, a handler slot per command); it is Ghidra-free (the
`.rdata` string map replaces a strings export), uses capstone and refuses a packed `.text`.

Retail DRM: Steam's SteamStub wrapper encrypts `.text` in place (extra `.bind` section holding
the stub; no SecuROM in either exe) but `.rdata` / `.data`
of the retail `KapowMulti.exe` are byte-identical to the unpacked exe, so the string harvest
works on a retail install.

### PS3 PPU vector idioms (the PS3 Part 2 executable)

`lvlx vN,0,p ; vspltw vN,vN,0` = splat of one float (217 of 239 sites load a TOC constant;
inferred from the addressing pattern, values read from the ELF bytes);
`stvlx v,0,p ; stvrx v,p,16` = unaligned 16-byte vector store (116 pairs, measured); `lvrx`
is never used. Ghidra prints a folded 16-byte constant as `auRam00000000` — read the float
from the `lvlx` operand address instead. A hash with the top bit set and a low half below
0x8000 is built as `li lo; oris hi`.

### Ruled out

- The raw dump is not the full executable: 2,000 SEH-prologue callers were 10-byte stubs and
  1,191 handlers undefined. "Not found" in the raw dump does not mean vtable dispatch or an
  external DLL.
- The CharacterAddonCtrl setup / update, SetupNewPage and UpdatePagePlayPos were never SEH
  stubs; they were undefined handlers.
