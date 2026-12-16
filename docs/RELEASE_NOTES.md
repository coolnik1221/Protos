# Protos 1.1: Tales of Graces f, PS3 to PC Remastered

Protos (formerly ps3port) converts a decrypted PS3 save of *Tales of Graces f* (BLUS30903) into
save files for *Tales of Graces f Remastered* on PC (Steam app 2530980). You
copy the output files into the PC save folder and load them in the game.

Protos is for Tales of Graces f only. Ports for other games are separate
programs in their own repositories.

## Testers wanted

Protos is in **public testing**. Every save is different, and some fields in the
save have widths that only a save with data in them can confirm. Each report
helps to make a complete conversion map.

Please convert your save, play it for a while (menus, battles, area changes,
quests), and then open an issue with the **Save test report** template. Reports
of saves that **work** are useful too.

## What the converter does

1. It reads your decrypted PS3 save (`TOGAPP.BIN`, `PARAM.SFO`) and, if it is
   there, your decrypted PS3 system save (`TOGSYS.BIN`).
2. It converts each field of the game data from big-endian (PS3) to
   little-endian (PC). The width of each field comes from a map that was built
   from the PC game code.
3. It puts the converted data into the PC container. It uses one of your own PC
   saves as the container template (encryption, JSON wrapper, thumbnail).
4. It updates the slot list entry (date, play time, leader, level, clear star).
5. It copies the "game cleared" and Extras-menu flags into your PC
   `SystemSaveData.sav`.
6. It decodes all output files again and checks them before you install them.

## Level of reconstruction

A console-to-PC save port is one of three levels. A higher level needs more
knowledge of the game and has more risk.

| Level | Name | What is different between the platforms | What the converter must do |
|---|---|---|---|
| 1 | Byte swap | Nothing in the layout. Same structs, same offsets. Only the byte order, the checksum and the encryption change. | Decrypt, swap each field with its correct width, encrypt again. |
| 2 | Translation | The same fields exist, but blocks are moved or resized. | Use an offset map: copy each block to its new offset and swap it. |
| 3 | Reconstruction | The layout or the flag order is different. | Decode the meaning of the data and set the PC flags from it. |

Where Graces f is on this chart:

| Part | Level | Notes |
|---|---|---|
| Slot game data (`NativeData`, 79,104 B) | **1** | Same size and layout as PS3 `TOGAPP.BIN`. Only the byte order changes, **per field**. The hard part is the width of each field ($1$, $2$ or $4$ B). A wrong width swaps the wrong bytes. All bugs found so far were wrong widths. The widths come from the game code (`GameNative.dll`), not from guesses, where the code reads the field. |
| System data (`SystemSaveData`, 37,064 B) | **1** (layout) | PS3 `TOGSYS.BIN` uses its first `0x90C8` bytes, which is the same block. The converter takes **only** the code-proven unlock flags. All other bytes (your PC settings) stay as they are. |
| DLC stamps (`0xBD3C + 4·cid`) | small **3** patch | Optional. It clears the stamps for DLC that your PC install does not have. The decision comes from the PS3 data and your install. |
| Extras / epilogue flags | small **3** patch | System bytes `+0x2`, `+0x3` (game cleared) and `0x90C0`–`0x90C3` (menu items). They are set only if they are set in your PS3 system save. |
| Container (encryption, JSON wrapper, thumbnail, `NobleData`) | template | These come from your own PC save. They hold no game progress. |

Rule: **interpret, never reconstruct.** The converter never types in a game
value. Every value of game progress comes from your PS3 file. The map tells the
tool *how* to read a field, never *what* the field contains. There are no
save-specific overrides.

## Changes since 1.0

- **Artes usage** (negative or zero counts): the artes list (character record
  `+0x6F4`, 64 entries of 12 B) is now converted with the struct that the game
  code uses.
- **Stat bonuses / damage**: 16-bit stat bonuses at character `+0xA0A..0xA16`,
  `+0xA3E/0xA40`, `+0xA44..0xA4E` are now converted as 16-bit values.
- **Battle fields**: the code harvest now follows the battle actor objects. Five
  more 16-bit fields (`+0xA20/A22`, `+0xA38/A3A`, `+0xAA0/AA2`, `+0xAD8/ADA`,
  `+0xB80`) are fixed. A field that the code reads with one width now keeps that
  width for every save. *Not yet confirmed in game.*
- **Extras menu and epilogue**: the converter now writes `SystemSaveData.sav`
  with the clear flags. Confirmed in game.
- **Slot list**: the leader and the clear star now come from the save.

## Requirements

- Windows 10 or 11, and *Tales of Graces f Remastered* installed from Steam.
- A **decrypted** PS3 save folder, for example from Apollo Save Tool or a
  similar tool. The converter refuses encrypted files.
- At least one save that the PC game made (the container template).
- To run from source or to build the exe: Python 3.7 or newer with tkinter.
  `dnfile` is needed for key extraction. `cryptography` is optional (faster AES).

## Install and run

**Option A: standalone exe.** Double-click `build_exe.bat` one time. It uses
Python only to build `dist\Protos.exe` with PyInstaller. Copy the exe to any
folder and start it. It writes `local\` (your keys) and `output\` next to it.

**Option B: from source.** Double-click `run_gui.bat`. It finds Python, checks
tkinter, and installs the requirements if they are missing.

## Use

1. **Back up** your PC save folder:
   `%LOCALAPPDATA%\BANDAI NAMCO Entertainment\Tales of Graces f Remastered\Saved`.
2. Turn **Steam Cloud off** for the game while you test. If not, Steam can put
   the old files back.
3. Start the game one time and make a save on PC, if you have none.
4. In Protos:
   1. Select the **PC game folder**, then click **Extract keys**. The keys come
      from your own install. They are not included with the tool.
   2. Select the **PS3 save folder** (decrypted `BLUS30903-...` folder). To get
      the Extras menu and the epilogue, put the decrypted system save folder
      (its name contains `SYSDATA`) in the same parent folder.
   3. Select the **PC Saved folder** and click **Scan**.
   4. Select a free **target slot**.
   5. Optional: **Leave out DLC that this PC install does not have**. Use it
      only if the game says that the save's downloadable content cannot be
      found.
   6. Click **Convert**. Read the log. The self-check must pass.
   7. Close the game. Click **Install**. The tool makes a zip backup of the
      whole `Saved` folder first, then copies the files.

Command line:
```
python -m protos.cli extract-keys --game-dir "<PC install>"
python -m protos.cli convert --ps3-dir "<decrypted PS3 save>" ^
    --template "<Saved>\SaveDat_000.sav" --list "<Saved>\SaveDataList.sav" ^
    --pc-sys "<Saved>\SystemSaveData.sav" --slot 4 --out out
```
`--slot` is 0-based: `--slot 4` is menu slot 5. Add `--leave-out-dlc --game-dir
"<PC install>"` for the DLC option, and `--ps3-sys <TOGSYS.BIN>` if the system
save is not in a `SYSDATA` folder next to the slot folder.

## Build the field map yourself (optional)

The release includes the maps. To build them again from your own install, see
`tools/re/` and section 3 of `README.md`. In short: `dis.py` (disassembly), then
`copyfn.py`, `flow.py`, `chara.py`, `build_fields.py` (code widths), `charptr.py`
(widths through the character table), `structs.py` (code-proven structs).

## Known issues

| Save | Problem | Status |
|---|---|---|
| Internet save 22435 (level 200, Lhant) | You cannot change areas, and the quest markers do not show. | Open. Not caused by the story counter. A region test did not find the cause. |
| Internet save 22571 APPDATA04 (level 104) | The battle party is empty. You get Chaos-level damage, also on a lower difficulty. | Open. Lead: an array at `0xAC76` (entries of `0x28` B with signed bytes) has no code evidence yet. |
| All saves | Some fields are never read by the game code. Their widths are inferred. The coverage line in the log shows how many. A save with data in such fields can show problems. | By design. Report it with the save. |
| All saves | Battles are not fully tested. | Please report. |

The author's own completed save works (items, mixer, titles, skits, Extras
menu, epilogue). Please report problems with the converter log, the game's
`Player.log` (usually in `%USERPROFILE%\AppData\LocalLow\BANDAI NAMCO Entertainment\Tales of Graces f Remastered\`;
copy it right after a crash), and the save if you can share it.

## Legal

Use this tool only with games and saves that you own. The tool contains no game
code, no keys and no game data. It reads the keys from your own install.
