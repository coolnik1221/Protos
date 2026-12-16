"""Tales of Graces f (PS3, BLUS30903) -> Tales of Graces f Remastered (PC, Steam 2530980).

PC container (from Noble.Encryption / Noble.SaveLoadManager in Assembly-CSharp.dll):
  section  = u32 LE cipher_len | u32 LE CRC32(cipher) | cipher
  cipher   = AES-128-CBC, PKCS7; key|iv = PBKDF2-HMAC-SHA1(password, utf8(salt), 1000)[:32]
  plain    = UTF-8 JSON
Files:
  SaveDat_NNN.sav  0xF8000: A @0x00000/0x61000 (meta JSON), B @0xC2000/0xDD000 (NativeData JSON)
  SystemSaveData   0x20000: A @0x0000/0x0800,               B @0x1000/0x10800
  SaveDataList.sav  31 x 0x200 records: u32 1 | f32 0.3 | u32 len | u32 crc | cipher
NativeData (79,104 B) is the PS3 TOGAPP.BIN block, same layout, little-endian.
"""
import base64, copy, datetime, json, os, struct
from ..plugin import GamePlugin
from ..crypto import pbkdf2_key_iv, aes_cbc_decrypt, aes_cbc_encrypt, crc32

SLOT_SIZE = 0xF8000
SLOT_LAYOUT = {"A": (0x00000, 0x61000), "B": (0xC2000, 0xDD000)}
SYS_SIZE = 0x20000
SYS_LAYOUT = {"A": (0x0000, 0x0800), "B": (0x1000, 0x10800)}
LIST_REC = 0x200
LIST_COUNT = 31
NATIVE_SIZE = 79104

# native offsets confirmed against PS3 PARAM.SFO and PC listParam
OFF_SCENARIO = 0x18      # u32  listParam.sv_sce_no
OFF_PARTY = 0x30         # u8[] party member ids (1-based)
OFF_LEADER = 0x3A        # u8 leader id for the save list (list builder 0x1802BDCDA)
OFF_ENDING = 0xBB74      # u8 game cleared -> listParam.ending, star icon (list builder 0x1802BDCF3, UI 0x1803B261D)
OFF_PLAYTIME = 0x76D8    # u32  frames at 60 fps (copy at 0xB9E0)
OFF_TO10 = 0x10500       # u32  listParam.to10 (PC only?)
CHAR_BASE, CHAR_STRIDE, CHAR_COUNT = 0x60, 0xBD8, 10
CHAR_LEVEL = 0x2C        # u32 inside a character record (exp @0x24, next @0x28)
# Add-on content (DLC) "applied" stamps: u32 per content id at 0xBD3C + 4*cid (12 ids).
# PC load check, GameNative.dll 0x18023C4B0: for DLC index 0x55..0x60 (not 0x58), cid = table[idx]
# (0x1805075E0). If stamp[cid] != 0 and that DLC pack is not installed, the load list shows
# "The downloadable content associated with this save data cannot be found."
# cid k (1..9) is Steam DLC app m_dlcAppIdList[k-1] (AddContentsManagerWindows), installed in
# <game>_Data/StreamingAssets/AddContent<k:02d>.
DLC_STAMP, DLC_STAMP_N = 0xBD3C, 12
DLC_CHECKED_CIDS = (7, 8, 1, 2, 3, 4, 5, 6)
DLC_STEAM_APPID = {k: 3030030 + 10 * k for k in range(1, 10)}


def _dumps(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


class Plugin(GamePlugin):
    name = "graces_f"
    display_name = "Tales of Graces f (PS3) -> Tales of Graces f Remastered (PC)"
    source_platform = "ps3"
    ps3_title_ids = ("BLUS30903",)
    ps3_files = ("TOGAPP.BIN (decrypted)", "PARAM.SFO")
    native_size = NATIVE_SIZE
    slot_count = LIST_COUNT
    # Windows defaults (shown in the GUI; the user can change them)
    pc_install_hint = r"C:\Program Files (x86)\Steam\steamapps\common\Tales of Graces f Remastered"
    pc_save_hint = r"%LOCALAPPDATA%\BANDAI NAMCO Entertainment\Tales of Graces f Remastered\Saved"
    slot_file = "SaveDat_{:03d}.sav"
    list_file = "SaveDataList.sav"
    sys_file = "SystemSaveData.sav"
    ps3_sys_name = "TOGSYS.BIN"

    def __init__(self, keys=None):
        super().__init__(keys)
        k = self.keys
        if k:
            self.key, self.iv = pbkdf2_key_iv(k["password"].encode("utf-8"),
                                              k["salt"].encode("utf-8"), int(k.get("iterations", 1000)))

    # ---------------- keys ----------------
    @staticmethod
    def extract_keys(game_dir):
        from ..keys import ldstr_in_method
        dll = os.path.join(game_dir, "Tales of Graces f Remastered_Data", "Managed", "Assembly-CSharp.dll")
        s = ldstr_in_method(dll, "Encryption", "Initialize")
        # Initialize: salt = UTF8.GetBytes(ldstr#0); new Rfc2898DeriveBytes(ldstr#1, salt){Iter=1000}
        return {"salt": s[0], "password": s[1], "iterations": 1000}

    # ---------------- sections ----------------
    def _read_section(self, d, off):
        n, c = struct.unpack_from("<II", d, off)
        ct = d[off + 8: off + 8 + n]
        if crc32(ct) != c:
            raise ValueError(f"CRC mismatch at 0x{off:x}")
        return json.loads(aes_cbc_decrypt(self.key, self.iv, ct).decode("utf-8"))

    def _section_bytes(self, obj):
        ct = aes_cbc_encrypt(self.key, self.iv, _dumps(obj))
        return struct.pack("<II", len(ct), crc32(ct)) + ct

    def decode_pc(self, path):
        d = open(path, "rb").read()
        base = os.path.basename(path)
        if len(d) == LIST_REC * LIST_COUNT:
            recs = []
            for i in range(LIST_COUNT):
                o = i * LIST_REC
                ver, fver, n, c = struct.unpack_from("<IfII", d, o)
                ct = d[o + 16: o + 16 + n]
                if crc32(ct) != c:
                    raise ValueError(f"list record {i}: CRC mismatch")
                recs.append(json.loads(aes_cbc_decrypt(self.key, self.iv, ct)))
            return {"kind": "list", "header": [ver, fver], "records": recs, "size": len(d)}
        if len(d) not in (SLOT_SIZE, SYS_SIZE):
            hint = " It looks like a raw PS3 save copy." if len(d) == NATIVE_SIZE else ""
            raise ValueError(f"{base} is {len(d):,} bytes, so it is not a save made by the PC game.{hint} "
                             f"Pick a SaveDat file that the PC game wrote ({SLOT_SIZE:,} bytes).")
        layout = SYS_LAYOUT if len(d) == SYS_SIZE else SLOT_LAYOUT
        kind = "system" if len(d) == SYS_SIZE else "slot"
        obj = {"kind": kind, "size": len(d)}
        for name, (prim, mirror) in layout.items():
            try:
                obj[name] = self._read_section(d, prim)
            except Exception as e1:
                try:
                    obj[name] = self._read_section(d, mirror)   # same fallback the game has
                except Exception as e2:
                    raise ValueError(f"{base}: section {name} unreadable in both copies ({e1}; {e2}). "
                                     f"Wrong keys, or the file is damaged.")
        return obj

    def encode_pc(self, obj):
        if obj["kind"] == "list":
            out = bytearray(obj["size"])
            ver, fver = obj["header"]
            for i, r in enumerate(obj["records"]):
                ct = aes_cbc_encrypt(self.key, self.iv, _dumps(r))
                rec = struct.pack("<IfII", ver, fver, len(ct), crc32(ct)) + ct
                assert len(rec) <= LIST_REC
                out[i * LIST_REC: i * LIST_REC + len(rec)] = rec
            return bytes(out)
        layout = SYS_LAYOUT if obj["kind"] == "system" else SLOT_LAYOUT
        out = bytearray(obj["size"])
        for name, offs in layout.items():
            b = self._section_bytes(obj[name])
            for o in offs:
                out[o:o + len(b)] = b
        return bytes(out)

    # ---------------- native helpers ----------------
    @staticmethod
    def native(obj):
        return base64.b64decode(obj["B"]["NativeData"])

    # ---------------- PS3 side ----------------
    def read_ps3(self, ps3_dir):
        app = os.path.join(ps3_dir, "TOGAPP.BIN")
        d = open(app, "rb").read()
        if len(d) != NATIVE_SIZE:
            raise ValueError("TOGAPP.BIN has the wrong size")
        if d.count(0) < len(d) // 5:
            # decrypted game data is mostly zero padding; AES output is near uniform
            raise ValueError("TOGAPP.BIN looks encrypted: decrypt it first (Apollo Save Tool / PFD tool)")
        sfo = {}
        p = os.path.join(ps3_dir, "PARAM.SFO")
        if os.path.exists(p):
            sfo = read_sfo(p)
        return {"app": d, "sfo": sfo}

    # ---------------- options ----------------
    def dlc_stamps(self, native_le):
        """{cid: stamp} for every content id that the PC load check verifies and that is set."""
        out = {}
        for cid in DLC_CHECKED_CIDS:
            v = struct.unpack_from("<I", native_le, DLC_STAMP + 4 * cid)[0]
            if v:
                out[cid] = v
        return out

    @staticmethod
    def installed_dlc(game_dir):
        """Content ids whose AddContentNN folder exists in the PC install (None if unknown)."""
        if not game_dir:
            return None
        sa = os.path.join(game_dir, "Tales of Graces f Remastered_Data", "StreamingAssets")
        if not os.path.isdir(sa):
            return None
        return {k for k in DLC_STEAM_APPID if os.path.isdir(os.path.join(sa, f"AddContent{k:02d}"))}

    def leave_out_dlc(self, native_le, installed, log=print):
        """Clear the applied-stamp of each checked DLC that this PC does not have. The content the
        DLC gave on PS3 (items, titles) stays in the save; only the marker is removed."""
        d = bytearray(native_le)
        for cid, v in self.dlc_stamps(native_le).items():
            if installed is not None and cid in installed:
                log(f"DLC {cid} (Steam app {DLC_STEAM_APPID[cid]}) is installed: kept")
                continue
            struct.pack_into("<I", d, DLC_STAMP + 4 * cid, 0)
            log(f"left out DLC {cid} (Steam app {DLC_STEAM_APPID[cid]}): stamp {v} -> 0 at 0x{DLC_STAMP + 4 * cid:X}")
        return bytes(d)

    # ---------------- system data ----------------
    # PS3 TOGSYS.BIN uses its first 0x90C8 bytes; this is the same block as PC SystemSaveData NativeData.
    # Only fields whose width and meaning the code proves are taken from the PS3 file; all else stays PC.
    SYS_UNLOCK = 0x90C0      # 4 x u8: menu items 4..7 are shown only when the byte is set
                             # (menu builder 0x18013E2F0; set at 0x1800A190D, 0x18009A862, 0x180097CD6, 0x1800974B0)

    SYS_FLAGS = [(0x2, "game cleared flag"),            # set with save 0xBB74 at game clear: 0x1800C574C; title menu 0x18013E09B
                 (0x3, "second clear flag"),            # set at 0x1800C57AA
                 (0x90C0, "menu item 4 unlock"), (0x90C1, "menu item 5 unlock"),
                 (0x90C2, "menu item 6 unlock"), (0x90C3, "menu item 7 unlock")]

    def convert_system(self, ps3_sys_path, pc_sys_obj, log=print):
        ps = open(ps3_sys_path, "rb").read()
        if len(ps) != 0x10000 or ps.count(0) < len(ps) // 5:
            raise ValueError("TOGSYS.BIN has the wrong size or looks encrypted: decrypt it first")
        out = copy.deepcopy(pc_sys_obj)
        nat = bytearray(self.native(out))
        for o, what in self.SYS_FLAGS:
            v = nat[o] | (1 if ps[o] else 0)          # keep what the PC already set
            if v != nat[o]:
                log(f"system: {what} (byte 0x{o:X}) 0 -> 1 from PS3")
            nat[o] = v
        out["B"]["NativeData"] = base64.b64encode(bytes(nat)).decode("ascii")
        return self.encode_pc(out), bytes(nat)

    # ---------------- build ----------------
    def build(self, ps3, template_slot, fieldmap, list_obj=None, slot=3, now=None,
              leave_out_dlc=False, game_dir=None, log=print):
        tmpl_native = self.native(template_slot)
        native_le = fieldmap.convert(ps3["app"], "big", "little", template=tmpl_native)
        stamps = self.dlc_stamps(native_le)
        if stamps:
            inst = self.installed_dlc(game_dir)
            miss = [c for c in stamps if inst is None or c not in inst]
            log(f"save uses PC DLC content ids {sorted(stamps)}; "
                + ("PC install not checked" if inst is None else f"installed here: {sorted(inst)}"))
            if leave_out_dlc:
                native_le = self.leave_out_dlc(native_le, inst, log)
            elif miss:
                log(f"WARNING: DLC {sorted(miss)} may be missing on this PC; the game can refuse the save. "
                    "Use 'leave out DLC this PC does not have'.")
        return self.build_from_native(native_le, ps3, template_slot, list_obj, slot, now)

    def build_from_native(self, native_le, ps3, template_slot, list_obj=None, slot=3, now=None, detail=None):
        out = copy.deepcopy(template_slot)
        out["B"]["NativeData"] = base64.b64encode(native_le).decode("ascii")

        lp = out["A"]["listParam"]
        now = now or datetime.datetime.now()
        party0 = native_le[OFF_LEADER]
        lvl = 0
        if 1 <= party0 <= CHAR_COUNT:
            lvl = struct.unpack_from("<I", native_le, CHAR_BASE + (party0 - 1) * CHAR_STRIDE + CHAR_LEVEL)[0]
        lp.update({
            "saveDate": {"year": now.year, "month": now.month, "day": now.day,
                         "hour": now.hour, "minutes": now.minute, "seconds": now.second},
            "playTime": struct.unpack_from("<I", native_le, OFF_PLAYTIME)[0],
            "leaderLevel": lvl,
            "to10": struct.unpack_from("<I", native_le, OFF_TO10)[0],
            "sv_sce_no": struct.unpack_from("<I", native_le, OFF_SCENARIO)[0],
            "partyLeader": party0,
            "ending": native_le[OFF_ENDING],
            "sectionClearFlag": 0,
            "isValid": 1,
        })
        # no thumbnail (same as a slot the game wrote without a capture)
        out["A"]["capture"] = base64.b64encode(bytes(16)).decode("ascii")
        out["A"]["captureSize"] = 0
        # PARAM.SFO-like strings: TITLE @0x0, SUB_TITLE @0x80, DETAIL @0x100
        sp = bytearray(base64.b64decode(out["A"]["pNativeSysParam"]))
        sfo = dict(ps3.get("sfo") or {})
        if detail:
            sfo["DETAIL"] = detail
        for key, off, size in (("TITLE", 0x0, 0x80), ("SUB_TITLE", 0x80, 0x80), ("DETAIL", 0x100, 0x400)):
            if key in sfo:
                v = sfo[key].encode("utf-8")[: size - 1]
                sp[off:off + size] = v + bytes(size - len(v))
        out["A"]["pNativeSysParam"] = base64.b64encode(bytes(sp)).decode("ascii")

        files = {f"SaveDat_{slot:03d}.sav": self.encode_pc(out)}
        if list_obj is not None:
            lo = copy.deepcopy(list_obj)
            lo["records"][slot] = copy.deepcopy(lp)
            lo["records"][slot]["sectionClearFlag"] = 0
            files["SaveDataList.sav"] = self.encode_pc(lo)
        return files, native_le


def read_sfo(path):
    d = open(path, "rb").read()
    _, _, kt, dt, n = struct.unpack_from("<IIIII", d, 0)
    out = {}
    for i in range(n):
        ko, fmt, ln, mx, do = struct.unpack_from("<HHIII", d, 20 + i * 16)
        k = d[kt + ko: d.index(b"\0", kt + ko)].decode()
        v = d[dt + do: dt + do + ln]
        if fmt == 0x0404:
            out[k] = struct.unpack("<I", v)[0]
        elif fmt == 0x0204:
            out[k] = v.rstrip(b"\0").decode("utf-8", "replace")
    return out
