"""Brings the folder "Mega Idol Converter" up to date with this project and zips it for sharing: python pack-converter.py
Writes "Mega Idol Converter <version>.zip" beside it.

Copied in again from the project each time: the three steps, the VicePeds scripts and built tools, the mod and its source.
Not touched: tools/python (the embeddable Python 3.13 with Pillow), tools/node, tools/licences, convert.py, the .bat, READ ME.txt.
Left out of the zip: everything a run of the tool makes (the converted characters, the log, its settings, its work folder,
a downloaded Blender) and whatever lies in "Put model packs here", so that no model, no game file and no folder name of
this computer goes along."""
import os
import re
import shutil
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(HERE, "Mega Idol Converter")
V, T = "viceped-src/", "tools/viceped/"
COPIES = [("character/pippa_1_export.py", "tools/steps/1_export.py"), ("build/fit.mjs", "tools/steps/2_fit.mjs"),
          ("character/3_textures.py", "tools/steps/3_textures.py"), ("mod/target/release/pekora_love.dll", "tools/mod/pekora-love.dll")]
COPIES += [(f"{V}tools/zdd/{f}.py", f"{T}tools/zdd/{f}.py") for f in
           "atlas build gltf install reduce skeleton solid_body wardrobe writer zdd eye_probe".split()]
COPIES += [(f"{V}tools/characters/{f}.py", f"{T}tools/characters/{f}.py") for f in "make outfit store hashes".split()]
COPIES += [(V + f, T + f) for f in (
    "tools/data/names.txt", "tools/data/kits.json", "importer/data/skeleton_male.json", "importer/data/skeleton_female.json",
    "external/vicerpf/target/release/vicerpf.exe", "external/vicerpf-carve/target/release/vicerpf.exe",
    "tools/characters/loader/target/release/CustomCharacters.exe", "build/Release/CustomCharacters.dll",
    "build/modloader/Release/vicerpf_mods.dll")]
SKIP_FOLDERS = ("Converted", "tools/work", "tools/blender")
SKIP_FILES = ("tools/settings.json",)
PACKS, NOTE = "Put model packs here", "What goes here.txt"


def same(a, b):
    try:
        with open(a, "rb") as f, open(b, "rb") as g:
            return f.read() == g.read()
    except OSError:
        return False


for src, dst in COPIES:
    src, dst = os.path.join(HERE, src), os.path.join(KIT, dst)
    if not same(src, dst):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)
        print("brought up to date:", os.path.relpath(dst, KIT))
with zipfile.ZipFile(os.path.join(KIT, "tools", "mod", "source.zip"), "w", zipfile.ZIP_DEFLATED) as z:  # the GPL asks for it
    for f in ("Cargo.toml", "Cargo.lock", "build.rs", "winmm.def"):
        z.write(os.path.join(HERE, "mod", f), "pekora-love/" + f)
    for f in sorted(os.listdir(os.path.join(HERE, "mod", "src"))):
        z.write(os.path.join(HERE, "mod", "src", f), "pekora-love/src/" + f)
    z.write(os.path.join(HERE, "LICENSE"), "pekora-love/LICENSE")

with open(os.path.join(KIT, "tools", "convert.py"), encoding="utf-8") as f:
    VERSION = re.search(r'^VERSION = "([^"]+)"', f.read(), re.M)[1]
OUT = os.path.join(HERE, f"Mega Idol Converter {VERSION}.zip")
count = size = 0
with zipfile.ZipFile(OUT + ".part", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for folder, folders, files in os.walk(KIT):
        rel = os.path.relpath(folder, KIT).replace("\\", "/")
        rel = "" if rel == "." else rel
        folders[:] = sorted(d for d in folders if d != "__pycache__" and f"{rel}/{d}".lstrip("/") not in SKIP_FOLDERS)
        for f in sorted(files):
            name = f"{rel}/{f}".lstrip("/")
            if name in SKIP_FILES or (rel.split("/")[0] == PACKS and name != f"{PACKS}/{NOTE}"):
                continue
            z.write(os.path.join(folder, f), "Mega Idol Converter/" + name)
            count += 1
            size += os.path.getsize(os.path.join(folder, f))
os.replace(OUT + ".part", OUT)
print(f"{OUT}: {count} files, {size >> 20} MB, zipped {os.path.getsize(OUT) >> 20} MB")
