"""Shared crypto and checksum helpers for plugins.

Uses the 'cryptography' package when it is installed (fast). Otherwise falls back to a
small pure-Python AES-128/192/256, so the tool also runs with no extra packages.
"""
import hashlib, zlib

try:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    HAVE_FAST = True
except Exception:  # not installed, or too new/old for this Python
    HAVE_FAST = False


def pbkdf2_key_iv(password, salt, iters, key_len=16, iv_len=16):
    kd = hashlib.pbkdf2_hmac("sha1", password, salt, iters, key_len + iv_len)
    return kd[:key_len], kd[key_len:]


def _pad(data):
    n = 16 - len(data) % 16
    return data + bytes([n]) * n


def _unpad(data):
    n = data[-1]
    if not 1 <= n <= 16 or data[-n:] != bytes([n]) * n:
        raise ValueError("bad PKCS7 padding (wrong key?)")
    return data[:-n]


# ---------------- pure-Python AES (FIPS-197) ----------------
def _xt(a):
    return ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else a << 1


def _mul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = _xt(a); b >>= 1
    return r


def _build_sbox():
    sbox = [0] * 256
    p = q = 1
    while True:
        p = p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0)
        q ^= q << 1; q ^= q << 2; q ^= q << 4; q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        x = q ^ (q << 1 | q >> 7) ^ (q << 2 | q >> 6) ^ (q << 3 | q >> 5) ^ (q << 4 | q >> 4)
        sbox[p] = (x ^ 0x63) & 0xFF
        if p == 1:
            break
    sbox[0] = 0x63
    inv = [0] * 256
    for i, v in enumerate(sbox):
        inv[v] = i
    return sbox, inv


_S, _SI = _build_sbox()
_M2 = [_mul(i, 2) for i in range(256)]; _M3 = [_mul(i, 3) for i in range(256)]
_M9 = [_mul(i, 9) for i in range(256)]; _M11 = [_mul(i, 11) for i in range(256)]
_M13 = [_mul(i, 13) for i in range(256)]; _M14 = [_mul(i, 14) for i in range(256)]


def _expand(key):
    nk = len(key) // 4; nr = nk + 6
    w = [list(key[4 * i:4 * i + 4]) for i in range(nk)]
    rcon = 1
    for i in range(nk, 4 * (nr + 1)):
        t = list(w[i - 1])
        if i % nk == 0:
            t = [_S[b] for b in t[1:] + t[:1]]; t[0] ^= rcon; rcon = _xt(rcon)
        elif nk > 6 and i % nk == 4:
            t = [_S[b] for b in t]
        w.append([a ^ b for a, b in zip(w[i - nk], t)])
    return [sum(w[4 * r:4 * r + 4], []) for r in range(nr + 1)]


def _enc_block(rk, b):
    s = [x ^ k for x, k in zip(b, rk[0])]
    for r in range(1, len(rk)):
        s = [_S[x] for x in s]
        s = [s[(i + 4 * (i % 4)) % 16] for i in range(16)]          # ShiftRows
        if r != len(rk) - 1:
            t = []
            for c in range(4):
                a0, a1, a2, a3 = s[4 * c:4 * c + 4]
                t += [_M2[a0] ^ _M3[a1] ^ a2 ^ a3, a0 ^ _M2[a1] ^ _M3[a2] ^ a3,
                      a0 ^ a1 ^ _M2[a2] ^ _M3[a3], _M3[a0] ^ a1 ^ a2 ^ _M2[a3]]
            s = t
        s = [x ^ k for x, k in zip(s, rk[r])]
    return s


def _dec_block(rk, b):
    s = [x ^ k for x, k in zip(b, rk[-1])]
    for r in range(len(rk) - 2, -1, -1):
        s = [s[(i - 4 * (i % 4)) % 16] for i in range(16)]          # InvShiftRows
        s = [_SI[x] for x in s]
        s = [x ^ k for x, k in zip(s, rk[r])]
        if r:
            t = []
            for c in range(4):
                a0, a1, a2, a3 = s[4 * c:4 * c + 4]
                t += [_M14[a0] ^ _M11[a1] ^ _M13[a2] ^ _M9[a3], _M9[a0] ^ _M14[a1] ^ _M11[a2] ^ _M13[a3],
                      _M13[a0] ^ _M9[a1] ^ _M14[a2] ^ _M11[a3], _M11[a0] ^ _M13[a1] ^ _M9[a2] ^ _M14[a3]]
            s = t
    return s


def _py_cbc(key, iv, data, enc):
    rk = _expand(key); prev = list(iv); out = bytearray()
    for i in range(0, len(data), 16):
        blk = list(data[i:i + 16])
        if enc:
            prev = _enc_block(rk, [a ^ b for a, b in zip(blk, prev)]); out += bytes(prev)
        else:
            out += bytes(a ^ b for a, b in zip(_dec_block(rk, blk), prev)); prev = blk
    return bytes(out)


# ---------------- public API ----------------
def aes_cbc_decrypt(key, iv, data, pkcs7=True):
    if HAVE_FAST:
        d = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
        p = d.update(data) + d.finalize()
    else:
        p = _py_cbc(key, iv, data, False)
    return _unpad(p) if pkcs7 else p


def aes_cbc_encrypt(key, iv, data, pkcs7=True):
    if pkcs7:
        data = _pad(data)
    if HAVE_FAST:
        e = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
        return e.update(data) + e.finalize()
    return _py_cbc(key, iv, data, True)


crc32 = zlib.crc32
