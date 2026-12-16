"""High-level jobs shared by the CLI and the GUI.

Rule of the project: the converter only *interprets* the PS3 save. Every value in the
output native block comes from the PS3 file, re-encoded field by field (byte order and
field widths from the per-game map). Nothing is written from a hard-coded value or from
another person's save. The PC template supplies only the container and PC-only metadata
(NobleData, the empty name slots the PC version keeps blank, the list file).
"""
import datetime, glob, json, os, shutil, sys, zipfile

from .plugin import load_plugin
from .fieldmap import FieldMap

FROZEN = getattr(sys, "frozen", False)          # standalone .exe (PyInstaller)
# ROOT: writable folder (local/ keys, output/). DATA: read-only data shipped with the tool (maps/).
ROOT = os.path.dirname(sys.executable) if FROZEN else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = getattr(sys, "_MEIPASS", ROOT) if FROZEN else ROOT
GAMES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "games")
KNOWN_GAMES = ("graces_f",)                     # used when the plugin folder cannot be listed (.exe)


def list_games():
    out = []
    names = [os.path.splitext(os.path.basename(f))[0] for f in sorted(glob.glob(os.path.join(GAMES_DIR, "*.py")))]
    for n in names or KNOWN_GAMES:
        if n.startswith("_"):
            continue
        pl = load_plugin(n)
        out.append((n, getattr(pl, "display_name", n)))
    return out


def map_dir(game):
    return os.path.join(DATA, "maps", game)


def keys_path(game):
    return os.path.join(ROOT, "local", f"keys.{game}.json")


def have_keys(game):
    return os.path.exists(keys_path(game))


def get_plugin(game):
    kp = keys_path(game)
    keys = json.load(open(kp)) if os.path.exists(kp) else None
    return load_plugin(game, keys)


def extract_keys(game, game_dir):
    """Read the save keys from the user's own PC install. Keys never ship with the tool."""
    pl = load_plugin(game)
    k = type(pl).extract_keys(game_dir)
    os.makedirs(os.path.dirname(keys_path(game)), exist_ok=True)
    with open(keys_path(game), "w") as f:
        json.dump(k, f)
    return keys_path(game)


def records_for(mapdir):
    p = os.path.join(mapdir, "code_evidence.json")
    if os.path.exists(p):
        return [tuple(r[:3]) for r in json.load(open(p))["meta"].get("records", [])]
    return []


def load_map(mapdir, data=None):
    """inferred map < code-derived fields < record-pointer fields < one layout per record array < code-proven struct arrays < layout overrides"""
    fm = FieldMap.load(os.path.join(mapdir, "fieldmap.json"))
    p = os.path.join(mapdir, "code_fields.json")
    if os.path.exists(p):
        fm.merge(FieldMap.load(p))
    p = os.path.join(mapdir, "record_ptr_fields.json")   # widths read through record pointers
    if os.path.exists(p):
        fm.merge(FieldMap.load(p))
    recs = records_for(mapdir)
    if recs:
        fm.regularize(recs, data)
    p = os.path.join(mapdir, "struct_fields.json")       # struct arrays proven by code
    if os.path.exists(p):
        fm.merge(FieldMap.load(p))
    p = os.path.join(mapdir, "overrides.json")
    if os.path.exists(p):
        fm.merge(FieldMap.load(p))
    return fm


def expand(path):
    return os.path.expandvars(os.path.expanduser(path)) if path else path


def list_slots(game, saved_dir):
    """Return [(slot_index, file_exists, listParam or None)] for the PC Saved folder."""
    pl = get_plugin(game)
    saved_dir = expand(saved_dir)
    recs = []
    lp = os.path.join(saved_dir, pl.list_file)
    if os.path.exists(lp):
        try:
            recs = pl.decode_pc(lp)["records"]
        except Exception:
            recs = []
    out = []
    for i in range(pl.slot_count):
        f = os.path.join(saved_dir, pl.slot_file.format(i))
        r = recs[i] if i < len(recs) else None
        out.append((i, os.path.exists(f), r if (r and r.get("isValid")) else None))
    return out


def find_template(game, saved_dir, log=print):
    """First slot file in the Saved folder that decodes with the user's keys.
    Files that are not PC saves (for example raw PS3 copies) are skipped with a note."""
    pl = get_plugin(game)
    found = None
    for i, exists, _ in list_slots(game, saved_dir):
        if exists:
            p = os.path.join(expand(saved_dir), pl.slot_file.format(i))
            try:
                o = pl.decode_pc(p)
                if o.get("kind") == "slot" and found is None:
                    found = p
            except Exception as e:
                log(f"note: skipped {os.path.basename(p)}: {e}")
    return found


def find_ps3_system(pl, ps3_dir):
    """The PS3 system save next to the slot save: a sibling folder whose name contains SYSDATA
    and that holds a decrypted system file. None if there is none."""
    ps3_dir = os.path.abspath(expand(ps3_dir))
    parent = os.path.dirname(ps3_dir)
    if not os.path.isdir(parent):
        return None
    for name in sorted(os.listdir(parent)):
        f = os.path.join(parent, name, pl.ps3_sys_name)
        if "SYSDATA" in name.upper() and os.path.isfile(f):
            d = open(f, "rb").read()
            if d.count(0) >= len(d) // 5:          # decrypted (mostly zero padding)
                return f
    return None


def convert_system(game, ps3_sys_file, pc_sys_file, out_dir, log=print):
    """Copy the code-proven system flags (game cleared, menu unlocks) from the PS3 system save
    into a copy of the PC system save. Returns {file name: bytes}."""
    pl = get_plugin(game)
    data, _ = pl.convert_system(expand(ps3_sys_file), pl.decode_pc(expand(pc_sys_file)), log=log)
    out_dir = expand(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, pl.sys_file), "wb") as f:
        f.write(data)
    log(f"wrote {os.path.join(out_dir, pl.sys_file)}")
    return {pl.sys_file: data}


def convert(game, ps3_dir, template, out_dir, slot, list_path=None, log=print, ps3_sys=None, **options):
    """Convert one PS3 save. Writes the slot file and the updated list into out_dir.
    options go to the game plugin (Graces f: leave_out_dlc=bool, game_dir=PC install)."""
    pl = get_plugin(game)
    if not pl.keys:
        raise RuntimeError("No keys yet: run 'Extract keys' on your PC install first.")
    ps3 = pl.read_ps3(expand(ps3_dir))
    fm = load_map(map_dir(game), ps3["app"])
    if not template:
        raise RuntimeError("No template: press Scan, or pick a SaveDat file that the PC game wrote.")
    tmpl = pl.decode_pc(expand(template))
    lst = pl.decode_pc(expand(list_path)) if list_path and os.path.exists(expand(list_path)) else None
    opts = {k: (expand(v) if k.endswith("_dir") and v else v) for k, v in options.items()}
    files, native = pl.build(ps3, tmpl, fm, list_obj=lst, slot=slot, log=log, **opts)
    out_dir = expand(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    for name, data in files.items():
        with open(os.path.join(out_dir, name), "wb") as f:
            f.write(data)
        log(f"wrote {os.path.join(out_dir, name)}")
    # self-check: decode what we wrote and compare the native block
    back = pl.native(pl.decode_pc(os.path.join(out_dir, pl.slot_file.format(slot))))
    if back != native:
        raise RuntimeError("self-check failed: written slot does not decode to the converted data")
    rep = fm.coverage_report(ps3["app"])
    lp = pl.decode_pc(os.path.join(out_dir, pl.slot_file.format(slot)))["A"]["listParam"]
    log(f"self-check OK. Slot {slot + 1}: play time {lp['playTime'] // 216000}:{lp['playTime'] // 3600 % 60:02d}, "
        f"leader level {lp['leaderLevel']}")
    log(f"map: {rep['nonzero_words']} non-zero words, {rep['low_conf_words']} decided by inference only")
    # system save: clear flags and menu unlocks (Extras menu, epilogue) live there, not in the slot
    if getattr(pl, "sys_file", None) and list_path:
        pc_sys = os.path.join(os.path.dirname(expand(list_path)), pl.sys_file)
        ps3_sys = expand(ps3_sys) if ps3_sys else find_ps3_system(pl, ps3_dir)
        if not ps3_sys:
            log("system save: no decrypted PS3 SYSDATA folder next to the save; system flags not converted")
        elif not os.path.exists(pc_sys):
            log(f"system save: {pc_sys} not found; start the PC game once, then convert again")
        else:
            log(f"system save: {ps3_sys}")
            files = dict(files)
            files.update(convert_system(game, ps3_sys, pc_sys, out_dir, log=log))
    return files


def install(game, out_dir, saved_dir, names, log=print):
    """Back up the whole Saved folder to a zip next to it, then copy the named files in."""
    saved_dir = expand(saved_dir)
    if not os.path.isdir(saved_dir):
        raise RuntimeError(f"Saved folder not found: {saved_dir}")
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    zpath = os.path.join(os.path.dirname(saved_dir), f"Saved_backup_{stamp}.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _, fs in os.walk(saved_dir):
            for f in fs:
                p = os.path.join(root, f)
                z.write(p, os.path.relpath(p, os.path.dirname(saved_dir)))
    log(f"backup: {zpath}")
    for n in names:
        shutil.copy2(os.path.join(expand(out_dir), n), os.path.join(saved_dir, n))
        log(f"installed {n}")
    return zpath
