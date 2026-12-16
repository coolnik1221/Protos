# Contributing

## Rules for the converter

1. **Interpret, never reconstruct.** Every value of game progress in the output
   must come from the source save. A map says *how* to read a field (offset,
   width, type), never *what* the field contains.
2. **No save-specific overrides.** A fix must be a general rule that applies to
   every save.
3. **Code evidence first.** A field width comes from the game code when the code
   reads that field. Inference (`protos/infer.py`) is only for fields that the
   code never reads.
4. **Round-trip gate.** Every PC sample must decode and encode back to the same
   bytes before a plugin is used.

## Repository layout

| Path | Content |
|---|---|
| `protos/core.py` | Jobs shared by the GUI and the CLI: keys, scan, convert, self-check, install with backup |
| `protos/gui.py`, `protos/cli.py` | Desktop app (tkinter) and command line |
| `protos/plugin.py` | Plugin interface for one game |
| `protos/fieldmap.py` | Map format, per-field swap engine, record regularization, coverage report |
| `protos/infer.py`, `protos/constraints.py` | Width inference for fields that the code never reads |
| `protos/crypto.py`, `protos/keys.py` | AES and PBKDF2, key extraction from the game's own DLL |
| `protos/games/graces_f.py` | Tales of Graces f plugin (PS3 reader, PC container, slot list, system flags, DLC stamps) |
| `maps/graces_f/` | Field maps (see below) |
| `tools/re/` | Reverse-engineering scripts that build the maps from `GameNative.dll` |
| `docs/` | Release notes and the Steam guide |

## Map files and merge order

`core.load_map` merges, later files win:

1. `fieldmap.json`: inferred widths (lowest confidence)
2. `code_fields.json`: widths from the save copy routine and the indexed accessors
3. `record_ptr_fields.json`: widths read through the runtime character table
4. regularization: one layout for every element of a record array
5. `struct_fields.json`: struct arrays proven by code (for example the artes list)
6. `overrides.json`: layout-only overrides (widths and "take from PC template")

## Build the maps again

Needs Python 3.8+, `pip install capstone pefile`, and your own `GameNative.dll`
(`<PC install>/Tales of Graces f Remastered_Data/Plugins/x86_64/`). Run in `tools/re/`:

```
python dis.py "<path>/GameNative.dll"        # ins.pkl (disassembly)
python funcs_prim.py "<path>/GameNative.dll" # funcs_prim.pkl (function starts)
python copyfn.py ; python flow.py ; python chara.py ; python build_fields.py
python charptr.py                            # record_ptr_fields.json
python structs.py                            # struct_fields.json
```

Some scripts were written for one investigation and keep fixed addresses for
this game build. They document how each fact was found. Check a script before
you run it against a different game version.

## Add a game

Add `protos/games/<name>.py` that implements the `GamePlugin` interface
(`read_<platform>`, `decode_pc`, `encode_pc`, `build`) and a `maps/<name>/`
folder. Pass the round-trip gate, then build the map with code evidence first.
