"""The game's two name hashes: joaat (32 bits) and name64 (the low half of MurmurHash3 x64_128), both of the lowercase name."""
import struct
M = (1 << 64) - 1


def joaat(s):
    h = 0
    for c in s.lower().encode():
        h = (h + c) & 0xFFFFFFFF
        h = (h + (h << 10)) & 0xFFFFFFFF
        h ^= h >> 6
    h = (h + (h << 3)) & 0xFFFFFFFF
    h ^= h >> 11
    return (h + (h << 15)) & 0xFFFFFFFF


def _turn(x, r):
    return ((x << r) | (x >> (64 - r))) & M


def _mix(k):
    k ^= k >> 33
    k = k * 0xFF51AFD7ED558CCD & M
    k ^= k >> 33
    k = k * 0xC4CEB9FE1A85EC53 & M
    return k ^ (k >> 33)


def name64(s):
    d = s.lower().encode()
    c1, c2 = 0x87C37B91114253D5, 0x4CF5AD432745937F
    h1 = h2 = 0
    n = len(d) // 16
    for i in range(n):
        k1, k2 = struct.unpack_from("<QQ", d, 16 * i)
        h1 ^= _turn(k1 * c1 & M, 31) * c2 & M
        h1 = ((_turn(h1, 27) + h2) * 5 + 0x52DCE729) & M
        h2 ^= _turn(k2 * c2 & M, 33) * c1 & M
        h2 = ((_turn(h2, 31) + h1) * 5 + 0x38495AB5) & M
    t = d[16 * n:]
    k1, k2 = int.from_bytes(t[:8], "little"), int.from_bytes(t[8:], "little")
    h2 ^= _turn(k2 * c2 & M, 33) * c1 & M
    h1 ^= _turn(k1 * c1 & M, 31) * c2 & M
    h1 ^= len(d)
    h2 ^= len(d)
    h1 = (h1 + h2) & M
    h2 = (h2 + h1) & M
    h1, h2 = _mix(h1), _mix(h2)
    return (h1 + h2) & M
