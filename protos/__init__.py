"""Protos: convert a decrypted Tales of Graces f PS3 save into Tales of Graces f Remastered (PC) save files.

Layers:
  1. PS3 input   - decrypted save files (decrypt with Apollo / PFD tools first).
  2. Field map   - JSON that says how wide each field is, so the
                   big-endian PS3 block can be byte-swapped to little-endian.
  3. PC codec    - game module (games/graces_f.py) that decodes/encodes the PC container
                   (crypto, checksums, JSON wrappers, mirrors).
  4. Template    - a real PC save supplies everything the PS3 save lacks.
"""
__version__ = "0.1.0"
