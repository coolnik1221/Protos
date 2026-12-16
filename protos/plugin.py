"""Plugin interface. One subclass per game (PS3 title id + PC port)."""
import os, importlib


class GamePlugin:
    name = "base"
    ps3_title_ids = ()          # e.g. ("BLUS30903",)
    native_size = None          # size of the shared native block, bytes

    def __init__(self, keys=None):
        self.keys = keys or {}

    # --- PS3 side --------------------------------------------------------
    def read_ps3(self, ps3_dir):
        """Return dict of named big-endian native blobs from a decrypted PS3 save dir."""
        raise NotImplementedError

    # --- PC side ---------------------------------------------------------
    def decode_pc(self, path):
        """Return a decoded, editable object for a PC save file."""
        raise NotImplementedError

    def encode_pc(self, obj):
        """Return bytes of a PC save file from a decoded object."""
        raise NotImplementedError

    # --- glue ------------------------------------------------------------
    def build(self, ps3_blobs, template_obj, fieldmap, **opts):
        """Return dict {relative_output_path: bytes}."""
        raise NotImplementedError


def load_plugin(name, keys=None):
    mod = importlib.import_module(f"protos.games.{name}")
    return mod.Plugin(keys=keys)
