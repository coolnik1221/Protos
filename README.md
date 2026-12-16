# Protos: convert console saves to their PC ports

Protos converts a decrypted PS3 save into files that you can drop into the
PC port's save folder. It is built so that more games can be added, each as
one plugin.

| Game | Status |
|---|---|
| Tales of Graces f (PS3, BLUS30903) to Tales of Graces f Remastered (PC) | **Works.** Tested in game: load, menus, items, titles, skits, character switch, save points, mixer, combo records. Battles are not fully tested yet. |
| Tales of Xillia, Persona 4 Arena / Ultimax, Tales of Eternia (PSP), Sonic Colors (Wii) | Planned. See section 6. |

## 1. Quick start (Windows)

**Option A, standalone program (no Python needed to run it).** Double-click
`build_exe.bat` once. It uses your Python 3.7+ only to build `dist\Protos.exe`
(PyInstaller, about a minute). Then copy `Protos.exe` to any folder and start it.
It writes `local\` (your keys) and `output\` next to itself.

**Option B, from source.** Double-click `run_gui.bat`. It picks one Python 3.7+
with tkinter (the `py` launcher first), prints which one, and installs the
requirements into that same Python if they are missing. `cryptography` is
optional: without it a built-in AES is used (about 2 s per conversion).

In the window:
   1. **PC game folder**, then **Extract keys**. The save keys are read from your
      own install. They are not included with the tool.
   2. **PS3 save folder**: a *decrypted* save folder (for example from Apollo Save
      Tool). The tool refuses encrypted files.
   3. **PC Saved folder**, then **Scan**. A save that the PC game made is used as
      the container template. Make at least one save on PC first.
   4. **Target slot**: pick a free slot.
   5. **Convert**. The files go to the output folder, and the tool decodes them
      again to check them.
   6. Optional: **Leave out DLC that this PC install does not have**. Use it when
      the game says that the save's downloadable content cannot be found.
   7. Optional: **Install**. This makes a zip backup of the whole `Saved` folder
      first, then copies the files in. Close the game before you install.

Turn Steam Cloud off for the game while you test. Otherwise Steam can put the
old files back.

Command line equivalent:
```
python -m protos.cli extract-keys --game-dir "<PC install>"
python -m protos.cli convert --ps3-dir <decrypted PS3 save> --template "<Saved>\SaveDat_000.sav" \
    --list "<Saved>\SaveDataList.sav" --slot 3 --out out      (slot is 0-based: 3 = menu slot 4)
```

## 2. Rule: interpret, never reconstruct

The level-of-reconstruction chart (byte swap, translation, reconstruction) and
where each part of a Graces f save sits on it are in `docs/RELEASE_NOTES.md`.

Every byte of the game data in the output comes from **your PS3 file**. The
tool re-encodes each field: it changes the byte order and keeps the width. It
never types in a value.

| Output part | Source |
|---|---|
| `NativeData` (all game progress) | Your PS3 `TOGAPP.BIN`. Each field is converted by the per-game map. |
| Slot list entry (date, play time, level, scenario, leader) | Read back from the converted data |
| Slot title and detail text | Your PS3 `PARAM.SFO` |
| `NobleData`, thumbnail (empty), container | Your own PC template save (PC-only data with no PS3 equivalent) |
| Character custom-name fields | Taken from the PC template, because the PC version keeps them blank |

How I checked this (2026-12-10):
- `overrides.json` holds only field widths and two kinds of rule: "convert"
  and "take from the PC template". It contains no `set` transform and no
  literal value.
- The code-derived map (`code_fields.json`, 20,719 entries) holds only widths.
- The map tells the tool **how** to read a field, never **what** the field
  contains. A different player's save goes through the same rules.
- One known limit: some fields are never read by the game code, and their
  width had to be inferred. That inference used this project's PS3 save and two
  early-game PC saves as examples. For this save it decides 640 of 4,434
  non-zero words. A field that is zero in this save but non-zero in another
  player's save can therefore get a guessed width. The coverage line after each
  conversion shows the count. A test with an internet save, as planned, is the
  right check.

## 3. How the Graces f map was built (evidence, best first)

1. **Decompiled loader** (`GameNative.dll`, x64): the field-by-field copy of the
   save struct, the typed reads through the save pointer, and the indexed
   accessors of each array, which give the true entry sizes and field widths.
   The tools are in `tools/re/`. Run `dis.py` first, then `copyfn.py`, `flow.py`,
   `chara.py` and `build_fields.py`.
2. **Data patterns that the code confirms**: for example, the per-character
   title list (200 entries of {u32, u16 id, u8, u8}).
3. **Inference** (`infer.py`) for the rest, using PS3 and PC samples. Each
   record array is made consistent (one layout for every element).

Rules learned from the bugs (each was found in game):

| Symptom | Cause | General fix |
|---|---|---|
| Crash on load | Weapon instance array swapped with the wrong entry size | Entry sizes from the indexed accessors |
| Child Asbel as leader | Story counter `0x10500` was copied from a child-arc template | Never copy game state from the template |
| Weapon "+256", Items crash | Wrong entry sizes (26 and 8 B) | Same as above |
| Items crash (2) | List at `0xABBC` of {u8, u8, u16} was swapped as u32 | Harvest every indexed save array |
| Combo 6,553,600 | The copy routine moves two u16 fields in one dword | Split a dword when other code reads it narrower |
| Eleth 43,264 | An array harvest ran over the next fields | An array ends where the code reads a different width (3 or more hits) |
| Strategy tab crash (other people's saves) | Field at character record +0x6EC is read as u32 through a record pointer; the title list was assumed 200 long (it is 190) and forced u16 there | Harvest widths through record pointers (`tools/re/charptr.py`, `record_ptr_fields.json`); title list = 190 from the game's own loops |
| Negative or zero artes usage | Artes entries (character +0x6F4, 64 x 12 B) converted partly as u32 | Code-proven struct: u8 flags, u8, 4 x {u8 kind, u8 value}, u16 count (`tools/re/structs.py`) |
| Absurd damage | u16 stat bonuses at character +0xA0A, +0xA3E converted as part of a u32 | Stat getter 0x1800FC490 reads u16; character table is 0x180758728 with the record pointer at +8 (`tools/re/charptr.py`) |
| No Extras menu / no epilogue | Clear flags are in the system save, which was not converted | System bytes +2, +3 (game cleared, set with save 0xBB74 at 0x1800C5744) and 0x90C0-0x90C3 (menu unlocks) are copied from the PS3 SYSDATA folder next to the save |
| "DLC cannot be found" (other people's saves) | PS3 DLC stamps for content ids that the PC sells as Steam DLC | Opt-in: clear stamps for DLC that the PC install does not have |

## 4. Facts: Tales of Graces f

| Item | Value |
|---|---|
| PC save folder | `%LOCALAPPDATA%\BANDAI NAMCO Entertainment\Tales of Graces f Remastered\Saved` |
| Section | `u32 len`, `u32 CRC32(cipher)`, cipher; each section is written twice |
| Cipher | AES-128-CBC, PKCS7. Key and IV = PBKDF2-HMAC-SHA1(password, salt, 1000), bytes 0-15 and 16-31 |
| Slot file | `SaveDat_NNN.sav`, 0xF8000 B. A = meta JSON, B = `NativeData` + `NobleData` |
| List file | `SaveDataList.sav`, 31 records of 0x200 B. Record N = slot N |
| NativeData | 79,104 B = PS3 `TOGAPP.BIN`, same layout, little-endian per field |
| Story progress | u32 `0x10500`. The adult arc starts at $2\times10^8$ and the epilogue at $9\times10^8$ |
| Play time | u32 frames at 60 fps at `0x76D8` and `0xB9E0` |
| Characters | 10 records of 0xBD8 B at `0x64`. Level at +0x28, equipment at +0xA4 |
| Item instances | `0x76DC` (4 B x 202), `0x7A04` (26 B x 202), `0x8E88` (22 B x 202), `0x9FE4` (8 B x 202) |
| Eleth | u16 current at `0xABF8`, u16 max at `0xABFA` |
| System save | PS3 TOGSYS.BIN uses its first 0x90C8 bytes, the same block as PC SystemSaveData. Only code-proven flags are taken; everything else (settings) stays from the PC file. The converter finds a decrypted `*SYSDATA*` folder next to the slot folder and writes SystemSaveData.sav to the output (Install backs up first). |
| DLC stamps | u32 per content id at `0xBD3C + 4*cid`. On load the PC checks content ids 1-8 (Steam DLC apps 3030040-3030110, folder `StreamingAssets/AddContentNN`). A set stamp for DLC that is not installed gives "The downloadable content associated with this save data cannot be found". |
| DLC option | Off by default. **Leave out DLC that this PC install does not have** clears only those stamps and logs each one. Items or titles that the DLC gave stay. PS3 add-on titles that the PC does not have are removed by the game itself on load. |

## 5. Layout

```
protos/
  core.py        jobs shared by CLI and GUI (keys, scan, convert + self-check, install with backup)
  gui.py         desktop app (tkinter)
  cli.py         command line
  plugin.py      GamePlugin interface
  fieldmap.py    map format, swap engine, array regularization, coverage report
  infer.py       width inference for fields the code never touches
  crypto.py, keys.py
  games/graces_f.py
maps/graces_f/   fieldmap.json (inferred), code_fields.json (from code), code_evidence.json, overrides.json
tools/re/        disassembly and harvest scripts that produce code_fields.json
local/           keys extracted from YOUR install (never shipped)
```

## 6. Adding a game

A plugin implements `read_<platform>` (source save to a raw big-endian or
little-endian block), `decode_pc` and `encode_pc` (the PC container), and
`build`. Gate: every PC sample must decode and encode back to identical bytes.
Then build the map with the steps in section 3.

| Planned | Notes |
|---|---|
| Tales of Xillia (PS3) | Same engine family as Graces f. Same PS3 reader, and the code tools should carry over. |
| Persona 4 Arena / Ultimax (PS3) | Different engine. The PC container must be found first. |
| Tales of Eternia (PSP) | PSP saves are encrypted with a per-game key. PSP is little-endian, so the map may be close to identity. |
| Sonic Colors (Wii) | Needs a Wii save reader (`data.bin` or a Dolphin export). Wii is big-endian. |
