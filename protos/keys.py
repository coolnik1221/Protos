"""Find crypto constants in a Unity Mono game's own Assembly-CSharp.dll.

The keys are not shipped with this tool. Run `protos extract-keys` against
your own install; it writes a local keys file next to the field maps.
Needs: pip install dnfile
"""
import json, struct


def _method_body(pe, rva):
    data = pe.__data__
    off = pe.get_offset_from_rva(rva)
    h = data[off]
    if h & 3 == 2:                       # tiny header
        return data[off + 1: off + 1 + (h >> 2)]
    _, _, size, _ = struct.unpack_from("<HHII", data, off)
    return data[off + 12: off + 12 + size]


def _user_string(pe, idx):
    """#US heap entry as str, across dnfile versions (0.13 returns raw bytes, 0.15+ objects)."""
    us = pe.net.user_strings
    r = None
    if hasattr(us, "get_us"):
        try:
            r = us.get_us(idx)
        except Exception:
            r = None
    if r is None:
        r = us.get(idx)
    if hasattr(r, "value"):
        r = r.value
    if isinstance(r, (bytes, bytearray)):
        b = bytes(r)
        if len(b) % 2:                   # trailing "has special chars" flag byte
            b = b[:-1]
        r = b.decode("utf-16-le")
    return str(r)


def _row(m):
    return m.row if hasattr(m, "row") else m


def ldstr_in_method(dll_path, type_name, method_name):
    """Return every string literal loaded (ldstr) in Type::Method, in order."""
    import dnfile
    pe = dnfile.dnPE(dll_path)
    md = pe.net.mdtables
    out = []
    for t in md.TypeDef:
        if str(t.TypeName) != type_name:
            continue
        for m in t.MethodList:
            m = _row(m)
            if str(m.Name) != method_name:
                continue
            b = _method_body(pe, m.Rva)
            i = 0
            # cheap scan: 0x72 = ldstr <token 0x70xxxxxx>
            while i < len(b) - 4:
                if b[i] == 0x72 and b[i + 4] == 0x70:
                    tok = struct.unpack_from("<I", b, i + 1)[0]
                    out.append(_user_string(pe, tok & 0xFFFFFF))
                    i += 5
                else:
                    i += 1
    return out
