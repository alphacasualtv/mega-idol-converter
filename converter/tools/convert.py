"""Mega Idol Converter: makes idol 3D model packs ready for GTA VI (the Pekora Love mod, on VODKA).
So far: the four official Pipkin Pippa models.

"Mega Idol Converter.bat" runs this with the Python that sits beside it. By hand:
    tools\\python\\python.exe tools\\convert.py [folder with the packs] [--again] [--no-install] [--yes]

  1. finds the packs' .vrm files (loose, or inside the .zip files as they were downloaded)
  2. finds Blender, the game and VODKA, and asks when one is not found
  3. makes one .character file per model in the folder "Converted"
  4. offers to put them, with the mod, into VODKA's mods folder

The packs and the game are only read. Nothing leaves this computer; the only download is Blender, and only when asked for.
"""
import glob
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import zipfile

VERSION = "1.0"
HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(HERE)
PACKS = os.path.join(KIT, "Put model packs here")
OUT = os.path.join(KIT, "Converted")
WORK = os.path.join(HERE, "work")
SETTINGS = os.path.join(HERE, "settings.json")
DONE = os.path.join(WORK, "done.json")
LOG = os.path.join(OUT, "log.txt")
VICEPED = os.path.join(HERE, "viceped")
NODE = os.path.join(HERE, "node", "node.exe")
STEPS = os.path.join(HERE, "steps")
LOADER = os.path.join(VICEPED, "tools", "characters", "loader", "target", "release", "CustomCharacters.exe")
STARTER = os.path.join(VICEPED, "build", "Release", "CustomCharacters.dll")
MOD_LOADER = os.path.join(VICEPED, "build", "modloader", "Release", "vicerpf_mods.dll")
MOD = os.path.join(HERE, "mod", "pekora-love.dll")
QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)
GAME_VERSION = "1.0.2.1"
POINTS = 32700  # the game's characters stop at 32,766 points

# name in the game, work folder, file in the pack, its SHA-256 in the pack version this was made with, and for step 1:
# most triangles, and how many half-shown faces are cut up (more gives these two too many points)
MODELS = (
    ("Pippa", "pippa", "Pippa.vrm", "fee5f08651d74e7c098c6859c7b19f08981e895c9d1ac264414bc46373eddfcd", ("49500", "250"),
     "pack 1, Pipkin Pippa v1.5 (base model)"),
    ("Pippa Nurse", "pippa_nurse", "RabbitNursePippa.vrm", "e2e8934eff3a718a8c004fd2af8fb05ad3e6ae8bf59e521670d2c869f8e625bd", (),
     "pack 2, Rabbit Nurse + Bunny Barrage Pippa v1.0"),
    ("Pippa Barrage", "pippa_barrage", "BunnyBarragePippa.vrm", "60ee813ce0cda1d9e421eb676766a58b27ecb8bf9352b54ca3301476e334298e", ("48600", "70"),
     "pack 2, Rabbit Nurse + Bunny Barrage Pippa v1.0"),
    ("Pippa Sweater", "pippa_sweater", "BunnySweaterPippa.vrm", "704b07c242508bd357c0dd7bca8ba0545676c92a9088cfc6b133d162c2b8307a", (),
     "pack 4, Bunny Sweater Pippa v1.1"),
)

BLENDER_URL = "https://download.blender.org/release/Blender5.3/blender-5.3.1-windows-x64.zip"
BLENDER_SHA = "7545c1e6e505297e8ba63d2cd6939daeba6c90c91946a8f6b7ef741e334b8005"
BLENDER_OWN = os.path.join(HERE, "blender")


class Stop(Exception):
    """A reason to stop that the user can read."""


NOBODY = False  # nobody is at the keyboard (the input has ended)


# ---------- talking ----------

def log(text):
    os.makedirs(OUT, exist_ok=True)
    with open(LOG, "a", encoding="utf-8", errors="replace") as f:
        f.write(text.rstrip("\n") + "\n")


def say(text=""):
    print(text, flush=True)
    log(text)


def ask(question, default=""):
    """What the user types. Nobody there to type (a script runs this): the default."""
    global NOBODY
    try:
        answer = input(question).strip()
    except EOFError:
        answer, NOBODY = "", True
    log(f"{question}{answer}")
    return answer or default


def yes(question, default=True):
    return ask(f"{question} [{'Y/n' if default else 'y/N'}] ", "y" if default else "n").lower().startswith("y")


def path_typed(text):
    """A path as it is typed, pasted or dragged into the window."""
    return os.path.expandvars(text.strip().strip('"').strip("'").strip())


def settings():
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            out = json.load(f)
        return out if isinstance(out, dict) else {}
    except (OSError, ValueError):
        return {}


def remember(key, value):
    s = settings()
    s[key] = value
    with open(SETTINGS, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def run(cmd, env=None, cwd=None):
    """Run one step. Returns (exit code, what it printed), and keeps all of it in the log."""
    log("> " + " ".join(f'"{c}"' if " " in c else c for c in cmd))
    try:
        p = subprocess.run(cmd, capture_output=True, env=env, cwd=cwd, creationflags=QUIET)
    except OSError as e:
        log(f"could not start: {e}")
        return 1, str(e)
    out = (p.stdout + b"\n" + p.stderr).decode("utf-8", errors="replace").replace("\r\n", "\n").strip()
    log(out)
    return p.returncode, out


# ---------- the packs ----------

def find_models(folder):
    """{work name: path of the .vrm}. Loose files first; then the first .zip that holds one, from which only it is taken."""
    want = {file.lower(): (key, sha) for _, key, file, sha, _, _ in MODELS}
    found, zips = {}, []
    for d, _, files in os.walk(folder):
        for f in sorted(files):
            p = os.path.join(d, f)
            if f.lower() in want:
                key, sha = want[f.lower()]
                if key not in found or sha256(p) == sha:
                    found[key] = p
            elif f.lower().endswith(".zip"):
                zips.append(p)
    for z in sorted(zips):
        try:
            with zipfile.ZipFile(z) as archive:
                for info in archive.infolist():
                    name = os.path.basename(info.filename).lower()
                    if name in want and want[name][0] not in found and not info.is_dir():
                        key = want[name][0]
                        to = os.path.join(WORK, "packs", key + ".vrm")
                        os.makedirs(os.path.dirname(to), exist_ok=True)
                        say(f"  taking {os.path.basename(info.filename)} out of {os.path.basename(z)}")
                        with archive.open(info) as src, open(to, "wb") as dst:
                            shutil.copyfileobj(src, dst, 1 << 20)
                        found[key] = to
        except (zipfile.BadZipFile, OSError, NotImplementedError) as e:
            say(f"  {os.path.basename(z)} could not be read ({e}). Unpack it by hand into the same folder.")
    return found


def other_archives(folder):
    return [f for d, _, files in os.walk(folder) for f in files if f.lower().endswith((".rar", ".7z"))]


# ---------- Blender ----------

def blender_version(exe):
    try:
        p = subprocess.run([exe, "--version"], capture_output=True, timeout=120, creationflags=QUIET)
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(rb"Blender (\d+)\.(\d+)(?:\.(\d+))?", p.stdout)
    return tuple(int(x or 0) for x in m.groups()) if m else None


def steam_folders():
    import winreg
    out = []
    for root, key, value in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                             (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath")):
        try:
            with winreg.OpenKey(root, key) as k:
                out.append(os.path.normpath(winreg.QueryValueEx(k, value)[0]))
        except OSError:
            pass
    for steam in list(out):
        try:
            with open(os.path.join(steam, "steamapps", "libraryfolders.vdf"), encoding="utf-8", errors="replace") as f:
                out += [os.path.normpath(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', f.read())]
        except OSError:
            pass
    return out


def blender_places():
    out = [settings().get("blender"), os.environ.get("BLENDER")]
    out += glob.glob(os.path.join(BLENDER_OWN, "*", "blender.exe"))
    out += [os.path.join(s, "steamapps", "common", "Blender", "blender.exe") for s in steam_folders()]
    for base in {os.environ.get("ProgramFiles"), os.environ.get("ProgramW6432"), os.environ.get("ProgramFiles(x86)")}:
        if base:
            out += glob.glob(os.path.join(base, "Blender Foundation", "*", "blender.exe"))
    out.append(shutil.which("blender"))
    seen, real = set(), []
    for p in out:
        if p and os.path.isfile(p) and os.path.normcase(os.path.abspath(p)) not in seen:
            seen.add(os.path.normcase(os.path.abspath(p)))
            real.append(os.path.abspath(p))
    return real


def download_blender():
    import urllib.request
    os.makedirs(BLENDER_OWN, exist_ok=True)
    part = os.path.join(BLENDER_OWN, "blender.zip.part")
    say(f"  downloading {BLENDER_URL}")
    h, got, last = hashlib.sha256(), 0, 0
    try:
        with urllib.request.urlopen(BLENDER_URL, timeout=60) as r, open(part, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            while True:
                block = r.read(1 << 20)
                if not block:
                    break
                f.write(block)
                h.update(block)
                got += len(block)
                if time.time() - last > 1:
                    last = time.time()
                    print(f"\r  {got >> 20} of {total >> 20} MB", end="", flush=True)
        print("\r" + " " * 40 + "\r", end="")
    except OSError as e:
        raise Stop(f"The download did not finish ({e}). Try again, or install Blender yourself from blender.org.")
    if h.hexdigest() != BLENDER_SHA:
        os.remove(part)
        raise Stop("The downloaded Blender is not the file that was expected, so it was thrown away. Try again.")
    say("  unpacking")
    with zipfile.ZipFile(part) as z:
        z.extractall(BLENDER_OWN)
    os.remove(part)
    exe = glob.glob(os.path.join(BLENDER_OWN, "*", "blender.exe"))
    if not exe:
        raise Stop("Blender was unpacked, but blender.exe is not in it.")
    return exe[0]


def find_blender():
    found = [(blender_version(p), p) for p in blender_places()]
    found = sorted(((v, p) for v, p in found if v), reverse=True)
    good = [(v, p) for v, p in found if v >= (5, 0)]
    if good:
        return good[0]
    say()
    if found:
        v, p = found[0]
        say(f"Blender {'.'.join(map(str, v))} is here ({p}), but this was made with Blender 5.")
    else:
        say("Blender is needed to read the models, and was not found on this computer.")
    while True:
        say("  1  Download Blender 5.3.1 for this tool only (free, from blender.org; 406 MB, about 1.5 GB unpacked,")
        say("     into this folder; nothing is installed in Windows)")
        say("  2  I have Blender 5: let me say where blender.exe is")
        if found:
            say(f"  3  Try with Blender {'.'.join(map(str, found[0][0]))} anyway")
        choice = ask("Type the number and press Enter: ", "1")
        if NOBODY:
            raise Stop("Blender 5 is needed, and nobody answered.")
        if choice == "1":
            exe = download_blender()
        elif choice == "2":
            exe = path_typed(ask("Drag blender.exe into this window and press Enter: "))
            if os.path.isdir(exe):
                exe = os.path.join(exe, "blender.exe")
        elif choice == "3" and found:
            return found[0]
        else:
            continue
        v = blender_version(exe) if os.path.isfile(exe) else None
        if v:
            remember("blender", exe)
            return v, exe
        say("  That is not a Blender that starts.")


# ---------- the game and VODKA ----------

def launcher():
    """What the Americas launcher knows: (game folder, VODKA's folder)."""
    base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "AmericasLauncher")
    try:
        with open(os.path.join(base, "config.json"), encoding="utf-8-sig") as f:
            c = json.load(f)
    except (OSError, ValueError):
        c = {}
    root = c.get("VodkaRoot") or os.path.join(base, "sources", "vodka")
    return c.get("GameFolder"), [root, os.path.join(root, "target", "release")]


def vodka_launcher_game():
    try:
        with open(os.path.join(os.environ.get("APPDATA", ""), "app.skuza.vodka", "launcher-config.json"), encoding="utf-8-sig") as f:
            return json.load(f)["paths"]["gameDir"]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def is_game(p):
    return bool(p) and os.path.isfile(os.path.join(p, "packs.rpf")) and os.path.isfile(os.path.join(p, "game_scarlett_master.exe"))


def is_vodka(p):
    return bool(p) and (os.path.isfile(os.path.join(p, "vodka.exe")) or os.path.isdir(os.path.join(p, "mods")))


def a_folder(typed):
    p = path_typed(typed)
    return os.path.dirname(p) if os.path.isfile(p) else p.rstrip("\\/")


def find_game():
    for p in (settings().get("game"), os.environ.get("CHARACTERSWAP_GAME"), launcher()[0], vodka_launcher_game(), r"C:\Games\GTA6\GTA6 Xbox"):
        if is_game(p):
            return os.path.abspath(p)
    say()
    say("Where is the game? It is the folder that holds packs.rpf and game_scarlett_master.exe.")
    while True:
        p = a_folder(ask("Drag that folder (or packs.rpf) into this window and press Enter: "))
        if is_game(p):
            remember("game", os.path.abspath(p))
            return os.path.abspath(p)
        if not p:
            raise Stop("The game's folder is needed: the characters are built with parts of its own files.")
        say("  packs.rpf and game_scarlett_master.exe are not both in that folder.")


def game_version(game):
    for name in ("appxmanifest.xml", "MicrosoftGame.Config"):
        try:
            with open(os.path.join(game, name), encoding="utf-8-sig", errors="replace") as f:
                m = re.search(r'<Identity\b[^>]*\bVersion="([^"]+)"', f.read())
            if m:
                return m[1]
        except OSError:
            pass
    return None


def find_vodka():
    places = [settings().get("vodka"), os.environ.get("CHARACTERSWAP_VODKA"), *launcher()[1],
              os.path.join(os.environ.get("LOCALAPPDATA", ""), "VODKA")]
    for sure in (True, False):  # a folder with vodka.exe before one that only has a mods folder
        for p in places:
            if is_vodka(p) and (not sure or os.path.isfile(os.path.join(p, "vodka.exe"))):
                return os.path.abspath(p)
    say()
    say("Where is VODKA? It is the folder that holds vodka.exe (its \"mods\" folder is in it).")
    while True:
        p = a_folder(ask("Drag that folder (or vodka.exe) into this window and press Enter, or just Enter to skip: "))
        if not p:
            return None
        if os.path.basename(p).lower() == "mods" and is_vodka(os.path.dirname(p)):
            p = os.path.dirname(p)
        if is_vodka(p):
            remember("vodka", os.path.abspath(p))
            return os.path.abspath(p)
        say("  There is no vodka.exe and no mods folder in that folder.")


def running():
    try:
        out = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, creationflags=QUIET, timeout=60).stdout.decode(errors="replace").lower()
    except (OSError, subprocess.SubprocessError):
        return False
    return any(f'"{p}"' in out for p in ("vodka.exe", "game_scarlett_master.exe"))


# ---------- converting ----------

def already(name, sha):
    try:
        with open(DONE, encoding="utf-8") as f:
            was = json.load(f).get(name)
    except (OSError, ValueError):
        return False
    path = os.path.join(OUT, name + ".character")
    return bool(was) and was.get("vrm") == sha and was.get("kit") == VERSION and os.path.isfile(path) and was.get("file") == sha256(path)


def note_done(name, sha):
    try:
        with open(DONE, encoding="utf-8") as f:
            done = json.load(f)
    except (OSError, ValueError):
        done = {}
    done[name] = {"vrm": sha, "kit": VERSION, "file": sha256(os.path.join(OUT, name + ".character"))}
    with open(DONE, "w", encoding="utf-8") as f:
        json.dump(done, f, indent=1)


def last_line(out):
    lines = [x.strip() for x in out.splitlines() if x.strip()]
    return lines[-1][-300:] if lines else "no reason given"


def convert(name, key, vrm, numbers, blender, game):
    """One model, in four steps. Raises Stop with the reason when one fails."""
    folder = os.path.join(WORK, "models", key)
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    source, plain, fitted = (os.path.join(folder, f) for f in ("source.glb", "plain.glb", "fitted.glb"))
    python = [sys.executable, "-X", "utf8"]

    say("  1 of 4  Blender reads the model and makes it fit the game's rules")
    code, out = run([blender, "-b", "--factory-startup", "--python-exit-code", "1", "--python", os.path.join(STEPS, "1_export.py"),
                     "--", vrm, folder, *numbers])
    if code or not os.path.isfile(source):
        raise Stop("Blender could not make the model ready: " + last_line(out))

    say("  2 of 4  putting her on the game's skeleton")
    with open(os.path.join(folder, "height.txt"), encoding="utf-8") as f:
        height = f.read().strip()
    code, out = run([NODE, os.path.join(STEPS, "2_fit.mjs"), source, plain, height])
    if code or not os.path.isfile(plain):
        raise Stop("The fit to the skeleton failed: " + last_line(out))
    points = sum(int(m) for m in re.findall(r"(\d+) points\s*$", out, re.M))
    if points > POINTS:
        raise Stop(f"The model has {points:,} points after fitting, and the game takes {POINTS:,}. "
                   "This pack is probably a newer version than the one this tool was made for.")

    say("  3 of 4  textures")
    code, out = run([*python, os.path.join(STEPS, "3_textures.py"), plain, folder, fitted])
    if code or not os.path.isfile(fitted):
        raise Stop("The textures could not be put in: " + last_line(out))

    say("  4 of 4  building the game's files (the longest step)")
    target = os.path.join(OUT, name + ".character")
    env = {**os.environ, "CHARACTERSWAP_GAME": game, "CHARACTERSWAP_VODKA": os.path.join(WORK, "vodka"),
           "CHARACTERSWAP_WORK": os.path.join(WORK, "installer")}
    os.makedirs(os.path.join(WORK, "vodka", "mods"), exist_ok=True)
    code, out = run([*python, os.path.join(VICEPED, "tools", "characters", "make.py"), fitted, "--name", name, "--out", target], env=env)
    result = {}
    for line in out.splitlines():
        try:
            line = json.loads(line)
        except ValueError:
            continue
        if isinstance(line, dict):
            result.update({k: v for k, v in line.items() if k in ("error", "done", "size")})
    if code or result.get("error") or result.get("done") != "character" or not os.path.isfile(target):
        raise Stop(result.get("error") or "The game's files could not be built: " + last_line(out))
    shutil.rmtree(folder, ignore_errors=True)
    return target


# ---------- into the game ----------

def about(path):
    """A .character file's description, or {} when it isn't one."""
    try:
        with open(path, "rb") as f:
            head = f.read(16)
            if head[:8] != b"GTA6CHAR":
                return {}
            return json.loads(f.read(min(struct.unpack_from("<I", head, 12)[0], 1 << 20)))
    except (OSError, ValueError, struct.error):
        return {}


def same(a, b):
    try:
        return os.path.getsize(a) == os.path.getsize(b) and sha256(a) == sha256(b)
    except OSError:
        return False


def put(src, dst, backup):
    """Copy SRC to DST. What was at DST and differs is kept in BACKUP. Returns "new", "updated" or "same"."""
    if same(src, dst):
        return "same"
    was = os.path.exists(dst)
    if was:
        os.makedirs(backup, exist_ok=True)
        shutil.copy2(dst, os.path.join(backup, os.path.basename(dst)))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copyfile(src, dst + ".new")
    os.replace(dst + ".new", dst)
    return "updated" if was else "new"


def install(vodka, files):
    mods = os.path.join(vodka, "mods")
    folder = os.path.join(mods, "Custom Characters")
    backup = os.path.join(OUT, "replaced " + time.strftime("%Y-%m-%d %H.%M.%S"))
    while running():
        ask("The game or VODKA is running. Close it, then press Enter. ")
        if NOBODY:
            raise Stop("The game or VODKA is running, so nothing was put in. Close it and run this again.")
    os.makedirs(folder, exist_ok=True)
    there = {about(os.path.join(folder, f)).get("id"): f for f in os.listdir(folder) if f.lower().endswith(".character")}
    for path in files:
        name = there.get(about(path).get("id")) or os.path.basename(path)  # over the one with the same id, whatever its name
        say(f"  {name}: {put(path, os.path.join(folder, name), backup)}")
    # the loader that puts the characters into the game's files at each start
    for src, dst, what in ((LOADER, os.path.join(folder, "loader", "CustomCharacters.exe"), "the characters' loader"),
                           (STARTER, os.path.join(mods, "CustomCharacters.dll"), "its starter"),
                           (MOD_LOADER, os.path.join(mods, "vicerpf_mods.dll"), "the changed-files loader")):
        if not os.path.exists(dst):
            put(src, dst, backup)
            say(f"  {os.path.basename(dst)} ({what}): new")
        elif not same(src, dst):
            say(f"  {os.path.basename(dst)} ({what}): yours is another version and was kept")
    # the mod that lets Lucia play as them
    other = [m for m in ("protagonist-swap.dll", "mandy-love.dll", "mandy-love.asi") if os.path.exists(os.path.join(mods, m))]
    if other:
        say(f"  pekora-love.dll was NOT put in: {other[0]} is in the mods folder, and only one swap mod can be used.")
        say("  Take that one out and run this again to play as her.")
    else:
        say(f"  pekora-love.dll (the mod): {put(MOD, os.path.join(mods, 'pekora-love.dll'), backup)}")
    if os.path.isdir(backup):
        say(f"  What was replaced is kept in: {backup}")
    if not any(os.path.isfile(os.path.join(p, "ViceHook.dll")) for p in (vodka, mods)):
        say()
        say("  NOTE: ViceHook.dll is not in VODKA's folder or its mods folder. VODKA needs ViceHook (0.9.0 or newer)")
        say("  to load mods: https://github.com/0x000NULL/vicehook/releases")
    return mods


# ---------- all of it ----------

def main():
    args = sys.argv[1:]
    again, no_install, sure = "--again" in args, "--no-install" in args, "--yes" in args
    folders = [a for a in args if not a.startswith("--")]
    packs = a_folder(folders[0]) if folders else PACKS
    os.makedirs(WORK, exist_ok=True)
    os.makedirs(PACKS, exist_ok=True)
    log(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')}  Mega Idol Converter {VERSION}")
    say(f"Mega Idol Converter {VERSION}")
    say("3D model & outfit: darlin(TM) / Wonderverse. This tool holds none of their files: it changes your own copies.")
    say()

    say(f"Looking for the packs in: {packs}")
    found = find_models(packs) if os.path.isdir(packs) else {}
    todo = []
    for name, key, file, sha, numbers, pack in MODELS:
        if key not in found:
            say(f"  {name:14} not here ({file}, from {pack})")
            continue
        mine = sha256(found[key])
        say(f"  {name:14} found" + ("" if mine == sha else "  (another version than this tool was made with: it may not convert)"))
        todo.append((name, key, found[key], mine, numbers))
    if not todo:
        say()
        say("No model was found. Put the packs you downloaded into that folder, as the .zip files they came as or")
        say("unpacked, and run this again. \"READ ME.txt\" says where the packs come from.")
        rest = other_archives(packs) if os.path.isdir(packs) else []
        if rest:
            say(f"({rest[0]} is not a .zip: unpack it first, into the same folder.)")
        return 1

    skip = [t for t in todo if not again and already(t[0], t[3])]
    work = [t for t in todo if t not in skip]
    files, failed = [os.path.join(OUT, t[0] + ".character") for t in skip], []
    for t in skip:
        say(f"  {t[0]:14} is converted already (run with --again to do it once more)")
    if work:
        version, blender = find_blender()
        say(f"Blender {'.'.join(map(str, version))}: {blender}")
        game = find_game()
        say(f"The game: {game}")
        gv = game_version(game)
        if gv and gv != GAME_VERSION:
            say(f"  NOTE: this is version {gv}. The tools were made for {GAME_VERSION} and may stop with an error.")
        for i, (name, key, vrm, sha, numbers) in enumerate(work, 1):
            say()
            say(f"=== {name}  ({i} of {len(work)})")
            start = time.time()
            try:
                files.append(convert(name, key, vrm, numbers, blender, game))
                note_done(name, sha)
                say(f"  done in {time.time() - start:.0f} s: Converted\\{name}.character")
            except Stop as e:
                failed.append(name)
                say(f"  FAILED: {e}")
    shutil.rmtree(os.path.join(WORK, "packs"), ignore_errors=True)

    say()
    say(f"Converted: {len(files)} of {len(todo)}" + (f"   failed: {', '.join(failed)} (details: {LOG})" if failed else ""))
    if not files:
        return 1
    say(f"The .character files are in: {OUT}")
    mods = None
    if not no_install:
        say()
        vodka = find_vodka()
        if vodka and (sure or yes(f"Put them into the game now ({os.path.join(vodka, 'mods')})?")):
            mods = install(vodka, files)
    say()
    if mods:
        say("Ready. Start the game and load a save (use a copy of your save the first time). F5 opens the menu;")
        say("on \"Lucia plays as\", Left and Right go through the characters. A newly picked one shows after a save is loaded.")
    else:
        say("To use them: copy the .character files into VODKA's mods\\Custom Characters, or run this again and answer Y.")
    return 1 if failed else 0


if __name__ == "__main__":
    try:
        code = main()
    except Stop as e:
        say()
        say(f"Stopped: {e}")
        code = 1
    except KeyboardInterrupt:
        print("\nStopped.")
        code = 1
    except Exception as e:  # noqa: BLE001  say it, and keep the details
        import traceback
        log(traceback.format_exc())
        print(f"\nSomething went wrong ({type(e).__name__}: {e}). The details are in {LOG}")
        code = 1
    sys.exit(code)
