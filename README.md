# Mega Idol Converter

Play GTA VI as your idol. Mega Idol Converter turns idol 3D model packs that **you** download into characters for the
game, so that Lucia can play as them. Put the packs in a folder, double-click one file, done.

**[Download the latest version](https://github.com/alphacasualtv/mega-idol-converter/releases/latest)**
(`Mega.Idol.Converter.1.0.zip`, 64 MB)

No models and no game files are in this project. The converter changes your own copies, on your own PC, and nothing
leaves your computer.

## Models it knows

| In the game | File in the pack | Pack |
| --- | --- | --- |
| Pippa | `Pippa.vrm` | 1 · Pipkin Pippa v1.5 (base model) |
| Pippa Nurse | `RabbitNursePippa.vrm` | 2 · Rabbit Nurse + Bunny Barrage Pippa v1.0 |
| Pippa Barrage | `BunnyBarragePippa.vrm` | 2 · Rabbit Nurse + Bunny Barrage Pippa v1.0 |
| Pippa Sweater | `BunnySweaterPippa.vrm` | 4 · Bunny Sweater Pippa v1.1 |

These are the open Pipkin Pippa packs, 3D model & outfit by darlin™ / Wonderverse. The download links are in darlin's
release posts: [Bunny Barrage](https://x.com/darlin_ai/status/2118928015292076290),
[Rabbit Nurse](https://x.com/darlin_ai/status/2121587240732340588),
[Bunny Sweater](https://x.com/darlin_ai/status/2125982936210305208).
You do not need all of them: the converter does the ones it finds. A newer version of a pack may not convert.

## What you need

- Windows 10 or 11, 64-bit.
- Your own copy of GTA VI for Xbox Series, version **1.0.2.1**, running on [VODKA](https://github.com/skuza-oss/vodka).
  Start the game with it once before adding mods.
- [ViceHook](https://github.com/0x000NULL/vicehook/releases) 0.9.0 or newer in VODKA. It loads mods.
- The model packs.
- Blender 5. If you do not have it, the converter offers to download a copy for itself (406 MB, free).

Python and everything else it uses are inside the zip. Nothing is installed in Windows.

## How to use it

1. Download the zip from [Releases](https://github.com/alphacasualtv/mega-idol-converter/releases/latest) and unpack the
   whole folder somewhere (not inside the game's folder).
2. Put the packs into the folder `Put model packs here`. The `.zip` files as you downloaded them are fine, and so are
   unpacked folders. Unpack `.rar` or `.7z` first.
3. Double-click `Mega Idol Converter.bat`.
   - It finds Blender, the game and VODKA by itself. When it cannot, it asks: drag the folder into the window and press Enter.
   - Each model takes about a minute.
4. At the end it asks whether to put them into the game. Close the game first, then answer `Y`.
5. Start the game and load a save (use a copy of your save the first time). **F5** opens the menu. On **Lucia plays as**,
   Left and Right go through Lucia herself and every character. A newly picked one shows after a save is loaded.

The finished files are in the folder `Converted`, one `.character` file per model. Answering `N` at step 4 leaves the
game alone, and you can copy them into VODKA's `mods\Custom Characters` yourself.
Running it again converts only what is new.

## What it puts into the game

Only when you answer `Y`, and only into VODKA's `mods` folder. The game's own files are only read.

| File | What it is |
| --- | --- |
| `mods\Custom Characters\<name>.character` | the characters |
| `mods\Custom Characters\loader\` | their loader, from VicePeds, if it is not there |
| `mods\CustomCharacters.dll` | starts that loader, if it is not there |
| `mods\vicerpf_mods.dll` | lets the game open changed files, if it is not there |
| `mods\pekora-love.dll` | the mod: Lucia plays as a character. Not put in beside another swap mod |

A file of yours that it replaces is copied to `Converted\replaced <date>` first.

## What to expect

- Story, voice, missions and fights stay Lucia's.
- Faces do not move, and ears, hair, braids and skirts have no physics of their own.
- The game's wardrobe does not fit them and is off.
- The game draws nothing see-through: the parts of the models that were are cut along their outline or left out.
- Pippa (the first pack) has no finger bones, so her hands stay open. The other three have them.
- Pippa Barrage's gun turrets are part of her body: they do not move, and stick out through doors and car seats.
- The textures are painted without light and shade. The game lights them itself, so they look flatter or shinier than
  in the packs.

## Taking it out again

One character: with the game closed, delete her `.character` file from `mods\Custom Characters` and start the game once.

All of it: delete `pekora-love.dll`, `pekora-love.ini`, `pekora-love.log` and the `.character` files from `mods`, and
start the game once. Then `CustomCharacters.dll`, `vicerpf_mods.dll` and the `Custom Characters` folder can go too, if
no other mod uses them.

## When something goes wrong

`Converted\log.txt` holds everything the tools said. It has your folder names in it, and so your Windows user name:
look through it before you post it in an issue.

| What you see | What to do |
| --- | --- |
| A model is "not here" | The converter looks for the file names in the table above. Put the pack's `.zip`, or its unpacked folder, into `Put model packs here` |
| "another version than this tool was made with" | The pack was updated after this converter. It tries anyway |
| The game's files step fails | The game must be version 1.0.2.1, and whole (`packs.rpf` is about 4.8 GB) |
| Nothing shows in the game | Is ViceHook in VODKA? `mods\pekora-love.log` says what the mod did |
| It found the wrong Blender, game or VODKA | Delete `tools\settings.json` and it asks again |

## How it works

For each model the converter runs four steps:

1. **Blender** reads the `.vrm` and makes it fit the game's rules: faces the texture shows only part of are cut along
   their outline, hair follows the head, single-layer cloth gets a back, and the big texture sheet is cut into pieces
   the game takes (`converter/tools/steps/1_export.py`).
2. The model is put on the game's skeleton with the fitting code of the VicePeds importer (`2_fit.mjs`).
3. The textures are put back in (`3_textures.py`).
4. The VicePeds character tools build the game's own file formats, using parts of your game's files, and pack them into
   one `.character` file (`converter/tools/viceped`).

`converter/tools/convert.py` runs all of it. `mod/` is the source of Pekora Love, the mod that lets Lucia play as a
character. [BUILDING.md](BUILDING.md) says how the release zip is put together.

## Credits and licences

- **Pippa**: 3D model & outfit by darlin™ / Wonderverse. Pipkin Pippa is a character of Phase Connect. The packs have
  terms of their own, which apply to what you make with them: read the README in each pack.
- **The character tools**: [VicePeds](https://github.com/FrosttysBots/VicePeds) by FrosttysBots, MIT, with ViceHook and
  vicerpf by Ethan Aldrich. Two values are changed here: the triangle limits in `tools/zdd/build.py`, and the shading
  map in `tools/characters/outfit.py`.
- **Pekora Love** (`mod/`): changed from the Protagonist Swap Mod alpha 2.2 by Sweet-Victory, after the pattern of
  Mandy Love by Cosatal.
- The release zip also carries Python, Pillow, Node.js and three.js. Their licences are in `converter/tools/licences`.

This project is GPL-3.0-or-later, see [LICENSE](LICENSE). The parts from VicePeds keep their MIT licence.

Not made by, or connected with, Rockstar Games, Take-Two, Phase Connect, Wonderverse or darlin.
