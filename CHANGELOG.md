# Changelog
Version numbers follow [Semantic Versioning](https://semver.org): while it starts with 0, the middle number goes up for new features and the last one for fixes.

## 0.103.0 - 2026-12-31
### Added
- `asset_finalize` looks at the shape of a final model and says what is wrong with it (#342): faces that point inward, so you look right through that side, small holes, and faces twice in one place. `repair=true` mends that in the game's copy, with the user's yes; their own file stays as it is. Textures, bones and moves are kept. It says only what somebody would see from outside, and leaves linings and drawn outlines alone. It doesn't build the mesh anew: that would lose the textures and bones.

## 0.102.0 - 2026-12-31
### Added
- A still person gets a skeleton too, not only a still animal (#341): `asset_place(..., moves="mesh2motion:people-locomotion")` on a knight, zombie or goblin that comes without one makes it walk. It has to stand on two separate legs with its arms away from its body. A robe down to the ground, arms against the body or a base under the feet: it says so and changes nothing. `asset_preview` says beforehand whether it can work. Capes, long coats and things held in the hand can bend along, so look at each clip.

## 0.101.0 - 2026-12-31
### Added
- New source `cgbookcase`: 572 CC0 textures made from photos by Dorian Zgraggen of cgbookcase.com. Walls, wood, stone, metal, cloth, bark, roads and their markings, single leaves, fingerprints and stains, at 1k or 2k (#339). They come from a checked copy in our own open repo, and each result says whether it repeats as a surface.
### Changed
- The Pixel Grove sprites are read from our [asset pack](https://github.com/Rare-Works/super-rare-asset-pack) instead of a repo of their own (#340). They are the same files with the same ids. Version 0.100.0 and older read the old repo, which stays up until January 31, 2027.

## 0.100.0 - 2026-12-31
### Added
- Skies as six square pictures: `asset_place(..., format="cube")` (#337). Roblox takes a sky no other way. The six are named after the fields of the Sky object in Roblox, the 6 Sided skybox in Unity, or the order three.js loads them in, and turned so the edges meet there. It works with skies from Poly Haven, ambientCG and the light maps, up to 1024 pixels a side. The wide file stays the default: only that one holds real light.

## 0.99.0 - 2026-12-31
### Added
- 87 packs that 68 makers gave away on itch.io (`superrare`, #335), from our own new repo [super-rare-asset-pack](https://github.com/Rare-Works/super-rare-asset-pack): over 900 models, 3,300 pictures and 700 sounds. itch.io can't be read by a tool, so we downloaded the packs, checked each license, cleaned them up and wrote down every change. 45 packs are CC0, 42 show when you allow credit (CC-BY 4.0).
### Changed
- The docs show two ways to share your art: as a source of its own, from your repo, or in our asset pack. All nine READMEs say so.

## 0.98.0 - 2026-12-31
### Added
- `asset_search` can leave out sounds and animations by length (`min_seconds`, `max_seconds`) and keep only those that loop (`loop`), #333. Those that don't state it stay in, marked NOT SURE.
- `asset_search` finds characters by their skeleton (`skeleton="person"` or `"animal"`, on four legs) and those whose face can move (`moving_face`), #333. For the sources with most of the rigged characters it knows this beforehand. Of the others it opens the best matches, as `moves` does.
- `asset_preview` says when a character's face can move.

## 0.97.0 - 2026-12-31
### Added
- 158 pieces of CC0 music from freepd.com, a site that closed in 2025 (`freepd`, #331). Songs by two musicians who sell licenses for them elsewhere are left out.
- 2,087 CC0 light maps from BlenderKit, CGEES and Open HDRI (`lightmaps`, #331). They are 1024 x 512 pixels: right for light and reflections, coarse as a sky you look at. The results say so, and sharper ones from other sites come first. They arrive as `.hdr`, which every engine takes as a sky.

## 0.96.0 - 2026-12-31
### Changed
- Pick several cards and send them together (#325). A click on "Use this one" or "Change this" now marks the card, and one button below the cards sends all the marks in one message. Before, every click was its own message, and Claude asked "Allow once" for each of them.

### Fixed
- The cards no longer say "Told the chat" before you agreed to send it. They say that your chat app may ask, and that nothing arrives without a yes (#325).

## 0.95.0 - 2026-12-30
### Added
- `asset_audit(textures=True)` estimates how much graphics memory the textures of a game take, puts the biggest first, and says what each would save at half the size ([how](docs/texture-memory.md), #315). It reads placed pictures and the ones inside GLB models, and changes no files. Built by @DeBrie in #317. Thank you!
- `scene_look(budget=True)` says how far the open scene is over its limits for draw calls and triangles, and ranks what could help: drawing copies together, or the lighter copies and atlases you already have ([how](docs/scene-budgets.md), #316). Set your own limits with `draw_budget` and `triangle_budget` in `project_style`. When something in the scene can't be counted, it says how many things. Built by @DeBrie in #319. Thank you!

## 0.94.0 - 2026-12-30
### Added
- `asset_audit` lists which pieces of a game were made with AI, as their makers say, because stores like Steam ask for it: slots, animations fitted to a character, and files made from placed art (#321).

### Fixed
- The guide that tells agents how to use the tool arrives whole again. It had grown to 7,597 characters, and Claude Code cuts it off at 4,096, so rules like "don't choose a style for the user" and "tell the user about AI-made art" never got there (#321). It is about half as long now, with those rules first. The details moved into the tools they are about, and tests keep every text under the limit.

## 0.93.0 - 2026-12-30
### Added
- New source: HoaKit's free CC0 packs, 1,451 pieces: 453 sounds, 255 textures, 138 pixel effects, icons, button prompts, 144 PS1-style models, parallax backgrounds and interface kits (#318). Results say how long a sound is and whether it loops, and how many frames an effect has.

### Fixed
- `cut="frames"` also reads a list that calls its pieces `parts`, as some interface kits do (#318).

## 0.92.0 - 2026-12-29
### Added
- When a job is done, the agent shows cards of the art it put in the game, each with a "Change this" button. Click it, and the agent shows others for that place and swaps in the one you choose. It doesn't wait for an answer, so you can walk away while it works. In an app that can't show cards you get a picture with numbers. Ask "show me what's in my game" to see it at any time (`asset_preview` with `placed`, #313).

## 0.91.0 - 2026-12-29
### Added
- New source: Horrd (`horrd`), 1,402 very detailed CC0 models in real-world size, all marked AI-made: furniture, kitchens, bathrooms, food, tools, offices, street props, shops and buildings (#307). Their maker, Himashi (@naurunnahansa), offered the API for it. A model is only fetched when it is placed.
- `asset_preview` measures up to 4 models whose maker states no size, and says that it is the size in the file and seldom metres (#309).
- `library_note` with `remove=true` deletes the note on a pack, and `game-assets folder D:/Art --remove` stops searching a folder you added. The packs and folders themselves are never touched (#310).

### Changed
- When a site refuses because it was asked too often and says how long to wait, the tool leaves that kind of file on that site alone until then, also in the next session, and tells how long it takes (#307).
- `asset_place` says in its first line that it takes a whole list in one call, with `slots` (#310).

## 0.90.0 - 2026-12-29
### Removed
- The old tool names `style_pick` and `source_find` (#290), deprecated since 0.86.0. Use `style_option(option=..., pick=true)` and `asset_sources(find=...)`. Agents see the new ones by themselves. Only an old name in your own instructions, scripts or list of allowed tools needs a change.

## 0.89.0 - 2026-12-29
### Added
- Undo a swap (#301): when `asset_place` or `asset_finalize` puts other art in a slot, what was there is kept on your computer, outside the game. `asset_restore(slot="barrel")` shows old and new side by side, and `earlier=1` puts the old one back at its path with its license record and credit line, also final art. The last 5 of each slot are kept, up to 2 GB for all games: placeholders for 90 days, final art without a time limit. `uvx game-assets kept` shows how much that is, and `--clear` deletes it, for one game or for all.
- New source: Poly by Hoze (`hoze`), 4,810 plain low-poly CC0 models in real-world size and one look (#302).
- New source: GameAssets.co (`gameassetsco`), the free CC0 web versions of 114 realistic street props (#302).
- Kids Game UI, 177 soft 3D pictures, icons and letters for children's games, for projects that allow credit (#302).

### Fixed
- A file that its site replaced is fetched again. Before, the copy kept from an earlier download could make placing it fail as damaged (#302).

## 0.88.0 - 2026-12-28
### Added
- A still animal that stands on four legs gets a skeleton when it is placed with `moves` (#294), so a cow, dog, horse or elephant that comes without bones can walk, run, sit and sleep: `moves="mesh2motion:animal-moves"`. The tool makes it from the shape of the model, whichever way that is turned, and the credit line says that a skeleton was made. A model that sits or lies down, doesn't have four separate legs or has more than 100,000 triangles is refused with the reason. Compressed models need glTF Transform to be opened.
- `asset_preview` says for an animal without a skeleton whether it can get one.

### Fixed
- Moves on four-legged animals: each paw that stands is on the ground now, not only the lowest one. Knees bend to one side throughout a clip, and a big head, a low belly or a tail no longer goes through the floor (#294).

## 0.87.0 - 2026-12-28
### Added
- `asset_finalize` without a `path` corrects a wrong credit and leaves the art alone (#292). The maker's name can be put right for any slot, and is then right in every slot with art of that maker from the same page, and in the credit lines. For final art that you described yourself, the license, source and title can be corrected too. A license or page that the tool read at the source can't be changed this way.

### Changed
- Clearer descriptions for agents (#292): when to use `asset_label` and when `library_note`, what `asset_choices` gives, that `asset_atlas` never changes the original model, how `scene_add` puts things at a spot or a texture on what is there, what happens when a repo for `source_add` has another license, and that art taken out with `asset_remove` can be placed again.

## 0.86.0 - 2026-12-28
### Changed
- Picking a look is part of `style_option` now, with `pick=true`, and looking for new places with free art is part of `asset_sources`, with `find="tileset"` (#289). An agent reads the whole list of tools before it starts, and this makes it shorter.

### Deprecated
- ~~`style_pick` and `source_find` still work, say what to use instead, and go away in 0.90.0 (#290).~~ Gone since 0.90.0.

## 0.85.0 - 2026-12-28
### Added
- `moves` also fits clips to animals on four legs (#287): a husky, a cow or a sheep can sit, sleep, bow, trot or graze with the clips of another animal. Legs with one bone or seven, and paws that hang on the root, are fine, and the paws stay on the ground. An animal whose bones have names that say nothing is refused, and so are a person's moves on an animal.
- New source: Mesh2Motion (`mesh2motion`), 38 CC0 models with a skeleton and 333 clips: a fox, dog, panda, horse, birds, dragon, T-Rex, spider, snake, shark and whale, retro people, and sets of clips for people and for animals (#287).
- `asset_preview` says when a model goes on four legs and where to get more moves for it.

## 0.84.0 - 2026-12-27
### Added
- Packs on GitHub that say what each file is are searched by that too, and results show it (#281): SFX Kit (what a sound is like and what it suits), Retro UI Sounds, and OpenKit's props, icons and tiles.
- TextureCan's results are found by the description on each texture's page and show it.
- Quaternius models from Hugging Face list their animations by name.
- Sketchfab results say how big the textures are, and objects from the Cleveland Museum of Art and the Met how big the real thing is.
- Spritefetch's descriptions show once a result's own record is read.
- Short lists (`brief=true`) say how many triangles a model has, how big it is and how long a sound lasts, where the source states it (#285).
- `asset_remove` takes several slots in one call: all of them go, or none (#285).
- `asset_audit` says how big all the art is together and which slots are heaviest, and says so when every slot is named in the code (#285).
- Round, friendly fonts for children's games are found by that, and by the names of well-known ones like Fredoka or Baloo (#285).

### Changed
- Pixel Buildings are called after the building ("thatched cottage winter") instead of only "winter", and are found by their setting, like harbour or fairground.
- The scripts that rebuild the bundled lists share their Hugging Face code, and unused and repeated code is gone (#283).
- `moves` also looks past the first 12 characters, at those whose animations are known without a download (#285).

### Fixed
- "frisbee" is no longer read as a foreign word for "ultimate", nor are 382 other English words, like ember ("human"), chariot ("wagon") and shuttle ("bird"). "frisbee" also looks for flying discs (#285).
- OpenAssets lists over 1,300 packs whose files its site doesn't have, about 37,600 files. They no longer come up (#285).
- `moves="fly"` finds clips called Flying or flyA (#285).
- The same line is no longer repeated for a pack with every drawing in two sizes, or for each model when lighter copies need a program that isn't installed (#285).

## 0.83.0 - 2026-12-27
### Added
- OpenGameArt's packs are found by their tags and by what their makers wrote, not only by title (#281). "inventory" finds 64 of the CC0 packs instead of 7, "chest" 67 instead of 35. A word that only stands in a description counts less than one in the name or the tags. Results show the start of the description.
- Results say more of what their source knows (#281):
  - OpenAssets sounds: length, whether it loops, and the tempo of music.
  - Poly Haven: time of day, weather, season and contrast of a sky, material and condition of models, condition of textures.
  - ambientCG: the real size where it is given, and whether a texture is a scan or made in a program.
  - Grab3D: which parts of a model can move, like a lid or a door.
  - The Cleveland Museum of Art: what the object is made of.
- Sketchfab and Poly Pizza results are also sorted by their categories and descriptions.
- `source_add(remove=true)` takes a GitHub repo you added out of your sources again. Art from it stays in the games that have it.

### Changed
- The texts an agent reads to choose a tool are clearer: when to use which, what to use instead, and what happens in the odd cases. `asset_lod` and `asset_atlas` each say when the other one is the right one.
- `scene_change` refuses `remove` together with a move, instead of quietly ignoring the move.

## 0.82.0 - 2026-12-27
### Added
- AutoSprite's free library as a source, `autosprite` (#267): 13 animated characters, 50 animated items, props, plants and spell effects, and 20 3D models, all CC0 and marked AI-made. A character is one result that lists its other animations and directions, and each result says which frames to play.
- `asset_lod` makes lighter copies of models with WebP pictures or `KHR_materials_specular`. When it refuses a model, it names the extension that is in the way.

### Fixed
- Models with WebP pictures came without them in Unity. They are now turned into PNG when the project uses Unity, Unreal or Roblox. Models placed earlier: place them again with `replace=true`.
- A frame list that writes each frame's numbers without a `frame` part is read.
- After placing a heavy model in a web game, the answer points to `asset_lod` instead of saying the tool can't make it lighter.

## 0.81.0 - 2026-12-27
### Added
- Unreal 5.9 switches to the lighter copies of `asset_lod` too, for still models and for characters ([how](docs/unreal-lod.md), #273). That was the last of the four engines of #247. It is a second, optional plugin that has to be built with C++. Still models with Nanite keep it, unless you ask for a copy without. Built by @DeBrie. Thank you!
- Web: a helper for three.js that draws many copies of the same still prop together, like fence posts or shelves ([how](docs/web-instancing.md), #275). In our test with 13 sets of 40 books the draw calls went from 1,041 to 81, shadows included. Built by @DeBrie in #277. Thank you!
- `asset_lod` says how to set the switching up in an Unreal project (#278).

## 0.80.0 - 2026-12-27
### Added
- Games switch to the lighter copies of `asset_lod` by themselves, and back when the model is close again (#247). All three built by @DeBrie. Thank you!
  - Web: a helper for three.js, by size on screen or by distance ([how](docs/web-lod.md), #270).
  - Godot: a button in the dock, for the model you selected ([how](docs/godot-lod.md), #272).
  - Unity: a menu that makes a normal LOD Group, which you can adjust and undo ([how](docs/unity-lods.md), #271).

  A character keeps its animation going, and taking it out again puts the model back as it was.
- `asset_lod` says how to set that up for the project's engine (#274).

## 0.79.0 - 2026-12-27
### Added
- `fsd50k` finds sounds by what the people who recorded them wrote, and shows it in the results: 27,600 of the 43,361 clips have a line like "A heavy metal gate, slowly closing" (#268). An agent can't hear a sound, but it can read that. Words in it count less than the name and the labels.
- `asset_lod` can check its own work: `quality_check=true` draws the original and the lighter copy side by side in Blender, in several poses and from several sides, and says where they differ most. `retry=true` makes a flagged copy again with more triangles (#246). Optional, and off unless you ask. Built by @DeBrie in #266. Thank you!
- A link for tips, for who wants to: they go to testing and to the services the tool is built with and runs on.

### Fixed
- 18 clips of `fsd50k` are gone. Their license is a free one, but their description takes part of that back.

## 0.78.0 - 2026-12-27
### Added
- `pixelgrove`: Pixel Grove by goemon-labs, 6,000 subjects in 5 pixel styles each (16-bit, 8-bit, 1-bit, very detailed, isometric), 30,000 animated sprites, CC0, AI-made and marked that way (#255). Its maker keeps them as drawing code. We drew each one into a sheet beforehand, in [a repo of its own](https://github.com/Rare-Works/pixel-grove-sheets), so none of that code runs on your computer: the tool only downloads the PNG and checks it.
- A sheet that is one loop shows its first frame in `asset_preview`, large, and says how to place it as a playing animation.
- Lighter copies of a model can come with it: `asset_place` and `project_style` take `lod`, `"auto"` (one copy at half the triangles, for models over 5,000) or a list like `[0.75, 0.5]`. `asset_finalize` makes them again from the final art, and Unity keeps its references to them. Off unless you ask (#245). Built by @DeBrie in #260. Thank you!
- FLAC sounds and GIF pictures can be placed, which brings back 377 OpenGameArt packs. FLAC becomes a WAV with its own rate and channels, or an MP3. A still GIF becomes a PNG, and a moving one a sprite sheet with the time of every frame (#151). Built by @DeBrie in #263. Thank you!

## 0.77.0 - 2026-12-27
### Added
- `purplemaple`: 60 pieces of game music by Purple Maple for battles, bosses, towns, visual novels, chiptune, cyberpunk and mystery, each whole and as a loop alone, AI-made and marked that way (#259). 40 are CC0, 20 ask for credit. Results say the tempo, the key and from which second to which it loops; every loop point was checked against its file.

## 0.76.0 - 2026-12-27
### Added
- More than 4,000 new free pictures and sprites, all CC0 and marked as AI-made (#258):
  - Pixel RPG by psy88620: 47 heroes, villagers and monsters, 7 animals and 3 bosses that walk four ways, 73 effects, items, tiles, buildings, portraits, interface and sounds, in one set of 32 colors.
  - OpenKit: 2,000 outlined props, characters, icons and ground tiles, from a blacksmith's forge to a moon crater.
  - SpriteCook: animated pixel characters and 179 painted spell icons, each one labeled with what it shows.
  - Sticker Library, Clay Icons and Human Avatars: 375 stickers, 200 soft 3D icons, 200 portraits of people who don't exist.
  - SpriteAI kits: a seaside farm, a forge outpost and a Christmas village.
- An animation that comes as a file for each frame shows once in a search, with its rows named: "archer_down_1-4, archer_left_1-4". A row goes in one slot by that name (#258). Only in packs that say so.

## 0.75.0 - 2026-12-27
### Added
- Four new sources of 3D models, 3,071 together (#256). Every file was measured, so triangle counts and clips are what the file really has, and a size only counts as real where it is:
  - `gobkit`: 453 free models from Gobkit, CC0. Nearly all are characters and animals that walk, attack and die: people of many jobs, knights, orcs, robots, dinosaurs, insects.
  - `lowpolyworld`: 2,000 low-poly models by daftAI, CC-BY: buildings, household, vehicles, food, plants, animals.
  - `scandihome`: 527 pieces by Tao for a whole house in one look, in real size, CC-BY.
  - `sint`: 91 detailed little worlds, vehicles, creatures and weapons, CC-BY and marked as AI-made, each in a light version and a full one (`resolution=2k`).

## 0.74.0 - 2026-12-27
### Added
- 20 realistic garden plants from Horrd Garden, CC0 and marked as AI-made, with their sizes and triangle counts (#243). Suggested by @naurunnahansa, who works on them. Thank you!
- `scene_look` says when the placed models are heavy to draw, in separate pieces or in triangles, and names the ones that cost the most (#253). FBX models count too.
- `asset_preview` and `asset_place` name the common characters a font has no drawing for, like the space, digits or small letters. In a web game those show as empty boxes (#253).
- `asset_place` says when one model has more than 100,000 triangles, also for an FBX in Unity (#253).

### Changed
- `asset_place` warns about models made of more than 15 separate pieces, not only from 41 (#253).

### Fixed
- `by:` in a search takes the name of a source too: `lamp by:polyhaven` found nothing (#253).
- A search with `moves` and `brief=true` says which characters have the moves, not only how many (#253).

## 0.73.0 - 2026-12-27
### Added
- `asset_lod` with `ratios=[0.75, 0.5, 0.25]` makes several lighter copies of a model in one call, each from the original, and shows them side by side with `compare=true` when Blender is there (#244). Built by @DeBrie in #248. Thank you!

### Fixed
- `asset_finalize` keeps the credit line when the final art is a changed copy of CC-BY or OGA-BY art, and says that it was changed. Before, the line was lost, so the maker was missing under "Credits the game must show" (#249).
- Other final art whose license asks for credit gets its line in `ASSET_CREDITS.md` too, and the answer says so (#249).
- Games that lost credit lines this way get them back: `asset_audit` shows them right away, and `ASSET_CREDITS.md` has them again after the next change to the art (#249).

## 0.72.0 - 2026-12-26
### Added
- `asset_lod` also makes a lighter copy of your final art, shows both side by side with `compare=true` when Blender is there, and web games find the copy in `asset-paths.json` (#30). Built by @DeBrie in #232. Thank you!
- `asset_lod` also works on characters and models that move. The copy keeps the skeleton, clips and materials (#231). Built by @DeBrie in #235. Thank you!
- `asset_lod` also takes models whose textures are shifted, turned or scaled, and checks that they stay that way (#218). Built by @DeBrie in #234. Thank you!

### Fixed
- Unreal: a character with a bone that rests squashed, like an eye in the middle of a blink, no longer comes in with that part stretched into a long bar (#233).
- Unreal: a character made of two skins of different sizes comes in as one, not with one part many times too big (#233).
- Unreal: a character whose skin was made at another size than its bones comes in at its real size, not many times too small or too big (#233).
- Unreal: the sky no longer blocks characters once the game starts (#233).
- Unreal: still models get collision that follows their shape, so you can walk through a door frame or an arch (#233).
- Unreal: music, wind and other sounds that go on are set to loop, going by the name of their slot (#233).
- Unreal: art that an older add-on brought in is imported again, with these fixes, when your agent adds it to the level again. What you changed in Unreal yourself stays as it is (#233).
- A slot name with a slash says what the slash means, instead of an error about looks (#233).

## 0.71.0 - 2026-12-26
### Added
- `asset_atlas` with `join_meshes=true` also joins the parts of a model that share a picture, so a book set of 40 draws becomes 2. Off unless you ask for it (#30). Built by @DeBrie in #229. Thank you!
- Pictures from museums can be cut: draw a line around one figure in an old print, or take a drawing off its paper (#228).
- A model with metal parts in a web game says that three.js draws metal nearly black without an environment, and what to do about it (#228).

### Changed
- `asset_atlas` also packs normal, metallic-roughness, occlusion and emissive maps, all in one layout, so parts with different maps can share a draw (#30). Built by @DeBrie in #227. Thank you!

### Fixed
- Pictures that carry a small SVG in their notes about who made them have a preview again, instead of "'utf-8' codec can't decode byte 0x89" (#228).
- `look="undecided"` and `view="undecided"` in a search mean the same as leaving them out, instead of being refused (#228).
- Models from Kenney's furniture, nature, racing and space kits have their real colors, in previews and in the game. The copy they come from stores them so that a game shows them pale (#228).
- A museum search keeps a name as you typed it: "Posada" finds the artist and not only inns (#228).
- Music that says it is a cover or a tribute gets the warning that the tune can be someone else's (#228).

## 0.70.0 - 2026-12-26
### Added
- `asset_atlas` puts a model's pictures together into one, so a game has less to draw at a time. It writes `crate.atlas.glb` beside the original, which stays as it is, and only when that saves something. Off unless you ask for it (#30). Built by @DeBrie in #219. Thank you!

### Changed
- OpenAssets has grown to over 200,000 files. An animation that comes as a file per frame is now one result that names its first and last frame, instead of up to 16 results (#224).
- When the tool itself trips over something, the answer says what it was, instead of only that a tool failed (#224).

### Fixed
- OpenAssets can be searched and placed again. It split its list into a file per pack on 2026-12-25, and 0.69.0 can't read that. Art your games already use keeps its id (#224).
- Models with points that are no number are put right when they are previewed or placed. A few such points are enough for a game to draw nothing at all, like the crab that went missing in two of our test games (#224).

## 0.69.0 - 2026-12-25
### Added
- Lower-detail copies of 3D models, for things seen from far away: `asset_lod(slot="tree-oak", ratio=0.5)` writes `tree-oak.lod1.glb` beside the original, which stays as it is. It says how many triangles were saved. For models that don't move, and it needs the free glTF Transform program (#30). Built by @DeBrie in #217, the first feature from outside the team. Thank you!
- `brief=true` in `asset_search` gives one short line for each result: id, name and kind, and only what could rule it out. For long shopping lists (#222).
- Art that a released game gave away, like Glitch and Duelyst, says which game it is from. It is free to use, but players can know it (#222).
- The preview says when `moves` won't work on a rigged character, instead of only finding out when it is placed (#222).
- A sound of more than 8 seconds in a slot for a sound effect says how long it is (#222).
- The README names the people who sent code (#220).

### Changed
- A list of slots goes on when a site says it was asked too often: it waits 10 and then 30 seconds. If the site still refuses, the answer says which ones to place again later (#222).
- Slots called `icon-...`, `ui-...` or `button-...` go in the `ui` folder, also when the source calls the picture a sprite (#222).
- Reading the style of a game whose folder isn't there yet says what to do next, instead of being an error (#222).
- The guides are up to date again: lower-detail models, what the tool starts on your computer, what an artist's file names have to say, and the newer features in the Chinese README. A test now fails when a tool or a file is missing from them (#220).

### Fixed
- `format=clear` places an icon that is already see-through as it is, instead of refusing it (#222).
- One song in several formats is one thing again when OpenGameArt numbered its files, so it can be placed by its pack (#222).
- `format=webp` for a list of pictures leaves a sky in that list as it comes, instead of failing for it (#222).
- Models with KTX2 pictures no longer get the tip to use `format=jpg`, which did nothing for them (#222).

## 0.68.0 - 2026-12-25
### Added
- Ask for a character by the moves the game needs: `moves="walk, attack, die"` in `asset_search` reads the clips inside the first models and the files beside the first sprites. Those that have most of them come first, and each says which it has (#215).
- A search for a list of things says which pack has most of them: for barrel, crate, torch, chest and bed, the KayKit dungeon pack has all five (#215).

### Changed
- With look=pixel, art whose source suggests another look comes behind art that says nothing (#215).
- Shorter answers: a pack that is in the id isn't named again, and what most results don't state is said once (#215).

## 0.67.0 - 2026-12-25
### Added
- Slow down: say it, or click it on the cards, and the agent shows one set of art at a time and waits for your answer, in all your games. "Speed up" goes back (`user_tastes(one_by_one=...)`) (#211).
- Switch a source off for good: "never use Sketchfab" keeps it out of every search, in every game (`user_tastes(sources_off=[...])`). `asset_sources` shows what is off (#212).
- The tool cleans up after itself. Once a day it takes out downloads nobody used for 30 days, and the longest unused ones when they are over 2 GB together. A session that sits idle for 15 minutes lets go of its lists in memory (#213).

### Changed
- Many searches at once are faster, and the sites they ask get fewer questions: Poly Haven and ambientCG one instead of two or three, Icosa half the results, and all searches of a session together at most four at a time per site (#211).
- A game that takes only CC0 no longer waits for Icosa and Polyfork, where nearly everything asks for credit. The search says so when it finds little (#211).
- A site that says it was asked too often is left alone for a minute (#211).
- A search that had to wait for others says so, and that one search takes several things (#211).

## 0.66.0 - 2026-12-25
### Added
- `asset_finalize` says when a final 3D model (GLB) does not stand as the placeholder did: another pivot, size or direction, or clips and bones it lacks. With `feet=true` it gets the pivot and size of the old one, in the game's copy only (#206).
- Models with the old specular-glossiness materials, which three.js no longer reads, get today's kind when they are placed. The credits say so (#207).
- A preview of up to 4 models also shows them from behind, in color with Blender and in gray without it (#201).
- A pack that holds one surface, a color map with its normal, roughness and so on, is placed as that texture (#203).
- The name of a file is enough to find it in its pack, without its folder (#203).
- [A README in Chinese](README.zh-CN.md) (#208).

### Changed
- Search says that Polyfork's animals are animated, with clips of their own (#201).
- OpenAssets: a surface with its normal, height, roughness and so on is one texture, pixel art and isometric art are found as that, and what its maker files under "generated" counts as AI-made, so `no_ai` leaves it out (#210).
- Catalogs are downloaded compressed, a tenth of the size for the largest (#210).
- The README says what results are ranked by: the game's look, view, tile size and packs, not only words (#208).

### Fixed
- OpenAssets moved to openvfx.ai and grew to over 27,000 assets. Since that move its art could not be placed (#210).
- Old materials are also found in a file that doesn't list them (#207).
- A license that is share-alike, non-commercial or without changes is refused with a reason that says so, instead of "CC-BY family".

## 0.65.0 - 2026-12-24
What three test games found that were built with 0.64.0: a dungeon, a wasteland fight and a farm. You can play them at [ga.rare-works.com](https://ga.rare-works.com).

### Added
- "animated" or "rigged" in a search puts models first whose source says they are, and Mint's people and animals are marked `no skeleton` (#200).
- Polyfork kits open with `pack=`, by the name their results show (#203).
- A preview says when pixel art was saved 2 or more times bigger than it was drawn (#202).
- A pack of sounds is previewed by its first sound (#201).
- `made_from` in `game-assets.json` says which placed art a file of your own was made from, so `asset_audit` stops asking (#204).
- A word about models that are heavy for how simple they are (#204).

### Changed
- "golem" also finds `golemstone`, and two words in a pack no longer match everything in a folder named after one of them (#202).
- With look=pixel, icons made of lines and photos of surfaces that don't state their look come last, as 3D models already did (#202).
- A search word takes one or two of Poly Pizza's 3,000 free requests a month instead of four. PSX Pizza is asked when the words say psx, ps1 or retro (#195).

### Fixed
- One asset that can't be read no longer loses the whole preview (#201).
- Characters whose bones rest in a matrix are measured as they stand. Some were called 0.6 high that are 1.7 (#204).
- `format=jpg` on a surface leaves a 16 bit height map as it is and converts the other maps (#204).
- When Poly Pizza refuses the key, it says that the month's requests may be used up, and isn't asked again for half an hour (#195).
- `preview --cut` on the command line takes a pack with one picture (#186).
- A credit license without its version is refused with a reason that says so (#204).

## 0.64.0 - 2026-12-24
### Added
- Sounds as loud as each other: `sound="even, trim"` in `asset_place` brings sounds from different makers to one loudness and cuts the silence at the start and end (#187).
- `cut="box x,y,w,h ..."` takes exact boxes out of a sheet, a grid can have two different gaps and margins, and a sheet whose frames differ in size is cut by the list that comes with it. The tool names frames that lie outside the picture and loose bits, and says where the feet are in pieces trimmed one by one (#188).
- About a 3D model, before and after it is placed: which end of a gun is the thin one, its materials, whether it has bones, real glass that makes three.js draw the scene twice, and many separate parts that are slow to draw (#189).
- `moves` without `clips` takes one clip each for standing, walking, running, attacking, getting hit and dying, and says which of those are missing. `clips` can also name the character's own clips to keep (#189).
- Fonts are shown at the size of the game with `drawn_px`, and a pack of fonts by its first font instead of its cover (#190).
- LOOK TWICE on art named after a known game, film or brand: a free license from an uploader doesn't cover a design that is someone else's. It is only pointed out, never left out (#192).

### Changed
- Shorter answers: who states the license is said once, numbered rows take one line, and a model's long list of clips is not repeated (#186).
- With look=pixel or painted, 3D models that don't state their look come last (#186).
- Advice on a heavy model depends on what weighs, its pictures or its triangles, and is not repeated once followed (#189).
- Packs of letters drawn as pictures say that they hold no font file (#190).

### Fixed
- `asset_place` takes the short ids that the tool prints itself, like `nature_pack:Rock_3` (#186).
- `asset_audit` counts `walk-000` and its row as the slot `walk` (#191).
- "lily pad" no longer finds a ThinkPad (#193).

## 0.63.0 - 2026-12-24

- You see what your agent does in Unity, Godot, Blender and Unreal. The editor's view turns to what was added or moved, unless it is well in view already, and a message says what it was, where it stands and how big it is. The message shows on whatever tab you have open; the editor never switches tabs by itself (#184).
- The Godot add-on loads in Godot 4.2 again. It did not since 0.52.0. Every change is now tried in Godot 4.2 and 4.4 before it goes out.

## 0.62.0 - 2026-12-24
- **Put art in the open level in Unreal.** `scene_look`, `scene_add` and `scene_change` now work in Unreal 5.9 as they do in Unity, Godot and Blender: the agent sees the level, with a picture, and puts models, surfaces, skies and sounds in it. Each time it is one step that undo takes back. The user switches it on in the Tools menu. The plugin is a download in every release and needs nothing compiled.
- Characters come into Unreal as one thing, with what they hold and wear, and their animations.

## 0.61.0 - 2026-12-24
### Added
- The user's tastes: say "I love neon, I'm tired of scribbles, never AI-made art" and the agent keeps it with `user_tastes`, for all of their games. What they ask for comes first, then the game's own style, then their tastes. Likes and dislikes change the order; only "never" leaves art out, and the search says how much (#174).
- Fresh looks: while a look is still open, packs that the user's other games used come later, and `style_option` asks for at least one look from other packs. A pack, a maker or a source asked for by name is not moved (#175).
- Both stay in one file on the user's computer, `~/.game-assets/tastes.json`. `project_style(no_tastes=true)` leaves them out of one game, `user_tastes(fresh=false)` switches fresh looks off, and `forget=["everything"]` empties it.

## 0.60.0 - 2026-12-24
### Added
- `asset_preview` says which way a character faces, and shows up to 4 models from above and from the side with their axes, so a gun or a car points the right way at once (#176).
- `format="jpg"` works on a model: its pictures become jpg where nothing is see-through, for a much smaller download (#176).
- A model placed in a web game says when three.js needs more code to load it, when its old kind of material would show without colors, and when it is heavy (#176).
- `cut="drawings"` works on old sheets with a plain background color, like cyan or white, in place of see-through (#177).
- A frame list (.json) that comes with a sheet is read: `cut="frames"` takes its frame size, and the preview says which numbers are which animation (#177).
- `max_px` and `format` work on pieces cut out of a sheet (#177).
- `slots` takes the end of a file name when only one file in the pack fits, and a numbered row: `{"walk": "walk_000-018"}` (#177, #179).
- `asset_audit` with `short` shows only what needs doing (#179).
- A sound's preview says where the sound itself ends, and when one file holds several sounds and where each starts (#179).
- A plain white strip along one side of a picture is pointed out (#177).

### Changed
- A list of more than 8 things looks for the first 8 and names the rest, in place of an error (#178).
- In a list, what meets only one word of a phrase is left out when at least 4 meet more (#178).
- Numbered files of a pack are listed on one line, a font that comes in several formats is listed once, and a search in a pack that finds nothing says what the pack holds (#178).
- The font preview shows the digits largest, and Q beside O (#179).
- With `slots`, `max_px` and `format` go only to what they suit, so pictures and sounds can go in one call (#179).

### Fixed
- The size of a character counts how its bones scale it: one that is 1.8 m tall in the game was said to be 2 cm (#176).
- A pack with one sound in several formats can be listened to and placed by its own id (#179).
- `asset_audit` no longer says that numbered frames are never used when the code counts their numbers up (#179).

## 0.59.0 - 2026-12-24
### Added
- `asset_preview` lays pieces of a tileset out as a room before any code is written: `pieces="1 2 3 / 4 0 5 / 6 7 8"`. It marks where neighbors don't line up (#170).
- `cut` shows up to 4 sheets in one call (#170).
- `asset_search` takes `without`, kinds and sources to leave out: `without="audio, iconify"`. On the command line: `--without` (#171).
- Opening a pack names other packs by the same maker in the same style (#171).
- Fonts are found by feel: gothic, medieval, uncial, fantasy, runic (#171).
- One look can have its own art in a slot that all looks share. `style_pick` puts it in place of the shared one, and never deletes final art. Not in Unity, whose scenes would lose the shared one (#172).
- A wav over 1 MB placed in a web or Godot game says how big it is and how to make it small (#172).

### Changed
- A search for a phrase leaves out what meets only one of its words, when a page full meets more, and says how many (#171).
- A search with a look or a view leaves out sounds, and one for a list of things or a painted game no longer waits for museums (#171).
- `slots` goes on after one that can't be filled, and says first how many are filled and which are not (#172).
- Long lists of a model's clips are grouped: idle, walk and run, attack, death (#172).
- Up to 4 sprites or sheets are shown twice as large (#172).

### Fixed
- `joins` no longer draws a wrong room from a floor and a wall named together: it says they look like two sets, and which pieces belong together when their colors tell (#170).
- With `slots`, every model gets its size line, also when two are the same size (#172).
- An id of a pack given as an asset lists what is in it (#172).

## 0.58.0 - 2026-12-24
### Added
- `asset_preview` with `joins="sides"` tells which piece of a tileset goes where: on which sides its wall, floor or road goes on and where it ends, for full sets of 47 pieces as well as small ones. It builds sample rooms from the pieces, so a wrong one shows, and lists the shapes the set lacks (#162).
- `asset_preview` with `cut="zoom 0,0 1000,800"` shows a part of a big sheet large enough to read (#164).
- Placing a model says how big it is and where its pivot sits, says so when it is 20 times bigger or smaller than the others, and lists its clips, also for models that show only a picture at their source (#165).
- Placing a walking character says where its feet are in a frame, for its shadow and for who is drawn in front (#165).
- `style_option` can rename a look, take one out, and note which slots a look does without (#165).
- `asset_audit` names slots the game's code never uses (#165).

### Changed
- A sheet cut on a grid is shown as it is, with a number on every piece, in place of loose pieces in rows. Neighbors stay together, its own labels can be read, and far bigger sheets fit in one picture (#164).
- The picture cards in chat say that no answer is needed: the agent picks, and a click is for choosing one yourself (#164).
- The warning that no walk goes up is given for the hero, no longer for every enemy (#165).
- "four directions", "4-way" and "4dir" are the same words now, and a result says when a character faces 4 or 8 ways (#166).
- Museum prints and photos come behind the game art, unless you ask for a painting, a print or a background (#166).
- `kind=font` and `kind=ui` show what is one first, and what only might be one after it (#166).

### Fixed
- Searches no longer wait 4 seconds when one try to reach a site gets lost: a second try starts beside it. In a list of several things, one slow answer no longer holds up the rest. Test lists took 4 to 6 seconds in place of 10, with nothing missing, except when a site itself was slow (#166).
- "mage animated" finds mages, not everything that is animated, and "marker font" finds fonts, not sea markers (#166).
- A site that didn't answer is named once in a result, not twice (#166).
- Fonts that every browser refuses because of one wrong entry in their character table, like all nine of Kenney's pixel fonts, are put right when they are placed. Every letter stays as it was (#164).
- A pack with only one thing in it can be placed by the pack's id, as it could already be looked at (#164).
- 878 credit-only packs with nothing in them that can be placed, like only a .7z or a Photoshop file, no longer show up in searches (#164).

## 0.57.1 - 2026-12-24
### Fixed
- `game-assets key` could say "Saved" without your key (#167). Some Windows terminals pass Ctrl+V on in place of pasting, and that one character was saved as the key. Now the key is taken from the clipboard then, and a wrong key saved this way is ignored, so the site asks for one again. If Poly Pizza, Sketchfab, Smithsonian or itch.io never worked for you, save your key once more.

### Added
- `game-assets key <site> --clipboard` saves the key you just copied, without showing it (#167).
- Saving a key says how many characters arrived (#167).

## 0.57.0 - 2026-12-24
The same small game built a fourth time, and what still got in the way.
### Added
- `asset_preview` with one pack shows 16 of its files, from all its folders, in place of only its cover (#161).
- Music is told apart (#161): calm, busy or in between, with how many notes or beats start in a second, and a dark, warm or bright sound.
- A search for the name of a pack says so and how to open it (#160).

### Changed
- Museum objects that aren't named like the search come after the art that is (#160). "hero walk sword top down four directions" started with a panel and a tapestry, and now with a hero that walks.
- "top down", "side view" and "isometric" in a search decide the order, and are no longer looked for in names (#160).
- A pack lists each drawing once when it comes in several sizes, and says the folders they share once (#161): 140 lines instead of 276 for Scribble Dungeons.
- `format=mp3` keeps a sound that is small enough already, and says so (#161). It used to refuse it.
- The font sample shows every letter and digit, and wide fonts fit (#161).
- With several slots at once, deleted files are always listed under "Removed" (#161).

## 0.56.0 - 2026-12-23
### Added
- Your agent tells you when a newer version is out (#158), once per session and with how to update for the way you installed it. It looks on PyPI once a day, never updates itself, and `GAME_ASSETS_NO_UPDATE_CHECK=1` turns it off.
- [Staying up to date](README.md#staying-up-to-date) in the README: how each kind of install gets new versions.

## 0.55.0 - 2026-12-23
The same small game built a third time, a third faster than before, and what still got in the way.
### Added
- `format=mp3` makes long sounds small enough for a web, Godot or Roblox game (#155): a 42 second track went from 7.7 MB to 0.64 MB. It uses [lameenc](https://github.com/chrisstaite/lameenc) (LGPL), which comes along on Windows and macOS; on Linux add it with `uvx --with lameenc game-assets@latest`.
- `asset_preview` tells how a sound sounds in measured words (#155): how loud, high or low, silence at the start, and a warning when it is almost silent.
- Find by maker (#153): `chest by:kenney`.
- A character that carries all of its weapons at once says so (#154).

### Changed
- A pack that asks for credit opens when it is named, and says what placing something of it needs (#153).
- Searching the CC-BY packs for a font no longer shows swords and buildings (#153), and the groups of OpenAssets open like packs.
- Better frame sizes for small characters, from the tile size of their pack, and the same size whether a sheet is looked at, cut or animated (#154).
- Packs whose files are all in a zip show a picture, and a pack of one file is looked at without opening it first (#154).
- The pieces of a cut sheet say how their numbers follow from row and column (#154).
- Characters with the same animations list them once (#154).
- `asset_audit` says once what holds for many files, and names a tileset that may hold the slots a look seems to lack (#156).
- `project_style` makes the folder of a new game (#156).

## 0.54.0 - 2026-12-23
The same small game built a second time, and what got in the way this time.
### Added
- Several files in one call (#147): `slots` in `asset_place` also takes separate files, with the pack as `asset_id`. What holds for all of them, like the license, is said once.
- Fonts by how they look (#148): "handwritten", "cursive", "marker" and "comic" find fonts whose name doesn't say it.
- `format=clear` places an svg icon without the solid square behind it (#150).
- A game seen from above is told when its hero has no frames that walk up (#150).

### Changed
- Searches are up to eight times faster on your computer, with the same results, and two run at a time (#149). Four at once made quick sites look too slow, so up to eight sources were missing from an answer; now it is two to four, mostly museums with limits of their own.
- 829 packs from the OpenGameArt mirror that hold no file a game can use are gone from the search, and the others say how many files they have (#149).
- `like` with a query also looks in the maker's sister packs: the coin and key of Scribble Platformer come first for Scribble Dungeons (#149).
- A search for several words says how many results are named with all of them, "potion" finds flasks, and kind=font leaves out pictures that are no font (#148, #149).
- `asset_preview` draws the rest when one id is wrong, and shows a Spritefetch sheet whole instead of its first frame (#150).
- `asset_audit` lists what one look has and another doesn't by itself, no longer as a problem (#150).

## 0.53.0 - 2026-12-23
All of this comes from building a small game with the tool and writing down what got in the way.
### Added
- Smaller files (#143): `clips` without `moves` keeps only the animations your game plays, `max_px` makes big pictures smaller, also those on a model, and `format` can be webp or jpg. A KayKit knight with 4 of its 76 clips goes from 3.7 to 0.55 MB, a paper background from 11.9 to 0.09 MB. A model with many clips says so when it is placed.
- Every look loads the same way (#142): a web game gets `asset-paths.json` in the art folder and in each look's own, with the files of every slot in the order they were asked for. `asset_audit` says which slots a look still lacks.
- Several slots from one sheet in one call (#145): `slots` in `asset_place`.
- `asset_preview` lists the parts and clips of a model, for up to 4 at a time, and says when an icon has a solid background (#144).
- Icon sets open as packs, and `asset_sources` lists them (#145).

### Changed
- Searches (#141): "dungeon tileset" brings no sounds, "hand drawn" is one word that also finds sketches and doodles, a number or a "II" alone is no match, and sounds have no look or view. Museums are not asked for a pixel art or low-poly game, unless you name one. `like` finds the maker's sister packs, and packs of particles come up for effects.
- A pack is listed in short, with what counts for all of it said once, and a limit above 80 says that 80 is the most (#145).
- One credit line for each work, however many slots it is in (#145).
- A sound in a slot called `sfx-...` goes with the other sounds, also when it is a grunt (#142).

## 0.52.0 - 2026-12-23
### Added
- Your agent can put art in the scene you have open in Unity, Godot or Blender (#139): "put three barrels by the door". `scene_look` shows it what is there, where and how big, with a picture; `scene_add` adds placed art, a surface or a sky; `scene_change` moves, turns, scales or takes out what it added. Undo takes back each step. Only while **Let my AI agent work in this scene** is on in the editor's Game Assets panel, and that is off each time the editor starts. The panels need this version too.

## 0.51.0 - 2026-12-23
### Added
- Final art stands where the placeholder stood (#135): `asset_finalize` says when a sprite's feet moved, by how many pixels, and `feet=true` moves the drawing inside its picture so they are on the same spot again. Every frame of a sheet moves alike, a picture with more air around the same drawing gets its old size back, and nothing is ever cut off. Your own file is not changed.

## 0.50.0 - 2026-12-23
### Added
- Ready-made animations from a sprite sheet (#132): say which frames are which move, like `walk 1-6 at 12, die 7-10 once`, and get what the engine plays: SpriteFrames for Godot, clips and an animator controller for Unity, and a JSON file that Phaser and PixiJS read for everything else. In `asset_place` (`play`), on the command line (`--play`), and on the browse page, where they play while you pick the frames.

## 0.49.0 - 2026-12-23
### Added
- `asset_restore`, and `game-assets restore` on the command line (#130): fetches the placeholders whose files are gone again, from the list in game-assets.json. For a teammate, another computer, or a file deleted by mistake. A file is written only when it is the same as the one that was placed, and nothing that is there is touched.

## 0.48.0 - 2026-12-23
### Added
- Search by color (#129): a name like "red" or "dark green", or a code like #a0522d. The best matches for the words are sorted by how much of that color they show, from their own pictures. In `asset_search` (`color`), on the command line (`--color`), on the browse page, and in Godot, Unity and Blender.

### Changed
- When a site is busy or has trouble, a search says so in plain words instead of showing its address (#129).

## 0.47.0 - 2026-12-23
### Added
- The browse page shows a surface in 3D, on a ball, a cube or a floor where it repeats, with all its maps, and a sky from the inside (#127). Matcaps and all-around sky pictures too.
- The browse page can search one site, and all kinds at once (#126).

### Changed
- A site that was too slow for a search gets one second in the next ones, for five minutes or until it answers in time again (#126). Asked for by name, it still gets its full ten seconds.

## 0.46.0 - 2026-12-22
### Changed
- Whole sentences find the right thing more often (#124). In "an old rusty car I can put in an abandoned street" the car counts most, filler words are left out, and "no leaves" no longer looks for leaves. On 40 sentences that were not used to build it, the right thing came first 39 times instead of 35. Plain words work as before.

### Fixed
- "in an" in an English sentence was read as the Vietnamese word for printing (#124).

## 0.45.0 - 2026-12-22
### Added
- "Goes with it" on the browse page, in Godot and in Unity (#121), as in Blender: it shows what fits a piece, and the words you type next look for things that fit it too, until you turn it off. The VS Code extension shows the browse page, so it is there as well.

### Changed
- "Goes with it", and `like` with an agent, now shows the rest of the set instead of more of the same (#121). A pack is no longer cut off after ten pieces. For a piece that came without a pack, up to three packs in which its maker has one of the same name are used.

### Fixed
- One slow site no longer holds up a search (#123). A site that is asked live gets 10 seconds for the whole search; then the search shows what the others found and says which site was too slow. Search again a moment later to get the rest.

## 0.44.0 - 2026-12-22
### Added
- Draw roughly around a drawing on a sheet and get exactly that one (#118): its loose parts come along, bits of its neighbors stay out, and drawings that touch are cut at your line. On the browse page drag around it in "Pick pieces"; with an agent it is `cut="around 430,300 680,590"`.
- Several pieces as one picture, like a golem and its feet: `pieces="3+6+7"` (#118).
- Keep the parts of a character separate, so a game can move its arms and feet (#120). Draw around it in "Pick pieces" and tick "Keep its parts separate", or `cut="parts around 430,300 680,590"` with an agent. Each part is its own picture, and `parts.json` says where each one goes.

### Fixed
- Cutting by drawings could lump a whole sheet into one piece when a few drawings sat close together. Now a drawing keeps its loose parts, its neighbors stay out, and no piece holds bits of another (#118).

## 0.43.0 - 2026-12-22
### Added
- Browse page: "Pick pieces" shows a sprite sheet or tileset with a line around every piece. Click the ones you want and place only those (#115).
- Blender add-on: "Goes with it" on every result shows what fits it: its pack first, then the same maker and look (#116).

### Fixed
- The frame size of tightly packed sprite sheets is right far more often: 22 instead of 7 of 35 test sheets, and 48 instead of 39 of 48 effect sheets (#114).

## 0.42.0 - 2026-12-22
### Added
- Cards to pick from inside the chat (#111). In chat apps with [MCP Apps](https://modelcontextprotocol.io/extensions/apps/overview), like Claude Desktop, `asset_preview` shows each asset as a card with its picture, maker, site and license, and "Use this one" tells the agent your pick. Other apps get the picture sheet, as before.

## 0.41.0 - 2026-12-22
### Added
- The browser page shows models in 3D (#110): "Look around" turns a model with the mouse and plays its animations, "Play" does the same for animations, and "Play frames" plays a sprite sheet, row by row or all of it. Only loaded when you click, so searches stay as fast as they were. Models that don't come as glb need Blender for this, like when they are placed.

## 0.40.0 - 2026-12-22
### Added
- Search results say whose word the license is before you pick: the maker, the uploader, the museum, the site, the repo or a copy (#108). Also on the browser page, and in `game-assets search --json` as `stated_by`. A placement still checks the license itself.

### Fixed
- The browser page and the Blender, Godot and Unity windows now say which site a piece comes from, next to its maker (#107). Poly Haven's rules for apps ask for that. `game-assets search --json` has it as `site`.

## 0.39.0 - 2026-12-22
### Added
- Roblox as an engine (#103): after placing, the answer says how the file gets into Studio, and warns when Roblox won't take it: a mesh over 20,000 triangles, or a picture that isn't PNG, JPG, BMP or TGA. The VS Code extension knows a Rojo project as Roblox.
### Changed
- Animations are found by other names for the same move (#105): "running" finds `Sprint_Loop` and `Jog_Fwd_Loop`, "dying" finds `Death01`.
- Searches for animations take about half as long: sites that only have single models are no longer asked again with related words.
### Fixed
- Model packs from Godot's store no longer show up in searches for pictures.

## 0.38.0 - 2026-12-22
### Added
- Cut a sprite sheet or tileset into pieces when placing it (#101): `asset_place` and `game-assets place` take `cut`, either `frames` (the size the sheet seems to have), a size like `32x32` or `16x16 gap 1 margin 1`, or `drawings` (each drawing by itself, whatever its size). `pieces` keeps only some of them, like `1-4, 9`.
- `asset_preview` with the same `cut` shows the pieces with their numbers first. Pixels stay as they were, and the credits say the art was cut.
### Fixed
- Swapping a placeholder for one with fewer files no longer leaves an empty folder behind.
- Museum photos of objects no longer show up in searches for textures, tilesets and UI (#102).

## 0.37.0 - 2026-12-22
### Added
- `godotstore`: 47 CC0 art packs from Godot's Asset Store, for any engine: Quaternius' MegaKits, rocks, mushrooms, food, furniture, swords, pixel effects, UI, icons and sounds (#99). Search finds a pack, and only the files you pick are read out of it. Code, tools and shaders are left out, and so are packs whose own text names another license than the store.

## 0.36.0 - 2026-12-22
### Added
- A package for Unity 2022.3 and newer: **Window > Game Assets** searches with pictures, and one click puts the asset in your game. It can also go straight into the open scene: a model, a surface on the selected objects, a sky, a sprite or a sound, and undo takes it out again. It installs from the Package Manager, with a Git address or `game-assets-unity.tgz` from the release (#96).

## 0.35.0 - 2026-12-22
### Added
- An extension for VS Code 1.101 and newer: its agent gets the Game Assets tools without any setup, **Browse Free Art** opens the browse page in a tab beside your code, and **Save a Key** asks for a site's key in the terminal, where it stays hidden. `game-assets-vscode.vsix` is on every release (#95).
### Changed
- The browse page may be shown inside a tab of VS Code. Websites still can't show it inside theirs (#95).

## 0.34.0 - 2026-12-22
### Added
- A plugin for Godot 4.2 and newer: search in a dock beside the inspector, and one click puts the asset in your game. It can also go straight into the open scene: a model as a node, a surface on the selected mesh, a sky, a sprite or a sound, and undo takes it out again. `game-assets-godot.zip` is on every release (#92).
- Command line: `search --pack ID` lists what is in the pack of an asset (#92).

## 0.33.0 - 2026-12-22
### Added
- `source_find` also lists the asset packs you own on itch.io that match your words, once you save your key with `uvx game-assets key itch` (#91). You download the pack and put it in the library folder; its license is checked like any other.

## 0.32.0 - 2026-12-22
### Added
- Unity: a placed surface comes with a `material.mat` for the project's own renderer (URP or built-in), with metal and smoothness packed the way Unity reads them and the normal map marked as one (#65). Swapping the surface keeps the same ids, so nothing in a scene comes loose, and a material you changed is kept and never deleted. HDRP projects get the pictures only.

## 0.31.0 - 2026-12-22
### Added
- Sketchfab as a source (`sketchfab`, #88): its CC0 models, and the CC-BY ones when you allow credit, searched live. It needs your own free API token, saved with `game-assets key sketchfab`. Models tagged NoAI are never shown or downloaded, and those whose maker says AI made them are marked.

## 0.30.0 - 2026-12-22
### Added
- Put an animation on another character (#86): `asset_place` takes `moves`, the id of another asset, and `clips`, like "Walk_Loop, Sword_Attack". The character comes with those clips in its file, fitted to its own body, with no need for Blender. It works for characters with two arms and two legs whose bones have common names; otherwise it says which bones it could not find. Both licenses are checked, and both makers are recorded.
- `project_style` and `style_pick` take `why`: one line on where the style comes from, kept in `game-assets.json` for the next session (#85). It goes when the look, view or tile size changes.

## 0.29.0 - 2026-12-22
### Added
- Search in other languages (#83): `Schwert`, `espada`, `меч` and `剣` all find swords. The result says how a word was read. It knows everyday things in 30 other languages, from a word list that comes with the tool, so there is no AI model to download. Whole sentences and unusual words are still best in English. The names come from Wikidata (CC0).

## 0.28.1 - 2026-12-22
### Changed
- `no_ai` also leaves out models built by code that an AI wrote, like most of Grab3D (#81). They still show in every other search, marked as before.

## 0.28.0 - 2026-12-22
### Added
- `asset_search` takes several things at once, `bucket, barrel, bottle, jug`, and mixes the results: some of each, so a broad request like "water containers" finds what it covers (#76).
- Broad words find what they cover: "vehicle" also finds cars, trucks and buses, "furniture" chairs and tables. 26 such words, also on the browse page (#78).
- A minus leaves a word out: `tank -water` finds no water tanks (#78).
- `asset_search` takes a `picture`: the best 48 matches for the words are sorted by how much they look like it, by color and shape. It is compared on your computer, with no AI model (#75).

## 0.27.0 - 2026-12-22
### Added
- `asset_place` takes `why`: one line on why the piece fits the game. It is kept in `game-assets.json`, also after the final art goes in, and `asset_audit` lists it (#72).
- `asset_preview` takes `drawn_px`: every sprite, icon and model is also shown as high as the game draws it, and a note says which turn blurry or uneven at that size (#73).

## 0.26.1 - 2026-12-22
### Fixed
- `game-assets browse`: each picture shows as soon as it is there. One slow site or a model Blender has to draw no longer holds up the others, and a bar shows how far it is (#70).

## 0.26.0 - 2026-12-22
### Added
- `game-assets browse`: a page in your own browser to search, see pictures, listen to sounds and look inside packs. With `--project`, a button places what you pick in the game, after the same license check. Only your computer can open it (#68).

## 0.25.0 - 2026-12-22
### Added
- Searching for a jail also finds prisons. When less than a page of art is named with a word, words that mean about the same are tried too, ranked lower, and the answer says which. Nothing to install, nothing sent anywhere (#66).
### Fixed
- Final art for a Godot surface was refused unless it brought its own `material.tres` (#66).

## 0.24.0 - 2026-12-22
### Added
- An add-on for Blender 4.2 and newer: search in the sidebar of the 3D view, click a picture, and the model, surface or sky is in your scene, with its maker and license on it. `game-assets-blender.zip` is on every release (#63).
- For programs: `game-assets search --json` and `game-assets preview --each <folder>` (#63).

## 0.23.0 - 2026-12-22
### Added
- Models that come as FBX or OBJ only are turned into GLB when you ask for GLB and Blender is installed, with their textures and animations inside. The game's list and the credit line say so (#61).
- LazyTextures' 297 models: buildings, rooms, streets and nature. Pictures named after a material are joined to it (#61).
- Godot: a placed surface comes with a `material.tres` that joins its maps (#61).
### Changed
- An FBX brings the textures it names along, wherever they lie in its pack.

## 0.22.0 - 2026-12-21
### Added
- `fsd50k`: 43,379 recorded sounds under CC0 or CC-BY, with their length, from the FSD50K collection (#57).
- `objaverse`: 6,015 models people shared on Sketchfab, sorted out by CodePawl, each under its own license, CC0 or CC-BY (#58).
- `lazytextures` and `texturecan`: over 1,000 CC0 materials, dust and light overlays, and skies (#59).
- Pirate Nation in `github`: 1,268 CC0 voxel models from the game's makers: ships, sea monsters, buildings, trees, chests and items (#56).
- Packs picked for this list may keep their files in Git LFS. Each file is checked against the SHA-256 in the repo.
### Changed
- A model file that is only called `model` or `scene` is shown and found by its folder's name.

## 0.21.0 - 2026-12-21
### Added
- One-click file for Claude Desktop: `game-assets.mcpb` on every release (#54).
- Setup steps for twelve more agents in docs/install.md, and a skill for agents that take skills (#54).
- The library reads folders and Unity packages, not only zips (#53). An unpacked pack in the library folder is searched as it is.
- `game-assets folder <path>` also searches the packs in a folder of yours, like `D:/Art`. Nothing is copied, and nothing in it is changed.

## 0.20.0 - 2026-12-21
### Added
- Real sizes (#51): `asset_search(min_size_m=..., max_size_m=...)` filters models by their longest side, for the sources that state a real size. Models without one stay in, marked NOT SURE.
- `asset_search(like=<asset id>)` finds what goes with art already picked: its pack first, then the same maker, look and weight. With a query, like "chair", chairs that go with it.
- `asset_preview` shows a sound as its waveform, with its length. m4a files are the exception.
- `asset_preview` says which frame size a sprite sheet without frame data seems to have. It is a guess: on 27 real sheets it was right for 22, silent for 3 and wrong for 2.
- A command line for people: `game-assets search`, `preview`, `place` and `sources`.
### Changed
- `themet` reads half as many objects for a search and stops at the first refusal, because the museum blocks computers that ask too much.
### Fixed
- A model in the first version of glTF is refused with the reason. Before, one of them stopped the whole preview picture.

## 0.19.0 - 2026-12-21
### Added
- Seven sources, none of which needs a key (#49):
  - `grab3d`: Grab3D's whole catalog, over 3,800 CC0 models in real-world size, some rigged. `resolution="2k"` takes the full version where there is also a light one.
  - `icosa`: Icosa Gallery, over 100,000 models people uploaded, live. Nearly all are CC-BY, so they show when the project allows credit. A model that Google Poly also has comes once.
  - `themet`: The Metropolitan Museum of Art's CC0 images, live.
  - `iconify`: 96,000 icons from the 68 sets in Iconify's collection that are CC0 or CC-BY.
  - `khronos`: 85 of Khronos' glTF sample models, each with its own makers and license.
  - `scenario`: 311 AI-made models from Scenario's 3D collection, CC-BY 4.0.
- 38 more CC0 repos in `github`: Polygonal Mind's worlds (991 models), button prompts, particle textures, 4,231 instrument samples, street signs and lamps, pixel flags, fonts and more.
- A model in a repo that comes with its own picture is previewed with it, without Blender.
### Fixed
- A file that a repo keeps in Git LFS is refused with the reason. Before, the small text file GitHub sends in its place was taken for the art.

## 0.18.0 - 2026-12-21
### Added
- Nearly 29,000 more 3D files, from eight sets codepawl keeps on Hugging Face as plain glb (#45). Each is pinned to a commit, and each model is checked against its checksum:
  - CC-BY, shown when the project allows credit: `googlepoly` (9,971 models from Google Poly, each credited to its maker), `abo` (7,953 Amazon products in real size), `simready` (2,595 NVIDIA props), `scannedobjects` (1,033 scanned household things in real size) and `motion100` (810 motion-captured walks, runs and idles).
  - CC0: `worldfish` (121 fish of real species), `pixelatlas` (6,194 voxel items, marked AI-made) and `quaternius3d` (233 models from Quaternius kits the tool didn't have yet).
- Results from the product and scan sets say that they can show a real brand.
- A model that both Poly Pizza and Google Poly have comes once in a search.

## 0.17.0 - 2026-12-21
### Added
- Four sources with open APIs that welcome AI agents (#43), none of which needs a key:
  - `3dassets`: 3dassets.dev, CC0 models in real-world size, made with AI and checked by people.
  - `spritefetch`: CC0 sprites, sprite sheets and tilesets, with the frame size in the result.
  - `freegame3d`: Free Game 3D Assets, CC0 models, materials, decals, matcaps and 360 degree sky pictures.
  - `polyfork`: Polyfork's free low-poly models, some rigged. CC-BY 4.0, so they show when the project allows credit. Its paid models are never read.
- The license of each is read from the asset's own record at every placement, never from a cached copy. 3dassets and Polyfork models are marked AI-made, so `no_ai` leaves them out.

## 0.16.0 - 2026-12-21
### Added
- Shared labels (#6): `game_assets/labels/<source>.json` holds looks, views, kinds and tile sizes that users' agents saw and the maintainers reviewed. Every copy of the tool reads them from the repo's main once a day, with the copy in the package when offline. A merged label counts as known, not NOT SURE; the user's own labels still win, and only known fields and values are used.
- `asset_label` says when labels on public art could be shared, and gives the lines to add in a pull request ([CONTRIBUTING.md](CONTRIBUTING.md#sharing-labels)). Nothing is sent by the tool. Clearing your own label says when a shared one still applies.
- A labels check: tests keep the files valid; on a pull request that adds labels, `scripts/check_labels.py` checks the art still exists and makes a preview sheet of each new label for the reviewer; once a week it lists labels whose art is gone in an issue.

## 0.15.0 - 2026-12-21
### Added
- `animation`, a new kind: files of clips for 3D characters (#35). Quaternius' Universal Animation Library 1 (46 clips) and 2 (43 clips) and KayKit's character animations (a glb with 30 clips, and single clips as FBX), all CC0.
  The clip names of each glTF library come with the tool (animations-index.json, made by `scripts/make_animations.py`), so `asset_search("jump", kind="animation")` finds the libraries that hold a jump and names those clips. An animation is still a model, so `kind="model"` shows it too.
  A model is an animation when its file holds clips without a body of its own, or many clips beside the mannequin that shows them. A model the tool hasn't read is judged by its words and marked NOT SURE; `asset_label(kind="animation")` or `kind="model"` settles it.
- Placing an animation lists its clips (also saved in game-assets.json as `clips`, the names the game plays them by) and says which of the game's characters have its skeleton. Placing a rigged character says which of the game's animations fit it. Clips play only on a skeleton with the same bones; the tool says so when nothing placed matches. Placed animations go in `animations/`.

## 0.14.0 - 2026-12-21
### Added
- `effect`, a new kind: fire, smoke, sparks, explosions and magic, as animated sheets and single particle images (#33). About 660 CC0 effects from sources the tool already searches, and about 100 more that ask for credit.
  An effect is still a sprite or a texture, so `kind="sprite"` shows it too. It is read from the asset's own name, folder or pack, so it is marked NOT SURE, and `asset_label(kind="effect")` settles it either way. Placed effects go in `effects/`, and `source_find("effect")` suggests effect sites only.
- `voice`, a new kind: spoken lines, grunts, screams, shouts, taunts, laughs and announcers (#34). About 120 CC0 voice clips and packs, and about 50 more that ask for credit. A voice is still a sound, so `kind="audio"` shows it too. Placed voices go in `voice/`, and a sound swapped into a voice slot stays there, so the game plays it from the same path.
- A frame list named like its sprite sheet (`spritesheet.txt` beside `spritesheet.png`) goes along when the sheet is placed, like json, plist and xml frame data already did. The Zuujis effects come with theirs.

### Fixed
- The live tests expect `asset_remove` among the tools (missed in 0.13.0; the live tests don't run in CI).

## 0.13.0 - 2026-12-21
### Added
- `asset_remove` takes a placeholder out of the game: its files, its record in game-assets.json and its credit line (#28). Final art, and a file changed by hand since it was placed, are never deleted.

## 0.12.0 - 2026-12-21
### Changed
- Every tool input has its own description, and every tool says whether it only reads, deletes or replaces files, and whether it goes online (MCP tool annotations) (#26).
  The tool descriptions say when to use each tool and which one to use instead. Agents pick and fill in the tools with less guessing.

## 0.11.0 - 2026-12-21
### Added
- `source_find` also suggests sites with free art from the Free Game Dev Assets catalog (TMHSDigital, CC0 data): 176 CC0 and CC-BY sites, each with its license as the catalog read it and the date (#14). The tool doesn't download from them; the user puts a downloaded zip in the library folder. Sites the tool already searches are left out.

## 0.10.0 - 2026-12-21
### Added
- The Cleveland Museum of Art's CC0 images as the `cleveland` source (#13): paintings, prints and drawings as backgrounds, textiles as textures, photos of objects as sprites. Each object's own record says whether it is CC0, and it is read again when the art is placed.

## 0.9.2 - 2026-12-21
### Changed
- Install from PyPI: the README, the one-click links and the message about a missing key use `uvx game-assets` instead of the GitHub address (#21). A demo GIF at the top of the README shows a search, a preview and a placement.

## 0.9.1 - 2026-12-21
### Added
- Released on PyPI as `game-assets` and listed in the official MCP Registry as `io.github.Rare-Works/game-assets` (#19). A published GitHub release now publishes both, signed in through GitHub's OIDC token, so no password or API token is stored.

## 0.9.0 - 2026-12-21
### Added
- Kenney's 3D kits: all 4,451 models of his 46 kits as the `kenney3d` source, from the plain-glb copy codepawl keeps on Hugging Face (#12). kenney.nl itself is never contacted. Pinned to the copy's commit, each model checked against its checksum, and a kit opens as a pack.

## 0.8.0 - 2026-12-21
### Added
- game-icons.net: over 4,000 SVG icons as the `gameicons` source, one pack per artist, read from its GitHub repo and pinned to a commit (#10). Each artist's license comes from the repo's license file: CC-BY 3.0, or CC0 for the two artists it marks so. The CC-BY ones show when a project allows credit.
- License texts that say "Creative Commons 3.0 BY" are read as CC-BY 3.0; "BY-SA", "BY-NC" and "BY-ND" are still refused wherever they appear.

## 0.7.0 - 2026-12-20
### Added
- OpenGameArt's CC-BY and OGA-BY art, about 10,000 entries, as the `opengameart_by` source (#8). It comes from the copies nyuuzyou keeps on Hugging Face; the site itself is never contacted. Only the files you pick are downloaded, out of the copies' large zips, each checked against its checksum. Like all credit-only art it shows with `credit=true` or a project that allows credit.
- `library_note` accepts a credit-only license for a zip with no license file inside.

### Changed
- The README, the agent instructions and the descriptions now say the tool finds CC-BY art too, not only CC0.
- A credit line names the work (the pack's title), not the file picked from it.

## 0.6.0 - 2026-12-20
### Added
- Credit-only art, when the user agrees: `project_style(credit=true)` lets in CC-BY (2.0 to 4.0) and OGA-BY 3.0 art (#5). Each placed asset's credit line goes in `ASSET_CREDITS.md` under "Credits the game must show", and `asset_audit` lists them.
- Poly Pizza's CC-BY models, two to five times as many as its CC0 ones for common searches.
- `credit` in `asset_search` shows that art for one search. Without it, results say how many asked for credit.

### Changed
- Share-alike, GPL, non-commercial and no-derivatives licenses are still refused, and so is anything unclear or mixed.

## 0.5.0 - 2026-12-20
### Added
- Filters in `asset_search`: only one look, view or tile size, nothing AI-made, or models up to a number of triangles (#2).
- `project_style` can keep those filters for the whole game. With `no_ai` on, `asset_place` refuses AI-made art too.
- `asset_label`: the agent looks at art that doesn't say what it is and saves what it sees. Every later search on that computer uses it.
- `page` in `asset_search`, so every result can be reached.

### Changed
- Art that doesn't state what you filter by is never left out. It is shown and marked NOT SURE, and the results say how many were left out and why.
- Poly Haven no longer stops at 40 results, and the Smithsonian gives up to 100.
- Pictures whose kind was only guessed from a name are found when you search for another kind, like a tileset.

## 0.4.0 - 2026-12-20
### Added
- "What to ask for" in the README: looks, views, kinds, themes that find a lot, and prompts to copy (#1).
- `asset_choices`: the same list, for when you ask your AI "what can I ask for?".

## 0.3.0 - 2026-12-19
First public version.
