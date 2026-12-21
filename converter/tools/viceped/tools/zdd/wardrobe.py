"""Point the player's wardrobe items for one kind of clothing at a carrier kit, so whatever he wears of that
kind, the game draws the carrier (the custom character) instead.

The game's kits (packs.rpf/packs/base/data/character_kits_streamed.zmt) are of two kinds, both records of type
_0xF795E8BA: base kits, which name the pieces drawn (variant field _0x41ACF8EB, a name64), and wardrobe items,
which name no pieces and take them from their parent (_0x080EEC39). Jason's inventory holds items, not kits
(the outfit probe, tools/zdd/NOTES.md). Giving an item the carrier as its parent changes what that item draws
and nothing else. Other characters use many of the same items and base kits (seen in game: a man in the street drawn
as the character), so items that any other character's outfit file names are left alone (shared_kits).

    python -I wardrobe.py <character_kits_streamed.zmt.xml> <kits.json> <out.xml> --outfits <folder> [--carrier AAF748C6]

<character_kits_streamed.zmt.xml> is what `vicerpf convert` writes; <kits.json> names each kit's pieces
(tools/data/kits.json). The edited XML goes into a mod folder at packs.rpf/packs/base/data/, where `vicerpf mod
pack` writes it back into the entry (values only: no array changes size). All of them also take the look of Jason's jeans item (--look-of).
"""
import argparse
import array
import json
import os
import re
import sys

ID, PARENT, LOOK = "<_0x65121749>0x", "<_0x080EEC39>0x", "<_0xE13EBAF8>0x"
# men's trousers and shorts, the shared ones and Jason's own
LOWER = re.compile(r"^(?:player_story000_01_)?(?:pants|shorts)[a-z]*_mr1_")
CARRIER = "AAF748C6"  # Jason's own work trousers (player_story000_01_pantswork_mr1_000): no other character's file names them
CARRIER_LIKE = "C9FD268A"  # Jason's own jeans, the model's template and the cloth it is drawn with. 130 others wear them
OWN_OUTFITS = "player_story000_01.zkit"  # Jason's own file among the outfit files
# An item's _0xE13EBAF8 picks its look (colours and pattern) for the compound textures of the kit it draws: base
# kits leave it 0, every item sets one. Seen in game: redirected items each kept their own look on the jeans.
LOOK_OF = "0B1BCE4D"  # the jeans item Jason owns, whose look (blue denim) is the one tested in game


def records(lines):
    """id -> (line of its parent field, parent id) for every top-level kit record; and id -> (line of its look
    field, look)."""
    out, looks, cur = {}, {}, None
    for i, line in enumerate(lines):
        if line.startswith("          " + ID):
            cur = line.strip()[len(ID):-len("</_0x65121749>")].upper()
            out[cur] = (None, "00000000")
        elif cur and line.startswith("          " + PARENT):
            out[cur] = (i, line.strip()[len(PARENT):-len("</_0x080EEC39>")].upper())
        elif cur and line.startswith("          " + LOOK):
            looks[cur] = (i, line.strip()[len(LOOK):-len("</_0xE13EBAF8>")].upper())
        elif line.startswith("        </Item>"):
            cur = None
    return out, looks


def piece_names(kits_json):
    """kit id -> the piece its Base variant draws, for kits that name one."""
    out = {}
    for k in json.load(open(kits_json, encoding="utf-8")):
        for v in k["variants"]:
            name = next((val for f, val in v["refs"] if f == "_0x41ACF8EB"), None)
            if name and not name.startswith("0x"):
                out[k["id"][2:].upper()] = name
                break
    return out


def shared_kits(folder, kit_ids, own=OWN_OUTFITS):
    """The ids of `kit_ids` that the outfit file of any character but the target names. FOLDER holds the extracted
    .zkit files of packs.rpf/packs/base/data/character_kits_streamed.rpf."""
    ids, out, files, found_own = {int(k, 16): k for k in kit_ids}, set(), 0, False
    for at, _, names in os.walk(folder):
        for name in names:
            if not name.endswith(".zkit"):
                continue
            if name == own:
                found_own = True
                continue
            files += 1
            with open(os.path.join(at, name), "rb") as f:
                data = f.read()
            out.update(ids[x] for x in set(array.array("I", data[:len(data) // 4 * 4])) & ids.keys())
    if not files or not found_own:
        raise ValueError(f"{folder}: {files} outfit files, the target's own {'found' if found_own else 'missing'}")
    return out


# A kit whose `_0xEAD733FC` is a colour image in the texture stores shows that image: Jason's Chelsea boots do, with
# the jeans' own shader. Next to it are the surface image (`_0xD689B17F`), a shine image (`_0x9D1000D8`) and, under
# 0x1D543995 where cloth has 0x1A271DE4, a wear pattern. Every item of such a kit has the look 0.
COLOUR, NORMAL = "120d713e5b4bc26b", "f912ffb0fec5ccd3"  # a baseball glove's colour and surface images (2048 x 2048),
IMAGE_STORE = "data/ttdb/peds/ttdb_peds_3_3.ttpf"  # both in this store, and named by no kit and no .zkit
SHINE = "535e13f28ae835fe"  # Jason's henley shirt's: plain cloth
WEAR = "b46fb7c500240862"  # both of his plain-image boots'


def wear_images(lines, carrier=CARRIER):
    """Make every variant of the carrier show the colour and surface images above. Changes `lines`."""
    first, last = record(lines, carrier)
    values = {"_0xEAD733FC": COLOUR, "_0xD689B17F": NORMAL, "_0x9D1000D8": SHINE, "_0x7DEBA6F8": WEAR}
    done = dict.fromkeys(values, 0)
    slots = variants = 0
    for i in range(first, last):
        line = lines[i].strip()
        variants += line.startswith("<_0x3EADDCD7>")
        m = re.match(r'<(_0x[0-9A-F]{8}) hex="1">([0-9a-f]{16})<', line)
        if m and m[1] in values:
            lines[i] = lines[i].replace(m[2], bytes.fromhex(values[m[1]])[::-1].hex())  # stored low byte first
            done[m[1]] += 1
        elif line == "<_0x6098A50E>0x1A271DE4</_0x6098A50E>":
            lines[i] = lines[i].replace("0x1A271DE4", "0x1D543995")
            slots += 1
    if not variants or slots != variants or set(done.values()) != {variants}:
        raise ValueError(f"kit {carrier} is not laid out as expected: {done}, {slots} of {variants}")


def wear_like(lines, carrier=CARRIER, like=CARRIER_LIKE):
    """Give the carrier's variants the cloth (texture and material references) of the same variants of `like`,
    which the model was made from. Changes `lines`."""
    field = re.compile(r'<(_0xEAD733FC|_0xD689B17F|_0x9D1000D8|_0x7DEBA6F8) hex="1">([0-9a-f]{16})<')

    def variants(kid):
        first, last = record(lines, kid)
        out, name = {}, None
        for i in range(first, last):
            line = lines[i].strip()
            if line.startswith("<_0x3EADDCD7>"):
                name = line[len("<_0x3EADDCD7>"):].split("<")[0]
                out[name] = []
            elif name and field.match(line):
                out[name].append((i, *field.match(line).groups()))
        return out

    ours, theirs = variants(carrier), variants(like)
    for name, fields in ours.items():
        if name not in theirs or [f[1] for f in fields] != [f[1] for f in theirs[name]] or len(fields) != 4:
            raise ValueError(f"variant {name} of {carrier} is not laid out like {like}'s")
        for (i, _, old), (_, _, new) in zip(fields, theirs[name]):
            lines[i] = lines[i].replace(old, new)


def redirect(xml_text, kits_json, shared, carrier=CARRIER, pick=LOWER, look_of=LOOK_OF, images=False):
    """The XML with every item that draws a piece `pick` matches given `carrier` as its parent, and a list of
    (item, the piece it drew). With look_of, every item that then draws the carrier (those, and the carrier's own
    items) also takes that item's look, so all of them show one texture. Items in `shared` are left alone. With `images` the
    carrier shows the model's own images instead of the jeans' cloth (wear_images), and the look is 0."""
    lines = xml_text.split("\n")
    (recs, looks), names = records(lines), piece_names(kits_json)
    if carrier not in recs:
        raise ValueError(f"the carrier kit {carrier} is not in the file")
    if carrier in shared:
        raise ValueError(f"other characters wear the carrier kit {carrier}")
    (wear_images if images else wear_like)(lines, carrier)

    def drawn(kid):
        seen = set()
        while kid not in names and kid in recs and kid not in seen and recs[kid][1] != "00000000":
            seen.add(kid)
            kid = recs[kid][1]
        return kid, names.get(kid)

    changed = []
    for kid, (line, parent) in recs.items():
        if line is None or parent == "00000000" or kid in names or kid == carrier:
            continue  # base kits (they name pieces) and the carrier stay
        base, name = drawn(kid)
        if not name or not pick.search(name) or base == carrier or parent == carrier or kid in shared:
            continue
        lines[line] = lines[line].replace(f"0x{parent}<", f"0x{carrier}<").replace(f"0x{parent.lower()}<", f"0x{carrier}<")
        changed.append((kid, name))
    if look_of:
        if look_of not in looks:
            raise ValueError(f"{look_of} has no look field")
        look = "00000000" if images else looks[look_of][1]
        wearers = {k for k, _ in changed} | {k for k, (line, parent) in recs.items() if parent == carrier and k not in names}
        for k in wearers:
            if k in looks and looks[k][1] != look:
                i, old = looks[k]
                lines[i] = lines[i].replace(f"0x{old}<", f"0x{look}<")
    return "\n".join(lines), changed


# ---------- hiding the rest of the target ----------
#
# A base kit's variant holds a hide list, _0x35FF19D7: { layer, 256 bits }, rising by layer. Bit n switches off the
# triangles of region n on that layer, and a vertex's region is its second-texture colour's first byte - 1 (slot 26;
# 0 = no region). Its _0x83698D93 names variants that other worn items switch to: at 0x612D31EA hair and beards
# draw the game's own invisible piece, as they do under a full-head mask.
HIDER = "6F696CAC"  # trousers kit with the carrier's two variants, a hide list in each, and the tags of the carrier's old
#                     parent. No character's file names it; its one user is a pair of Lucia's jeans
HIDER_USER, HIDER_TWIN = "CFCE184C", "C2335420"  # those jeans, and the kit they get as parent instead: the same tags and
#                     nearly the same hide lists (18 regions differ, and it also hides boot tops)
CARRIER_PARENT = "14156F6C"  # the carrier's old parent
HIDER_LAYER = "0x64B4D967"  # the layer the carrier was on under it (the trousers' own)
NOTHING = "9896B788"  # a men's base kit that draws the game's invisible piece
HIDE_LAYERS = ("0xB4D9D470",  # body: torso, arms, hands
               "0xE0622B84",  # legs and feet
               "0xC31870ED",  # head, eyes, teeth
               "0xD23C8F39",  # body hair: chest and arms. The three hair items in his outfit file are shared, so they stay
               # garments with regions, for the ones he shares with others, which keep their own piece:
               "0xFE838E0E", "0x6593DC29",  # socks, shoes. The shorter list has no room for boots (0xBF1F8F5F), and
               # he owns none that others wear; a list can be lengthened, but that moves 10 MB of the file: not tried
               "0xF0ACEDC1")  # hats (only in the longer list)
HIDE_TAGS = ("0x6E40CCF6",  # what all trousers name first: the genitals and their hair are not drawn
             "0x612D31EA", "0x90E97AD8")  # what the full-head masks name
WORN = re.compile(r"^(?:player_story000_01_|s01_|cs_jason_)?(?:tshirt|shirt|tanktop|sweatshirt|hoodie|jacket|gilet|vest|basetops|"
                  r"shoes|boots|socks|gloves|hat|shades|specs|necklace|bracelet|watch|rings|chesthair|bodyhair|undies)[a-z]*_mr1_")


def record(lines, kid):
    """(first, last) line of a kit's record."""
    for i, line in enumerate(lines):
        if line.startswith("          " + ID) and line.strip()[len(ID):-len("</_0x65121749>")].upper() == kid:
            for j in range(i, len(lines)):
                if lines[j].startswith("        </Item>"):
                    return i, j
    raise ValueError(f"kit {kid} is not in the file")


def hide_target(xml_text, kits_json, shared, carrier=CARRIER):
    """The XML in which wearing the carrier hides the wearer's head, hair, beard and skin, and every wardrobe item of
    men's tops, shoes, hats, eyewear and jewellery that no other character wears (`shared`) draws nothing. Tops have
    no regions, so a top he shares with others shows over the character. Values only. Returns it, the number of variants
    whose hide lists changed, and the list of (item, piece it drew)."""
    lines = xml_text.split("\n")
    (recs, _), names = records(lines), piece_names(kits_json)

    def reparent(kid, old, new):
        line, parent = recs[kid]
        if parent != old:
            raise ValueError(f"kit {kid} has parent {parent}, not {old}")
        lines[line] = re.sub(r"0x[0-9A-Fa-f]{8}<", f"0x{new}<", lines[line])

    users = [k for k, (_, parent) in recs.items() if parent == HIDER]
    if users != [HIDER_USER] or recs[HIDER][1] != "00000000" or HIDER in shared:
        raise ValueError(f"kit {HIDER} is used by {users}: not the file this was made for")
    reparent(HIDER_USER, HIDER, HIDER_TWIN)
    reparent(carrier, CARRIER_PARENT, HIDER)
    first, last = record(lines, HIDER)
    variants, i = 0, first
    while i < last:
        line = lines[i].strip()
        if line.startswith("<_0x1D52BC91>"):
            lines[i] = re.sub(r"0x[0-9A-Fa-f]{8}<", HIDER_LAYER + "<", lines[i])
        elif line.startswith("<_0x83698D93 n="):
            for k, tag in enumerate(HIDE_TAGS, 1):
                if not re.fullmatch(r"<Item>0x[0-9A-F]{8}</Item>", lines[i + k].strip()):
                    raise ValueError("a variant names fewer variants than expected")
                lines[i + k] = re.sub(r"0x[0-9A-F]{8}", tag, lines[i + k])
        elif line.startswith("<_0x35FF19D7 n="):
            n = int(line.split('"')[1])
            if not 4 <= n <= len(HIDE_LAYERS):
                raise ValueError(f"a hide list of {n} layers")
            for k, layer in enumerate(sorted(HIDE_LAYERS[:n], key=lambda x: int(x, 16))):
                a, b = i + 2 + 4 * k, i + 3 + 4 * k
                if "<_0x6098A50E>0x" not in lines[a] or '<_0x063FA3F2 hex="1">' not in lines[b]:
                    raise ValueError("a hide list is not laid out as expected")
                lines[a] = re.sub(r"0x[0-9A-F]{8}<", layer + "<", lines[a])
                lines[b] = re.sub(r">[0-9a-f]{64}<", ">" + "f" * 64 + "<", lines[b])
            variants += 1
        i += 1

    hidden = []
    for kid, (line, parent) in recs.items():
        if line is None or parent in ("00000000", NOTHING) or kid in names or kid in shared:
            continue
        seen, at = set(), kid
        while at not in names and at in recs and at not in seen:
            seen.add(at)
            at = recs[at][1]
        if WORN.search(names.get(at, "")):
            reparent(kid, parent, NOTHING)
            hidden.append((kid, names[at]))
    return "\n".join(lines), variants, hidden


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("xml")
    ap.add_argument("kits")
    ap.add_argument("out")
    ap.add_argument("--outfits", required=True, help="the extracted .zkit files (every character's outfit file)")
    ap.add_argument("--carrier", default=CARRIER)
    ap.add_argument("--look-of", default=LOOK_OF, help="the item whose look all of them take (empty: keep their own)")
    a = ap.parse_args()
    text = open(a.xml, encoding="utf-8").read()
    shared = shared_kits(a.outfits, records(text.split("\n"))[0])
    text, changed = redirect(text, a.kits, shared, a.carrier.upper(), look_of=a.look_of.upper() or None)
    open(a.out, "w", encoding="utf-8", newline="\n").write(text)
    for kid, name in changed:
        print(f"  {kid} {name}")
    print(f"{len(changed)} items now draw kit {a.carrier.upper()}", file=sys.stderr)


if __name__ == "__main__":
    main()
