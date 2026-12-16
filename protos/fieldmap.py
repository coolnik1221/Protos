"""Field maps: describe field widths of a big-endian blob so it can be swapped.

JSON format (list of entries, sorted by offset, may be sparse):
  {"offset": "0x20", "size": 4, "type": "u32", "count": 1,
   "conf": 0.9, "note": "...", "transform": null}
type: u8 | u16 | u32 | f32 | u64 | bytes | str   (u8/bytes/str are not swapped)
transform (optional, applied after swap): {"op": "div", "value": 60}
                                         {"op": "set", "value": 0}
                                         {"op": "template"}  (copy from PC template)
Any byte not covered by an entry uses the map's "default" type.
"""
import json, struct

WIDTH = {"u8": 1, "bytes": 1, "str": 1, "u16": 2, "u32": 4, "f32": 4, "u64": 8}
FMT = {"u16": "H", "u32": "I", "f32": "f", "u64": "Q"}


def _int(x):
    return int(x, 0) if isinstance(x, str) else int(x)


class FieldMap:
    def __init__(self, size, entries=None, default="u32", meta=None):
        self.size = size
        self.default = default
        self.entries = sorted(entries or [], key=lambda e: _int(e["offset"]))
        self.meta = meta or {}

    # ---------- io ----------
    @classmethod
    def load(cls, path):
        j = json.load(open(path, encoding="utf-8"))
        return cls(j["size"], j["entries"], j.get("default", "u32"), j.get("meta"))

    def save(self, path):
        out = {"size": self.size, "default": self.default, "meta": self.meta,
               "entries": self.entries}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=1)

    def merge(self, other):
        """Entries of `other` (hand overrides) replace overlapping entries here."""
        cover = set()
        for e in other.entries:
            o = _int(e["offset"]); n = e.get("count", 1) * WIDTH[e["type"]]
            cover.update(range(o, o + n))
        keep = []
        for e in self.entries:
            o = _int(e["offset"]); w = WIDTH[e["type"]]
            for k in range(e.get("count", 1)):     # split runs so only the overlapped elements go
                s = o + k * w
                if not cover.intersection(range(s, s + w)):
                    ne = dict(e); ne["offset"] = hex(s); ne["count"] = 1
                    keep.append(ne)
        self.entries = sorted(keep + list(other.entries), key=lambda e: _int(e["offset"]))
        return self

    def regularize(self, records, data=None):
        """Give every element of a record array the same layout.

        records: (base, stride, count) triples. For each byte position inside an element,
        the elements vote on (type, start-within-element); elements whose source bytes are
        non-zero weigh more. Fields that would cross the element boundary are not allowed.
        """
        import collections
        t = self.types_per_byte()
        new = []
        cover = set()
        for base, stride, count in records:
            lay = {}
            rel = 0
            while rel < stride:
                votes = collections.Counter()
                for e in range(count):
                    b = base + e * stride + rel
                    typ, st = t[b]
                    r0 = st - (base + e * stride)
                    if r0 < 0 or r0 + WIDTH[typ] > stride:
                        typ, r0 = "u8", rel
                    wgt = 1.0
                    if data is not None:
                        wgt = 1.0 if any(data[base + e * stride + r0: base + e * stride + r0 + WIDTH[typ]]) else 0.05
                    votes[(typ, r0)] += wgt
                (typ, r0), _ = votes.most_common(1)[0]
                if r0 != rel:             # winner starts earlier: already placed, or not placeable
                    typ, r0 = "u8", rel
                lay[rel] = typ
                rel += WIDTH[typ]
            for e in range(count):
                for r, typ in lay.items():
                    o = base + e * stride + r
                    new.append({"offset": hex(o), "type": typ, "conf": 1.0, "src": "regularized"})
            cover.update(range(base, base + stride * count))
        self.merge(FieldMap(self.size, new, self.default))
        return self

    # ---------- apply ----------
    def types_per_byte(self):
        """Return list: for every byte offset, (type, start_of_field)."""
        t = [None] * self.size
        for e in self.entries:
            o = _int(e["offset"]); w = WIDTH[e["type"]]
            for k in range(e.get("count", 1)):
                s = o + k * w
                for b in range(w):
                    if s + b < self.size:
                        t[s + b] = (e["type"], s)
        w = WIDTH[self.default]
        for i in range(self.size):
            if t[i] is None:
                s = i - (i % w)
                if any(t[j] is not None and t[j][0] != self.default or
                       (t[j] is not None and t[j][1] != s) for j in range(s, min(s + w, self.size))):
                    t[i] = ("u8", i)          # gap inside a partly known word: leave the byte as is
                else:
                    t[i] = (self.default, s)
        return t

    def convert(self, data, src="big", dst="little", template=None):
        """Swap `data` field by field and apply transforms."""
        assert len(data) == self.size, (len(data), self.size)
        out = bytearray(data)
        if src != dst:
            done = set()
            for i, (typ, start) in enumerate(self.types_per_byte()):
                if start in done:
                    continue
                done.add(start)
                w = WIDTH[typ]
                if w > 1 and start + w <= self.size:
                    out[start:start + w] = data[start:start + w][::-1]
        dfmt = "<" if dst == "little" else ">"
        for e in self.entries:
            tr = e.get("transform")
            if not tr:
                continue
            o = _int(e["offset"]); typ = e["type"]; w = WIDTH[typ]
            for k in range(e.get("count", 1)):
                s = o + k * w
                if tr["op"] == "template":
                    if template is None:
                        raise ValueError("transform 'template' needs a template blob")
                    out[s:s + w] = template[s:s + w]
                elif tr["op"] == "set":
                    if typ in FMT:
                        struct.pack_into(dfmt + FMT[typ], out, s, tr["value"])
                    else:
                        out[s:s + w] = bytes([tr["value"]]) * w
                elif tr["op"] == "div":
                    v = struct.unpack_from(dfmt + FMT[typ], out, s)[0]
                    struct.pack_into(dfmt + FMT[typ], out, s, type(v)(v // tr["value"]) if typ != "f32" else v / tr["value"])
                elif tr["op"] == "mul":
                    v = struct.unpack_from(dfmt + FMT[typ], out, s)[0]
                    struct.pack_into(dfmt + FMT[typ], out, s, v * tr["value"])
                else:
                    raise ValueError("unknown transform " + tr["op"])
        return bytes(out)

    def coverage_report(self, data):
        """How many non-zero source words rely on low-confidence or default typing."""
        t = self.types_per_byte()
        conf = [None] * self.size
        for e in self.entries:
            o = _int(e["offset"]); n = e.get("count", 1) * WIDTH[e["type"]]
            for b in range(o, min(o + n, self.size)):
                conf[b] = e.get("conf", 1.0)
        nz = [i for i in range(0, self.size, 4) if any(data[i:i + 4])]
        low = [i for i in nz if conf[i] is None or conf[i] < 0.6]
        return {"nonzero_words": len(nz), "low_conf_words": len(low),
                "low_conf_offsets": [hex(i) for i in low[:200]]}
