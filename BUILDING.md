# How the release zip is put together

To use the converter, download the zip from
[Releases](https://github.com/alphacasualtv/mega-idol-converter/releases/latest). This page is for people who want to
build it themselves or change it.

The repository holds the converter's own text files and the mod's source. A clone does not run by itself: the programs
and the large data below are only in the release's zip, where they sit in the same folders.

| In the zip | Where it comes from |
| --- | --- |
| `tools/python/` | The Python 3.13.17 embeddable package for Windows x64 from python.org, with `Lib\site-packages` added to `python313._pth` |
| `tools/python/Lib/site-packages/` | The Pillow 13.0.0 wheel (cp313, win_amd64), unpacked |
| `tools/node/node.exe` | Node.js 24.14.0 for Windows x64 from nodejs.org |
| `tools/viceped/external/vicerpf/target/release/vicerpf.exe` | [vicerpf](https://github.com/0x000NULL/vicerpf) with VicePeds' `patches/vicerpf.patch`, built by VicePeds' `tools/build.ps1` |
| `tools/viceped/external/vicerpf-carve/target/release/vicerpf.exe` | the same with `patches/vicerpf-carve.patch` |
| `tools/viceped/tools/characters/loader/target/release/CustomCharacters.exe` | VicePeds' `tools/characters/loader` (Rust) |
| `tools/viceped/build/Release/CustomCharacters.dll`, `tools/viceped/build/modloader/Release/vicerpf_mods.dll` | VicePeds' CMake targets |
| `tools/viceped/tools/data/names.txt` | VicePeds' `tools/data/names.txt` (30 MB) |
| `tools/mod/pekora-love.dll` | `cargo build --release --locked` in `mod/` (Rust 1.92 or newer), renamed from `pekora_love.dll` |
| `tools/mod/source.zip` | `mod/` and `LICENSE`, zipped |

[VicePeds](https://github.com/FrosttysBots/VicePeds) is built from its source with `building/build-tools.ps1`, which
runs its `tools/build.ps1` without the importer's window. Two values in its scripts are changed, and the changed files
are the ones in `converter/tools/viceped`:

- `tools/zdd/build.py`: the triangle limits are 50000, 24000 and 7000.
- `tools/characters/outfit.py`: the shading map is the even `0c1580dac28d1bf8` instead of Jason's shirt's, whose
  creases showed on the models as dirt.

`converter/tools/steps/2_fit.mjs` is `building/2_fit.mjs` bundled with esbuild, together with three.js and the
`src` folder of the VicePeds importer (the `@viceped/...` paths).

`building/pack-converter.py` and `building/sync-repo.py` are the two scripts that make the zip and fill this
repository. They expect the layout of the working project they come from (the VicePeds source in `viceped-src`, the
steps in `character`, the kit in `Mega Idol Converter`), so read them as a description more than as something to run here.

## Adding a model

`converter/tools/convert.py` has the list `MODELS`: the name in the game, the file to look for in the pack, its
SHA-256, and the two numbers step 1 takes (the most triangles, and how many half-shown faces are cut up). The game's
limits are 50,000 triangles, 32,766 points and one 2048 texture sheet a character. `1_export.py` is written for the
Pippa models: its hair bone names, texture windows and head height are theirs, so another model needs its own step 1.
