"""Turn code evidence into per-word layout constraints for infer().

copy   : widths seen in a compiler-generated struct copy. A 1-byte copy is exact.
         A 2- or 4-byte copy can be one field or several smaller fields merged,
         so it only says that no field crosses its edges.
access : widths seen in real typed accesses (arithmetic, compare, movzx ...).
         These say the field starts here, is this wide, and has no inner edge.
"""
def build(copy_fields, access_fields, size):
    req, forb = {}, {}

    def add_req(pos):
        if 0 <= pos <= size and pos % 4:
            req.setdefault(pos // 4, set()).add(pos % 4)

    def add_forb(pos):
        if 0 < pos % 4:
            forb.setdefault(pos // 4, set()).add(pos % 4)

    for off, w in copy_fields:
        if w in (1, 2, 4):
            add_req(off); add_req(off + w)
            if w == 1:
                pass
    for off, w in access_fields:
        if w in (1, 2, 4):
            add_req(off); add_req(off + w)
            for p in range(off + 1, off + w):
                add_forb(p)
    out = {}
    for wi in set(req) | set(forb):
        r = req.get(wi, set()); f = forb.get(wi, set()) - r
        out[wi] = (r, f)
    return out
