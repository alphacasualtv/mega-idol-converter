"""Put a character into the game in Jason's place, take him out again, or bring the previous one back. The importer's
Install window runs this; it also works by hand. Needs Pillow (so no -I).

    python install.py status
    python install.py install <character.glb, as the importer exports it> --name "Average Man"
                      add --own-skeleton to keep its proportions: Jason gets a skeleton with its bone lengths
                      and --body for hit shapes and a walking body of its size
    python install.py normal      Jason as the game has him; the character is put on the shelf
    python install.py swap        the character on the shelf goes in, the one in the game goes on the shelf

Writes one JSON object per line: {"step": ..., "text": ...} while it works, then {"done": ..., "status": ...} or
{"error": ...}.

It keeps two characters at most: the one in the game (mods\\rpf) and the one before it (work/installer/shelf). Installing
a character again under its name replaces it and leaves the one on the shelf. It only
ever moves or deletes files that it recorded itself (work/installer/installed.json: size and time of each). Files it
doesn't know at those two places are another mod's, and it stops. The new files are built, packed and read back
before anything in the mods folder changes; the change itself is a few renames, undone if one of them fails.
"""
import argparse
import json
import msvcrt
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
WORK = os.environ.get("CHARACTERSWAP_WORK") or os.path.join(ROOT, "work", "installer")  # another place, and another VODKA, for tests
SHELF, BUILD, OLD = (os.path.join(WORK, n) for n in ("shelf", "build", "old"))
RECORD, SETTINGS = os.path.join(WORK, "installed.json"), os.path.join(WORK, "settings.json")
VICERPF = os.path.join(ROOT, "external", "vicerpf", "target", "release", "vicerpf.exe")
NAMES = os.path.join(ROOT, "tools", "data", "names.txt")
MOD_LOADER = os.path.join(ROOT, "build", "modloader", "Release", "vicerpf_mods.dll")  # makes the game open what is in mods\\rpf
OWN = " (own proportions)"  # after the name of one with a skeleton of its own, so that it doesn't replace the other fit
PACKS, STORE = "packs.rpf", "data/ttdb/peds/ttdb_peds_3_3.ttpf"
FILES = (PACKS, STORE)  # what a character is made of, under the game folder and under mods\rpf
DATA = "data.rpf"  # and this one too, when it brings a body of its own size
ALL = (*FILES, DATA)
MODELS = "packs.rpf/packs/base/models/metapeds_player.rpf"
KITS = "packs.rpf/packs/base/data/character_kits_streamed.zmt"
QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Stop(Exception):
    """A reason to stop that the user can read."""


def say(**what):
    """False when nobody is listening any more (the importer is gone)."""
    try:
        print(json.dumps(what), flush=True)
        return True
    except OSError:
        return False


def settings():
    out = {"game": r"C:\Games\GTA6\GTA6 Xbox", "vodka": os.path.join(os.environ.get("LOCALAPPDATA", ""), "VODKA")}
    try:  # where VODKA's launcher starts the game from
        with open(os.path.join(os.environ.get("APPDATA", ""), "app.skuza.vodka", "launcher-config.json"), encoding="utf-8") as f:
            out["game"] = json.load(f)["paths"]["gameDir"] or out["game"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            out.update({k: v for k, v in json.load(f).items() if k in out and isinstance(v, str) and v})
    except (OSError, ValueError):
        pass
    for key in out:  # what the importer's Settings say, or a test
        out[key] = os.environ.get("CHARACTERSWAP_" + key.upper()) or out[key]
    return out


SET = settings()
GAME, RPF = SET["game"], os.path.join(SET["vodka"], "mods", "rpf")


def at(root, rel):
    return os.path.join(root, *rel.split("/"))


def mark(path):
    """What tells a file from another one: its size and time. None when it isn't there."""
    try:
        s = os.stat(path)
    except OSError:
        return None
    return [s.st_size, s.st_mtime_ns]


def load():
    try:
        with open(RECORD, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"installed": None, "shelf": None}
    except ValueError:
        raise Stop(f"The installer's record is damaged: {RECORD}")


CAMERA = os.path.join(os.path.dirname(RPF), "VicePeds.camera")


def camera_profile(entry):
    """Height in mm, archive size and Windows last-write time. Never use a stale profile."""
    if not entry or not entry.get("height"):
        return "0 0 0\n"
    size, ns = entry["files"][PACKS]
    return f"{round(entry['height'] * 1000)} {size} {ns // 100 + 116444736000000000}\n"


def carrier_height(root):
    """The actual high-detail mesh for older installs and fits reskinned to Jason."""
    part = f"{MODELS}/player_story000_01_pantswork_mr1_000_regular_mw_long_full+hi.zdd"
    data = vicerpf(["cat", part], root)
    def ptr(offset):
        return struct.unpack_from("<Q", data, offset)[0] - 0x50000000
    drawable = ptr(ptr(0x30))
    bounds = struct.unpack_from("<8f", data, drawable + 0x30)
    height = bounds[6] - bounds[2]
    if not 0.1 <= height <= 100:
        raise Stop("Invalid model height in the carrier.")
    return round(height, 3)


def save(record):
    tmp = RECORD + ".new"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(record, f, indent=1)
    # Publish before committing the record. exchange() rolls the archives back on error.
    # A missing or mismatched profile always leaves the stock camera alone.
    profile = CAMERA + ".new"
    with open(profile, "w", encoding="ascii") as f:
        f.write(camera_profile(record["installed"]))
    os.replace(profile, CAMERA)
    try:
        os.replace(tmp, RECORD)
    except BaseException:
        with open(profile, "w", encoding="ascii") as f:
            f.write(camera_profile(load()["installed"]))
        os.replace(profile, CAMERA)
        raise


def whole(entry, root):
    """Are all of a recorded character's files at ROOT, as they were recorded?"""
    return bool(entry) and all(mark(at(root, rel)) == m for rel, m in entry["files"].items())


def running():
    try:
        out = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, creationflags=QUIET, timeout=60).stdout.decode(errors="replace").lower()
    except (OSError, subprocess.SubprocessError):
        out = ""
    if '"' not in out:
        raise Stop("Couldn't check whether the game is running, so nothing was changed. Try again.")
    return any(f'"{p}"' in out for p in ("vodka.exe", "game_scarlett_master.exe"))


def problems():
    """What is missing on this computer, in the user's words."""
    out = []
    if not os.path.isfile(os.path.join(GAME, "packs.rpf")):
        out.append({"what": "game", "text": f"The game files aren't at {GAME}."})
    if not os.path.isdir(os.path.join(SET["vodka"], "mods")):
        out.append({"what": "vodka", "text": f"VODKA isn't at {SET['vodka']}."})
    for path, name in ((VICERPF, "the archive tool"), (NAMES, "its list of names"), (os.path.join(ROOT, "tools", "data", "kits.json"), "the list of clothes")):
        if not os.path.isfile(path):
            out.append({"what": "tool", "text": f"Part of VicePeds is missing, {name}: {path}"})
    return out


def game_mark(files=FILES):
    return {rel: mark(at(GAME, rel)) for rel in files}


def mine(here, rel):
    return bool(here) and here["files"].get(rel) == mark(at(RPF, rel))


def status():
    r, missing = load(), problems()
    here, shelf = r["installed"], r["shelf"]
    intact = whole(here, RPF)
    strange = [rel for rel in FILES if mark(at(RPF, rel)) and not mine(here, rel)]
    return {
        "installed": here["name"] if intact else None,
        "lost": bool(here) and not intact,  # recorded, but the files were changed or taken away
        "strange": strange,
        "old_game": intact and not missing and here.get("game") != game_mark(here["files"]),
        "body": bool(intact and DATA in here["files"]),
        "body_taken": bool(mark(at(RPF, DATA))) and not mine(here, DATA),  # another mod's data.rpf: no body then
        "shelf": shelf["name"] if whole(shelf, SHELF) else None,
        "problems": missing, "game": GAME, "vodka": SET["vodka"],
    }


# ---------- moving ----------

def move(src, dst):
    """Rename, or copy and delete when the two are on different drives."""
    if os.path.exists(dst):
        raise Stop(f"There is already a file at {dst}")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    try:
        os.rename(src, dst)
        return
    except OSError as e:
        if getattr(e, "winerror", None) != 17:  # not the same drive
            raise
    part = dst + ".part"
    shutil.copy2(src, part)
    if os.path.getsize(part) != os.path.getsize(src):
        os.remove(part)
        raise Stop(f"Copying to {dst} went wrong")
    os.rename(part, dst)
    os.remove(src)


def clear(folder):
    """Delete one of this tool's own folders."""
    if os.path.dirname(os.path.abspath(folder)) != os.path.abspath(WORK):
        raise ValueError(folder)
    if os.path.isdir(folder):
        shutil.rmtree(folder)


def exchange(new, new_root):
    """Take the installed character's files to the shelf, and put NEW's (at NEW_ROOT) in, or nothing when NEW is None.
    The character that was on the shelf is deleted at the end, unless it is the one that goes in."""
    r = load()
    if running():
        for _ in range(1200):
            if not say(step="wait", text="Everything is ready. Close the game to finish."):
                raise Stop("The importer was closed while waiting for the game to close, so nothing was changed.")
            time.sleep(3)
            if not running():
                time.sleep(3)  # it lets go of its files a moment after it is gone
                break
        else:
            raise Stop("The game was still open after an hour, so nothing was changed.")
    say(step="install", text="Putting the files in place")
    check_place(r, new["files"] if new else FILES)
    here = r["installed"] if whole(r["installed"], RPF) else None
    clear(OLD)
    moves = []
    again = bool(here and new and new_root != SHELF and here["name"] == new["name"])
    if again:
        moves += [(at(RPF, rel), at(OLD, rel)) for rel in here["files"]]
    elif here and r["shelf"] and new_root != SHELF:
        moves += [(at(SHELF, rel), at(OLD, rel)) for rel in r["shelf"]["files"] if os.path.exists(at(SHELF, rel))]
    if new_root == SHELF:  # through a folder in between, as the two change places
        new_root = OLD
        moves += [(at(SHELF, rel), at(OLD, rel)) for rel in new["files"]]
    if here and not again:
        moves += [(at(RPF, rel), at(SHELF, rel)) for rel in here["files"]]
    if new:
        moves += [(at(new_root, rel), at(RPF, rel)) for rel in new["files"]]
    done = []
    try:
        for src, dst in moves:
            move(src, dst)
            done.append((src, dst))
        if new:
            new["files"] = {rel: mark(at(RPF, rel)) for rel in new["files"]}
        shelf = r["shelf"] if again else here or (None if new and new_root == OLD else r["shelf"])
        save({"installed": new, "shelf": shelf})
    except BaseException as e:
        for src, dst in reversed(done):
            move(dst, src)
        if isinstance(e, PermissionError):
            raise Stop("Windows didn't let go of a game file, so everything was put back as it was. Is the game or its launcher still open?")
        raise
    clear(OLD)


def place_mod_loader(mods=None):
    """Without vicerpf_mods.dll in VODKA's mods folder the game never sees mods\\rpf. One that is there stays, whatever its version."""
    to = os.path.join(mods or os.path.dirname(RPF), os.path.basename(MOD_LOADER))
    if not os.path.exists(to) and os.path.isfile(MOD_LOADER):
        shutil.copyfile(MOD_LOADER, to + ".new")
        os.replace(to + ".new", to)
    return os.path.exists(to)


def check_place(r, files=FILES):
    strange = [rel for rel in files if mark(at(RPF, rel)) and not mine(r["installed"], rel)]
    if strange == [DATA]:
        raise Stop(f"{at(RPF, DATA)} is from another mod, and collision that fits the model needs that file. Nothing was changed. "
                   "Untick \"Collision that fits the model\" to install without it.")
    if strange:
        raise Stop(f"{at(RPF, strange[0])} isn't from VicePeds, or something changed it. Another mod may be using it, and "
                   "two mods can't share that file, so nothing was changed. Move it away if you don't need it, then try again.")


# ---------- building ----------

def vicerpf(args, cwd=GAME):
    p = subprocess.run([VICERPF, "--exe", os.path.join(GAME, "game_scarlett_master.exe"), *args], cwd=cwd, capture_output=True,
                       creationflags=QUIET, env={**os.environ, "VICERPF_NAMES": NAMES})
    if p.returncode:
        raise Stop(f"The archive tool stopped ({' '.join(args[:2])}): {p.stderr.decode(errors='replace').strip()[-300:]}")
    return p.stdout


def tool(args, isolated=False):
    """Run one of the tools here and return what it printed; its last line is the reason when it fails."""
    cmd = [sys.executable, *(["-I"] if isolated else []), "-X", "utf8", *args]
    p = subprocess.run(cmd, capture_output=True, creationflags=QUIET, env={**os.environ, "VICERPF_NAMES": NAMES}, cwd=HERE)
    out, err = p.stdout.decode(errors="replace"), p.stderr.decode(errors="replace").strip()
    if p.returncode:
        with open(os.path.join(WORK, "last_error.txt"), "w", encoding="utf-8") as f:
            f.write(out + "\n" + err)
        why = err.splitlines()[-1] if err else "no reason given"
        raise Stop(re.sub(r"^(ValueError|RuntimeError|SystemExit): ", "", why))
    return out


def store_index(path):
    """A texture store's images: sizes and formats, and names."""
    with open(path, "rb") as f:
        head = f.read(4 << 20)
    i = head.find(b"ETPF")
    count = struct.unpack_from("<I", head, i + 8)[0]
    return head[i + 16:i + 16 + 16 * count:1], head[i + 16 + 16 * count:i + 16 + 24 * count], count


def verify(mod, staged):
    """Read the packed files back: the parts, the clothes list and the images are the ones built, the rest is the game's."""
    from PIL import Image, ImageChops
    import solid_body
    import skeleton
    import wardrobe
    folder = at(mod, MODELS)
    names = sorted(os.listdir(folder))
    for f in names:
        with open(os.path.join(folder, f), "rb") as part:
            if vicerpf(["cat", f"{MODELS}/{f}"], staged) != part.read()[16:]:
                raise Stop(f"{f} didn't come back from the packed file as it was built")
    for f in ("player_story000_00_head_fr1_lat_000_m.zdd", "player_story000_01_head_mr1_cau_000_m_eyes.zdd",
              "player_story000_01_pantsjeans_mr1_002_regular_mw_long_full+hi.zdd"):
        if f not in names and vicerpf(["cat", f"{MODELS}/{f}"], staged) != vicerpf(["cat", f"{MODELS}/{f}"]):
            raise Stop(f"{f} should be the game's own, and it isn't")
    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        vicerpf(["convert", "-o", tmp, KITS], staged)
        back = [os.path.join(d, f) for d, _, fs in os.walk(tmp) for f in fs]
        with open(at(mod, KITS) + ".xml", encoding="utf-8") as want, open(back[0], encoding="utf-8") as got:
            if want.read() != got.read():
                raise Stop("the list of clothes didn't come back from the packed file as it was built")
    if os.path.isfile(at(mod, solid_body.BOUNDS_ENTRY) + ".xml"):
        with tempfile.TemporaryDirectory(dir=WORK) as tmp:
            vicerpf(["convert", "-o", tmp, solid_body.BOUNDS_ENTRY], staged)
            back = [os.path.join(d, f) for d, _, fs in os.walk(tmp) for f in fs]
            with open(at(mod, solid_body.BOUNDS_ENTRY) + ".xml", encoding="utf-8") as want, open(back[0], encoding="utf-8") as got:
                if want.read() != got.read():
                    raise Stop("the list of bodies didn't come back from the packed file as it was built")
        for other in ("data.rpf/data/tune/playerinfo.zmt", "data.rpf/data/motiontaskdata.zmt"):
            if vicerpf(["cat", other], staged) != vicerpf(["cat", other]):
                raise Stop(f"{other} should be the game's own, and it isn't")
    bones = f"{skeleton.FRAGMENTS}/{skeleton.SPARE}.zft"
    if os.path.isfile(at(mod, bones)):
        with open(at(mod, bones), "rb") as f:
            if vicerpf(["cat", bones], staged) != f.read()[16:]:
                raise Stop("the skeleton didn't come back from the packed file as it was built")
        shared = f"{skeleton.FRAGMENTS}/{skeleton.SHARED}.zft"
        if vicerpf(["cat", shared], staged) != vicerpf(["cat", shared]):
            raise Stop("the skeleton everyone else uses should be the game's own, and it isn't")
        with tempfile.TemporaryDirectory(dir=WORK) as tmp:
            vicerpf(["convert", "-o", tmp, skeleton.PEDS_ENTRY], staged)
            back = [os.path.join(d, f) for d, _, fs in os.walk(tmp) for f in fs]
            with open(at(mod, skeleton.PEDS_ENTRY) + ".xml", encoding="utf-8") as want, open(back[0], encoding="utf-8") as got:
                if want.read() != got.read():
                    raise Stop("the list of people didn't come back from the packed file as it was built")
    sizes, keys, count = store_index(at(staged, STORE))
    if (sizes, keys, count) != store_index(at(GAME, STORE)):
        raise Stop("the packed texture store doesn't hold the game's images")

    def picture(key, root):
        with tempfile.TemporaryDirectory(dir=WORK) as tmp:
            vicerpf(["convert", "-o", tmp, f"{STORE}/{key}"], root)
            got = [os.path.join(d, f) for d, _, fs in os.walk(tmp) for f in fs]
            with Image.open(got[0]) as im:
                return im.convert("RGB")

    def apart(a, b):
        h = ImageChops.difference(a, b).histogram()
        return sum(v % 256 * n for v, n in enumerate(h)) / (3 * a.width * a.height)
    for key in (wardrobe.COLOUR, wardrobe.NORMAL):
        with Image.open(os.path.join(at(mod, STORE), key + ".png")) as im:
            want = im.convert("RGB")
        if apart(picture(key, staged), want) > 12:  # the game's compression alone gives 1 to 3
            raise Stop("a texture didn't come back from the packed file as it was built")
    ours = {int(k, 16) for k in (wardrobe.COLOUR, wardrobe.NORMAL)}
    other = next(k for k in struct.unpack(f"<{count}Q", keys)[count // 2:] if k not in ours)
    if apart(picture(f"{other:016x}", staged), picture(f"{other:016x}", GAME)) > 0:
        raise Stop("another image of the packed texture store changed")


def model_info(glb):
    """Read the fitted target and height before atlas generation."""
    with open(glb, "rb") as f:
        head = f.read(20)
        if head[:4] != b"glTF":
            raise Stop("That isn't a .glb file.")
        doc = json.loads(f.read(struct.unpack_from("<I", head, 12)[0]))
    for node in doc.get("nodes", []) + doc.get("scenes", []):
        own = (node.get("extras") or {}).get("characterswap")
        if own:
            return own
    return {}


def install(glb, name, own=False, fitted=False):
    fitted = fitted and own  # a character fitted to Jason has his body
    files = ALL if fitted else FILES
    missing = problems()
    if missing:
        raise Stop(missing[0]["text"])
    info = model_info(glb)
    target = info.get("target")
    if target != "male":
        raise Stop("Only Jason can be replaced so far. Set Game skeleton to male and install again." if target else
                   "Open this file in the importer and install it from there.")
    check_place(load(), files)
    if running():
        raise Stop("The game is open. Close it, then install.")
    need = sum(os.path.getsize(at(GAME, rel)) for rel in files) + (1 << 30)
    for folder in {WORK, RPF if os.path.isdir(RPF) else SET["vodka"]}:
        free = shutil.disk_usage(folder).free
        if free < need:
            raise Stop(f"This needs {need / 2**30:.0f} GB free on drive {os.path.abspath(folder)[:2]}, and it has {free / 2**30:.1f} GB.")
    clear(BUILD)
    atlas, mod, staged = (os.path.join(BUILD, n) for n in ("atlas", "mod", "staged"))
    os.makedirs(BUILD)
    try:
        say(step="textures", text="Combining the textures")
        tool([os.path.join(HERE, "atlas.py"), os.path.abspath(glb), atlas])
        say(step="model", text="Building the game's model files")
        tool([os.path.join(HERE, "build.py"), "--textures", atlas, "--target", "jason", "--into", "jeans", "--game", GAME,
              "--mod", mod, "--vicerpf", VICERPF, *(["--own-skeleton"] if own else []), *(["--body"] if fitted else [])], isolated=True)
        said = vicerpf(["mod", "check", GAME, mod]).decode(errors="replace")
        if not re.search(r"\b0 errors, 0 warnings", said):
            raise Stop("The built files didn't pass the check: " + said.strip()[-300:])
        say(step="pack", text="Packing the game's archives")
        vicerpf(["mod", "pack", GAME, mod, "-o", staged])
        for rel in files:
            if not os.path.isfile(at(staged, rel)):
                raise Stop(f"The archive tool didn't write {rel}")
        say(step="check", text="Reading everything back to check it")
        verify(mod, staged)
        height = info.get("height") if own else None
        if type(height) not in (float, int) or not 0.1 <= height <= 100:
            height = carrier_height(staged)
        exchange({"height": height, "name": name + (OWN if own else ""), "game": game_mark(files), "time": time.strftime("%Y-%m-%d %H:%M"),
                  "files": {rel: mark(at(staged, rel)) for rel in files}}, staged)
        if not place_mod_loader():
            raise Stop("The character is in place, but the game needs vicerpf_mods.dll in VODKA's mods folder to show it. It comes with the VicePeds mod.")
    finally:
        try:
            clear(BUILD)
        except OSError:
            pass  # cleared the next time


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="do", required=True)
    sub.add_parser("status")
    sub.add_parser("where", help="say which folder the game is in")
    p = sub.add_parser("install")
    p.add_argument("glb")
    p.add_argument("--own-skeleton", action="store_true")
    p.add_argument("--body", action="store_true")
    p.add_argument("--name", required=True)
    sub.add_parser("normal")
    sub.add_parser("swap")
    p = sub.add_parser("adopt", help="record files that were installed by hand as this character")
    p.add_argument("--name", required=True)
    a = ap.parse_args()
    if a.do == "where":
        say(game=GAME)
        return
    os.makedirs(WORK, exist_ok=True)
    lock = open(os.path.join(WORK, "lock"), "a")
    try:
        if a.do != "status":
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise Stop("Another install is still running.")
        if a.do == "install":
            install(a.glb, a.name, a.own_skeleton, a.body)
        elif a.do == "normal":
            r = load()
            if not whole(r["installed"], RPF):
                raise Stop("There is no character from VicePeds in the game.")
            exchange(None, None)
        elif a.do == "swap":
            r = load()
            if not whole(r["shelf"], SHELF):
                raise Stop("There is no earlier character to bring back.")
            exchange(r["shelf"], SHELF)
        elif a.do == "adopt":
            r, files = load(), {rel: mark(at(RPF, rel)) for rel in FILES}
            if r["installed"] or not all(files.values()):
                raise Stop("Nothing to record.")
            save({**r, "installed": {"name": a.name, "game": game_mark(), "time": time.strftime("%Y-%m-%d %H:%M"), "files": files}})
        say(done=a.do, status=status())
    except Stop as e:
        say(error=str(e))
        return 1
    except Exception as e:  # noqa: BLE001  say it, and keep the details
        import traceback
        with open(os.path.join(WORK, "last_error.txt"), "w", encoding="utf-8") as f:
            traceback.print_exc(file=f)
        say(error=f"Something went wrong ({type(e).__name__}: {e}). Details: {os.path.join(WORK, 'last_error.txt')}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
