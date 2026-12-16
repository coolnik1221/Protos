"""Command line: python -m protos.cli <command> ...

  extract-keys  --game graces_f --game-dir <PC install>          -> local/keys.<game>.json
  decode        --game graces_f <file.sav> [--out dir]          -> JSON + native .bin dump
  roundtrip     --game graces_f <file.sav>...                   -> re-encode, compare
  infer-map     --game graces_f --ps3 <TOGAPP.BIN>... --pc <SaveDat.sav>... -> maps/<game>/fieldmap.json
  convert       --game graces_f --ps3-dir <dir> --template <SaveDat.sav> [--list <SaveDataList.sav>]
                --slot 3 --out <dir>        (slot is 0-based: 3 = menu slot 4)
  gui           desktop app (python -m protos.gui)
"""
import argparse, base64, json, os, sys
from .plugin import load_plugin
from .fieldmap import FieldMap
from . import infer as inferm

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME_RECORDS = {"graces_f": [(0x64, 0xBD8, 10, 0xBD8)]}


from .core import load_map  # noqa: E402  (shared with the GUI)


def records_for(game, mapdir):
    from .core import records_for as _r
    return _r(mapdir) or GAME_RECORDS.get(game, ())


def keys_path(game):
    return os.path.join(ROOT, "local", f"keys.{game}.json")


def get_plugin(game):
    kp = keys_path(game)
    keys = json.load(open(kp)) if os.path.exists(kp) else None
    return load_plugin(game, keys)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="protos")
    ap.add_argument("cmd")
    ap.add_argument("files", nargs="*")
    ap.add_argument("--game", default="graces_f")
    ap.add_argument("--game-dir")
    ap.add_argument("--ps3", nargs="*", default=[])
    ap.add_argument("--pc", nargs="*", default=[])
    ap.add_argument("--ps3-dir")
    ap.add_argument("--template")
    ap.add_argument("--list")
    ap.add_argument("--slot", type=int, default=3)
    ap.add_argument("--out", default="out")
    ap.add_argument("--ps3-sys", help="decrypted PS3 TOGSYS.BIN (default: SYSDATA folder next to --ps3-dir)")
    ap.add_argument("--pc-sys", help="PC SystemSaveData.sav to copy the system flags into")
    ap.add_argument("--leave-out-dlc", action="store_true",
                    help="clear DLC stamps for DLC that the PC install (--game-dir) does not have")
    a = ap.parse_args(argv)
    mapdir = os.path.join(ROOT, "maps", a.game)

    if a.cmd == "extract-keys":
        pl = load_plugin(a.game)
        k = type(pl).extract_keys(a.game_dir)
        os.makedirs(os.path.dirname(keys_path(a.game)), exist_ok=True)
        json.dump(k, open(keys_path(a.game), "w"))
        print("keys written to", keys_path(a.game))
        return

    pl = get_plugin(a.game)
    if a.cmd == "decode":
        os.makedirs(a.out, exist_ok=True)
        for f in a.files:
            o = pl.decode_pc(f)
            stem = os.path.join(a.out, os.path.basename(f))
            json.dump(o, open(stem + ".json", "w"), indent=1)
            if o["kind"] in ("slot", "system"):
                open(stem + ".native.bin", "wb").write(base64.b64decode(o["B"]["NativeData"]))
            print("decoded", f)
    elif a.cmd == "roundtrip":
        for f in a.files:
            d = open(f, "rb").read(); e = pl.encode_pc(pl.decode_pc(f))
            n = sum(1 for x, y in zip(d, e) if x != y)
            print(os.path.basename(f), "identical" if n == 0 else f"{n} bytes differ (stale tail bytes are normal)")
    elif a.cmd == "infer-map":
        ps3 = [open(f, "rb").read() for f in a.ps3]
        pcs = [base64.b64decode(pl.decode_pc(f)["B"]["NativeData"]) for f in a.pc]
        cons = None
        cp = os.path.join(mapdir, "code_evidence.json")
        if os.path.exists(cp):
            from .constraints import build
            ce = json.load(open(cp))
            cons = build(ce.get("copy", []), ce.get("access", []), pl.native_size)
        extra = [open(f, "rb").read() for f in a.files]   # extra LE samples (e.g. default tables)
        fm, _ = inferm.infer(ps3, pcs + extra, pl.native_size, records=records_for(a.game, mapdir),
                             constraints=cons)
        os.makedirs(mapdir, exist_ok=True)
        fm.save(os.path.join(mapdir, "fieldmap.json"))
        print("map written:", len(fm.entries), "entries")
    elif a.cmd == "gui":
        from .gui import main as gmain
        gmain()
    elif a.cmd == "convert":
        ps3 = pl.read_ps3(a.ps3_dir)
        fm = load_map(mapdir, ps3["app"])
        tmpl = pl.decode_pc(a.template)
        lst = pl.decode_pc(a.list) if a.list else None
        files, native = pl.build(ps3, tmpl, fm, list_obj=lst, slot=a.slot,
                                 leave_out_dlc=a.leave_out_dlc, game_dir=a.game_dir)
        os.makedirs(a.out, exist_ok=True)
        for name, data in files.items():
            open(os.path.join(a.out, name), "wb").write(data)
            print("wrote", os.path.join(a.out, name))
        open(os.path.join(a.out, "native_converted.bin"), "wb").write(native)
        if a.pc_sys:
            from protos import core as _core
            sysf = a.ps3_sys or _core.find_ps3_system(pl, a.ps3_dir)
            if sysf:
                _core.convert_system(a.game, sysf, a.pc_sys, a.out)
            else:
                print("no decrypted PS3 system save found; system flags not converted")
        rep = fm.coverage_report(ps3["app"])
        json.dump(rep, open(os.path.join(a.out, "map_coverage.json"), "w"), indent=1)
        print("non-zero PS3 words:", rep["nonzero_words"], " low-confidence:", rep["low_conf_words"])
    elif a.cmd == "bisect":
        # one slot per region: template NativeData with only that region converted
        regions = json.load(open(os.path.join(mapdir, "regions.json")))
        ps3 = pl.read_ps3(a.ps3_dir)
        fm = load_map(mapdir, ps3["app"])
        tmpl = pl.decode_pc(a.template)
        lst = pl.decode_pc(a.list)
        tn = pl.native(tmpl)
        full = fm.convert(ps3["app"], "big", "little", template=tn)
        os.makedirs(a.out, exist_ok=True)
        plan = []
        variants = [("control: PC template data, nothing converted", [])]
        variants += [(f"only {r['name']} converted", [r]) for r in regions]
        variants += [("full conversion", [{"start": "0x0", "end": hex(len(full))}])]
        slot = a.slot
        for label, regs in variants:
            mixed = bytearray(tn)
            for r in regs:
                s0, s1 = int(r["start"], 0), int(r["end"], 0)
                mixed[s0:s1] = full[s0:s1]
            files, _ = pl.build_from_native(bytes(mixed), ps3, tmpl, lst, slot, detail=f"TEST {slot + 1}: {label}")
            for name, data in files.items():
                open(os.path.join(a.out, name), "wb").write(data)
            lst = pl.decode_pc(os.path.join(a.out, "SaveDataList.sav"))
            plan.append(f"slot file SaveDat_{slot:03d}.sav (menu slot {slot + 1}): {label}")
            slot += 1
        open(os.path.join(a.out, "TEST_PLAN.txt"), "w").write("\n".join(plan) + "\n")
        print("\n".join(plan))
    else:
        ap.error("unknown command " + a.cmd)


if __name__ == "__main__":
    main()
