"""The extract driver  --  master asset extractor for
*Watchmen: The End Is Nigh, Part 2* (Kapow engine, PC).

Feed it game.naz and it walks the whole reverse-engineered chain and writes:

    OUT/files/      every NAZ entry, decrypted & inflated (the raw asset tree)
    OUT/textures/   <asset>/<j>_<label>_<WxH>_<FMT>.png      (diffuse/normal/
                                                              specular/glossiness)
    OUT/models/     <asset>.obj (+ .mtl)                     (Model/ModelRes:
                    per-submesh objects, each material named by its texture and
                    linking diffuse->map_Kd normal->norm specular->map_Ks
                    glossiness->map_Ns from the textures/ dump above)
    OUT/audio/      <asset>.wav (SFX/voice, MS-ADPCM/PCM at the header's rate:
                    44100 mono, the file's own rate stereo); sound_info.json
                    (rate, length, loop flag, cue points of every sound)
    OUT/audio/      <name>_track<k>.mediastream_s.ogg        (.mediastream_s =
                    Vorbis; one file per track of a music stream) + <name>.json
                    (tracks, cue points, MusicSetup track states)
    OUT/extracted/  <asset> (+ .stream, + .json)             (every raw block asset)

Pipeline: see docs/WATCHMEN_EXTRACTION_MASTER.md for the detail, and the
docstring of each module for its step.

Usage:
    python wlib/extract_driver.py game.naz -o OUT
        [--no-files] [--no-textures] [--no-models] [--no-audio]
        [--exact-audio]   sample-perfect Ogg granulepos (parses Vorbis modes)
        [--flat-music]    music streams as ONE file each (the output of releases before 1.4.0)
        [--music-track-labels]  MusicStreamSlot track names in the file names
        [--smpl-loops]    RIFF smpl loop chunk on sounds with the loop flag
        [--no-text]       no text/ (every text asset, every language)
        [--no-nav]        no nav/ (per level navigation mesh + graph)
        [--limit N]       stop after N block assets (debug)
        [--quiet]

Requires numpy and Pillow. Python 3.13+.
"""

import argparse
import dataclasses
import functools
import os
import struct
import sys
from pathlib import Path

# the flat wlib modules import each other by name (`import kapow_props`); one path
# setup for this module, also when it is run as a script or loaded by file path.
# Append, never insert(0): flat module names must not shadow the stdlib.
_WLIB = os.path.dirname(os.path.abspath(__file__))
if _WLIB not in sys.path:
    sys.path.append(_WLIB)
import audio_decode  # noqa: E402
import extract_log  # noqa: E402
import extract_paths  # noqa: E402
import kapow_block  # noqa: E402
import model_export  # noqa: E402
import model_header  # noqa: E402
import model_mesh  # noqa: E402
import naz_archive  # noqa: E402
import obj_mtl  # noqa: E402
import sound_header  # noqa: E402
import texture_carve  # noqa: E402
import texture_sheet  # noqa: E402


#: asset classes / name suffixes that some step of the toolkit decodes (extract itself,
#: binds / characters for animations, the nav and text exports).  Anything else that
#: `extract` meets is kept raw under extracted/ and counted in its summary ("raw only").
_DECODED_CLASSES = frozenset(("Texture", "Model", "ModelRes", "sound", "mediastream"))
_DECODED_SUFFIXES = (".animation", ".aipathdata", ".txt", ".wav", ".bmp", ".tga", ".model")


#: why kapow_json did not import (the asset loop names it on each asset it leaves raw)
_KAPOW_JSON_ERROR = []


@functools.cache
def _kapow_json():
    """Lazy import of kapow_json (fragment/pb/sequence/particle/... -> JSON); None
    (kept) when it does not import, the reason in _KAPOW_JSON_ERROR."""
    try:
        import kapow_json as _kj
    except ImportError as e:
        _KAPOW_JSON_ERROR[:] = ["%s: %s" % (type(e).__name__, e)]
        return None
    return _kj


#: the archive entries that are one half of a block or of a standalone pair
_HALVES = frozenset(k + h for k in ("block", "texture", "modelres") for h in ("_h_z", "_s_z"))
#: ExtractOptions field -> the environment variable apply_env hands it on in
ENV_OPTIONS = {
    "rig": "WATCHMEN_RIG",
    "frame": "WATCHMEN_FRAME",
    "names": "WATCHMEN_NAMES",
    "json_floats": "WATCHMEN_JSON_FLOATS",
}
#: stream-only block files (Part 1 Prison) kept in memory at once by `extract`
_STREAM_CACHE = 4
#: extract: a block whose inflated assets (headers + streams) take at most this many
#: bytes keeps them from the check pass for the asset pass; a larger one is parsed
#: and inflated again, so the memory stays bounded (0 = never keep)
BLOCK_CACHE_BYTES = 64 << 20


class ModelSpool:
    """The model jobs of an `extract` run: (header, stream, out_path, order,
    platform) tuples in the order they were added, the header and stream bytes
    kept in an anonymous temporary file in `folder` (removed when closed, or by
    the system if the process dies) instead of in memory.  Iterating reads one
    job back at a time."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self._f = None
        self._jobs = []

    def append(self, job):
        header, stream, out_path, order, platform = job
        if self._f is None:
            import tempfile

            self.folder.mkdir(parents=True, exist_ok=True)
            self._f = tempfile.TemporaryFile(
                prefix=".watchmen_models_", suffix=".spool", dir=str(self.folder)
            )
        f = self._f
        f.seek(0, os.SEEK_END)
        off = f.tell()
        hl = -1 if header is None else len(header)
        sl = -1 if stream is None else len(stream)
        if hl > 0:
            f.write(header)
        if sl > 0:
            f.write(stream)
        self._jobs.append((off, hl, sl, out_path, order, platform))

    def __len__(self):
        return len(self._jobs)

    def __iter__(self):
        for off, hl, sl, out_path, order, platform in self._jobs:
            self._f.seek(off)
            header = None if hl < 0 else self._f.read(hl)
            stream = None if sl < 0 else self._f.read(sl)
            yield header, stream, out_path, order, platform

    def close(self):
        if self._f is not None:
            self._f.close()
            self._f = None


def texture_size_arg(v):
    """argparse type of --glb-texture-size: an integer >= 1."""
    try:
        n = int(v)
    except ValueError:
        raise argparse.ArgumentTypeError("%r is not a whole number" % v)  # noqa: B904
    if n < 1:
        raise argparse.ArgumentTypeError("must be at least 1 (got %d)" % n)
    return n


@dataclasses.dataclass(frozen=True)
class ExtractOptions:
    """The options of one `extract` run: the argparse values and what follows
    from them (from_args).  The `--glb` group: `glb` (asked for),
    `vertex_attrs`, `glb_texture_size`, and `model_glb`, the switches
    decode_model gets (model_export.GlbOptions with rig_glb loaded, load_glb;
    None without --glb or when rig_glb does not import).  `rig`, `frame`,
    `names` and `json_floats` reach the modules that read them through the
    environment (apply_env)."""

    naz: Path
    out: Path
    files: bool = True
    textures: bool = True
    models: bool = True  # --glb turns it on whatever --no-models says
    audio: bool = True
    extract_all: bool = True
    glb: bool = False
    vertex_attrs: bool = True
    glb_texture_size: int | None = None
    rig: str | None = None
    frame: str | None = None
    names: str | None = None
    json_floats: str | None = None
    exact_audio: bool = False
    vgmstream_cli: Path | None = None
    keep_xma: bool = False
    flat_music: bool = False
    music_track_labels: bool = False
    smpl_loops: bool = False
    text: bool = True
    nav: bool = True
    limit: int | None = None
    model_lod: object = 0
    language: int = 0
    quiet: bool = False
    model_glb: model_export.GlbOptions | None = None

    @classmethod
    def from_args(cls, a):
        """The options of the parsed arguments `a` (_parser); `model_glb` stays
        None until load_glb."""
        return cls(
            naz=a.naz,
            out=a.out,
            files=not a.no_files,
            textures=not a.no_textures,
            models=not a.no_models or a.glb,
            audio=not a.no_audio,
            extract_all=not a.no_extract_all,
            glb=a.glb,
            vertex_attrs=not a.no_vertex_attrs,
            glb_texture_size=a.glb_texture_size,
            rig=a.rig,
            frame=a.frame,
            names=a.names,
            json_floats=a.json_floats,
            exact_audio=a.exact_audio,
            vgmstream_cli=a.vgmstream_cli,
            keep_xma=a.keep_xma,
            flat_music=a.flat_music,
            music_track_labels=a.music_track_labels,
            smpl_loops=a.smpl_loops,
            text=not a.no_text,
            nav=not a.no_nav,
            limit=a.limit,
            model_lod=a.model_lod,
            language=a.language,
            quiet=a.quiet,
        )

    def apply_env(self):
        """--rig, --frame, --names and --json-floats, for the modules that read
        them: $WATCHMEN_RIG (variant_glb.rig_mode), $WATCHMEN_FRAME (frame.mode),
        $WATCHMEN_NAMES (canonical_names.mode), $WATCHMEN_JSON_FLOATS
        (f32json.mode).  An option not given leaves its variable as it is; main
        puts all four back when the run ends."""
        for field, var in ENV_OPTIONS.items():
            if getattr(self, field):
                os.environ[var] = getattr(self, field)

    def load_glb(self):
        """With --glb: these options with `model_glb` set (rig_glb loaded); a
        WARNING on stderr and no model GLBs when rig_glb does not import."""
        if not self.glb:
            return self
        try:
            g = model_export.glb_options(self.vertex_attrs, self.glb_texture_size)
        except ImportError as e:
            print(
                "WARNING: --glb requested but rig_glb.py (or numpy) not importable (%s: %s); "
                "skipping rig export" % (type(e).__name__, e),
                file=sys.stderr,
            )
            return self
        return dataclasses.replace(self, model_glb=g)


class BlockPlan:
    """The blocks of an `extract` run as pass 1 plans them, and their readers.

    `blocks`: stem -> {"h": NazEntry, "s": NazEntry[, "standalone": True]} --
    archive entries only; each half is read again (and inflated) when its block
    is processed and dropped after it, so the run never holds the archive.
    `stream_only`: the stream-only `.block_s_z` files (no header half) that the
    stream sets of another block's header name (Part 1 Prison: four rooms), read
    when a set first names them, the last `_STREAM_CACHE` of them kept;
    `stream_used`: stream-set file path -> times read.
    `failed`: the stems whose halves did not read or whose parse failed (fail);
    the block pass leaves out those pass 1 put there."""

    def __init__(self, naz, log):
        self.naz = naz
        self.log = log
        self.blocks = {}
        self.stream_only = {}
        self.stream_used = {}
        self.failed = []
        self._stream_cache = {}  # stream-only file -> bytes, most recently used last
        self._find = None

    def fail(self, stem):
        """Count block (or standalone pair) `stem` as failed, once."""
        if stem not in self.failed:
            self.failed.append(stem)

    def seal(self):
        """After pass 1: the stream-only files of the plan, and their lookup."""
        self.stream_only = {
            k + "_s_z": v for k, v in self.blocks.items() if "h" not in v and "s" in v
        }
        self._find = kapow_block.stream_file_lookup({k: k for k in self.stream_only})

    def half(self, hs, k):
        """Bytes of half `k` ("h" / "s") of a planned block, read now: the
        archive entry, inflated for a standalone file; None without that half."""
        ent = hs.get(k)
        if ent is None:
            return None
        raw = naz_archive.naz_read(self.naz, ent)
        return kapow_block.inflate_standalone(raw) if hs.get("standalone") else raw

    def entry_bytes(self, ent):
        """An audio entry of pass 1, read again for its post-block pass."""
        return naz_archive.naz_read(self.naz, ent)

    def stream_file(self, path):
        """The bytes of the stream-only file a stream set names (`path`), or None
        when the plan has no such file or it does not read."""
        key = self._find(path)
        if key is None:
            return None
        blob = self._stream_cache.pop(key, None)
        if blob is None:
            try:
                blob = self.half(self.stream_only[key], "s")
            except Exception as ex:
                self.log("  ! %s: %s" % (key, ex))
                self.fail(key.removesuffix("_s_z"))
                return None
        self._stream_cache[key] = blob  # most recently used last
        while len(self._stream_cache) > _STREAM_CACHE:
            self._stream_cache.pop(next(iter(self._stream_cache)))
        self.stream_used[path] = self.stream_used.get(path, 0) + 1
        return blob


@dataclasses.dataclass
class AudioQueue:
    """What the block pass collects for the audio passes after it."""

    # (name, NazEntry) console mediastream_s, decoded post-blocks
    console_audio: list = dataclasses.field(default_factory=list)
    # (name, NazEntry) PC mediastream_s, split per track post-blocks
    pc_audio: list = dataclasses.field(default_factory=list)
    # mediastream path (lower, no leading /) -> (ch, rate, samples)
    media_meta: dict = dataclasses.field(default_factory=dict)
    # same key -> (descriptor asset name, media_desc_from_header)
    media_desc: dict = dataclasses.field(default_factory=dict)
    # (name, header, order) of fragments holding a MusicStreamSlot
    music_frags: list = dataclasses.field(default_factory=list)
    # sound asset name -> header facts (audio/sound_info.json)
    sound_info: dict = dataclasses.field(default_factory=dict)
    # console sound assets no audio could be written for
    sfx_failed: list = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class RunReport:
    """The counts and lists the summary of an `extract` run prints."""

    stats: dict = dataclasses.field(default_factory=lambda: dict(files=0, tex=0, mdl=0, aud=0))
    # Texture / ModelRes name -> (class, why) left without stream data
    no_stream: dict = dataclasses.field(default_factory=dict)
    # JSON kind (".font", ...) -> [assets, not fully decoded]
    misc: dict = dataclasses.field(default_factory=dict)
    # class / suffix of assets no decoder of this command reads -> count
    raw_only: dict = dataclasses.field(default_factory=dict)
    # stream-set file -> assets whose stream came from it
    from_sets: dict = dataclasses.field(default_factory=dict)
    # requested outputs an error kept from being written, by name: a texture, sound,
    # music stream or model that raised, model GLBs, .model.json files, an archive
    # entry that does not read, text/, nav/, skeletons/, the canonical-name map
    failed_outputs: list = dataclasses.field(default_factory=list)
    n_assets: int = 0
    tex_repeats: int = 0
    mdl_repeats: int = 0
    # models that gave no output: decode_model logged the reason
    mdl_none: list = dataclasses.field(default_factory=list)
    glb_yes: int = 0
    # reason -> [model names]: decoded models that got no .glb (--glb)
    glb_none: dict = dataclasses.field(default_factory=dict)
    # models whose vertex colours are not decoded
    col_none: list = dataclasses.field(default_factory=list)
    # models decoded incompletely (fewer submeshes than the header lists)
    mdl_partial: list = dataclasses.field(default_factory=list)


class ExtractRun:
    """One `extract` run: the options (ExtractOptions), the log, the block plan, the audio
    queue, the model queue, the report and the naming state, with one method
    per pass."""

    def __init__(self, opts, log):
        self.opts = opts
        self.log = log
        self.block_plan = BlockPlan(opts.naz, log)
        self.audio = AudioQueue()
        self.report = RunReport()
        self.platform = None  # the console of a big-endian source; None on PC
        self.name_run = None  # --names: canonical_names.Run of this run
        self.names = None  # extract_paths.OutputNames: one output per asset name
        self.text_writer = None
        self.model_stored = {}  # model output path -> the archive's spelling of a respelled name
        # (header, stream, out_path, order, platform) -- deferred until all textures
        # are dumped; header and stream wait in a spool file under the output folder
        self.model_jobs = None
        self.setups = []  # MusicSetup records of the music fragments (music pass)
        self._file_keys = {}  # files/ output path (output_key) -> entry name, lower case

    def plan(self):
        """Pass 1, archive order: files/, the standalone audio streams, and the
        block plan."""
        opts, log = self.opts, self.log
        stats = self.report.stats
        console_audio, pc_audio = self.audio.console_audio, self.audio.pc_audio
        entries = list(naz_archive.naz_entries(opts.naz, warn=lambda m: log("  ! " + m)))
        log("NAZ %s : %d entries -> %s" % (opts.naz, len(entries), opts.out))
        # the console of a big-endian source, named by its derived root (the path of
        # a loose tree, or the block paths inside the .naz); None on PC
        run_platform = model_mesh.console_platform_of(opts.naz)
        for e in entries:
            if run_platform:
                break
            run_platform = model_mesh.console_platform_of(e.name)
        # --names: the canonical spelling of every output path, and what was respelled
        name_run = extract_paths.names_module().begin()
        # extracted/, textures/, models/ and audio/ spell every folder alike
        extract_paths.names_module().share_folders(opts.out)
        names = extract_paths.OutputNames(
            log, name_run
        )  # one output per asset name (repeats, twins, variants)
        text_writer = None
        if opts.text:
            try:
                import text_assets as _ta

                text_writer = _ta.TextWriter(opts.out, log)
            except Exception as ex:
                log("note: text_assets not importable (%s) -> no text/" % ex)

        # pass 1, archive order: files/, the standalone audio streams, and the plan.
        # An entry is read here only when its bytes are used here: for files/, or a
        # standalone audio stream.  With --no-files the block halves and the standalone
        # texture / model halves are planned from the directory alone (the block pass
        # reads them), so the archive is read once, not twice.
        for e in entries:
            low = e.name.lower()
            _audio = opts.audio and low.endswith(".mediastream_s")
            if not opts.files and not _audio:
                data = None  # planned from the directory; read when its block is processed
            else:
                try:
                    data = naz_archive.naz_read(opts.naz, e)
                except Exception as ex:
                    log("  ! %s: %s" % (e.name, ex))
                    if not self._plan_half(e, failed=True):
                        self.report.failed_outputs.append(e.name)
                    continue
            if data is not None and opts.files:
                p = extract_paths.safe(
                    opts.out / "files", self._file_name(e.name, name_run.name(e.name))
                )
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(data)
                stats["files"] += 1
            # pair block halves, and the halves of a standalone texture / model;
            # defer processing until both are known
            if self._plan_half(e):
                continue
            # standalone audio (PC = Vorbis packet container; console handled after
            # the block pass so channel/rate metadata is available)
            if opts.audio and low.endswith(".mediastream_s"):
                try:
                    if not opts.flat_music and audio_decode.audio_packets(data):
                        pc_audio.append((e.name, e))  # needs the descriptors
                    elif audio_decode.decode_audio(
                        data, extract_paths.safe(opts.out / "audio", e.name + ".ogg"), True, log
                    ):
                        stats["aud"] += 1
                    else:
                        console_audio.append((e.name, e))
                except Exception as ex:
                    log("      ! audio %s: %s" % (e.name, ex))
                    self.report.failed_outputs.append(e.name)
                continue
        data = None  # pass 1 keeps no entry's bytes
        self.platform = run_platform
        self.name_run, self.names, self.text_writer = name_run, names, text_writer
        self.block_plan.seal()
        self.model_jobs = ModelSpool(opts.out)

    def _file_name(self, stored, name):
        """The name entry `stored` is written under in files/: `name`, with `~2`, `~3` ...
        when another entry already has that path (`a:b` and `a_b`)."""
        out, k = name, 1
        while True:
            holder = self._file_keys.setdefault(extract_paths.output_key(out), stored.lower())
            if holder == stored.lower():
                break
            k += 1
            out = "%s~%d" % (name, k)
        if k > 1:
            self.log("  WARNING: files/%s is another entry's path: written as %s" % (stored, out))
        return out

    def _plan_half(self, e, failed=False):
        """Plan archive entry `e` when it is one half of a block (`.block_h_z` /
        `.block_s_z`) or of a standalone texture / model; False for any other
        entry.  `failed`: pass 1 could not read it, so its block counts as failed
        and is left out of the block pass (one half alone is no block)."""
        low = e.name.lower()
        kind = low.rsplit(".", 1)[-1]
        if kind not in _HALVES:
            return False
        stem = e.name[: -len("_h_z")]
        hs = self.block_plan.blocks.setdefault(stem, {})
        hs[kind[-3]] = e
        if not kind.startswith("block_"):
            hs["standalone"] = True
        if failed:
            self.block_plan.fail(stem)
        return True

    def blocks(self):
        """The block pass: every asset of every planned block, in a fixed order."""
        opts, rep = self.opts, self.report
        unread = frozenset(self.block_plan.failed)  # pass 1 named the reason
        # blocks in a fixed order that does not depend on the letter case an archive
        # stores their paths in (OutputNames: the first copy names the output)
        for stem, hs in sorted(
            self.block_plan.blocks.items(), key=lambda kv: (kv[0].lower(), kv[0])
        ):
            if "h" not in hs or stem in unread:
                continue
            if hs.get("standalone"):
                self._standalone(stem, hs)
                continue
            # real block pair
            if opts.limit is not None and rep.n_assets >= opts.limit:
                break  # --limit N: stop after N block assets
            it = self._block_assets(stem, hs)
            if it is None:
                continue
            for e, header, stream in it:
                if opts.limit is not None and rep.n_assets >= opts.limit:
                    break
                rep.n_assets += 1
                self._asset(stem, e, header, stream)

    def _standalone(self, stem, hs):
        """A standalone `.texture` / `.modelres` pair: carved now, or queued for
        the model pass."""
        opts, log = self.opts, self.log
        low = stem.lower()
        if hs.get("s") is None:
            return
        try:
            header, stream = self.block_plan.half(hs, "h"), self.block_plan.half(hs, "s")
        except Exception as ex:
            log("  ! %s: %s" % (stem, ex))
            self.block_plan.fail(stem)
            return
        # same registry as the block assets; the folder names a differing copy
        name, placed = extract_paths.standalone_output_name(self.names, stem, header, stream)
        if placed == "repeat":
            return
        if opts.textures and ".texture" in low:
            self._carve(name, header, stream)
        elif opts.models and ".modelres" in low:
            self.model_jobs.append(
                (
                    header,
                    stream,
                    extract_paths.safe(opts.out / "models", name + ".obj"),
                    None,
                    model_mesh.console_platform_of(stem) or self.platform,
                )
            )

    def _block_assets(self, stem, hs):
        """The assets of one block pair, after a check pass that parses and
        inflates the whole block (what does not inflate is reported then, before
        any asset of the block is written); None when the block does not read."""
        opts, log, plan = self.opts, self.log, self.block_plan
        log("\nBLOCK %s" % stem)
        try:
            h_data, s_data = plan.half(hs, "h"), plan.half(hs, "s")
        except Exception as ex:
            log("  ! %s: %s" % (stem, ex))
            plan.fail(stem)
            return None
        text_read = True
        if self.text_writer is not None:  # text assets, all six language slots
            try:
                self.text_writer.add_block(h_data, stem)
            except Exception as ex:
                log("  ! text assets: %s" % ex)
                text_read = False
        _args = (h_data, s_data, opts.language) if opts.language else (h_data, s_data)
        try:
            # check pass: the whole block parses and inflates.  The assets are kept
            # for the asset pass while they fit in BLOCK_CACHE_BYTES; a larger block
            # is parsed again below -- holding a whole level's assets is what the
            # memory would go on
            _rep = lambda m: log("  ! " + m)
            _kept, _size, _cap = [], 0, BLOCK_CACHE_BYTES
            for _item in kapow_block.extract_block(
                *_args, report=_rep, stream_files=plan.stream_file
            ):
                if _kept is not None:
                    _size += len(_item[1] or b"") + len(_item[2] or b"")
                    if _size <= _cap:
                        _kept.append(_item)
                    else:
                        _kept = None  # too big: the asset pass parses it again
        except Exception as ex:
            log("  ! parse failed: %s" % ex)
            plan.fail(stem)
            return None
        if not text_read:  # (a block that does not parse is named as such)
            self.report.failed_outputs.append("text of " + stem)
        # the assets one at a time (the same parse; its reports were logged above)
        if _kept is not None:
            return iter(_kept)
        return kapow_block.extract_block(*_args, report=None, stream_files=plan.stream_file)

    def _asset(self, stem, e, header, stream):
        """One asset of a block: its name, the music descriptions, the raw dump,
        then the sound, texture, model or music stream it is."""
        opts = self.opts
        # script classes ("ModelEffects(ModelRes)", "TextureEffects(Texture)")
        # are read by their base class loader -> dispatch on the base name
        cls = kapow_block.asset_base_class(kapow_block.asset_class(header, e.order))
        # the name this copy is written under, and whether an earlier block
        # already wrote the same bytes (OutputNames: "repeat")
        name, placed = self.names.place(e.name, stem, header, stream)
        low = name.lower()
        # class-name compare is case-insensitive: the typename is spelled both
        # "mediastream" and "MediaStream"; a case-sensitive miss here would leave
        # media_meta empty (console XMA then wrapped with default 2ch/48000
        # instead of the real channel/rate/sample values).
        if opts.audio and cls.lower() == "mediastream":
            self._media_description(name, header, e)
        if opts.audio and low.endswith(".fragment") and b"MusicStreamSlot" in header:
            self.audio.music_frags.append((name, header, e.order))
        # dump EVERY asset raw (header + optional stream) to extracted/ for offline
        # analysis; a "repeat" is skipped: the same header is there already, with its
        # JSON and the files beside it, and a repeat can lack the stream they were made from
        if opts.extract_all and placed != "repeat":
            self._dump_raw(name, low, placed, cls, header, stream, e)
        # SFX / voice 'sound' assets keep their PCM INLINE in the header
        # (stream is None) -> handle these before the stream-None skip below.
        if opts.audio and cls == "sound":
            self._sound(name, header, e)
            return
        if cls in ("Texture", "Model", "ModelRes"):
            self._note_stream(name, cls, stream, placed, e)
        if stream is None:
            return
        if e.stream_file:
            from_sets = self.report.from_sets
            from_sets[e.stream_file] = from_sets.get(e.stream_file, 0) + 1
        self._stream_asset(stem, e, name, low, cls, placed, header, stream)

    def _media_description(self, name, header, e):
        """The channels, rate and stream of a MediaStream asset, for the music pass."""
        aq = self.audio
        try:
            mm = sound_header.media_meta_from_header(header, e.order)
            if mm:
                aq.media_meta[mm[0].lower().lstrip("/")] = mm[1:]
            md = sound_header.media_desc_from_header(header, e.order)
            if md:
                aq.media_desc[md["stream"].lower().lstrip("/")] = (name, md)
        except (struct.error, ValueError, IndexError, KeyError) as ex:
            self.log(
                "      WARNING: music %s: stream description not read, channels and "
                "rate left to the stream (%s: %s)" % (name, type(ex).__name__, ex)
            )

    def _dump_raw(self, name, low, placed, cls, header, stream, e):
        """extracted/: the header and stream as stored, the JSON of the property-bag
        kinds, or a count of a kind no step of the toolkit reads."""
        rep = self.report
        _ep = extract_paths.safe(self.opts.out / "extracted", name)
        _ep.parent.mkdir(parents=True, exist_ok=True)
        _ep.write_bytes(header if header else b"")
        if stream:
            (_ep.parent / (_ep.name + ".stream")).write_bytes(stream)
        # human-readable JSON for property-bag / sequence / fragment assets
        # (.fragment.json, .pb.json, .sequence.json, .particle.json, ...)
        if header and low.endswith(
            (
                ".fragment",
                ".sequence",
                ".pb",
                ".particle",
                ".grass",
                ".detailmesh",
                ".terrain",
                ".scene",
                ".font",
                ".terraincoloringasset",
            )
        ):
            self._asset_json(name, low, placed, header, stream, e, _ep)
        elif header and not (
            cls in _DECODED_CLASSES
            or cls.lower() in _DECODED_CLASSES
            or low.endswith(_DECODED_SUFFIXES)
        ):
            # a kind no step of the toolkit reads: kept raw, and counted
            _k = cls if cls and cls != "unknown" else "." + low.rsplit(".", 1)[-1]
            rep.raw_only[_k] = rep.raw_only.get(_k, 0) + (placed != "fill")

    def _asset_json(self, name, low, placed, header, stream, e, _ep):
        """<asset>.json beside the raw dump (fonts, scenes and terrain also write
        their images and GLB there), counted in the misc summary, with a WARNING:
        line for an asset not decoded completely."""
        log = self.log
        _kind = "." + low.rsplit(".", 1)[-1]
        # counted once per output name (a later copy that brings the stream the
        # first one lacked is written again but is the same asset)
        _one = 1 if placed != "fill" else 0
        _cnt = self.report.misc.setdefault(_kind, [0, 0])
        _cnt[0] += _one
        try:
            kj = _kapow_json()
            d = None
            if kj:
                _lines = []
                if low.endswith(kj.EXPORT_EXTS):
                    # font / scene / terrain / terrain colouring / detail mesh:
                    # JSON plus the atlas, maps and terrain GLB beside the asset;
                    # what is not decoded comes back as log lines
                    d, _lines = kj.export(
                        name,
                        header,
                        stream,
                        str(_ep),
                        e.order,
                        glb=bool(self.opts.glb),
                    )
                else:
                    d = kj.to_json(low, header, order=e.order)
                if d and low.endswith(".fragment"):
                    # never silent: a fragment not decoded exactly, or
                    # with values typed by guess, is named in the log
                    import kapow_fragment as _kfr

                    _lines = _kfr.notes(name, d)
                _why = kj.undecoded(d)
                if _why:
                    # one line per asset that is not decoded completely; the
                    # same fact is a marker in its JSON (kapow_json.undecoded)
                    _cnt[1] += _one
                    if not any(_l.startswith("WARNING:") for _l in _lines):
                        _lines = list(_lines) + [
                            "WARNING: %s %s: not decoded completely: %s" % (_kind[1:], name, _why)
                        ]
                for _ln in _lines:
                    log("      " + _ln)
                if d:
                    import f32json as _f32j

                    with open(
                        _ep.parent / (_ep.name + ".json"),
                        "w",
                        encoding="utf-8",
                        newline="\n",
                    ) as _f:
                        # exact mode: a NaN or an infinity is null
                        _f.write(_f32j.dumps(d, indent=1))
            else:
                _cnt[1] += _one
                log(
                    "      WARNING: %s %s: not decoded: kapow_json not importable (%s)"
                    % (_kind[1:], name, "; ".join(_KAPOW_JSON_ERROR))
                )
        except Exception as ex:
            _cnt[1] += _one
            log("      WARNING: %s %s: not decoded: %s" % (_kind[1:], name, ex))
            if isinstance(ex, OSError):  # not the asset: its JSON or a file beside it
                self.report.failed_outputs.append(name + ".json")

    def _sound(self, name, header, e):
        """A 'sound' asset (its PCM inline in the header) to .wav, with its cue record."""
        opts, log, aq, stats = self.opts, self.log, self.audio, self.report.stats
        try:
            if e.order == "<":
                r = audio_decode.decode_sfx(header)
                if r:
                    wn = name if name.lower().endswith(".wav") else name + ".wav"
                    si = sound_header.sfx_info(header) or {}
                    loop = bool(si.get("looping"))
                    audio_decode.write_wav(
                        r[0],
                        r[1],
                        r[2],
                        extract_paths.safe(opts.out / "audio", wn),
                        opts.smpl_loops and loop,
                    )
                    stats["aud"] += 1
                    if si:
                        si.pop("_pe", None)
                        si["file"] = extract_paths.out_rel(opts.out / "audio", wn)
                        aq.sound_info[name.replace("\\", "/").lstrip("/")] = si
                else:
                    aq.sfx_failed.append(name)
                    log("      WARNING: sfx %s: sound header not decoded; no audio written" % name)
            else:
                si = audio_decode.decode_sfx_console(
                    header,
                    e.order,
                    name,
                    opts.out / "audio",
                    opts.vgmstream_cli,
                    log,
                    opts.keep_xma,
                )
                if si:
                    stats["aud"] += 1
                    if isinstance(si, dict):
                        aq.sound_info[name.replace("\\", "/").lstrip("/")] = si
                else:
                    aq.sfx_failed.append(name)
                    log("      WARNING: sfx %s: sound header not decoded; no audio written" % name)
        except Exception as ex:
            log("      ! sfx %s: %s" % (name, ex))
            self.report.failed_outputs.append(name)

    def _note_stream(self, name, cls, stream, placed, e):
        """A texture / model without stream data gets no PNG / OBJ: say so, once
        per output name, unless a later block's copy brings the stream
        (OutputNames: "fill")."""
        no_stream = self.report.no_stream
        if stream:
            no_stream.pop(name, None)
        elif stream is not None and self.opts.models and cls != "Texture":
            pass  # an empty stream record: decode_model names it with the reason
        elif placed != "repeat":
            if stream is None:
                why = "header only, " + (e.stream_note or "not in any stream set")
            else:
                why = "its stream record is empty (0 bytes)"
            no_stream[name] = (cls, why)

    def _stream_asset(self, stem, e, name, low, cls, placed, header, stream):
        """A texture carved now, a model queued for the model pass, a music stream
        to Ogg."""
        opts, log, rep = self.opts, self.log, self.report
        if opts.textures and cls == "Texture":
            if placed == "repeat":  # same bytes as an earlier block's copy
                rep.tex_repeats += 1
                return
            self._carve(name, header, stream)
        elif opts.models and (cls in ("Model", "ModelRes") or ".modelres" in low):
            if placed == "repeat":
                rep.mdl_repeats += 1
                return
            if self.name_run.stored_of(name):
                self.model_stored[extract_paths.safe(opts.out / "models", name + ".obj")] = (
                    self.name_run.stored_of(name)
                )
            self.model_jobs.append(
                (
                    header,
                    stream,
                    extract_paths.safe(opts.out / "models", name + ".obj"),
                    e.order,
                    model_mesh.console_platform_of(stem) or self.platform,
                )
            )
        elif opts.audio and (cls.lower() == "mediastream" or ".mediastream" in low):
            try:
                if audio_decode.decode_audio(
                    stream, extract_paths.safe(opts.out / "audio", name + ".ogg"), True, log
                ):
                    rep.stats["aud"] += 1
            except Exception as ex:
                log("      ! audio %s: %s" % (name, ex))
                rep.failed_outputs.append(name)

    def _carve(self, name, header, stream):
        """A texture to PNGs + sheet.json under textures/."""
        try:
            if texture_carve.carve_texture(
                stream, header, extract_paths.safe(self.opts.out / "textures", name), self.log
            ):
                self.report.stats["tex"] += 1
                texture_sheet.mark_stored_name(
                    extract_paths.safe(self.opts.out / "textures", name),
                    self.name_run.stored_of(name),
                )
        except Exception as ex:
            self.log("      ! texture %s: %s" % (name, ex))
            self.report.failed_outputs.append(name)

    def stream_set_report(self):
        """The stream-only block files the stream sets read or no set names, and
        the textures / models the block pass left without stream data."""
        log, plan, rep = self.log, self.block_plan, self.report
        if rep.from_sets or plan.stream_only:
            log("\nSTREAM SETS: %d stream-only block file(s)" % len(plan.stream_only))
            for sfile, cnt in sorted(rep.from_sets.items()):
                log("  %s: %d asset stream(s) read" % (sfile, cnt))
            _find = kapow_block.stream_file_lookup({k: k for k in plan.stream_only})
            _hit = {_find(sfile) for sfile in plan.stream_used}
            for k in sorted(plan.stream_only):
                if k not in _hit:
                    log("  WARNING: %s: no stream set of any block names this file; not read" % k)
        if rep.no_stream:
            log("\nNO STREAM: %d texture / model asset(s) without stream data" % len(rep.no_stream))
            for _nm, (_cls, _why) in sorted(rep.no_stream.items()):
                log("  note: no stream: %s (%s): %s" % (_nm, _cls, _why))

    def music(self):
        """The MusicSetup fragments (track names, track states) of the block pass,
        then the PC music streams: one file per track and a sidecar, now that the
        descriptors (tracks, cue points) are known.  A stream that does not
        split is written as one file, one that does not decode goes to the
        console pass."""
        opts, log = self.opts, self.log
        aq, stats = self.audio, self.report.stats
        setups = self.setups
        for fname, fhead, forder in aq.music_frags:
            try:
                import sound_meta as _sm

                setups += _sm.music_setups_from_bytes(fhead, fname, forder)
            except Exception as ex:
                log("      ! music setup %s: %s" % (fname, ex))

        for name, ent in aq.pc_audio:
            try:
                raw = self.block_plan.entry_bytes(ent)
                tr = audio_decode.decode_audio_tracks(
                    raw, opts.out / "audio", name, True, log, self._slot_labels(name)
                )
                if tr:
                    stats["aud"] += len(tr)
                    self._music_sidecar(name, tr, "one file per track")
                elif audio_decode.decode_audio(
                    raw, extract_paths.safe(opts.out / "audio", name + ".ogg"), True, log
                ):
                    stats["aud"] += 1
                    log("      ! %s does not split into tracks: written as one file" % name)
                else:
                    aq.console_audio.append((name, ent))
            except Exception as ex:
                log("      ! audio %s: %s" % (name, ex))
                self.report.failed_outputs.append(name)
            raw = None

    def _desc_of(self, name):
        """(descriptor asset name, descriptor) of a stream entry: by its path,
        else by the one descriptor whose stream path ends with it (a loose tree
        rooted below `derived_<platform>/`)."""
        media_desc = self.audio.media_desc
        key = name.lower().lstrip("/")
        if key in media_desc:
            return media_desc[key]
        hits = [v for k, v in media_desc.items() if k.endswith("/" + key)]
        return hits[0] if len(hits) == 1 else (None, None)

    def _music_sidecar(self, name, tracks, layout):
        """audio/<name>.json: the tracks of a music stream, their cue points and
        the MusicSetup that plays it."""
        dname, desc = self._desc_of(name)
        mine = [
            s
            for s in self.setups
            if dname
            and (s.get("stream_asset") or "").replace("\\", "/").lstrip("/").lower()
            == dname.replace("\\", "/").lstrip("/").lower()
        ]
        slot = mine[0]["track_names"] if mine else []
        for k, t in enumerate(tracks):
            dt = desc["tracks"][k] if desc and k < len(desc["tracks"]) else {}
            t["slot_track_name"] = slot[k] if k < len(slot) else None
            t["source"] = dt.get("source")
            if dt.get("samples"):
                t["descriptor_samples"] = dt["samples"]
            rate = t.get("rate") or dt.get("rate")
            t["cue_points"] = [
                dict(c, time_s=round(c["sample"] / float(rate), 4) if rate else None)
                for c in dt.get("cue_points", [])
            ]
        doc = {
            "format": "watchmen-music-stream/1",
            "stream": name.replace("\\", "/").lstrip("/"),
            "descriptor": dname,
            "layout": layout,
            "tracks": tracks,
            "setups": mine,
        }
        import json as _json

        jp = extract_paths.safe(self.opts.out / "audio", name + ".json")
        jp.parent.mkdir(parents=True, exist_ok=True)
        with open(jp, "w", encoding="utf-8", newline="\n") as _f:
            _f.write(_json.dumps(doc, indent=1))

    def _slot_labels(self, name):
        """--music-track-labels: the MusicStreamSlot track names of a stream."""
        if not self.opts.music_track_labels:
            return None
        dname = self._desc_of(name)[0]
        for s in self.setups:
            if (
                dname
                and (s.get("stream_asset") or "").lstrip("/").lower() == dname.lstrip("/").lower()
            ):
                return s["track_names"]
        return None

    def sounds(self):
        """audio/sound_info.json: the header facts of every sound asset, and the
        sound assets no reader took."""
        opts, log = self.opts, self.log
        sound_info, sfx_failed = self.audio.sound_info, self.audio.sfx_failed
        if not (sound_info or sfx_failed):
            return
        import json as _json

        doc = {"format": "watchmen-sound-info/1", "sounds": dict(sorted(sound_info.items()))}
        if sfx_failed:  # marker: sound assets whose header no reader took
            doc["not_decoded"] = sorted(n.replace("\\", "/").lstrip("/") for n in sfx_failed)
        (opts.out / "audio").mkdir(parents=True, exist_ok=True)
        with open(
            extract_paths.safe(opts.out / "audio", "sound_info.json"),
            "w",
            encoding="utf-8",
            newline="\n",
        ) as _f:
            _f.write(_json.dumps(doc, indent=1))
        src = {}
        for si in sound_info.values():
            if "duration_source" in si:  # console records only
                src[si["duration_source"]] = src.get(si["duration_source"], 0) + 1
        if src or sfx_failed:
            kept = sum(1 for si in sound_info.values() if not si["file"].lower().endswith(".wav"))
            log(
                "\nSOUND INFO: %d sounds -> audio/sound_info.json (duration from: %s; "
                "%d not decoded)"
                % (
                    len(sound_info),
                    ", ".join("%s %d" % kv for kv in sorted(src.items())) or "the PC header",
                    len(sfx_failed),
                )
            )
            if src:
                log(
                    "CONSOLE SFX: %d of %d sounds written as .mp3 / .xma containers (vgmstream: %s)"
                    % (kept, len(sound_info), opts.vgmstream_cli or "not set")
                )

    def console_music(self):
        """The console music streams (and PC streams the music pass could not
        decode), with the per-stream channel / rate the block pass read."""
        opts, log = self.opts, self.log
        aq, stats = self.audio, self.report.stats
        if not aq.console_audio:
            return
        log(
            "\nCONSOLE AUDIO: %d streams (vgmstream: %s)"
            % (len(aq.console_audio), opts.vgmstream_cli or "not set")
        )
        for name, ent in aq.console_audio:
            try:
                raw = self.block_plan.entry_bytes(ent)
                meta = aq.media_meta.get(name.lower().lstrip("/"))
                r = audio_decode.decode_console_audio(
                    name,
                    raw,
                    opts.out / "audio",
                    meta,
                    opts.vgmstream_cli,
                    log,
                    opts.keep_xma,
                    tracks=not opts.flat_music,
                    labels=self._slot_labels(name),
                    desc=self._desc_of(name)[1],
                )
                if isinstance(r, list):
                    stats["aud"] += len(r)
                    self._music_sidecar(name, r, "one file per track")
                elif r:
                    stats["aud"] += 1
                else:
                    log("      ! unrecognized mediastream %s" % name)
            except Exception as ex:
                log("      ! console audio %s: %s" % (name, ex))
                self.report.failed_outputs.append(name)
            raw = None

    def skeletons(self):
        """--glb: the base skeletons' rest poses -> skeletons/*.json."""
        opts, log = self.opts, self.log
        # SKELETON REFERENCE DUMP: decode the base *_Skeleton.model rest poses to
        # OUT/skeletons/*.json (file-decoded; see docs/ENGINE_CONSTANTS.md).  This is
        # reference output only -- the glb rig takes its joint names/order from each
        # model's OWN embedded palette in decode_model (skeleton assets have a 0-byte
        # stream, so they never enter model_jobs; collect them straight from the naz).
        if self.opts.model_glb is not None:
            try:
                import extract_skeletons as _es
                import json as _json

                _sk = _es.collect(str(opts.naz))
                skdir = opts.out / "skeletons"
                skdir.mkdir(parents=True, exist_ok=True)
                for _fam, _s in _sk.items():
                    with open(
                        skdir / ("skeleton_%s.json" % _fam), "w", encoding="utf-8", newline="\n"
                    ) as _f:
                        _json.dump(_s, _f, indent=1)
                log("\nSKELETONS: %d base skeletons decoded from file -> %s" % (len(_sk), skdir))
                for _fam, _s in sorted(_sk.items()):
                    log("  skeleton_%-12s %3d bones" % (_fam, _s["bone_count"]))
                import skeleton_records as _skr

                _note = _skr.scan_note()
                if _note:
                    log("  note: " + _note)
            except Exception as _ex:
                log("  ! skeleton pass: %s" % _ex)
                self.report.failed_outputs.append("skeletons/")

    def models(self, tex_index):
        """Every queued model, decoded with the texture index `tex_index` (all
        textures are on disk by now, so per-submesh materials resolve)."""
        opts, log, rep = self.opts, self.log, self.report
        model_jobs, model_stored = self.model_jobs, self.model_stored
        stats, mdl_repeats = rep.stats, rep.mdl_repeats
        model_lod = opts.model_lod
        log(
            "\nMODELS: %d  (textures indexed: %d)%s"
            % (
                len(model_jobs),
                len(tex_index),
                (
                    "  [%d entries: %d identical copies in other blocks not decoded again]"
                    % (len(model_jobs) + mdl_repeats, mdl_repeats)
                    if mdl_repeats
                    else ""
                ),
            )
        )
        mdl_none = []  # models that gave no output: decode_model logged the reason
        glb_yes = 0
        glb_none = {}  # reason -> [model names]: decoded models that got no .glb (--glb)
        col_none = []  # models whose vertex colours are not decoded
        mdl_partial = []  # models decoded incompletely (fewer submeshes than the header lists)
        _platform_before = model_mesh.CONSOLE_PLATFORM
        for header, stream, out_path, mo, mplat in model_jobs:
            try:
                _st = {}  # what decode_model records about this model
                model_mesh.set_console_platform(mplat)
                # stored_name only for a respelled model (--names canonical)
                _kw = {"stored_name": model_stored[out_path]} if out_path in model_stored else {}
                if model_export.decode_model(
                    header,
                    stream,
                    out_path,
                    tex_index,
                    log,
                    order=mo,
                    lod=model_lod,
                    status=_st,
                    glb=opts.model_glb,
                    **_kw,
                ):
                    stats["mdl"] += 1
                    _mn = out_path.name[: -len(".obj")]
                    if _st.get("glb"):
                        glb_yes += 1
                    elif _st.get("glb") is False:
                        glb_none.setdefault(_st.get("glb_reason") or "not written", []).append(_mn)
                    if _st.get("color_not_decoded"):
                        col_none.append(_mn)
                    if _st.get("partial"):
                        mdl_partial.append(_mn)
                    rep.failed_outputs += _st.get("not_written", ())
                else:
                    mdl_none.append(out_path.name[: -len(".obj")])
            except Exception as ex:
                mdl_none.append(out_path.name[: -len(".obj")])
                rep.failed_outputs.append(out_path.name[: -len(".obj")])
                log("      ! model %s: %s" % (out_path.name, ex))
        model_mesh.set_console_platform(_platform_before)
        rep.mdl_none, rep.glb_yes, rep.glb_none = mdl_none, glb_yes, glb_none
        rep.col_none, rep.mdl_partial = col_none, mdl_partial

    def text(self):
        """text/: every text asset the block pass collected, in every language."""
        log, text_writer = self.log, self.text_writer
        if text_writer is not None:
            try:
                text_writer.write()
            except Exception as ex:
                log("  ! text assets: %s" % ex)
                self.report.failed_outputs.append("text/")

    def nav(self):
        """nav/: the navigation data of the levels this run (or an earlier one) wrote."""
        opts, log = self.opts, self.log
        stats, name_run = self.report.stats, self.name_run
        if opts.nav:  # navigation data of the levels this run (or an earlier one) wrote
            try:
                import nav_data as _nav

                trees = _nav.extract_trees(opts.out)
                if opts.naz.is_dir():
                    # a loose-folder source (Part 1 PC / Xbox Live) keeps the .hpd path
                    # data and the .bik movies beside the folder it was given: bring
                    # them to files/data/, where the archive sets have them (--no-files:
                    # the path data is read in place, the movies are not fetched)
                    if not opts.files:
                        trees = trees + [
                            p
                            for _n, p in _nav.loose_source_files(opts.naz)
                            if not p.lower().endswith(".bik")
                        ]
                    else:
                        stats["files"] += len(
                            _nav.stage_loose_source(opts.naz, opts.out, log, name_run)
                        )
                        trees = _nav.extract_trees(opts.out)
                res = _nav.export(trees, str(opts.out / "nav"))
                if res:
                    errors = [r for r in res if "error" in r]
                    bad = len(errors)
                    for r in errors:
                        log("  ! nav %s: %s" % (r["level"], r["error"]))
                        self.report.failed_outputs.append("nav/" + r["level"])
                    log(
                        "NAV: %d level(s) -> %s%s"
                        % (len(res) - bad, opts.out / "nav", ", %d failed" % bad if bad else "")
                    )
                    nohpd = [r["level"] for r in res if "error" not in r and not r.get("hpd")]
                    if nohpd:
                        log(
                            "  WARNING: nav: no path data (.hpd) found for %s: definition only, no .nav.glb"
                            % ", ".join(nohpd)
                        )
            except Exception as ex:
                log("  ! navigation data: %s" % ex)
                self.report.failed_outputs.append("nav/")

    def summary(self):
        """The closing summary, and `_canonical_names.json`.  Returns 1 when a block
        could not be read or parsed (its assets are missing) or a requested output
        could not be written (RunReport.failed_outputs), else 0."""
        opts, log, rep = self.opts, self.log, self.report
        blocks, model_jobs = self.block_plan.blocks, self.model_jobs
        names, name_run = self.names, self.name_run
        stats, n_assets, failed_blocks = rep.stats, rep.n_assets, self.block_plan.failed
        failed_outputs = rep.failed_outputs
        if opts.glb and opts.model_glb is None:  # load_glb said why
            failed_outputs.append("model GLBs (rig_glb not importable)")
        tex_repeats, misc, raw_only = rep.tex_repeats, rep.misc, rep.raw_only
        mdl_none, glb_yes, glb_none = rep.mdl_none, rep.glb_yes, rep.glb_none
        col_none, mdl_partial = rep.col_none, rep.mdl_partial
        log("\nDONE  (%d assets across %d blocks)" % (n_assets, len(blocks)))
        log("  files       : %d" % stats["files"])
        log(
            "  textures    : %d%s"
            % (
                stats["tex"],
                (
                    "  (+ %d identical copies in other blocks, not written again)" % tex_repeats
                    if tex_repeats
                    else ""
                ),
            )
        )
        log(
            "  models      : %d%s"
            % (
                stats["mdl"],
                (
                    "  of %d  (%d without output, reason logged above: %s)"
                    % (len(model_jobs), len(mdl_none), ", ".join(sorted(mdl_none)))
                    if mdl_none
                    else ""
                ),
            )
        )
        if self.opts.model_glb is not None:
            _ng = sum(len(v) for v in glb_none.values())
            log(
                "  model GLBs  : %d%s"
                % (
                    glb_yes,
                    (
                        '  (%d decoded model(s) WITHOUT a .glb; "glb" in their .model.json'
                        " says why)" % _ng
                        if _ng
                        else ""
                    ),
                )
            )
            for _why, _nms in sorted(glb_none.items()):
                log(
                    "  note: no GLB for %d model(s): %s: %s"
                    % (
                        len(_nms),
                        _why,
                        ", ".join(sorted(_nms)[:12]) + (" ..." if len(_nms) > 12 else ""),
                    )
                )
        if mdl_partial:
            log(
                '  WARNING: %d model(s) decoded incompletely ("submeshes" under not_decoded in'
                " their .model.json): %s" % (len(mdl_partial), ", ".join(sorted(mdl_partial)))
            )
        if col_none:
            log(
                "  note: vertex colours not decoded for %d model(s) (not_decoded: COLOR_0 in"
                " their .model.json; the console is not known and their data does not show"
                " the colour byte order: set WATCHMEN_CONSOLE=x360 or ps3)" % len(col_none)
            )
        if misc:
            _bad = ["%s %d of %d" % (k, v[1], v[0]) for k, v in sorted(misc.items()) if v[1]]
            log(
                "  misc JSON   : %s"
                % ", ".join("%s %d" % (k, v[0]) for k, v in sorted(misc.items()))
            )
            log(
                "  not decoded completely: %s"
                % (", ".join(_bad) + "  (a WARNING: line above names each)" if _bad else "none")
            )
        if raw_only:
            log(
                "  WARNING: raw only (no decoder for this kind; kept under extracted/): %s"
                % ", ".join("%s %d" % kv for kv in sorted(raw_only.items()))
            )
        if names.case_twins:
            log(
                "  names       : %d stored under a second spelling that differs only in letter case;"
                " written once, under the spelling of the first block in case-insensitive block"
                " order: %s"
                % (len(names.case_twins), ", ".join("%s (= %s)" % t for t in names.case_twins))
            )
        if names.variants:
            log(
                "  names       : %d stored with different content in different blocks, or with the"
                " output path of another asset; each kept under its own name: %s"
                % (len(names.variants), ", ".join(v[1] for v in names.variants))
            )
        try:
            name_run.write(opts.out)
        except OSError as ex:
            log("  ! %s: %s" % (extract_paths.names_module().RUN_FILE, ex))
            failed_outputs.append(extract_paths.names_module().RUN_FILE)
        if name_run.renamed:
            log(
                "  names       : %d written under their canonical spelling (--names stored keeps"
                " the archive's); canonical -> stored in %s"
                % (len(name_run.renamed), extract_paths.names_module().RUN_FILE)
            )
        log("  audio       : %d" % stats["aud"])
        log(extract_log.scan_line())
        log("  output      : %s" % opts.out)
        if failed_blocks:
            log(
                "  ! blocks    : %d not extracted (reason logged above; exit code 1): %s"
                % (len(failed_blocks), ", ".join(failed_blocks))
            )
        if failed_outputs:
            log(
                "  ! outputs   : %d not written (reason logged above; exit code 1): %s"
                % (len(failed_outputs), ", ".join(failed_outputs))
            )
        return 1 if failed_blocks or failed_outputs else 0

    def run(self):
        """All passes in order -> the exit code (summary)."""
        self.plan()
        extract_log.push(self.log)
        try:
            self.blocks()
            self.stream_set_report()
            self.music()
            self.sounds()
            self.console_music()
            # all blocks parsed -> textures are now on disk; decode models last with the
            # full texture index so per-submesh materials resolve correctly.
            tex_index = obj_mtl.build_texture_index(self.opts.out / "textures")
            self.skeletons()
            self.models(tex_index)
            self.text()
            self.nav()
            return self.summary()
        finally:
            extract_log.pop()
            self.model_jobs.close()


def main(argv, outcome=None):
    """`extract`: see --help.  The run's name record (canonical_names.Run) is
    closed, and the variables apply_env sets are put back, however the extraction
    ends.  `outcome`: a dict that gets the blocks that failed ("failed_blocks") and
    the outputs that could not be written ("failed_outputs"), which the exit code
    does not tell apart."""
    env = {k: os.environ.get(k) for k in ENV_OPTIONS.values()}
    try:
        a = _parser().parse_args(argv)
        if not a.naz.exists():
            print("error: %s not found" % a.naz, file=sys.stderr)
            return 2
        opts = ExtractOptions.from_args(a)
        opts.apply_env()
        if a.glb and a.no_models:
            print("note: --glb requires model decoding; overriding --no-models", file=sys.stderr)
        opts = opts.load_glb()
        run = ExtractRun(opts, extract_log.extract_logger(opts.quiet))
        rc = run.run()
        if outcome is not None:
            outcome["failed_blocks"] = list(run.block_plan.failed)
            outcome["failed_outputs"] = list(run.report.failed_outputs)
        return rc
    finally:
        extract_paths.names_module().end()
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _parser():
    """The argument parser of `extract`."""
    ap = argparse.ArgumentParser(description="Extract Watchmen Part 2 (Kapow) assets from game.naz")
    ap.add_argument("naz", type=Path)
    ap.add_argument("-o", "--out", type=Path, default=Path("watchmen_out"))
    ap.add_argument(
        "--no-files", action="store_true", help="don't write the raw decrypted asset tree"
    )
    ap.add_argument("--no-textures", action="store_true")
    ap.add_argument("--no-models", action="store_true")
    ap.add_argument("--no-audio", action="store_true")
    ap.add_argument(
        "--no-extract-all",
        action="store_true",
        help="don't dump every raw asset (fragment/sequence/particle/etc.) to extracted/",
    )
    ap.add_argument(
        "--glb",
        action="store_true",
        help="also emit rigged+textured .glb (bind pose) for skinned character models; the skin rig's joint names/order come from each model's own embedded skeleton header, so no capture artifacts are needed (just numpy+Pillow). For engine-exact ANIMATED per-character glbs use `watchmen.py characters` (file-only binds + baked clips).",
    )
    ap.add_argument(
        "--no-vertex-attrs",
        action="store_true",
        help="with --glb: write the 1.3.0 .glb files (skinned models only; no NORMAL / TANGENT / COLOR_0, diffuse-only double-sided materials, file winding). Default: per-vertex attributes from the mesh buffers, sheet-driven materials (alpha blend / cut-out, two-sided, normal map) and a static .glb for rigid models too.",
    )
    ap.add_argument(
        "--rig",
        choices=("hierarchy", "flat"),
        default=None,
        help="with --glb: the skeleton of a rigged model's .glb. hierarchy (default) = one joint node per header node, named after it and parented as the header says, rest transform local to the parent and real inverse bind matrices (the bones stand where the model's skeleton puts them; the mesh node is a scene root); flat = the 1.4.0 file: joints without a transform, all children of 'Armature', identity inverse bind matrices. The mesh renders the same in both. Also $WATCHMEN_RIG.",
    )
    ap.add_argument(
        "--glb-texture-size",
        type=texture_size_arg,
        default=None,
        metavar="N",
        help="with --glb: shrink every texture embedded in a model .glb to at most N x N pixels (aspect kept). Default: the full size of the extracted PNG; 512 gives the 1.4.0 files.",
    )
    ap.add_argument(
        "--frame",
        choices=("true", "mirrored"),
        default=None,
        help="coordinate frame of the models (.obj / .glb) and the nav .glb: true (default) = right-handed, x = -engine x, the game as it looks; mirrored = the engine's left-handed numbers verbatim, a mirror image, byte-identical to what 1.3.0 wrote. Also $WATCHMEN_FRAME.",
    )
    ap.add_argument(
        "--exact-audio",
        action="store_true",
        help="(default now; kept for compatibility) sample-perfect Ogg granulepos",
    )
    ap.add_argument(
        "--vgmstream-cli",
        type=Path,
        default=None,
        metavar="PATH",
        help="path to a vgmstream-cli executable (any platform); used to decode console (X360 XMA2 / PS3 MP3) music streams to .wav. Without it, console music is written as .xma/.mp3 containers instead.",
    )
    ap.add_argument(
        "--keep-xma",
        action="store_true",
        help="X360 XMA is ALWAYS kept (default), and .wav is only written when --vgmstream-cli is given. This flag additionally keeps PS3 .mp3 containers alongside their .wav. Valid XMA2/MP3 a working decoder can re-convert (some short X360 XMA2 fail in current vgmstream/ffmpeg but the data is good -- see MASTER §14).",
    )
    ap.add_argument(
        "--flat-music",
        action="store_true",
        help="write each music stream as ONE file, the 1.3.0 output: a multi-track stream then holds all its tracks' chunks appended in turn (N times the real length) and no sidecar is written. Default: one file per track (<name>_track<k>...), plus <name>.json with the tracks, their cue points and the MusicSetup track states.",
    )
    ap.add_argument(
        "--music-track-labels",
        action="store_true",
        help="append the MusicStreamSlot track name to each per-track music file name (..._track1_Intro_loop...). Off by default: every shipped setup but one carries the same ten editor names, so they do not describe the stems; the names are in the sidecar either way.",
    )
    ap.add_argument(
        "--smpl-loops",
        action="store_true",
        help="add a RIFF 'smpl' chunk (one forward loop over the whole file) to the .wav of sounds whose header has the loop flag. Default: the flag is only listed in audio/sound_info.json.",
    )
    ap.add_argument(
        "--no-text",
        action="store_true",
        help="don't write text/ (every text asset in every language: raw, .json, .csv; see docs/TEXT_ASSETS.md). --language does not apply to it.",
    )
    ap.add_argument(
        "--no-nav",
        action="store_true",
        help="don't write nav/ (per level <Level>.nav.json + .nav.glb from the .hpd under files/ and the .aipathdata under extracted/; see docs/NAV_DATA.md)",
    )
    ap.add_argument(
        "--limit", type=int, default=None, metavar="N", help="stop after N block assets (debug)"
    )
    ap.add_argument(
        "--model-lod",
        type=model_header.model_lod_arg,
        default=0,
        metavar="N|all",
        help="which level of detail of each model to write: 0 (default) = full detail, N = that LOD (clamped per part), 'all' = every LOD in one file",
    )
    ap.add_argument(
        "--language",
        type=kapow_block.language_arg,
        default=0,
        metavar="0..5|NAME",
        help="language slot used for localized block assets (per-language header blobs and streams); default 0. A number 0..5 or a name / code: english|uk|en, french|fr, italian|it, german|de, spanish|es, danish|dk|da (the Danish slot of the shipped games is a copy of English)",
    )
    ap.add_argument(
        "--names",
        choices=("canonical", "stored"),
        default=None,
        help="spelling of output paths whose letter case differs between the archives: canonical (default) = the one spelling wlib/canonical_names.json lists for them, on every platform and both parts, one spelling per folder, and lower-case names for the files brought from beside a loose folder; the stored spelling goes into _canonical_names.json, the texture's sheet.json and the model's .model.json (stored_name). stored = every path as its archive stores it. Also $WATCHMEN_NAMES.",
    )
    ap.add_argument(
        "--json-floats",
        choices=("exact", "rounded"),
        default=None,
        help="how the decoded JSON writes float32 values: exact (default) = the shortest decimal that reads back as the same float32 (NaN / infinity as null); rounded = the 1.4.0 output (6 places, 5 for sequence keys). Also $WATCHMEN_JSON_FLOATS.",
    )
    ap.add_argument(
        "--quiet",
        action="store_true",
        help="no progress log; the warning lines ('!' and 'WARNING:') still go to stderr",
    )
    return ap


if __name__ == "__main__":
    # run through the module of that name, so a module that imports
    # extract_driver shares this run's state with it
    import extract_driver

    sys.exit(extract_driver.main(sys.argv[1:]))
