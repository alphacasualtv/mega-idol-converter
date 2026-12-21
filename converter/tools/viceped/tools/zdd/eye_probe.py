"""Trace Jason's eye colour source without changing any texture store."""
from pathlib import Path

IRIS = bytes.fromhex("242b967b64e4e425")[::-1]
CLOTH = bytes.fromhex("45343043e3608e1d")[::-1]
WATCH = bytes.fromhex("bbf9314fecc2bb75")[::-1]


DIAL = bytes.fromhex("6a3151fb93a8bd7f")[::-1]


def patch_model(virtual):
    # The type-6 parameter has an eight-byte id, a pointer and a texture hash.
    pos = virtual.find(IRIS)
    if (pos < 24 or virtual.count(IRIS) != 1 or
            virtual[pos-24:pos-8] != bytes.fromhex("0600000000000000 eee198f200000000")):
        raise ValueError("unexpected eye shader parameter")
    return virtual.replace(IRIS, CLOTH)


def patch_kit(path, colour=WATCH):
    data = Path(path).read_bytes()
    key = b"<_0x65121749>0xCB3B9D2C</_0x65121749>"
    if data.count(key) != 1:
        raise ValueError("expected one Jason eye kit")
    start = data.index(key)
    end = data.index(b"\n        </Item>", start)
    kit = data[start:end]
    old = b'<_0xEAD733FC hex="1">' + IRIS.hex().encode() + b'</_0xEAD733FC>'
    if kit.count(old) != 3 or kit.count(b'<_0x41ACF8EB hex="1">3daab9e3c58ad382</_0x41ACF8EB>') != 3:
        raise ValueError("expected Jason's eye piece and colour in all three variants")
    new = old.replace(IRIS.hex().encode(), colour.hex().encode())
    return data[:start] + kit.replace(old, new) + data[end:]


JASON_KIT = "packs.rpf/packs/base/data/character_kits_streamed.rpf/fbf1dae41545b75d.zkit"
EYES = bytes.fromhex("82d38ac5e3b9aa3d")[::-1]
NORMAL = bytes.fromhex("010a3a958f93af6e")[::-1]


def patch_streamed(data, colour=WATCH):
    """Change only the colour words paired with Jason's eye piece and normal."""
    record = EYES + IRIS + NORMAL
    if data[16:20] != b"0DRP" or data.count(EYES) != 3 or data.count(record) != 3:
        raise ValueError("unexpected Jason streamed eye records")
    return data.replace(record, EYES + colour + NORMAL)


def patch_pair(virtual):
    """Use the two name fields of Lucia's watchdress texture, retaining local pointers."""
    from zdd import Res
    r = Res(virtual, len(virtual))
    # Physical buffers are absent here. Follow the dictionary's drawable list directly.
    if r.u16(0x38) != 1 or r.v(0x30) is None:
        raise ValueError("expected one drawable in the eye dictionary")
    drawable = r.v(r.v(0x30))
    group = r.v(drawable + 0x10)
    shader = r.v(r.v(group + 0x10))
    if r.u16(group + 0x18) != 1 or r.u32(shader) != 0x89A1CF72:
        raise ValueError("expected ped_standard_eye")
    params = r.v(shader + 0x20)
    textures = r.v(shader + 0x10)
    slots = [r.u32(e + 4) // 4 for e in range(params + 8, params + 8 + 8 * r.u8(params + 1), 8)
             if r.u32(e) == 0xC8E8C282]
    if len(slots) != 1:
        raise ValueError("expected one DiffuseTex")
    texture = r.v(textures + 8 * slots[0])
    name = r.v(texture + 0x30)
    if (r.u64(name - 16) != 6 or r.u64(name - 8) != 0xF298E1EE or
            virtual[name+8:name+16] != IRIS):
        raise ValueError("unexpected eye DiffuseTex name")
    r.d[name-8:name-4] = (0x9EA17B34).to_bytes(4, "little")
    r.d[name+8:name+16] = DIAL
    return bytes(r.d)


CATALOGUE = "packs.rpf/packs/base/models/metaped_textures_e.zmt"
# Offsets of the keys in 1.0.2.1. The repeated hash 32 bytes later is in the value.
CATALOGUE_PROBE = {
    688: ("1955d5c1bb8a433b", "044e56096b500202"),   # red cap
    784: ("242b967b64e4e425", "6a3151fb93a8bd7f"),   # white ERAS dial
    2048: ("39e23c8d94a8e2a1", "45343043e3608e1d"),  # blue fabric
    2144: ("acfb3becebe4ffa9", "bbf9314fecc2bb75"),  # gold watch
}


def psin_checksum(data):
    """Signed-byte joaat with the CHKS length and checksum fields zeroed."""
    h = 0x3FAC7125
    for c in memoryview(data[:-12] + bytes(8) + data[-4:]).cast("b"):
        h = ((h + c) * 1025) & 0xFFFFFFFF
        h ^= h >> 6
    h = (h * 9) & 0xFFFFFFFF
    return (((h ^ (h >> 11)) * 32769) & 0xFFFFFFFF).to_bytes(4, "big")


def patch_catalogue(data):
    if (data[:4] != b"PSIN" or data[-20:-16] != b"CHKS" or
            int.from_bytes(data[-12:-8], "big") != len(data) or data[-8:-4] != psin_checksum(data)):
        raise ValueError("unexpected eye catalogue header or checksum")
    out = bytearray(data)
    for pos, (source, target) in CATALOGUE_PROBE.items():
        key = bytes.fromhex(source)[::-1]
        if data.count(key) != 2 or data[pos:pos+8] != key or data[pos+32:pos+40] != key:
            raise ValueError(f"unexpected eye catalogue record for {source}")
        out[pos+32:pos+40] = bytes.fromhex(target)[::-1]
    out[-8:-4] = psin_checksum(out)
    return bytes(out)
