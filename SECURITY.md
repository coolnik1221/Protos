# Security and safety

## What Protos does on your computer

- It **reads** your decrypted PS3 save folder, your PC `Saved` folder and, when
  you click **Extract keys**, the game's `Assembly-CSharp.dll`.
- It **writes** only to its own folders: `local/` (your keys) and the output
  folder that you select.
- It writes into the PC `Saved` folder **only** when you click **Install**. Before
  it copies a file, it makes a zip backup of the whole `Saved` folder.
- It makes **no network connections**. It has no telemetry and no auto-update.
- It runs no downloaded code. The only dependencies are `dnfile` (reads .NET
  metadata for key extraction) and, optionally, `cryptography` (faster AES).
  Without `cryptography`, a pure-Python AES in `protos/crypto.py` is used.

## What is not in this repository

- **No encryption keys.** The PC save keys are read from your own install at run
  time and stored in `local/`, which `.gitignore` excludes. Do not commit or
  share `local/`.
- **No game code and no game files.** The field maps in `maps/` contain only
  offsets, widths and code addresses (facts about the save layout), not game
  data. The disassembly pickles that `tools/re/` makes from your
  `GameNative.dll` are excluded by `.gitignore`.
- **No save files.** `*.sav` and `*.BIN` are excluded.

## How to check a release yourself

1. Read `protos/core.py` (all file operations) and `protos/crypto.py`.
2. Search the source for network use: `grep -rn "socket\|urllib\|http\|requests" protos`
   must find nothing.
3. Build the exe yourself with `build_exe.bat` instead of using a downloaded exe.
   The build uses PyInstaller from PyPI.
4. If a release has an exe, compare its SHA-256 with the value in the release notes.

## Report a problem

Open an issue. For a security problem, do not attach keys, and do not attach a
save that has personal data in it.
