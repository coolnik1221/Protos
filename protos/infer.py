"""Infer a first-draft field map from sample blobs.

Evidence, strongest first:
  1. PS3 word vs PC word at the same offset: equal after a 4-byte swap -> u32,
     after 2-byte swaps -> u16, unchanged -> u8. Otherwise compare which byte
     lanes are zero (small numbers live in the low bytes).
  2. Repeated records (e.g. one block per character) pool their evidence.
  3. PS3-only shape priors (float exponent, 00 xx 00 yy, ASCII text).
  4. Neighbour smoothing for words that are still ambiguous.
Words that stay ambiguous are marked with low `conf` so a person can review.
"""
import re
from .fieldmap import FieldMap

# a class is the lane layout of one aligned 4-byte word
LAYOUT = {"u32": (4,), "u16": (2, 2), "u8": (1, 1, 1, 1),
          "u16_u8": (2, 1, 1), "u8_u16": (1, 1, 2)}
CLASSES = tuple(LAYOUT)
AMBIG = 0.05


def lanes(p, c):
    out, i = [], 0
    for w in LAYOUT[c]:
        out.append(p[i:i + w]); i += w
    return out


def swap(p, c):
    return b"".join(l[::-1] for l in lanes(p, c))


def _lane_vals(b, c):
    return [int.from_bytes(l, "little") for l in lanes(b, c)]


def pair_score(p, a):
    """Score each swap class for one PS3 word p (BE) vs one PC word a (LE).

    Exact match after the swap is strong proof. Otherwise the same field in two
    saves usually has a value of similar size, so compare lane values on a
    log scale (bit length) and check that zero lanes line up.
    """
    import math
    s = {}
    for c in CLASSES:
        q = swap(p, c)
        if q == a:
            s[c] = 3.0
            continue
        vq, va = _lane_vals(q, c), _lane_vals(a, c)
        close = 0.0
        for x, y in zip(vq, va):
            if x == y:
                close += 1.0
            elif x == 0 or y == 0:
                close += 0.0
            else:
                close += 1.0 - min(1.0, 2.0 * abs(x - y) / max(x, y))
        s[c] = 1.6 * close / len(vq) - 0.8          # -0.8 .. +0.8
        s[c] += 0.4 * sum(1 for k in range(4) if q[k] == a[k] and q[k] != 0)
    if p[::-1] == p:
        s = {c: 0.0 for c in CLASSES}
    return s


def _bits(v):
    return v.bit_length()


def prior_score(p):
    """PS3-only shape evidence for a non-zero BE word.

    Minimum-description idea: the right field width usually gives the
    smallest numbers. Cost = bits needed for each lane + a small cost per lane,
    so ties go to the wider type. Float-looking words get a bonus for u32.
    """
    cost = {c: sum(_bits(int.from_bytes(l, "big")) for l in lanes(p, c)) + 2.0 * len(LAYOUT[c])
            for c in CLASSES}
    exp = ((p[0] & 0x7F) << 1) | (p[1] >> 7)
    if 0x70 <= exp <= 0x90 and (p[3] == 0 or p[2] == 0 or exp >= 0x7C):
        cost["u32"] -= 20                  # float-like
    best = min(cost.values())
    s = {}
    for c in CLASSES:
        d = cost[c] - best
        s[c] = -min(d, 6.0) / 4.0          # 0 for best, down to -1.5
    return s


def ascii_words(blob, minlen=4):
    w = set()
    for m in re.finditer(rb"[\x20-\x7e]{%d,}\x00" % minlen, blob):
        for i in range(m.start() & ~3, m.end(), 4):
            w.add(i)
    return w


def infer(ps3, pcs, size, records=(), use_pc=True, smooth=8, default="u32", constraints=None):
    """ps3: list of BE blobs. pcs: list of LE blobs. records: [(base, stride, count, length)]."""
    nwords = size // 4
    score = [{c: 0.0 for c in CLASSES} for _ in range(nwords)]
    strong = [0.0] * nwords
    text = set()
    for p in ps3:
        text |= ascii_words(p)

    # group offsets that are the same field in repeated records
    groups = {}
    for base, stride, count, length in records:
        for rel in range(0, length, 4):
            g = [base + k * stride + rel for k in range(count)]
            for o in g:
                groups[o] = g

    def nzvec(blobs, offs):
        v = [0.0] * 4; n = 0
        for b in blobs:
            for oo in offs:
                w = b[oo:oo + 4]
                if any(w):
                    n += 1
                    for k in range(4):
                        v[k] += 1.0 if w[k] else 0.0
        return ([x / n for x in v], n) if n else (None, 0)

    PERM = {c: None for c in CLASSES}
    for c in CLASSES:   # where PS3 byte k lands after the swap
        idx = list(range(4)); out = []
        i = 0
        for w in LAYOUT[c]:
            out += idx[i:i + w][::-1]; i += w
        PERM[c] = out   # out[j] = source byte for destination j

    for wi in range(nwords):
        o = wi * 4
        offs = groups.get(o, [o])
        sc = {c: 0.0 for c in CLASSES}
        # 1. priors (averaged, so array length does not swamp the PC evidence)
        pri = {c: 0.0 for c in CLASSES}; npri = 0
        for p in ps3:
            for oo in offs:
                pw = p[oo:oo + 4]
                if any(pw):
                    ps = prior_score(pw); npri += 1
                    for c in CLASSES: pri[c] += ps[c]
        if use_pc:
            for a in pcs:
                for oo in offs:
                    aw = a[oo:oo + 4]
                    if any(aw):
                        ps = prior_score(aw[::-1]); npri += 1
                        for c in CLASSES: pri[c] += 0.5 * ps[c]
        if npri:
            for c in CLASSES: sc[c] += 0.7 * pri[c] / npri
        if use_pc:
            # 2. pairwise same-offset comparison (mean) + exact-match proof
            pair = {c: 0.0 for c in CLASSES}; npair = 0; exact = {c: 0 for c in CLASSES}
            for p in ps3:
                for a in pcs:
                    for oo in offs:
                        pw, aw = p[oo:oo + 4], a[oo:oo + 4]
                        if any(pw) and any(aw):
                            ps = pair_score(pw, aw); npair += 1
                            for c in CLASSES:
                                pair[c] += ps[c]
                                if ps[c] >= 3.0: exact[c] += 1
            if npair:
                for c in CLASSES:
                    sc[c] += 1.5 * pair[c] / npair + min(exact[c], 3) * 1.0
                strong[wi] = npair
            # 3. pooled non-zero byte positions
            vp, n1 = nzvec(ps3, offs); va, n2 = nzvec(pcs, offs)
            if vp and va:
                for c in CLASSES:
                    perm = PERM[c]
                    d = sum(abs(vp[perm[j]] - va[j]) for j in range(4)) / 4
                    sc[c] += 2.0 * (1 - 2 * d) * min(1.0, (min(n1, n2) / 3.0))
        score[wi] = sc

    def bounds(c):
        b, i = set(), 0
        for w in LAYOUT[c]:
            b.add(i); i += w
        b.add(4)
        return b

    def allowed(wi):
        if not constraints or wi not in constraints:
            return list(CLASSES)
        req, forb = constraints[wi]
        ok = [c for c in CLASSES if req <= bounds(c) and not (forb & bounds(c))]
        return ok or list(CLASSES)

    best = []
    for wi in range(nwords):
        sc = score[wi]
        al = allowed(wi)
        order = sorted(al, key=lambda c: -sc[c]) + [c for c in CLASSES if c not in al]
        # classes that give the same bytes for every sample are equivalent here
        def sig(c):
            return tuple(swap(p[wi * 4:wi * 4 + 4], c) for p in ps3)
        top = sig(order[0])
        rival = next((c for c in order[1:len(al)] if sig(c) != top), None)
        margin = sc[order[0]] - sc[rival] if rival else 9.0
        if constraints and wi in constraints and len(al) == 1:
            margin = 9.0
        best.append([order[0], margin])

    # neighbour smoothing for ambiguous words
    final = []
    for wi in range(nwords):
        c, m = best[wi]
        if m < AMBIG:
            votes = {k: 0.0 for k in CLASSES}
            for d in range(1, smooth + 1):
                for j in (wi - d, wi + d):
                    if 0 <= j < nwords and best[j][1] >= AMBIG:
                        votes[best[j][0]] += best[j][1] / d
            for k in list(votes):
                if k not in allowed(wi):
                    votes[k] = -1
            vc = max(votes, key=votes.get)
            if votes[vc] > 0:
                c, m = vc, min(0.49, votes[vc] / 4)
            else:
                c, m = default, 0.0
        if wi * 4 in text:
            c, m = "u8", 3.0
        final.append((c, m))

    # float labelling (cosmetic: same swap as u32)
    def floaty(i):
        for p in ps3:
            w = p[i * 4:i * 4 + 4]
            if any(w) and not (0x3A <= (w[0] & 0x7F) <= 0x4B):
                return False
        return any(any(p[i * 4:i * 4 + 4]) for p in ps3)

    entries = []
    for wi, (c, m) in enumerate(final):
        conf = round(min(1.0, m / 3.0) if m < 3 else 1.0, 2)
        o = wi * 4
        for w in LAYOUT[c]:
            typ = {4: "u32", 2: "u16", 1: "u8"}[w]
            if w == 4 and floaty(wi):
                typ = "f32"
            entries.append({"offset": o, "type": typ, "count": 1, "conf": conf})
            o += w

    # run-length merge identical neighbours with same conf bucket
    merged = []
    for e in entries:
        if merged:
            l = merged[-1]
            w = {"u32": 4, "f32": 4, "u16": 2, "u8": 1}[l["type"]]
            if (l["type"] == e["type"] and abs(l["conf"] - e["conf"]) < 0.15
                    and l["offset"] + l["count"] * w == e["offset"]):
                l["count"] += e["count"]
                l["conf"] = min(l["conf"], e["conf"])
                continue
        merged.append(dict(e))
    for e in merged:
        e["offset"] = hex(e["offset"])
    return FieldMap(size, merged, default=default,
                    meta={"generated_by": "protos.infer", "records": list(records)}), final
