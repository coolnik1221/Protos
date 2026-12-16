"""Protos: convert decrypted PS3 save data into PC-port save files.

Layers:
  1. PS3 input   - decrypted save files (decrypt with Apollo / PFD tools first).
  2. Field map   - per-game JSON that says how wide each field is, so the
                   big-endian PS3 block can be byte-swapped to little-endian.
  3. PC codec    - per-game plugin that decodes/encodes the PC container
                   (crypto, checksums, JSON wrappers, mirrors).
  4. Template    - a real PC save supplies everything the PS3 save lacks.
"""
__version__ = "0.1.0"
