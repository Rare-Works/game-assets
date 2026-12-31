# You make art? Get it into the tool

People ask their AI agent for "a wooden barrel" or "a top-down knight", and it searches the sources in this tool. Yours can be one of them.

## Two ways in
| | **As a source of its own** | **In our asset pack** |
|---|---|---|
| Where the files live | In your own GitHub repo. We don't copy them; the tool reads them there | In [super-rare-asset-pack](https://github.com/Rare-Works/super-rare-asset-pack), our repo with packs by many makers |
| Good for | A repo you keep adding to, or a big collection | A pack that is finished, or art that is only on itch.io or your own site |
| Who does the work | You name and sort the files | Send a link and we do it, or send a pull request with your pack |
| Licenses | CC0, CC-BY 4.0 or OGA-BY 3.0 | CC0 or CC-BY 4.0 |
| Files | GLB, glTF, FBX, OBJ, PNG, WebP, JPG, SVG, OGG, WAV, FLAC, MP3, TTF, OTF | [Its own list](https://github.com/Rare-Works/super-rare-asset-pack/blob/main/CONTRIBUTING.md): models as GLB, pictures as PNG, sounds as WAV or OGG |
| Something new or changed | Change your repo and tell us | Tell us or send a pull request. We also check the packs' itch.io pages once a week |
| How to send it | [This form](https://github.com/Rare-Works/game-assets/issues/new?template=art.yml) | [This form](https://github.com/Rare-Works/super-rare-asset-pack/issues/new?template=pack.yml) |

Not sure? Send it either way, and we'll say which fits. Please don't send the same art both ways: people would find it twice.

**Your art stays yours, both ways.** The tool names you in the game's `ASSET_CREDITS.md` and links to your page. The rest of this page is about a source of its own; most of it helps in the pack too.

## What it takes
1. **You made it**, or everyone who did agrees. No parts from other packs, and nothing from a known game, film or brand.
2. **A license the tool accepts:** CC0, or CC-BY 4.0 or OGA-BY 3.0 if you want to be credited. Not the ones with NC (non-commercial), SA (share-alike) or ND (no changes).
3. **A public GitHub repo** with the files in it. Only have it on itch.io or your own site? Then [the asset pack](https://github.com/Rare-Works/super-rare-asset-pack/issues/new?template=pack.yml) is the way.
4. **Made with AI?** That's fine, but say so. It is marked, and people can leave it out.

## The license file
Put a file called `LICENSE` at the top of the repo, with one license in it. For CC0, GitHub fills it in for you: **Add file > Create new file**, name it `LICENSE`, press **Choose a license template** and pick **Creative Commons Zero**. For CC-BY, this is enough:
```
The art in this repo is by YOUR NAME, licensed under CC BY 4.0: https://creativecommons.org/licenses/by/4.0/
```
Name the version. The tool refuses anything unclear, and also a file that names two licenses. Is there code under another license in the repo? A repo with only the art is the easiest.

## Names decide whether it is found
People search with plain words, and the tool looks at the names of your files and folders.

| Do | Not | Why |
|---|---|---|
| `wooden-barrel-broken.png` | `brl_02_fin.png` | Someone types "barrel" |
| `golem-stone.png` | `golemstone.png` | Words that are stuck together count for less, and short ones like `oak` in `oaktree` are missed |
| `characters/knight/walk-down.png` | `new folder/2.png` | The folder's name counts too |
| `forest-tileset.png` | `forest1.png` | `tileset`, `tilemap` or `tilesheet` in the name makes it a tileset |
| `ui/button-red.png`, `backgrounds/hills.png` | `misc/hills.png` | Those folders say what is in them |

Files whose name starts with `preview`, `sample` or `mockup`, and folders called `previews` or `samples`, are left out. That's the place for your cover pictures.

## The files
- **3D models:** GLB is best. glTF, FBX and OBJ work too. Not only a `.blend`. A picture beside the model with the same name and `_thumbnail`, like `barrel.glb` and `barrel_thumbnail.png`, is shown to people who choose.
- **Pictures:** PNG, WebP, JPG or SVG, with a see-through background. Pixel art at its real size, not made 2 or 4 times bigger. A still GIF becomes a PNG. A moving GIF gives the game a sprite sheet (`sheet.png`) and a list of frames (`sheet.json`) with each frame’s position and duration in milliseconds.
- **Sprite sheets:** every frame the same size, without words or lines between them. Is there a frame list from your editor? Put it beside the sheet with the same name: `knight.png` and `knight.json`.
- **Surfaces:** say in each name which map it is: `oak_color.png`, `oak_normal.png`, `oak_roughness.png`, `oak_height.png`.
- **Characters:** name the animations by what they do (`walk`, `attack`, `die`). People can ask for a character by its moves, and those names are what the tool reads. For a game seen from above, include walking up, down and sideways.
- **Sounds:** OGG, WAV, FLAC or MP3, one sound in each file. FLAC becomes 16-bit WAV with the original channels and sample rate unless the game asks for MP3.
- **Fonts:** TTF or OTF.
- Keep the files themselves in the repo: the tool doesn't open zips there, and can't read files kept in Git LFS.

## Say what it is
A file doesn't tell what it looks like, so write this in your README, and in the form below:

- **Look:** pixel, lowpoly, realistic or painted
- **View:** 3d, topdown, side, isometric or front
- **Tile size**, for pixel art on a grid: 16, 32, ...
- **What is in it**, in the words people would type: medieval, village, house, fence, well

## Try it first
Is it CC0? Then you don't have to wait for us. Ask an agent that has the tool: "Add the GitHub repo `you/your-art` to game-assets, then search it for a barrel." It says at once whether the license is read and what it found. That only changes your own computer.

## Send it
**[Fill in this short form](https://github.com/Rare-Works/game-assets/issues/new?template=art.yml).** You need a GitHub account, and don't have to write any code. Questions first? [Ask on Discord](https://discord.gg/zXRcxpPqpP).

A person looks at every pack before it goes in. If something is missing, we say what. Once it is in, everyone gets it with the next version. The tool keeps to the version of your repo we looked at, so tell us in the same issue when you have added more.

Changed your mind? Say so there, and we take it out of the search. A license you already gave can't be taken back from people who have the files.
