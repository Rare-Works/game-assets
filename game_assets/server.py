"""The MCP server. `game-assets` starts it; `game-assets key poly-pizza` saves an API key."""
import argparse
import json
import re
from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
from functools import wraps

from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import CACHE, LIBRARY, AssetError, choices, keys, labels, licenses, net, preview, project as games, sources

INSTRUCTIONS = """Free game art (CC0, and credit-only CC-BY when the user allows it), for any game project. Use it whenever a game needs tilesets, models, textures, skies, sprites, UI or sounds,
above all for placeholders: the game gets a real look now, and the art is swapped later when someone makes or generates the final version.
Don't leave grey boxes or build stand-in art in code when something here fits.

1. project_style: read the project's style. None yet? Look at the game (its docs, a screenshot, its art), set it, and tell the user in one line what you set.
2. asset_search with the project path, so results that fit the style come first. Short plain words work best: "barrel", "grass".
   The user wants only one look or view, nothing AI-made, or light models? Use the filters, or keep them in project_style for every search.
   Art that doesn't state its look is never left out: look at it with asset_preview, then save what you see with asset_label.
3. asset_preview on the best 4 to 12. LOOK at the sheet beside the game's own pictures and pick what fits: same look, view, pixel size, colors, level of detail.
   Prefer several assets from one pack or author over a mix. If nothing fits, say so; don't settle for a clash.
4. asset_place puts it in a slot: a fixed name and path. Point the game code at that path.
5. asset_finalize swaps in the final art at the same path, so no code changes. asset_audit lists the placeholders still left.

The user doesn't know what to ask for, or asked for something vague like "nice art"? Call asset_choices and offer the ones that suit the game, as multiple choice if you can.

Style not decided yet? Don't choose for the user. Build versions they can look at and pick from:
a. project_style with the engine only, then style_option for 2 to 4 looks that really differ (theme, color, mood, not small changes).
b. Fill the same slot names in every option (asset_search and asset_place with option=...). Things all looks share, like sounds, go in without an option.
c. The game loads from one base path, <asset_dir>/options/<option>/, and has a visible switch that changes the look without restarting. Only data differs per look
   (base path, colors, light), never the rules or the layout.
d. Show a screenshot of every option and say which you would pick and why. The user picks; mixing parts of two is fine (asset_place with replace).
e. style_pick: the winner moves to the normal paths and the others are removed. Then take the switch and the other looks' data out of the code.

Only CC0 gets in, checked on every placement, unless the user agrees to credit the makers: then project_style(credit=true) also lets in CC-BY and OGA-BY art,
and the tool writes each credit line in ASSET_CREDITS.md for the game's credits screen. Never copy art into a game around this tool, and never call a license CC0 without proof.
"AI-made" in a result means the maker says so. Tell the user before using one: stores like Steam ask for it, and some people don't want it.
Nothing fits? source_find looks for more CC0 repos on GitHub (source_add makes one searchable) and suggests other free-art sites the user can download from. Look at what is in a repo before adding it: a CC0 label
on art that came from someone else is worth nothing. kenney.nl and opengameart.org block AI agents, so don't fetch from them;
the opengameart source reads a public mirror on GitHub instead, and opengameart_by the CC-BY copies on Hugging Face. Their licenses are what each uploader stated,
so look twice at art that resembles a known game.
Never ask for an API key in the chat: the user saves it in their own terminal, as the message about the missing key says."""

mcp = MCPServer("game-assets", instructions=INSTRUCTIONS)


def tool(fn):
    """Registers a tool; our own errors reach the agent as plain text."""
    @wraps(fn)
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except AssetError as e:
            raise ToolError(str(e)) from e
    mcp.tool()(run)
    return fn


def _check_labels(look, view, kind=""):
    for name, value, allowed in (("look", look, games.LOOKS), ("view", view, games.VIEWS), ("kind", kind, sources.KINDS)):
        if value and value not in allowed:
            raise AssetError(f"{name} must be one of: {', '.join(allowed)}")


def _line(a, unsaid=()):
    facts = [a.kind, a.look, a.view, f"{a.tile_px}px tiles" if a.tile_px else "", f"{a.triangles:,} triangles" if a.triangles else "", a.detail, f"{a.made}-made" if a.made == "AI" else a.made, f"asks for credit ({a.credit})" if a.credit else "", "/".join(a.formats) if a.kind == "model" else "",
             f"NOT SURE: {', '.join(unsaid)}" if unsaid else ""]
    return f"{a.id}\n    {a.title}" + (f" ({a.pack})" if a.pack else "") + f" by {a.author} | " + ", ".join(f for f in facts if f)


@tool
def asset_search(query: str, kind: str = "", project: str = "", source: str = "", limit: int = 24, option: str = "",
                 pack: str = "", look: str = "", view: str = "", tile_px: int = 0, no_ai: bool = False, max_triangles: int = 0, credit: bool = False, page: int = 1) -> str:
    """Search free game assets (CC0; credit-only CC-BY too with credit=true): models, textures, skies (hdri), tilesets, sprites, backgrounds, ui, audio, fonts.
    kind: model, texture, hdri, tileset, sprite, background, ui, audio or font; empty for all. An empty query lists everything of that kind.
    project: full path of the game's folder; its style then decides the order. option: order for one of the looks being compared. source: one source only (see asset_sources).
    pack: look inside one pack. OpenGameArt results (opengameart, opengameart_by) are packs: pass that id here, with an empty query to list everything in it.
    Filters, when the user wants only that: look, view, tile_px (tilesets), max_triangles (models), no_ai (leaves out what its maker says is AI-made).
    credit: also show art that asks for a credit line (CC-BY, OGA-BY). Placing it needs project_style(credit=true).
    They leave out only art that states something else. Art that doesn't state it stays in, marked NOT SURE: see asset_label. page: 2 and up for the rest.
    Next: asset_preview the good ones before choosing."""
    _check_labels(look, view, kind)
    if source and source not in sources.SOURCES:
        raise AssetError(f"source must be one of: {', '.join(sources.SOURCES)}")
    if option and not project:
        raise AssetError("option needs the project too.")
    style = games.style_for(games.load(games.root_of(project)), option) if project else {}
    kind = kind or sources.kind_named(query)
    asked = {k: v for k, v in {"look": look, "view": view, "tile_px": tile_px, "no_ai": no_ai, "max_triangles": max_triangles, "credit": credit}.items() if v}
    want = games.filters_of(style) | asked | {"kind": kind}
    known = labels.load()
    limit = max(1, min(limit, 80))
    if query.strip() and not sources.tokens(query):
        raise AssetError("Use plain English words; the names of the assets are in English.")

    def ask(s, find, nothing=()):
        try:
            return find(), ""
        except Exception as e:  # one site that changed its answers must not stop the others
            return nothing or [], f"{s.name} failed: {e if isinstance(e, AssetError) else repr(e)}"

    def ask_with_labels(s):
        got, problem = ask(s, lambda: s.search(query, kind))
        if kind:
            (more, failed), other_problem = ask(s, lambda: sources.relabeled(known, kind, s.name), ([], {}))
            have = {a.id for a in got}
            got += [replace(a, score=score) for a in more if a.id not in have and (score := sources.match(query, a.title, f"{a.pack} {a.tags} {a.id}"))]
            if failed:
                other_problem = f"Labels on {', '.join(failed)} could not be read ({'; '.join(failed.values())}). If that art is gone, asset_label with clear=true removes them."
            problem = "\n".join(p for p in (problem, other_problem) if p)
        return got, problem

    if pack:
        answers = [(sources.in_pack(pack, query), "")]
    else:
        with ThreadPoolExecutor(12) as pool:
            answers = list(pool.map(ask_with_labels, [sources.SOURCES[source]] if source else sources.SOURCES.values()))
    labeled = [a for got, _ in answers for b in got if sources.may_be(a := labels.apply(b, known), kind)]
    order = style | asked
    problems = [problem for _, problem in answers if problem]
    found, unsaid, left_out = games.sift(labeled, want, order)
    page = max(page, 1)
    start = (page - 1) * limit
    if page > 1 and start >= len(found):
        raise AssetError(f"There is no page {page}: {len(found)} found, {limit} on a page." + "".join(f"\n{p}" for p in problems))
    out = [f"{len(found)} found" + (f", {start + 1} to {min(start + limit, len(found))} shown, page={page + 1} for more" if len(found) > start + limit else "")
           + (f", ordered for: {order.get('look', 'any look')}, {order.get('view', 'any view')}" if order else "")]
    if unsaid:
        missing = {field for fields in unsaid.values() for field in fields}
        out.append(f"{len(unsaid)} of them are marked NOT SURE: they don't state what you filter by."
                   + (" Look at them with asset_preview and save what you see with asset_label." if missing - {"triangles"} else "")
                   + (" A missing triangle count can't be seen or saved: tell the user it is unknown." if "triangles" in missing else ""))
    if left_out:
        out.append(f"{len(labeled) - len(found)} left out because they state something else: " + ", ".join(f"{why} {n}" for why, n in left_out.most_common())
                   + (". credit=true shows the ones that ask for credit." if "asks for credit" in left_out else ""))
    out += [_line(a, unsaid.get(a.id, ())) for a in found[start:start + limit]]
    out += problems
    if not found:
        out.append("Try one plain word (tree, wall, sword), another kind, or no kind. source_find looks for more repos on GitHub.")
    return "\n".join(out)


@tool
def asset_label(ids: list[str], look: str = "", view: str = "", tile_px: int = 0, kind: str = "", clear: bool = False) -> str:
    """Save what art looks like, for art that doesn't state it or states it wrong. Every later search in every project on this computer uses it.
    Only label what you have seen in asset_preview; leave out what you can't tell. ids: assets, or a whole pack when all its pictures are alike
    (the part of an asset's id before the last colon). clear: remove the labels from these ids."""
    _check_labels(look, view, kind)
    changes = {k: v for k, v in {"look": look, "view": view, "tile_px": tile_px, "kind": kind}.items() if v}
    if not ids or bool(changes) == clear:
        raise AssetError("Give ids, and either at least one of look, view, tile_px and kind, or clear=true.")
    for i in () if clear else ids:  # a label can outlive its art, like a zip that was removed
        asset = sources.labelable(i)
        if kind and (kind not in labels.PICTURES or asset and not labels.is_picture(asset)):
            raise AssetError(f"Only pictures can get another kind, and only one of these: {', '.join(labels.PICTURES)}. The file itself says what is a model, a sky, a sound or a font.")
    labels.save(ids, changes)
    return f"{'Removed the labels from' if clear else 'Labeled'} {len(ids)}: {', '.join(ids)}. Labels change the order of a search, so start it again at page 1."


@tool
def asset_choices() -> str:
    """What the user can ask for: looks, views, kinds, themes that find a lot, and example prompts. Use it when they ask how to filter or what to say,
    or when a request is too vague to search for."""
    return choices.text()


@tool
def asset_preview(ids: list[str], project: str = "") -> list:
    """A picture of up to 16 assets side by side, numbered in the order given. Pass project to see the game's own reference pictures first
    (marked YOUR GAME). 3D models are rendered with Blender, about a second or two each the first time. Always look before choosing."""
    if not 1 <= len(ids) <= 16:
        raise AssetError("Give 1 to 16 ids.")
    references = []
    if project:
        root = games.root_of(project)
        references = [games.inside(root, r) for r in games.load(root)["style"].get("references", [])]
    png, notes = preview.sheet([sources.find(i) for i in ids], references)
    path = CACHE / "last-preview.png"
    net.write_atomic(path, png)
    return ["\n".join([f"Also saved at {path}", *notes]), Image(data=png, format="png")]


@tool
def project_style(project: str, look: str = "", view: str = "", engine: str = "", tile_px: int = 0, asset_dir: str = "",
                  references: list[str] | None = None, notes: str = "", only_matching: bool | None = None, no_ai: bool | None = None,
                  max_triangles: int | None = None, credit: bool | None = None) -> str:
    """Read a game's style, or set it by passing look, view and engine (later calls can change one value).
    look: pixel, lowpoly, realistic, painted or undecided. view: 3d, topdown, side, isometric, front or undecided.
    Still undecided? Set only the engine, then compare looks with style_option. engine: web, unity, godot, unreal or other.
    tile_px: tile size for pixel art. references: up to 4 pictures of the game, paths inside the project; they show up in asset_preview; [] clears them.
    notes: anything else that matters, like palette, era or mood. asset_dir: where assets go, if not the engine's default.
    Filters for every search in this project: only_matching (leave out art that states another look, view or tile size), no_ai (no art its maker says is AI-made;
    asset_place refuses it too), max_triangles (for models), credit (also use CC-BY and OGA-BY art, which asks for a credit line in the game:
    only when the user agrees; asset_place writes each line in ASSET_CREDITS.md). false or 0 turns one off."""
    root = games.root_of(project)
    changes = {"look": look, "view": view, "engine": engine, "tile_px": tile_px, "asset_dir": asset_dir.strip("/"), "notes": notes, "references": None if references is None else references[:4],
               "only_matching": only_matching, "no_ai": no_ai, "max_triangles": max_triangles, "credit": credit}
    if any(v not in ("", 0, None) for v in changes.values()) or any(changes[k] is not None for k in games.FILTERS):
        style = games.set_style(root, changes)
    else:
        style = games.load(root)["style"]
    if not style:
        return ("No style set yet. Look at the game (docs, screenshots, its art), then call project_style with look, view and engine. "
               "Look not decided yet? Set only the engine, then use style_option to build versions the user can pick from.")
    data = games.load(root)
    return json.dumps(style | ({"options": data["options"]} if data.get("options") else {}), indent=2, ensure_ascii=False)


@tool
def style_option(project: str, option: str, look: str = "", view: str = "", tile_px: int = 0, notes: str = "") -> str:
    """Add or change one of several looks to compare while the style is undecided, so the user can see versions and pick.
    option: its name, like 'medieval'. notes: what makes this look different: theme, palette, mood. Fill it with asset_place(option=...),
    using the same slot names in every option."""
    options = games.set_option(games.root_of(project), option, {"look": look, "view": view, "tile_px": tile_px, "notes": notes})
    return json.dumps(options, indent=2, ensure_ascii=False)


@tool
def style_pick(project: str, option: str) -> str:
    """The user chose a look: it becomes the project's style, its files move to the normal paths, and the other options' placeholders are removed
    (the manifest keeps what they were made of). Only call this when the user has picked. Final art is never removed."""
    style, files, passed = games.pick(games.root_of(project), option)
    base = style["asset_dir"]
    return "\n".join([f"{option} is now the style. Its files:", *(f"  {f}" for f in files),
                      f"In the code, change {base}/options/{option}/ to {base}/ and take out the switch and the other looks' data.",
                      f"Passed over, listed in game-assets.json: {', '.join(passed) or 'none'}"])


@tool
def asset_place(project: str, asset_id: str, slot: str, format: str = "", resolution: str = "1k", replace: bool = False, option: str = "") -> str:
    """Check an asset's license, then put it in the game as a placeholder and record its source and license (game-assets.json, ASSET_CREDITS.md).
    slot: the name the game knows it by, like 'tree-oak'; the path comes from it and stays the same when the art is swapped.
    option: put it in one of the looks being compared (see style_option). format: glb (default, one file), fbx (default for Unity), obj. resolution: 1k, 2k or 4k for Poly Haven and ambientCG.
    replace: swap one placeholder for another. Anything that is not clearly CC0 is refused, except credit-only art when project_style has credit=true."""
    files, gone, asset, proof = games.place(games.root_of(project), asset_id, f"{option}/{slot}" if option else slot, format.lower(), resolution, replace)
    out = [f"Placed {asset.title} by {asset.author} in slot {slot}:", *(f"  {f}" for f in files),
           f"License: {proof['license'] or proof['credit']}, checked at {proof['checked']}" + (f" (stated by {proof['stated_by']})" if proof["stated_by"] else "")]
    if proof["credit"]:
        out.append("It asks for credit: the line is in ASSET_CREDITS.md under 'Credits the game must show'. Tell the user it must be shown in the game.")
    if gone:
        out += ["Removed with the old placeholder (check the code for these paths):", *(f"  {f}" for f in gone)]
    return "\n".join(out)


@tool
def asset_finalize(project: str, slot: str, path: str, author: str, license: str, source: str, title: str = "") -> str:
    """Swap a placeholder for the final art at the same path, so the game code stays as it is. path: the new file, or a folder with the same file names.
    author, license and source are recorded as given: ask if you don't know them, don't guess."""
    files = games.finalize(games.root_of(project), slot, path, author, license, source, title)
    return "\n".join([f"Slot {slot} now holds the final art:", *(f"  {f}" for f in files)])


@tool
def asset_audit(project: str) -> str:
    """What is in a game's asset folder: placeholders still to replace, final art, and problems (missing or changed files, files with no recorded source)."""
    data, problems = games.audit(games.root_of(project))
    out = []
    for status in ("placeholder", "final"):
        slots = [f"  {s}: {a['title']} by {a['author']}, {a['license']}" for s, a in data["assets"].items() if a["status"] == status]
        out += [f"{status}: {len(slots)}", *slots]
    if owed := sorted({a["credit"] for a in data["assets"].values() if a.get("credit")}):
        out += [f"credits the game must show: {len(owed)}", *(f"  {line}" for line in owed)]
    return "\n".join(out + [f"problems: {len(problems)}", *(f"  {p}" for p in problems)])


@tool
def asset_sources(source: str = "") -> str:
    """The sources searched, and the zips in the library with the license found in each. source: quaternius, kaykit, superpowers, github or kenney3d lists its packs."""
    if source:
        packs = getattr(sources.SOURCES.get(source), "packs", None)
        if not packs:
            raise AssetError(f"Packs are listed for: {', '.join(n for n, s in sources.SOURCES.items() if hasattr(s, 'packs'))}.")
        return "\n".join(f"{p['id']}: {p['title']} by {p['author']}, {len(sources.SOURCES[source].index(p))} assets" + (f", {p['made']}" if p.get("made") else "")
                         for p in packs)
    out = [f"{s.name}: {s.label}" for s in sources.SOURCES.values()]
    library = sources.SOURCES["library"]
    out.append(f"\nLibrary folder: {LIBRARY}")
    for key, path in library.zips().items():
        try:
            count, packs = len(library.scan(path)[1]), {t[0] for t in library.scan(path)[2]}
            if len(packs) > 1:
                out.append(f"  {key}: {len(packs)} packs, {count} assets, license checked per pack")
                continue
            got = library.pack_license(path, next(iter(packs), "") + "/x")
            out.append(f"  {key}: {got['license'] or 'BLOCKED, ' + got['reason']}, {count} assets")
        except AssetError as e:
            out.append(f"  {key}: {e}")
    return "\n".join(out)


@tool
def source_find(query: str) -> str:
    """For when the normal search has nothing that fits. Plain words: "tileset", "pixel font".
    Lists GitHub repos whose owner put them under CC0 (source_add makes one searchable), then other sites with free art from the
    Free Game Dev Assets catalog: those the user downloads in a browser and puts in the library folder (library_note for the license)."""
    sites = sources.find_sites(query)[:10]
    try:
        repos = sources.find_repos(query)
        out = ["GitHub repos (source_add):", *(f"  {r['full_name']} ({r['stargazers_count']} stars, {r['size'] // 1024} MB): {r['description'] or ''}" for r in repos)] \
            if repos else ["GitHub repos: none found."]
    except AssetError as e:  # GitHub down or rate-limited: the catalog still answers
        out = [f"GitHub repos: the search failed ({e}). Try again later."]
    if sites:
        out += ["", f"Other sites, from the Free Game Dev Assets catalog ({sources._catalog()['version']}, license as it read it on the date shown):",
                *(f"  {e[0]} ({e[2]}, read {e[6]}): {e[1]}\n    {e[7]}" for _, e in sites),
                "The tool can't download from these. The user downloads a pack in a browser and puts the zip in the library folder; "
                "if it has no license file, library_note records the license they read on the page."]
    return "\n".join(out)


@tool
def source_add(repo: str, look: str = "", view: str = "", tile_px: int = 0, tags: str = "", kind: str = "", only: str = "") -> str:
    """Add a GitHub repo (owner/name) to this user's sources, for every project. Only with a CC0 license file. Read its README first: the art must be the owner's own,
    not collected from other sites. look, view, tile_px and tags help the search. kind: what its pictures are, like texture or ui, if not sprites.
    only: a regular expression for the paths to use, to leave out screenshots and the like. Adding a repo again updates it."""
    _check_labels(look, view, kind)
    pack, counts = sources.add_repo(repo, look, view, tile_px, tags, kind, only)
    return f"Added {pack['id']}: " + ", ".join(f"{n} {k}" for k, n in counts.items()) + ". The owner's license file says CC0."


@tool
def library_note(zip_name: str, look: str = "", view: str = "", tile_px: int = 0, tags: str = "", author: str = "", page: str = "",
                 license: str = "", stated_by: str = "") -> str:
    """Describe a zip in the library (name as asset_sources shows it). look, view, tile_px and tags make it easier to find: set them after a preview.
    license, page and stated_by are only for a zip with no license file inside: the user reads the license on the download page and says what it is.
    CC0, or a credit-only license (CC-BY, OGA-BY 3.0) that a project can allow with project_style(credit=true).
    Never fill those in from a guess or from memory. A license file inside the zip always wins."""
    library = sources.SOURCES["library"]
    path = library.zips().get(zip_name)
    if not path:
        raise AssetError(f"No zip called {zip_name}. There are: {', '.join(library.zips()) or 'none yet'}.")
    _check_labels(look, view)
    if license:
        if not (page.startswith("https://") and stated_by.strip()):
            raise AssetError("A license needs the page it was read on (https link) and who read it (stated_by).")
        if not ((got := licenses.classify(license))["license"] or got["credit"]):
            raise AssetError(f"Only CC0 or a credit-only license (CC-BY, OGA-BY 3.0) can be used. '{license}' is neither.")
    changes = {k: v for k, v in {"look": look, "view": view, "tile_px": tile_px, "tags": tags, "author": author, "page": page,
                                                    "license": license, "stated_by": stated_by}.items() if v}
    with net.locked(library.note_path(path)):
        net.write_atomic(library.note_path(path), (json.dumps(library.note(path) | changes, indent=2, ensure_ascii=False) + "\n").encode())
    got = library.pack_license(path, next((t[1] for t in library.scan(path)[2]), ""))
    return f"Saved. License: {got['license'] or got['credit'] or 'BLOCKED, ' + got['reason']}"


def main():
    parser = argparse.ArgumentParser(prog="game-assets", description="Starts the MCP server when no command is given.")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("key", help="save or remove an API key in this computer's password store").add_argument("site", choices=keys.SITES)
    args = parser.parse_args()
    if args.command == "key":
        keys.ask_and_save(args.site)
    else:
        mcp.run()
