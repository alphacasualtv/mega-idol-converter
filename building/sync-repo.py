"""Copies what the GitHub repository holds from this project into ..\\mega-idol-converter: python sync-repo.py
Run pack-converter.py first. Then commit and push there, and attach "Mega Idol Converter <version>.zip" to a release.

The repository holds the converter's own text files and the mod's source. Programs and large data (Python, Node, the
built VicePeds tools, names.txt, the mod's .dll) are only in the release's zip. README.md, BUILDING.md, .gitignore and
.gitattributes are written in the repository itself and not touched here."""
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(HERE, "Mega Idol Converter")
REPO = os.path.normpath(os.path.join(HERE, "..", "mega-idol-converter"))
SKIP_FOLDERS = ("Converted", "tools/work", "tools/blender", "tools/python", "tools/node", "tools/mod")
SKIP_ENDS = (".exe", ".dll", ".pyc")
SKIP_FILES = ("tools/settings.json", "tools/viceped/tools/data/names.txt")
PACKS, NOTE = "Put model packs here", "What goes here.txt"

for folder in ("converter", "mod", "building"):
    shutil.rmtree(os.path.join(REPO, folder), ignore_errors=True)
count = 0
for folder, folders, files in os.walk(KIT):
    rel = os.path.relpath(folder, KIT).replace("\\", "/")
    rel = "" if rel == "." else rel
    folders[:] = [d for d in folders if d != "__pycache__" and f"{rel}/{d}".lstrip("/") not in SKIP_FOLDERS]
    for f in files:
        name = f"{rel}/{f}".lstrip("/")
        if name in SKIP_FILES or name.lower().endswith(SKIP_ENDS) or (rel.split("/")[0] == PACKS and name != f"{PACKS}/{NOTE}"):
            continue
        to = os.path.join(REPO, "converter", *name.split("/"))
        os.makedirs(os.path.dirname(to), exist_ok=True)
        shutil.copyfile(os.path.join(folder, f), to)
        count += 1
for f in ("Cargo.toml", "Cargo.lock", "build.rs", "winmm.def"):
    os.makedirs(os.path.join(REPO, "mod"), exist_ok=True)
    shutil.copyfile(os.path.join(HERE, "mod", f), os.path.join(REPO, "mod", f))
shutil.copytree(os.path.join(HERE, "mod", "src"), os.path.join(REPO, "mod", "src"))
os.makedirs(os.path.join(REPO, "building"))
for src, dst in (("character/2_fit.mjs", "2_fit.mjs"), ("pack-converter.py", "pack-converter.py"), ("sync-repo.py", "sync-repo.py"),
                 ("build-tools.ps1", "build-tools.ps1")):
    shutil.copyfile(os.path.join(HERE, src), os.path.join(REPO, "building", dst))
shutil.copyfile(os.path.join(HERE, "LICENSE"), os.path.join(REPO, "LICENSE"))
print(f"{REPO}: {count} converter files, the mod's source, the building notes' files")
