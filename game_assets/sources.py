"""Where assets come from. Each source gives: search(words, kind) -> Asset list, get(id) -> Asset,
check_license(asset) -> evidence dict, thumb(asset) -> image bytes or None, fetch(asset, fmt, resolution) -> {filename: bytes}."""
import csv
import hashlib
import html
import io
import itertools
import json
import math
import posixpath
import re
import struct
import tarfile
import time
import urllib.parse
import zipfile
import zlib
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from functools import cache, lru_cache
from pathlib import Path

from PIL import Image

from . import FOLDERS, LIBRARY, MY_REPOS, AssetError, convert, exr, glb, keys, labels, licenses, meshopt, motion, net, packs

DAY, WEEK = 86400, 7 * 86400
KINDS = ("model", "texture", "hdri", "tileset", "sprite", "background", "ui", "audio", "font", "effect", "voice", "animation")
# A narrower kind: one of the kinds above that its words single out. An effect is still a sprite or a texture, a voice still a sound, an animation still a model.
NARROW = labels.NARROW
_NARROW_WORDS = {"effect": re.compile(r"\b(?:vfx|fx|particle|effect|explosion|smoke|spark|impact|blast|burst|muzzle flash)\b"),
                 # Not "vocal" or "pain": songs have vocals, and titles like "Endless Pain of Nightmares".
                 "voice": re.compile(r"\b(?:voice\w*|grunt\w*|scream\w*|shout\w*|yell(?:s|ed|ing)?|taunt\w*|announc\w*|speech|spoken|dialog\w*|groan\w*|laugh\w*|hurt)\b"),
                 "animation": re.compile(r"\b(?:animation|anim|mocap)\b")}
ANIMATION_WORDS = _NARROW_WORDS["animation"]
# Materials and museum pictures: a "smoke" there is a wood color and "sparks" a photograph, never an effect.
_NEVER_NARROW = ("polyhaven", "ambientcg", "cleveland", "lazytextures", "texturecan", "cgbookcase")
# Sites with single models and no files of clips: asked for an animation once, by the words of the search, but not again with related words.
_SINGLE_MODELS = ("polypizza", "polyfork", "3dassets", "freegame3d", "mint", "grab3d", "openassets", "avatars", "spritefetch", "sketchfab", "scenario", "lowpolyworld", "scandihome", "gobkit", "sint", "hoze", "gameassetsco")
MODEL_EXT = ("glb", "gltf", "fbx", "obj", "blend", "dae")
STILL_EXT = ("png", "jpg", "jpeg", "webp", "svg")  # also usable as the pages of a sheet or the pictures beside a model
IMAGE_EXT = (*STILL_EXT, "gif")
AUDIO_EXT = ("ogg", "wav", "mp3", "m4a", "flac")
DATA_EXT = ("json", "plist", "xml", "atlas", "txt")  # frame data that lies beside a sprite sheet, named like it
MAX_MEMBER = 400 * 1024 * 1024


@dataclass
class Asset:
    id: str
    source: str
    title: str
    kind: str
    author: str
    page: str
    look: str = ""      # realistic, lowpoly, pixel, painted; empty when unknown
    view: str = ""      # 3d, topdown, side, front; empty when unknown
    tile_px: int = 0
    pack_tile_px: int = 0  # what its pack says, for art that turns out to be a tileset
    triangles: int = 0  # 0 when unknown
    metres: tuple = ()  # real size, when the source states one
    guessed: frozenset = frozenset()  # which of kind, look, view and tile_px were read from a title, so they can be wrong
    pack: str = ""
    tags: str = ""
    about: str = ""     # what its maker wrote about it, in sentences: it is found by them, but not named so
    formats: list = field(default_factory=list)
    detail: str = ""
    made: str = ""      # set when the maker says AI made it; stores like Steam ask
    narrow: str = ""    # a NARROW kind its words say it is, like effect
    also: str = ""  # a second kind it is found as: a character with many clips of its own is a model and an animation
    credit: str = ""    # a licenses.CREDIT license when the art asks for a credit line instead of being CC0
    score: float = 0
    ref: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.kind == "audio":  # its pack can be pixel art seen from above; a sound is neither
            self.look, self.view, self.tile_px, self.guessed = "", "", 0, self.guessed - {"look", "view", "tile_px"}


def evidence(result, url, stated_by=""):
    return {"license": result["license"], "credit": result.get("credit"), "reason": result["reason"], "quote": result["quote"], "checked": url, "stated_by": stated_by}


class Source:
    museum = False  # photos and scans of real objects
    at_once = 4  # questions a live site gets at a time, from all searches together
    credit_only = False  # all or nearly all it has asks for credit: a game that takes only CC0 needn't wait for it
    only_placed = False  # its maker counts every model that is sent, so one is fetched to be placed and never just to look at it
    live = False  # a site that is asked for every search, not a catalog that is read once: a search waits only so long for it

    def ready(self, kind):
        """Reads what a live site needs once. The first time can take long, so it does not count as waiting for its search."""

    def forget(self):
        """Lets go of what it keeps in memory to search faster."""

    def now(self, rest):
        """The asset as its source states it right now, for a placement. Sources that keep a record per asset read it past the cache."""
        return self.get(rest)

    def origin(self, asset):
        """Where exactly the files came from, for the record; {} when the asset's page says it all."""
        return {}

    def _itself(self, asset):
        """The first of its files as its picture. None for a model, which gets drawn."""
        return None if asset.kind == "model" else self._read(asset, next(iter(asset.ref["files"].values())))


def too_soon(source, asset):
    """Whether looking at this model would be a download that its maker gives only for a placement."""
    if not getattr(source, "only_placed", False) or asset.kind != "model":
        return False
    if not net.kept(asset.ref["url"]):
        return True
    return asset.ref["sha256"] not in ("", hashlib.sha256(net.get(asset.ref["url"])).hexdigest())  # a damaged copy would be fetched again


def peek(source, asset, fmt, resolution):
    """The files of an asset, only to look at them."""
    if too_soon(source, asset):
        raise AssetError(f"{asset.author} sends the model only when it is placed. Until then there is its picture.")
    return source.fetch(asset, fmt, resolution)


# ---------- word matching shared by the pack and library sources ----------

_SAME = [{"tree", "pine", "oak", "birch", "palm"}, {"house", "building", "home", "cottage", "hut"}, {"enemy", "monster", "creature"},
         {"rock", "stone", "boulder"}, {"person", "character", "human", "man", "woman", "npc", "villager"}, {"gun", "rifle", "pistol", "weapon"},
         {"sword", "blade", "weapon"}, {"ui", "hud", "interface", "button"}, {"sound", "sfx", "audio"}, {"ground", "terrain", "floor"},
         {"medieval", "castle", "knight"}, {"scifi", "space"}, {"handdrawn", "doodle", "scribble", "sketch"}, {"potion", "flask", "elixir", "vial"}, {"handwritten", "handwriting"},
         {"hero", "warrior", "adventurer"}]
# What fonts look like whose name doesn't say it, seen on a preview: {start of the file's name: words}
_ROUNDED = "rounded round bubbly friendly playful cute kids children child cartoon readable fredoka baloo nunito lilita"  # and the known fonts of that kind, which people ask for by name
_FONT_FEEL = {"CrayonLibre": "handwritten crayon chalk", "Drybrush": "handwritten brush marker comic", "FirstTimeWriting": "handwritten thin pen", "ErraticCursive": "handwritten script cursive pen",
              "MagneticDrawing": "handwritten sketch thin", "Stampcraft": "handwritten marker comic", "FreeCheese": "comic cartoon bubble chunky kids capitals",
              "Skyte": f"{_ROUNDED} bubble chunky", "Scabber": f"{_ROUNDED} chunky handwritten marker comic", "Rainbow2000": f"{_ROUNDED} bubble chunky handwritten capitals", "Happy Font": f"{_ROUNDED} handwritten",
              "Liber": "rounded bold friendly", "Jupiteroid": "clean rounded readable",
              "Vyaz Pixel": "gothic medieval blackletter narrow", "Vaticanus": "gothic medieval old book", "Coconut": "uncial medieval celtic round", "OSerif": "fantasy medieval elegant serif",
              "Unsightly": "rune runic fantasy", "Novem": "stars constellation"}
_STOP = {"a", "an", "the", "of", "for", "and", "with", "some", "asset", "pack", "tileset", "texture", "model", "sprite", "effect", "voice", "animation"}

_PARTS = {"ii", "iii", "iv", "vi", "vii", "viii"}
_WEAK = {"two", "four", "eight", "direction", "directional", "way", "twoway", "fourway", "eightway", "frame", "animated"}  # how a sprite is drawn, not what it shows

_VIEWS = (("topdown", r"top[ -]?down|from above|bird'?s[ -]eye|overhead"), ("side", r"side[ -]?(?:view|scroll(?:er|ing)?|on)"), ("isometric", r"isometric"))


def view_named(query):
    """-> (the query without the words for a view, that view), or the query as it is with "". Left in, "top down" finds a dumpster named so before a hero."""
    for view, words in _VIEWS:
        rest = re.sub(rf"(?<![\w-])(?:{words})(?:\s+view)?(?![\w-])", " ", query, flags=re.I)
        if rest != query and any(w not in _STOP | _WEAK for w in tokens(rest)):
            return " ".join(rest.split()), view
    return query, ""


def packs_named(query, source=""):
    """[(id, title)] of the packs that are called just that."""
    said = [w for w in tokens(query) if w not in _STOP]
    return [(p["id"], p["title"]) for s in SOURCES.values() if source in ("", s.name) for p in getattr(s, "packs", ())
            if said and isinstance(p, dict) and [w for w in tokens(p.get("title", "")) if w not in _STOP] == said]


_NUMBER = {"2": "two", "4": "four", "8": "eight"}
_WAYS = re.compile(r"(?<![a-z0-9])(two|four|eight|[248])[-_ ]?(?:way|dir|direction|directional)s?(?![a-z])")


@lru_cache(maxsize=200_000)
def tokens(text):
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text).lower().replace("sci-fi", "scifi").replace("sci_fi", "scifi")
    text = re.sub(r"\bhand[-_ ]?drawn\b", "handdrawn", text)
    if "dir" in text or "way" in text:  # "hero_4dir", "four directions" and "4-way" say the same thing. One word: a file can be called just 4
        text = _WAYS.sub(lambda m: f" {_NUMBER.get(m[1], m[1])}way ", text)
    words = re.findall(r"[a-z]+|\d+", text)
    return [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in words]


@lru_cache(maxsize=256)
def _asked(query):
    """-> (the words of a search, the spellings of which a text that matches has at least one). A search goes past every name there is,
    and most have none of the words: this tells without taking each name apart."""
    words = [w for w in tokens(query) if w not in _STOP]
    any_of = set(words).union(*(g for g in _SAME if g & set(words)))
    any_of |= {spelled for joined, spelled in (("scifi", "sci"), ("handdrawn", "hand"), *((f"{n}way", part) for n in ("two", "four", "eight") for part in ("dir", "way"))) if joined in any_of}  # tokens() joins these
    return words, tuple(any_of)


_JOINED = 0.9  # less than a word of its own, or one that means the same: a grasshopper is no grass


def joined(word, names):
    """Whether one of the names begins or ends with this word: golem in golemstone. Short ones say too little: the rock in rocket."""
    return len(word) > 4 and any(n.startswith(word) or n.endswith(word) for n in names)


def match(query, name, context):
    """0 when nothing matches. A hit in the asset's own name counts most, a related word counts least."""
    words, possible = _asked(query)
    if not words:
        return 1.0 if tokens(query) or not query.strip() else 0
    text = f"{name} {context}".lower()
    if not any(spelled in text for spelled in possible):
        return 0
    called, name, context, score = name, set(tokens(name)), set(tokens(context)), 0.0
    # "0x72 dungeon tileset II": a number, a letter or a part two says nothing by itself.
    strong = [w for w in words if not (w.isdigit() or len(w) == 1 or w in _PARTS or w in _WEAK)]
    if strong and len(strong) < len(words) and not any(w in name or w in context or joined(w, name) or any(w in g and g & (name | context) for g in _SAME) for w in strong):
        return 0
    for w in words:
        near = set().union(*(g for g in _SAME if w in g)) - {w}
        score += 3 if w in name else 1.5 if w in context else 1 if near & name else _JOINED if joined(w, name) else 0.4 if near & context else 0
    # "Lenovo ThinkPad" for "lily pad": half of a joined name is all it has. A file called OakTree does mean tree, and is found by more, or has no spaces.
    if len(strong) > 1 and " " in called.strip() and len(met := [w for w in strong if w in name or w in context]) == 1 and met[0] not in tokens(text):
        score *= 0.3
    # "Barrel 01" before "Backyard Barrel Sauna".
    extra = sum(1 for w in name if w not in words and not w.isdigit())
    return score / len(words) - min(0.05 * extra, 0.3) if score else 0


_LITTLE = frozenset("a an the of in on at to from by into onto with is are and or".split())  # not "up" or "over": level up, game over


def telling(query):
    """The words of a search that a sentence can be searched for: every sentence has some of the others."""
    return " ".join(w for w in query.split() if w.lower() not in _LITTLE)


def match_told(query, told, name, context, about):
    """match(), for art its maker also wrote about. Its name and tags come first. A word that only stands in the sentences counts less: "recorded while a dog slept" is no dog. told: telling(query)"""
    called = match(query, name, context)
    if not about or not told or not (described := match(told, name, f"{context} {about}")):
        return called
    return called + 0.4 * max(described - match(told, name, context), 0)  # both without the little words, so only the sentences make a difference


def wrote(about):
    """The start of what its maker wrote about it, for a list: what the name doesn't say, like the size or what is in the pack."""
    return f'its maker wrote: "{shortened(about, 120)}"' if about else ""


def shortened(text, most):
    """Plain text of at most that length, without a word cut in half"""
    text = re.sub(r"\s+", " ", licenses.plain(text)).strip().replace('"', "'")
    return text if len(text) <= most else re.sub(r"\W*\s\S*$", "", text[:most]) + "..."


# Words that start what an asset is for, where it goes or what happens to it: "a lamp FOR my city", "a chest THAT opens".
_TURNS = frozenset("for that which who where when while with without in on at to from near behind beside under over around through toward towards into onto between after before because so i you we they he she it the".split())
_FILLER = frozenset("""i you we they he she it me my our your their his her its this these there someone somebody something anything thing everybody people
    am is are was be been being has have had do does can could should would will want wants need needs needed like looking look search searching find help see add adding how give show get got put use used using make making made don doesn isn let lets please just
    very really some any every one ones no not without player game level where when while which who what that so because as if then than
    in on at to from near behind beside under over around through toward towards into onto between after before by up down out off away about""".split())
_NOT = ("no", "without")
_THINGS_TOO = ("can", "player")  # filler that can also be the thing itself: "a CAN for my city", "a PLAYER with a hat"
_THINGS_ING = frozenset("building ring king wing string spring ceiling painting clothing lightning awning railing landing wedding evening morning sling earring swing viking icing pudding dumpling flooring lighting".split())

_AFTER_THINGS = _TURNS - set("so i you we they he she it the".split()) | {"of", "and"}  # not "can I" or "use the"


def spoken(query):
    """-> (the words of a sentence that say something about the art, those that name what is asked for). Plain words, like "old barrel", come back as they are, with nothing."""
    words = re.findall(r"[A-Za-z0-9][\w'-]*", query.replace("\u2019", "'"))
    low = [w.lower().partition("'")[0] for w in words]  # "I'm" counts as "I"

    def thing(n):
        return low[n] in _THINGS_TOO and (n > 0 and low[n - 1] in ("a", "an", "the", "my", "some") or n + 1 == len(low) or low[n + 1] in _AFTER_THINGS)
    start = next((n for n, w in enumerate(low) if w not in _FILLER and w not in _STOP or thing(n)), 0)  # "I need a lamp for my city": from the lamp on
    turn = next((n for n in range(start + 1, len(low)) if low[n] in _TURNS), 0)
    if len(words) < 4 or not turn:
        return query, []
    kept = [n for n, w in enumerate(low) if (w not in _FILLER and w not in _STOP or n < turn and thing(n)) and not (n and (low[n - 1] in _NOT or n > 1 and low[n - 2] in _NOT and low[n - 1] in _STOP))]
    if {"something", "anything"} & set(low[:start]):  # "something to sit on": it is not called sit
        return " ".join(words[n] for n in kept), []
    named = [t for n in kept if n < turn for t in tokens(words[n]) if t not in KINDS]
    while len(named) > 1 and named[-1].endswith("ing") and named[-1] not in _THINGS_ING:  # "a zombie walking": the zombie is asked for
        named.pop()
    return " ".join(words[n] for n in kept), named


def is_about(named, asset):
    """How much better an asset fits a sentence because its title has the words that name what is asked for; the last one counts most: "old rusty CAR"."""
    title = set(tokens(asset.title))
    return 0.5 * sum(w in title for w in named) / len(named) + (1 if named[-1] in title else 0)


@cache
def _animations():
    """{asset id: {"clips": [[name, seconds]], "mesh": bool, "joints": [bone names]}} for the glTF models whose words say animation; see scripts/make_animations.py."""
    return json.loads((Path(__file__).parent / "animations-index.json").read_text(encoding="utf-8"))


def is_animation(moving):
    """Clips to play on characters: no body of its own, or many clips beside the mannequin that shows them."""
    return bool(moving["clips"]) and (not moving["mesh"] or len(moving["clips"]) >= 5)


@cache
def _related():
    """{word: words assets are named with that mean about the same}; see scripts/make_related.py."""
    return json.loads((Path(__file__).parent / "related-words.json").read_text(encoding="utf-8"))


def is_english(word):
    """A word assets are named with, so it isn't looked up in other languages."""
    return word.isascii() and (word in _related() or all(w in _related() or w in _STOP or w.isdigit() for w in tokens(word)))


def other_words(query, found, enough):
    """The query again with related words, for each word that fewer than enough found assets are named with. -> [(word, related word, new query)]"""
    named = [{*tokens(a.title), *tokens(f"{a.pack} {a.tags} {a.id}")} for a in found]
    words = tokens(query)
    rare = [w for w in dict.fromkeys(words) if w not in _STOP | _WEAK and w in _related() and sum(w in n for n in named) < enough][:2]
    return [(w, r, " ".join(r if x == w else x for x in words)) for w in rare for r in [r for r in _related()[w].split() if r not in words][:3 if len(rare) == 1 else 2]]


def has_all(query, asset):
    """Whether it is named with every word, not only one of them."""
    return {w for w in tokens(query) if w not in _STOP} <= set(tokens(f"{asset.title} {asset.pack} {asset.tags} {asset.id}"))


def words_of(asset):
    return " ".join(tokens(f"{asset.title} {asset.pack} {asset.id.partition(':')[2]}"))


def _with_clips(asset, moving):
    names = [c[0] for c in moving["clips"]]
    clips = f"{len(names)} clips: {', '.join(names[:8])}{', ...' if len(names) > 8 else ''}"
    return replace(asset, narrow="animation", guessed=asset.guessed - {"kind"}, detail="; ".join(d for d in (asset.detail, clips) if d),
                   tags=f"{asset.tags} {' '.join(names)}")


def narrowed(asset):
    """The asset with the narrower kind its name, folder or pack says it is. Read from words, so it is a guess until labeled.
    Not from tags: a description like 'a steamboat with smoke' says nothing about what the picture is.
    A model whose file was read (animations-index.json) is no guess: it is an animation or it isn't."""
    if asset.narrow:  # its pack says so
        return asset
    if asset.kind == "model" and (moving := _animations().get(asset.id)):
        return _with_clips(asset, moving) if is_animation(moving) else asset
    words = words_of(asset)
    for narrow, kinds in NARROW.items():
        if asset.kind in kinds and asset.source not in _NEVER_NARROW and _NARROW_WORDS[narrow].search(words):
            # Only pictures and models can be labeled another kind, so only for those is it a guess the agent can settle.
            return replace(asset, narrow=narrow, guessed=asset.guessed | ({"kind"} if asset.kind in (*labels.PICTURES, "model") else set()))
    return asset


# What libraries call the same move.
_MOVES = [{"run", "running", "jog", "jogging", "sprint", "sprinting"}, {"walk", "walking"}, {"jump", "jumping", "leap", "hop"}, {"idle", "standing", "breathing"},
          {"attack", "attacking", "slash", "swing", "strike"}, {"punch", "punching", "hook", "jab"}, {"kick", "kicking"}, {"hit", "hurt", "damage", "knockback"},
          {"death", "die", "dying", "dead"}, {"dance", "dancing"}, {"sit", "sitting", "seated"}, {"swim", "swimming"}, {"climb", "climbing"}, {"crouch", "crouching", "sneak", "sneaking"},
          {"roll", "rolling", "dodge", "dodging"}, {"shoot", "shooting", "fire", "firing"}, {"spell", "cast", "casting", "magic"}, {"throw", "throwing"}, {"push", "pushing"},
          {"talk", "talking", "speaking"}, {"wave", "waving"}, {"block", "blocking", "parry"}]


def _clip_match(query, name):
    """Like match, for the name of a clip. Another name for the move counts nearly as much; loop and cycle say nothing about it."""
    said, name = set(tokens(query)), set(tokens(name))
    words = [w for w in tokens(query) if w not in _STOP | {"loop", "cycle"}]
    if not words:
        return 0
    score = sum(3 if w in name else 2.5 if any(w in g and g & name for g in _MOVES) else 0 for w in words) / len(words)
    return score and score - min(0.05 * len(name ^ (said - _STOP)), 0.3)  # Walk_Loop before Walk and Walk_Formal_Loop when it was asked for by name


def clip_hits(query, source="", pack="", without=()):
    """Animations with a clip of that name, or of another name for that move, like 'jump': their file names don't say which clips are inside.
    Only those of one source or pack when asked, or not of some sources, and those are picked before anything is fetched."""
    out = []
    for asset_id, moving in _animations().items():
        site = re.split(r"[:/]", asset_id, maxsplit=1)[0]
        if source and site != source or site in without or pack and not asset_id.startswith(f"{pack}:"):
            continue
        hits = {c[0]: score for c in moving["clips"] if (score := _clip_match(query, c[0]))}
        if is_animation(moving) and hits:
            try:
                asset = narrowed(find(asset_id)[1])
                out.append(replace(asset, score=max(hits.values()), detail=f"{asset.detail}; clips for '{query}': {', '.join(hits)}"))
            except AssetError:  # gone from its source since the index was made
                pass
    return out


_SAYS_NO_NAME = {w for g in _MOVES for w in g} | {"up", "down", "left", "right", "front", "back", "side", "north", "south", "east", "west", "frame", "anim", "animation",
                                                  "strip", "sheet", "spritesheet", "sprite", "loop", "cycle", "4way", "8way", "png", "gif", "webp"}


def _who(a):
    """Its folder and what its name says besides the move, the direction and the number: knight_idle and orc_attack are two characters."""
    return posixpath.dirname(a.id), frozenset(w for w in tokens(a.title) if w not in _SAYS_NO_NAME and not w.isdigit())


def _characters(assets):
    """{who: [names of the files]}"""
    out = {}
    for a in assets:
        out.setdefault(_who(a), []).append(a.title)
    return out


def moves_of(asset, end=math.inf):
    """The names of the moves a character comes with: the clips in a model, or the files of the same character beside a sprite. None: can't be told without more work.
    end: when a model that is still loading is let go (time.monotonic())."""
    if moving := _animations().get(asset.id):
        return [c[0] for c in moving["clips"]]
    if "clips" in asset.ref:  # its source has read the file
        return asset.ref["clips"]
    if asset.kind == "model":
        if "no skeleton" in asset.detail:
            return []
        if "glb" not in asset.formats or "entry" in asset.ref and "files" not in asset.ref:
            return None
        with net.light(25 * 2**20, end):  # not every source says how big a model is
            files = peek(SOURCES[asset.source], asset, "glb", "1k")
        return next(([c[0] for c in glb.motion(data)["clips"]] for name, data in files.items() if name.endswith(".glb")), None)
    if asset.kind != "sprite" or not hasattr(SOURCES[asset.source], "in_pack"):
        return None
    if "entry" in asset.ref and "files" not in asset.ref:
        names = max(_characters(in_pack(asset.id)).values(), key=lambda names: sum(any(g & set(tokens(n)) for n in names) for g in _MOVES), default=[])  # of a pack: the one with most
    elif (head := asset.id.rpartition(":")[0]) != asset.source:
        names = _characters(in_pack(head)).get(_who(asset), [])
    else:
        return None
    return names if len(names) > 1 and any(g & set(tokens(n)) for g in _MOVES for n in names) else None  # one file can hold every move without saying so


def _stated(asset):
    """What a source says about it, without what its maker wrote."""
    return asset.detail.partition(' wrote: "')[0]


def seconds_of(asset):
    """How long a sound or an animation is, one number for each clip in it; none when it isn't stated."""
    if moving := _animations().get(asset.id):
        return [seconds for _, seconds in moving["clips"]]
    return [float(s) for s in re.findall(r"(?:^|, )(\d[\d.]*) s(?=,|$)", _stated(asset))[:1]]


def loops(asset):
    """Whether it can play over and over, by what its source says or by its name. None: not stated."""
    if "loops" in asset.ref:
        return asset.ref["loops"]
    names = [asset.title, *(c[0] for c in _animations().get(asset.id, {"clips": []})["clips"])]
    return True if re.search(r"\bloops?\b", _stated(asset)) or any({"loop", "loops", "looping"} & set(tokens(n)) for n in names) else None


@cache
def _bodies():
    """{asset id: [skeleton, whether its face can move]}, both as body_of says them; see scripts/make_bodies.py."""
    return json.loads((Path(__file__).parent / "bodies-index.json").read_text(encoding="utf-8"))


def known_body(asset):
    """What body_of says, as far as it is known without opening the model: None for what is not."""
    if asset.id in _bodies():
        return tuple(_bodies()[asset.id])
    if asset.source == "avatars":  # all of them are .vrm files, which must have the bones of a person
        return "person", None
    return ("none", False) if "no skeleton" in asset.detail else (None, None)


def body_of(asset, end=math.inf):
    """-> (the skeleton of a model: "person", "animal", "other" or "none", whether its face can move), None for what can't be told. It reads the file.
    end: as in moves_of."""
    known = known_body(asset)
    if None not in known:
        return known
    if "glb" not in asset.formats or "entry" in asset.ref and "files" not in asset.ref:
        return known
    with net.light(25 * 2**20, end):
        files = peek(SOURCES[asset.source], asset, "glb", "1k")
    data = next((data for name, data in files.items() if name.endswith(".glb")), None)
    return known if data is None else (known[0] or motion.body(data), glb.moving_face(data))


def knows_moves(asset):
    """Whether moves_of can tell without a download."""
    return asset.id in _animations() or asset.ref.get("clips") is not None


def with_moves(names, wanted):
    """Those of the wanted moves that one of the names says, also as Flying or flyA."""
    said = [n for name in names for n in (name, re.sub(r"([A-Za-z]{3,})(?:ing|[A-Z]\b)", r"\1", name))]
    return [w for w in wanted if any(_clip_match(w, n) > 2 for n in said)]


def sets_of(found, thing_of, things):
    """Which packs and which maker have most of a list of things. -> [(name, how to ask for it, [things])], the fullest first; only those with half of the list or more."""
    packs, makers = {}, {}
    for a in found:
        t = things[thing_of[a.id]]
        if not set(tokens(t)) <= set(tokens(a.title)):  # a tag can name what it only goes with
            continue
        head = a.id.rpartition(":")[0]
        if head == a.source:
            head = f"{a.source}:{a.pack}" if re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)+", a.pack) else ""
        if a.pack and head and hasattr(SOURCES[a.source], "in_pack"):
            packs.setdefault((a.pack, f'pack="{head}"'), {})[t] = 1
        name = re.split(r"\s*[(,]", a.author)[0]
        if maker := re.sub(r"[^\w-]", "", name):
            makers.setdefault((name, f"by:{maker}"), {})[t] = 1

    def fullest(sets, most):
        return [(name, ask, [t for t in things if t in has]) for (name, ask), has in sorted(sets.items(), key=lambda s: -len(s[1])) if len(has) > 1 and len(has) * 2 >= len(things)][:most]
    best = fullest(packs, 2)
    return best + [m for m in fullest(makers, 1) if not best or len(m[2]) > len(best[0][2])]


def ways(asset):
    """In how many directions its source says a character is drawn, or 0."""
    said = tokens(f"{asset.title} {asset.pack} {asset.tags} {asset.detail}") if asset.kind == "sprite" else ()
    return 8 if "eightway" in said else 4 if "fourway" in said else 0


_PRINTS = {"painting", "engraving", "print", "etching", "portrait", "museum", "drawing", "art", "artwork", "photo"}


def words_met(query, asset):
    """How many of the words it is named or described with, or with a word that means the same."""
    has = set(tokens(f"{asset.title} {asset.pack} {asset.tags} {asset.id} {asset.about}"))
    return sum(w in has or joined(w, has) or any(w in g and g & has for g in _SAME) for w in dict.fromkeys(tokens(query)) if w not in _STOP)


ENOUGH = 24


def only_near(found, query, enough=ENOUGH):
    """Without what meets a single word of a phrase, when a page full meets more. -> (what is left, how many are gone)
    "dungeon characters four directions" is no search for every character there is."""
    if len({w for w in tokens(query) if w not in _STOP}) < 2:
        return found, 0
    near = [a for a in found if words_met(query, a) > 1]
    return (near, len(found) - len(near)) if len(near) >= enough else (found, 0)


def asks_sound(query):
    return kind_named(query) in ("audio", "voice") or bool({"sound", "audio", "sfx", "music", "song", "noise", "voice", "jingle"} & set(tokens(query)))


def asks_prints(query):
    return bool(_PRINTS & set(tokens(query)))


def museum_last(found, query, kind):
    """A print of a knight or a photo of an old coin is no sprite: behind the game art, unless pictures like that are asked for."""
    if kind in ("background", "texture") or asks_prints(query):
        return found
    return sorted(found, key=lambda a: a.kind != "model" and getattr(SOURCES.get(a.source), "museum", False))


def is_kind(asset, kind):
    return kind in (asset.narrow, asset.also) if kind in NARROW else asset.kind == kind


def base_kinds(kind):
    """The kinds the sources know, to ask them for this one."""
    return NARROW.get(kind, (kind,))


def about_pictures(query):
    """"dungeon tileset" asks for something to see, so no sounds."""
    words = set(tokens(query))
    return bool(words & {"tileset", "sprite", "spritesheet", "texture", "model"}) and not words & {"sound", "sfx", "audio", "music", "song", "voice", "ambience"}


def can_have(source, kind, related=False):
    """Whether asking this source for that kind can find anything. related: with other words than those of the search."""
    return not (kind in NARROW and source in _NEVER_NARROW or related and kind == "animation" and source in _SINGLE_MODELS)


def may_be(asset, kind):
    """A kind that was only read from a title or file name does not rule out another kind of picture."""
    if kind in NARROW:
        return is_kind(asset, kind)
    if kind == "font" and asset.kind != "font" and "entry" not in asset.ref and "font" not in tokens(asset.title):
        return False  # one picture is only a font when it says so; a pack can hold some
    # An animation's guessed kind is animation or model, never a picture.
    return kind in ("", asset.kind) or "kind" in asset.guessed and kind in labels.PICTURES and asset.narrow != "animation"


def of_kind(found, kind):
    """What is or may be this kind; the ones that only may be rank lower."""
    # One picture that doesn't say it is a tileset seldom is one; a pack can well hold tiles.
    return [a if kind in ("", a.kind) else replace(a, score=a.score * (0.4 if kind == "tileset" and "entry" not in a.ref else 0.8)) for a in found if may_be(a, kind)]


def _by_name(query, asset, place):
    """A museum searches everything written about an object, so a panel can come first for "hero walk". One that is named so counts like any
    other art, the others come behind what is, in the museum's own order."""
    return replace(asset, score=max(0.8 * match(query, asset.title, asset.tags), 0.3) - place / 1000)


def of_museum(found, kind):
    """Like of_kind, for photos of real objects: one can pass for a sprite or a background, but a vase is no surface, tileset or button."""
    return of_kind(found if kind in ("", "sprite", "background") else [a for a in found if a.kind == kind], kind)


def view_in(kind, look, view):
    """-> (the view of one file in a pack with this look and view, which of the two are guesses)
    A model is 3d whatever its pack says. A 3D pack says nothing sure about the pictures in it, and a 2D pack nothing about its models."""
    pack_3d = view == "3d" or look == "lowpoly"
    if kind == "model":
        return "3d", set() if pack_3d else {"look"}
    return view, {"look", "view"} if pack_3d and kind != "texture" else set()


def kind_named(query):
    """"tileset" alone asks for a kind of asset, not for that word in a title."""
    words = tokens(query)
    kinds = [w for w in words if w in KINDS]
    return kinds[0] if len(kinds) == 1 and all(w in _STOP or w in KINDS for w in words) else ""


NAMED_KINDS = ("sprite", "tileset", "background", "ui")  # what kind_of reads from a file's name and folder, so it can be wrong


def kind_of(path):
    low = path.lower()
    ext = low.rsplit(".", 1)[-1]
    if ext in MODEL_EXT:
        return "model"
    if ext in AUDIO_EXT:
        return "audio"
    if ext in labels.FONT_EXT:
        return "font"
    if ext not in IMAGE_EXT:
        return ""
    if re.search(r"tile[-_ ]?(set|map|sheet)", posixpath.basename(low)):
        return "tileset"
    if re.search(r"(^|/)(hud|ui|gui|interface|cursors?|buttons?)(/|$)", posixpath.dirname(low)):
        return "ui"
    if re.search(r"(^|/)(backgrounds?|layers)/", low):
        return "background"
    return "sprite"


_FMT_DIR = re.compile(r"(^|/)(?:fbx|gltf|glb|obj|blend|dae)(?: format)?(?:\([^/]*\))?/", re.I)
_SKIP = re.compile(r"(^|/)(__macosx|samples?|previews?|\.git|\.github)/|(^|/)(preview|sample|mockup|license)[^/]*$", re.I)


def index_files(paths):
    """Groups a pack's files into assets: the same model in fbx, obj and gltf is one asset with three formats."""
    paths = [p for p in paths if not _SKIP.search(p)]
    # Images beside a model, or in a texture folder of a pack with models, are its parts, not sprites.
    model_dirs = {posixpath.dirname(p) for p in paths if kind_of(p) == "model"}
    has_sheet = any(kind_of(p) == "tileset" for p in paths)
    groups = {}
    for p in paths:
        kind = kind_of(p)
        is_image = p.rsplit(".", 1)[-1].lower() in IMAGE_EXT
        if not kind or (is_image and model_dirs and (posixpath.dirname(p) in model_dirs or "textur" in p.lower())):
            continue
        # Kenney packs hold the sheet and also every tile as its own file; the sheet is enough.
        if has_sheet and kind == "sprite" and re.search(r"tiles?/(.*/)?tile[-_ ]?\d+\.\w+$", p, re.I):
            continue
        stem, ext = p.rsplit(".", 1)
        stem = re.sub(r"\.(gltf|glb)$", "", stem, flags=re.I)
        key = _FMT_DIR.sub(r"\1", stem) if kind == "model" else p
        groups.setdefault(key, (kind, {}))[1][ext.lower()] = p
    return groups


def name_of(key):
    """The file's name, or its folder's when the file is only called model or scene."""
    name, above = posixpath.basename(key), posixpath.dirname(key)
    if not re.fullmatch(r"(model|scene|untitled)([-_ ]?\d+)?", name, re.I):
        return name
    while re.fullmatch(r"gl(tf|b)|ve|pngs?|models?|thumbnails?|raw files|exports?|final.*|\d+", posixpath.basename(above).strip(), re.I):
        above = posixpath.dirname(above)
    return posixpath.basename(above).strip() or name


def formats_of(kind, files):
    """A .gltf with loose parts is offered as glb, because it gets packed into one file."""
    if kind != "model":
        return sorted(files)
    return sorted(set(files) - {"gltf"} | ({"glb"} if "gltf" in files else set()))


def model_files(files, fmt, paths, read):
    """One model as {filename: bytes}. glb is always a single file."""
    if fmt == "glb" and "glb" in files:
        return {"model.glb": read(files["glb"])}
    if fmt == "glb" and "gltf" in files:
        base = posixpath.dirname(files["gltf"])
        return {"model.glb": glb.pack(read(files["gltf"]), lambda rel: read(posixpath.normpath(posixpath.join(base, rel))))}
    if fmt == "glb" and (have := next((f for f in ("fbx", "obj") if f in files), None)):
        return {"model.glb": convert.to_glb(model_files(files, have, paths, read))}
    if fmt == "gltf" or fmt not in files:
        raise AssetError(f"No {fmt} version. This model comes as: {', '.join(formats_of('model', files))}.")
    out = {f"model.{fmt}": read(files[fmt])}
    if fmt == "obj":
        return obj_files(files["obj"], out["model.obj"], paths, read)
    base = posixpath.dirname(files[fmt])
    near = [p for p in paths if posixpath.dirname(p) == base and p.rsplit(".", 1)[-1].lower() in STILL_EXT]
    if len(near) > 4:
        near = []
    if fmt == "fbx":  # it names its pictures, often by a path on the artist's own computer
        named = {n.decode("latin-1").lower() for n in re.findall(rb"[^\x00-\x1f\\/:*?\"<>|]+\.(?:png|jpe?g|webp)", out["model.fbx"], re.I)}
        at = Counter(posixpath.basename(p).lower() for p in paths)
        near += [p for p in paths if p not in near and posixpath.basename(p).lower() in named and at[posixpath.basename(p).lower()] == 1][:16]
    out.update({posixpath.basename(p): read(p) for p in near})
    return out


def unused(name, taken):
    """name, or a numbered one when a file called that is already there."""
    taken, new, n = {t.lower() for t in taken}, name, 2
    while new.lower() in taken:
        new, n = f"{n}-{name}", n + 1
    return new


def obj_files(path, data, paths, read):
    """An .obj with the materials and textures it names. They can lie anywhere in the pack, so they are put beside the model and the names changed to match."""
    known, out, names = {p.lower(): p for p in paths}, {}, {}

    def beside(line, base):
        """The line with the file it names replaced by its new name. Options can stand before the name, and names can hold spaces."""
        words, i = line.split(), 1
        while i < len(words) and words[i].startswith("-"):
            i += 1
            while i < len(words) and re.fullmatch(r"[-+]?[\d.]+(e[-+]?\d+)?|on|off|[rgbmlz]|sphere|cube_\w+", words[i], re.I):
                i += 1
        name = " ".join(words[i:]).replace("\\", "/")
        found = known.get(posixpath.normpath(posixpath.join(base, name)).lower())
        if not found:  # some exporters write the path on the artist's own computer
            same = [p for p in paths if posixpath.basename(p).lower() == posixpath.basename(name).lower()]
            found = same[0] if len(same) == 1 else None
        if not found:
            return line, None
        if found not in names:
            names[found] = unused(posixpath.basename(found), ["model.obj", *names.values()])
        return " ".join([*words[:i], names[found]]), found

    def rewrite(text, base, rx, use):
        lines = text.decode("utf-8", "surrogateescape").splitlines()
        for n, line in enumerate(lines):
            if re.match(rx, line, re.I):
                lines[n], found = beside(line, base)
                if found and names[found] not in out:
                    out[names[found]] = b""  # taken, so a file that names itself can't loop
                    out[names[found]] = use(found)
        return ("\n".join(lines) + "\n").encode("utf-8", "surrogateescape")

    def material(mtl):
        return rewrite(read(mtl), posixpath.dirname(mtl), r"\s*(map_\w+|bump|disp|decal|refl|norm)\s", read)
    model = rewrite(data, posixpath.dirname(path), r"\s*mtllib\s", material)
    return {"model.obj": model} | out


def license_files(paths):
    """The texts in a pack that can say what its license is."""
    return [p for p in paths if re.search(r"licen[cs]e|copying|credits|read ?me|^ofl\b", posixpath.basename(p), re.I)
            and posixpath.splitext(p)[1].lower() in ("", ".txt", ".md", ".html")]


def read_member(z, name):
    if z.getinfo(name).file_size > MAX_MEMBER:
        raise AssetError(f"{name} is over {MAX_MEMBER // 2**20} MB unpacked.")
    return z.read(name)


# ---------- Poly Haven: official API ----------

class PolyHaven(Source):
    name = "polyhaven"
    label = "Poly Haven (polyhaven.com), whole site, live"
    TYPES = {"texture": "textures", "model": "models", "hdri": "hdris"}
    CODE = {0: "hdri", 1: "texture", 2: "model"}
    MAPS = {"color": ("diffuse", "diff", "color", "col", "col_01", "col_1"), "normal": ("nor_gl",), "roughness": ("rough",),
            "ao": ("ao",), "height": ("displacement",), "metalness": ("metal",)}

    live = True

    def ready(self, kind):
        for k in base_kinds(kind) if kind else self.TYPES:
            if k in self.TYPES:
                self._all(k)

    def _all(self, kind):
        return net.get_list(f"https://api.polyhaven.com/assets?type={self.TYPES[kind]}", DAY / 2)

    def _asset(self, slug, d, score=0.0):
        kind = self.CODE[d["type"]]
        size = " x ".join(f"{x / 1000:.1f}" for x in d["dimensions"]) + " m" if kind != "hdri" and d.get("dimensions") else ""
        metres = tuple(x / 1000 for x in d["dimensions"]) if size else ()
        known = json.loads(json.dumps(d.get("attributes") or {}).replace("_", " "))  # "partly_cloudy"
        # What tells one sky or surface from the next. The rest only helps to find it.
        said = [f"{known[k]}{what}" for k, what in (("time of day", ""), ("weather", ""), ("season", ""), ("contrast", " contrast")) if isinstance(known.get(k), str)] if kind == "hdri" else \
            [w for k in ("material", "condition") for w in known.get(k) or [] if isinstance(w, str)]
        also = [w for v in known.values() for w in (v if isinstance(v, list) else [v]) if isinstance(w, str)]
        return Asset(f"polyhaven:{slug}", self.name, d["name"], kind, ", ".join(d["authors"]), f"https://polyhaven.com/a/{slug}",
                     look="realistic", view="3d", tags=" ".join(dict.fromkeys([*d.get("tags", []), *d.get("categories", []), *also])), about=d.get("description") or "",
                     formats=["fbx", "glb"] if kind == "model" else [], triangles=d.get("polycount") or 0, metres=metres, detail=", ".join(filter(None, [size, *said])), score=score, ref={"slug": slug})

    def search(self, query, kind):
        if kind and kind not in self.TYPES:
            return []
        lists = [self._all(k) for k in ([kind] if kind else self.TYPES)]
        if not query.strip():
            return [self._asset(s, d, 1) for known in lists for s, d in sorted(known.items(), key=lambda x: -x[1].get("download_count", 0))]
        known = {slug: d for some in lists for slug, d in some.items()}
        url = "https://api.polyhaven.com/search?" + urllib.parse.urlencode({"q": query} | ({"t": self.TYPES[kind]} if kind else {}))  # without a type it looks through all
        # Its search compares meaning and always fills the list; under 0.5 the hits have nothing to do with the words.
        return [self._asset(h["slug"], known[h["slug"]], h["score"] * 3) for h in net.get_json(url, DAY)["results"] if h["slug"] in known and h["score"] >= 0.5]

    def get(self, rest):
        for k in self.TYPES:
            known = self._all(k)
            if rest in known:
                return self._asset(rest, known[rest])
        raise AssetError(f"Poly Haven has no asset called {rest}.")

    def check_license(self, asset):
        url = "https://polyhaven.com/license"
        text = licenses.plain(net.get(url, DAY).decode("utf-8", "replace"))
        start = text.find("Asset License")
        return evidence(licenses.classify(text[start:start + 500] if start >= 0 else ""), url)

    def thumb(self, asset):
        return net.get(f"https://cdn.polyhaven.com/asset_img/thumbs/{asset.ref['slug']}.png?width=256&height=256")

    def _file(self, f):
        data = net.get(f["url"])
        if hashlib.md5(data).hexdigest() != f["md5"]:
            raise AssetError(f"Damaged download (checksum differs): {f['url']}")
        return data

    def fetch(self, asset, fmt, resolution):
        files = net.get_json(f"https://api.polyhaven.com/files/{asset.ref['slug']}", DAY)

        def at(tree):
            if resolution.lower() not in tree:
                raise AssetError(f"No {resolution} version. Available: {', '.join(sorted(tree, key=lambda r: int(r[:-1])))}.")
            return tree[resolution.lower()]

        if asset.kind == "hdri":
            return {"hdri.hdr": self._file(at(files["hdri"])["hdr"])}
        if asset.kind == "texture":
            lower, out = {k.lower(): v for k, v in files.items()}, {}
            for ours, names in self.MAPS.items():
                tree = next((lower[n] for n in names if n in lower), None)
                if tree:
                    out[f"{ours}.jpg"] = self._file(at(tree)["jpg"])
            if "color.jpg" not in out:
                raise AssetError(f"Found no color map for {asset.id}. Poly Haven lists: {', '.join(files)}.")
            return out
        source = "gltf" if fmt == "glb" else fmt
        if source not in files:
            raise AssetError(f"No {fmt} version of {asset.id}.")
        main = at(files[source])[source]
        parts = main.get("include", {})
        if fmt == "glb":
            return {"model.glb": glb.pack(self._file(main), lambda rel: self._file(parts[rel]))}
        return {f"model.{fmt}": self._file(main), **{posixpath.normpath(p): self._file(f) for p, f in parts.items()}}


# ---------- ambientCG: official API ----------

class AmbientCG(Source):
    live = True
    name = "ambientcg"
    label = "ambientCG (ambientcg.com), whole site, live"
    MAPS = {"Color": "color", "NormalGL": "normal", "Roughness": "roughness", "AmbientOcclusion": "ao", "Displacement": "height",
            "Metalness": "metalness", "Opacity": "opacity"}

    def _find(self, files=False, **params):
        params |= {"include": ("downloadData," if files else "") + "tagData,imageData,displayData", "limit": 100}
        return net.get_json("https://ambientcg.com/api/v2/full_json?" + urllib.parse.urlencode(params), DAY)["foundAssets"]

    MADE = {"PBRPhotogrammetry": "a scan of the real thing", "PBRProcedural": "made in a program, not a photo"}  # the others say nothing sure

    def _asset(self, d, score=0.0):
        metres = tuple(d[k] / 100 for k in ("dimensionX", "dimensionY")) if d.get("dimensionX") and d.get("dimensionY") else ()  # it gives centimetres
        return Asset(f"ambientcg:{d['assetId']}", self.name, d["displayName"], "hdri" if d["dataType"] == "HDRI" else "texture", "ambientCG",
                     f"https://ambientcg.com/a/{d['assetId']}", look="realistic", view="3d", tags=" ".join(d.get("tags") or []), score=score,
                     metres=metres, detail=", ".join(filter(None, [_metres(metres), self.MADE.get(d.get("creationMethod"), "")])), ref={"data": d})

    def search(self, query, kind):
        types = [t for k, t in (("texture", "Material"), ("hdri", "HDRI")) if kind in ("", k)]
        if not types:
            return []
        # ambientCG wants every word to match, so fall back to single words, the last (usually the noun) first.
        tries = [query, *reversed(query.split())] if " " in query else [query]
        found = next((got for q in tries if (got := self._find(q=q, type=",".join(types)))), [])
        return [self._asset(d, match(query, d["displayName"], " ".join(d.get("tags") or [])) * 0.8) for d in found]

    def get(self, rest):
        for d in self._find(files=True, id=rest):
            if d["assetId"] == rest and d["dataType"] in ("Material", "HDRI"):
                return self._asset(d)
        raise AssetError(f"ambientCG has no texture or HDRI called {rest}.")

    def check_license(self, asset):
        url = "https://docs.ambientcg.com/license/"
        text = licenses.plain(net.get(url, DAY).decode("utf-8", "replace"))
        start = text.find("All ambientCG assets are provided")
        return evidence(licenses.classify(text[start:start + 300] if start >= 0 else ""), url)

    def thumb(self, asset):
        return net.get(asset.ref["data"]["previewImage"]["256-PNG"])

    def fetch(self, asset, fmt, resolution):
        data = asset.ref["data"] if "downloadFolders" in asset.ref["data"] else self.get(asset.id.partition(":")[2]).ref["data"]  # a search leaves the files out
        groups = data["downloadFolders"]["default"]["downloadFiletypeCategories"].values()
        files = {f["attribute"].upper(): f for g in groups for f in g["downloads"]}
        res = resolution.upper()
        pick = next((files[a] for a in (f"{res}-JPG", f"{res}-HDR", res) if a in files), None)
        if not pick:
            raise AssetError(f"No {resolution} version of {asset.id}. Available: {', '.join(files)}.")
        data, out = net.get(pick["fullDownloadPath"]), {}
        if not zipfile.is_zipfile(io.BytesIO(data)):
            raise AssetError(f"{pick['fileName']} is not a zip.")
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for n in z.namelist():
                stem, _, ext = posixpath.basename(n).rpartition(".")
                if asset.kind == "hdri" and (stem.endswith("_TONEMAPPED") and ext.lower() == "jpg" if fmt == "cube" else ext.lower() in ("hdr", "exr")):  # the maker's own normal picture of the sky, for a cube
                    out[f"hdri.{ext.lower()}"] = read_member(z, n)
                elif asset.kind == "texture" and stem.rsplit("_", 1)[-1] in self.MAPS:
                    out[f"{self.MAPS[stem.rsplit('_', 1)[-1]]}.{ext.lower()}"] = read_member(z, n)
        if not out:
            raise AssetError(f"Nothing usable inside {pick['fileName']}.")
        return out


# ---------- Poly Pizza and PSX Pizza: official API, needs a free key ----------

class PolyPizza(Source):
    live = True
    name = "polypizza"
    KEY = "POLY_PIZZA_API"
    API = "https://api.poly.pizza/v1.1"
    NO_KEY = ("needs a free key. In the Claude Code plugin the user sets it with /plugin configure game-assets; otherwise they run this in their own terminal: "
              "uvx game-assets key poly-pizza")

    @property
    def label(self):
        return "Poly Pizza (poly.pizza), CC0 and CC-BY models on the whole site, live; its PSX Pizza when the words say psx, ps1 or retro" + ("" if keys.get(self.KEY) else f", OFF: {self.NO_KEY}")

    def _asset(self, d, score=0.0, site=""):
        site = (d.get("Site") or site or "").lower()
        host = "psx.poly.pizza" if site == "psx" else "poly.pizza"
        return Asset(f"polypizza:{d['ID']}", self.name, d["Title"], "model", d["Creator"]["Username"], f"https://{host}/m/{d['ID']}", look="lowpoly", view="3d", guessed=frozenset({"look"}),
                     about=shortened(d.get("Description") or "", 300), tags=" ".join([*(d.get("Tags") or []), d.get("Category") or ""]) + (" psx retro" if site == "psx" else ""), formats=["glb"],
                     triangles=d.get("Tri Count") or 0, detail=", ".join(x for x in ("animated" if d.get("Animated") else "", "PS1 style" if site == "psx" else "") if x),
                     credit=licenses.classify(d["Licence"])["credit"] or "", score=score, ref={"data": d})

    def search(self, query, kind):
        if kind not in ("", "model") or not query.strip() or not keys.get(self.KEY):
            return []
        out, told = {}, telling(query)
        # A free key has 3,000 requests a month, so as few as will do: PSX Pizza only when its look is asked for, and the CC0 ones by themselves (License=1) only when the
        # first 32 are not all there is. The names are case-sensitive; a wrong one is ignored without an error.
        for site in ("", "psx") if {"psx", "ps1", "retro"} & set(tokens(query)) else ("",):
            url = f"{self.API}/search/{urllib.parse.quote(query.strip(), safe='')}?Limit=32" + (f"&site={site}" if site else "")
            got_back = self._ask(url, WEEK)
            rows = got_back["results"] + (self._ask(f"{url}&License=1", WEEK)["results"] if got_back.get("total", 0) > len(got_back["results"]) else [])
            for d in rows:
                if (got := licenses.classify(d["Licence"]))["license"] or got["credit"]:
                    a = self._asset(d, site=site)
                    out.setdefault(d["ID"], replace(a, score=max(match_told(query, told, a.title, a.tags, a.about), 0.5)))  # their search found it, by words we may not see
        return list(out.values())

    _refused = {}  # {key: until when it isn't asked again}

    def _ask(self, url, max_age):
        key = keys.get(self.KEY)
        why = ("Poly Pizza refuses the key. Either its free requests for this month are used up (3,000), or the key is wrong: poly.pizza/settings/api shows the user which. "
               "What it has is missing here until then")
        try:
            # What is kept from before still counts.
            return net.get_json(url, max_age) if self._refused.get(key, 0) < time.monotonic() or net.kept(url, max_age) else self._no(why)
        except AssetError as e:
            if not re.search(r"HTTP Error 40[13]", str(e)):
                raise
            self._refused[key] = time.monotonic() + 1800
            raise AssetError(why) from e

    @staticmethod
    def _no(why):
        raise AssetError(why)

    def _model(self, rest, max_age):
        if not re.fullmatch(r"[A-Za-z0-9_-]+", rest):
            raise AssetError(f"Not a Poly Pizza id: {rest}")
        if not keys.get(self.KEY):
            raise AssetError(f"Poly Pizza {self.NO_KEY}")
        return self._ask(f"{self.API}/model/{rest}", max_age)

    def get(self, rest):
        return self._asset(self._model(rest, WEEK))

    def check_license(self, asset):
        d = self._model(asset.ref["data"]["ID"], 3600)
        link = re.search(r"Licence at (https://\S+)$", d.get("Attribution") or "")
        return evidence(licenses.classify(f"{d['Licence']} {link.group(1) if link else ''}"), asset.page)

    def thumb(self, asset):
        return net.get(asset.ref["data"]["Thumbnail"])

    def fetch(self, asset, fmt, resolution):
        if fmt != "glb":
            raise AssetError("Poly Pizza models come as glb only.")
        data = net.get(asset.ref["data"]["Download"])
        if data[:4] != b"glTF":
            raise AssetError(f"Poly Pizza did not send a model for {asset.id}.")
        return {"model.glb": data}


# ---------- CC0 packs in public GitHub repos, pinned to a commit ----------

class GitPacks(Source):
    def __init__(self, name, label, extra=None):
        self.name, self._label, self.extra = name, label, extra
        packs = json.loads((Path(__file__).parent / "packs.json").read_text(encoding="utf-8"))
        self._bundled = [p for p in packs if p["source"] == name]
        self.forget()

    def forget(self):
        self._indexes, self._names = {}, {}

    @property
    def packs(self):
        """The packs that come with the tool, then the repos the user added. Adding a bundled one again replaces it."""
        mine = json.loads(self.extra.read_text(encoding="utf-8")) if self.extra and self.extra.exists() else []
        replaced = {p["id"] for p in mine}
        return [p for p in self._bundled if p["id"] not in replaced] + mine

    @property
    def label(self):
        return f"{self._label}, {len(self.packs)} packs"

    def pack(self, pack_id):
        return next((p for p in self.packs if p["id"] == pack_id), None)

    def index(self, p):
        key = tuple(p.get(k) for k in ("id", "ref", "only", "skip", "kind"))
        if key not in self._indexes:
            paths = [f for f in pack_paths(p) if chosen(p, f)]
            kind = p.get("kind")
            # A narrower kind like effect stays the base kind here; _asset sets it as the narrow one.
            self._indexes[key] = {k: (kind if kind and kind not in NARROW and k_ == "sprite" else k_, files) for k, (k_, files) in index_files(paths).items()}
        return self._indexes[key]

    def rows(self, p):
        """{the first file: (title, what the row holds)} and the files a search leaves out, for a pack whose animations are a file for each frame (its "frames").
        Rows that share a folder are one thing: a hero's walk down, left, right and up. Their files keep their own ids."""
        known = id(self.index(p)), "rows"
        if known not in self._names:
            folders, first, hidden = {}, {}, set()
            for key in self.index(p):
                if m := re.fullmatch(r"(.*/)?([^/]*?)[-_ ]?(\d+)\.\w+", key):
                    folders.setdefault(m[1] or "", {}).setdefault(m[2], {})[int(m[3])] = key
            for folder, found in folders.items():
                whole = {name: files for name, files in sorted(found.items()) if name and len(files) > 2 and sorted(files) == [*range(min(files), max(files) + 1)]}
                if not whole:
                    continue
                keys = [files[n] for files in whole.values() for n in sorted(files)]
                said = [re.sub(r"(\d+)\.\w+$", lambda m, files=files: f"{m[1]}-{max(files)}", posixpath.basename(files[min(files)])) for files in whole.values()]
                about = f"{len(keys)} pictures, a file each: {', '.join(said)}. A row goes in one slot, by that name"
                first[keys[0]] = posixpath.basename(folder.rstrip("/")) or next(iter(whole)), about
                hidden |= {*keys[1:]}
            self._names[known] = first, hidden
        return self._names[known]

    def _title(self, p, key):
        """A file that is only called attack_sheet is named after its folder too, in a pack that says so."""
        above = [f for f in key.split("/")[:-1] if not re.fullmatch(r"audio|layers|tiles|\d+-tile", f)]
        return f"{above[-1]} {name_of(key)}" if above and p.get("named_by") == "folder" else name_of(key)

    def _named(self, p):
        """[(key, the name, what else says something about it)] of a pack. A search reads all of them, so they are worked out once."""
        index = self.index(p)
        known = id(index), p['title'], p['tags']  # an index is kept for good, so its id stays its own
        if known not in self._names:
            first, hidden = self.rows(p) if p.get("frames") else ({}, ())
            self._names[known] = [(key, first[key][0] if key in first else self._title(p, key), f"{first[key][1] if key in first else ''} {p.get('words', {}).get(key, '')} {p['title']} {p['tags']} {posixpath.dirname(key)} {_FONT_FEEL.get(re.split(r'[-!.]', posixpath.basename(key))[0], '')}")
                                      for key in index if key not in hidden]
        return self._names[known]

    def _asset(self, p, key, score=0.0):
        kind, files = self.index(p)[key]
        view, guessed = view_in(kind, p["look"], p["view"])
        triangles, metres = p.get("models", {}).get(key, (0, ()))
        narrow = p.get("kind") if kind in NARROW.get(p.get("kind"), ()) else ""  # the user said what the pack holds: no guess
        if kind in NAMED_KINDS and kind != p.get("kind") and not narrow:
            guessed.add("kind")
        about = p.get("about", {}).get(key, "")
        return Asset(f"{p['id']}:{key}", self.name, self._title(p, key), kind, p["author"], p["page"], look=p["look"],
                     view=view, guessed=frozenset(guessed),
                     tile_px=p["tile_px"] if kind == "tileset" else 0, pack_tile_px=p["tile_px"], pack=p["title"], tags=" ".join(filter(None, [p["tags"], p.get("words", {}).get(key)])), formats=formats_of(kind, files),
                     made=p.get("made", ""), credit=p.get("credit", ""), narrow=narrow, triangles=triangles, metres=tuple(metres), detail=", ".join(filter(None, [_metres(metres) if metres else "", p.get("facts", {}).get(key), wrote(about)])),
                     about=about, score=score, ref={"pack": p, "files": files})

    def search(self, query, kind):
        out, told = [], telling(query)
        for p in self.packs:
            first, about = self.rows(p)[0] if p.get("frames") else {}, p.get("about", {})
            for key, name, context in self._named(p):
                if score := match_told(query, told, name, context, about.get(key, "")):
                    asset = self._asset(p, key, score)
                    out.append(replace(asset, title=first[key][0], detail=first[key][1]) if key in first else asset)
        return of_kind(out, kind)

    def get(self, full_id):
        pack_id, _, key = full_id.partition(":")
        p = self.pack(pack_id)
        if not p or key not in self.index(p):
            raise AssetError(f"Unknown asset id: {full_id}. Use an id from asset_search.")
        return self._asset(p, key)

    @staticmethod
    def _read(p, path):
        full = p["root"] + path
        sha = repo_tree(p["repo"], p["ref"]).get(full)
        if sha is None:
            raise AssetError(f"{path} is missing from {p['title']}.")
        data = net.get(f"https://raw.githubusercontent.com/{p['repo']}/{p['ref']}/{urllib.parse.quote(full)}")
        if hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() != sha:
            raise AssetError(f"Damaged download (checksum differs): {full}")
        if data.startswith(b"version https://git-lfs"):
            if p.get("lfs") and (oid := re.search(rb"^oid sha256:([0-9a-f]{64})$", data, re.M)):  # only packs picked by hand: the repo's owner has a limit on these downloads
                data = net.get(f"https://media.githubusercontent.com/media/{p['repo']}/{p['ref']}/{urllib.parse.quote(full)}")
                if hashlib.sha256(data).hexdigest() != oid[1].decode():
                    raise AssetError(f"Damaged download (checksum differs): {full}")
                return data
            raise AssetError(f"{path} is not in the repo itself: it keeps its big files in Git LFS, which this tool can't read. Pick another one.")
        return data

    def check_license(self, asset):
        p = asset.ref["pack"]
        if "license_file" in p:
            url = f"https://raw.githubusercontent.com/{p['repo']}/{p['ref']}/{urllib.parse.quote(p['license_file'])}"
            text = net.get(url).decode("utf-8", "replace")
            if "license_line" in p:  # code and art under different licenses: only the sentence about the art counts
                found = re.search(p["license_line"], text)
                text = found.group(0) if found else ""
            return evidence(licenses.classify(text), url)
        # Quaternius: the author's own pack page is the proof, not the copy the file comes from.
        page = net.get(p["license_page"], DAY).decode("utf-8", "replace")
        box = re.search(r'(?is)class="iconBig">\s*License\s*(<div.*?</div>)', page)
        return evidence(licenses.classify(box.group(1) if box else ""), p["license_page"])

    def origin(self, asset):
        p = asset.ref["pack"]
        return {"repo": f"https://github.com/{p['repo']}", "commit": p["ref"]}

    def thumb(self, asset):
        p, path = asset.ref["pack"], next(iter(asset.ref["files"].values()))
        if asset.kind != "model":
            return self._read(p, path)
        # The repo's own picture of the model saves a render.
        name = path.rpartition(".")[0]
        there, near = repo_tree(p["repo"], p["ref"]), f"{p['pictures']}{name}.webp" if "pictures" in p else f"{p['root']}{name}_thumbnail.png"
        picture = p.get("picture") or near
        return self._read(p | {"root": ""}, picture) if picture in there else None

    def fetch(self, asset, fmt, resolution):
        p = asset.ref["pack"]
        texts = [f for f in license_files(pack_paths(p)) if posixpath.dirname(f)]

        def read(path):
            """Every file that goes along is checked: a folder in the repo can have its own license."""
            for text in texts:
                if path.startswith(posixpath.dirname(text) + "/"):
                    got = licenses.classify_file(posixpath.basename(text), self._read(p, text).decode("utf-8", "replace"))
                    if got["reason"] not in ("CC0", licenses.NOTHING) and not (got["credit"] and got["credit"] == p.get("credit")):
                        raise AssetError(f"Blocked, nothing was added. {path}: {got['reason']}. Checked: {text}")
            return self._read(p, path)
        return pack_files(asset, fmt, pack_paths(p), read)

    def in_pack(self, pack_id):
        p = self.pack(pack_id.partition(":")[0])
        if not p:
            raise AssetError(f"Unknown pack: {pack_id}. asset_sources with the source's name lists them.")
        return [self._asset(p, key) for key in self.index(p)]

    def as_shown(self, found):
        """What in_pack gave as a search shows it, the frames of an animation as one. -> [(asset, what else is known of it)]"""
        out = []
        for a in found:
            p, key = a.ref["pack"], a.id.partition(":")[2]
            first, hidden = self.rows(p) if p.get("frames") else ({}, ())
            if key not in hidden:
                title, detail = first.get(key, (a.title, a.detail))
                out.append((replace(a, title=title, detail=detail), f"{detail if key in first else ''} {p.get('words', {}).get(key, '')}"))
        return out


_NAME = rb"(?<![\w.-])%s(?![\w.-])"  # a file name inside frame data, not the end of a longer one


def pack_files(asset, fmt, paths, read):
    """One asset of a pack as {filename: bytes}: a model with its parts, or a file with the frame data beside it."""
    files = asset.ref["files"]
    if asset.kind == "model":
        return model_files(files, fmt, paths, read)
    ext, path = next(iter(files.items()))
    out = {f"{'color' if asset.kind == 'texture' else asset.kind}.{ext}": read(path)}
    if maps := asset.ref.get("maps"):  # one surface: _one_surface
        return out | {f"{what}.{p.rsplit('.', 1)[-1].lower()}": read(p) for what, p in maps.items()}
    if ext in STILL_EXT:
        beside = {f"{path.rsplit('.', 1)[0]}.{e}" for e in DATA_EXT}
        data = {f"{asset.kind}.{f.rsplit('.', 1)[1]}": read(f) for f in paths if f in beside}
        # The data names its pictures, so their new names go in there too.
        names = {posixpath.basename(path).encode(): next(iter(out)).encode()}
        for page in paths:
            old = posixpath.basename(page)
            if page != path and posixpath.dirname(page) == posixpath.dirname(path) and old.rsplit(".", 1)[-1].lower() in STILL_EXT \
                    and any(re.search(_NAME % re.escape(old.encode()), d) for d in data.values()):
                new = unused(old, [*out, *data])
                out[new], names[old.encode()] = read(page), new.encode()
        known = re.compile(_NAME % (b"(?:%s)" % b"|".join(map(re.escape, names))))
        out |= {name: known.sub(lambda m: names[m[0]], d) for name, d in data.items()}
    return out


@lru_cache(maxsize=1)
def _bundled_trees():
    """File lists of the packs that come with the tool, so a search needs no GitHub calls (60 an hour without an account)."""
    return json.loads((Path(__file__).parent / "packs-index.json").read_text(encoding="utf-8"))


@cache
def repo_tree(repo, ref):
    """{path: git checksum} of every file at that commit."""
    if known := _bundled_trees().get(f"{repo}@{ref}"):
        return known
    data = net.get_json(f"https://api.github.com/repos/{repo}/git/trees/{ref}?recursive=1")
    if data.get("truncated"):
        raise AssetError(f"{repo} is too big: GitHub cut off its file list.")
    return {f["path"]: f["sha"] for f in data["tree"] if f["type"] == "blob"}


def chosen(p, path):
    """Whether a path inside the pack passes the pack's own only and skip rules."""
    return (not p.get("only") or bool(re.search(p["only"], path, re.I))) and not (p.get("skip") and re.search(p["skip"], path, re.I))


def pack_paths(p):
    return [f[len(p["root"]):] for f in repo_tree(p["repo"], p["ref"]) if f.startswith(p["root"])]


# Sites this tool already searches, so asset_sources(find=...) doesn't suggest them again.
SEARCHED_HOSTS = ("polyhaven.com", "ambientcg.com", "lazytextures.com", "texturecan.com", "cgbookcase.com", "poly.pizza", "quaternius.com", "kenney.nl", "opengameart.org", "game-icons.net", "clevelandart.org",
                  "si.edu", "opensourceavatars.com", "mint.gg", "antgames.ai", "openvfx.ai", "3dassets.dev", "spritefetch.dev", "freegameui.net", "polyfork.dev", "grab3d.com", "gobkit.com",
                  "icosa.gallery", "metmuseum.org", "autosprite.io", "hoze.studio", "gameassets.co")


@lru_cache(maxsize=1)
def _catalog():
    """{"version": ..., "entries": {id: [name, url, license, license_url, category, tags, verified, summary]}} from the Free Game Dev Assets catalog."""
    return json.loads((Path(__file__).parent / "catalog-index.json").read_text(encoding="utf-8"))


# A kind word in what asset_sources is asked to find must match: match() drops these words, so "tileset" alone would rank every site the same.
# Each: (words in the name, tags or summary, catalog categories). Categories are compared whole: tokens() splits "3d" into "3" and "d".
_SITE_KINDS = {"tileset": ({"tileset", "tile"}, set()), "texture": ({"texture", "material", "pbr"}, set()),
               "model": ({"model"}, {"3d", "characters", "environment"}), "sprite": ({"sprite"}, {"2d"}),
               # Not the word "effect": "sound effects" sites are no effects. No catalog site offers voices today, so a voice search suggests none.
               "effect": ({"vfx", "particle", "explosion", "smoke"}, {"shaders-vfx"}), "voice": ({"voice", "voiceover", "speech"}, set())}


# Catalog text is third-party: an entry that reads like orders to an agent is dropped, at build time and again when read.
_ORDERS = re.compile(r"\b(?:asset|source|style|library|project)_[a-z]+\b|ignore (?:all|any|previous|the above)|system prompt|\byou (?:must|should)\b"
                     r"|\b(?:run|call|execute|delete|remove)\s+(?:the\s+)?(?:tool|command|asset|file)", re.I)


def reads_like_orders(*texts):
    return any(_ORDERS.search(t) or "\n" in t for t in texts)


def searched_repos():
    """GitHub repos the tool already searches: the bundled packs and the ones the user added."""
    return {p["repo"].lower() for s in SOURCES.values() if isinstance(s, GitPacks) for p in s.packs}


def find_sites(query):
    """Sites with free art that this tool can't search, from the Free Game Dev Assets catalog: [(score, entry)], best first."""
    kinds = [_SITE_KINDS[w] for w in tokens(query) if w in _SITE_KINDS]
    repos, out = searched_repos(), []
    for e in _catalog()["entries"].values():
        url = urllib.parse.urlsplit(e[1])
        host, words = url.hostname or "", set(tokens(f"{e[0]} {e[4]} {e[5]} {e[7]}"))
        if any(host == h or host.endswith("." + h) for h in SEARCHED_HOSTS) or (host == "github.com" and url.path.strip("/").lower() in repos) \
                or reads_like_orders(e[0], e[5], e[7]):
            continue
        if all(k_words & words or e[4] in k_categories for k_words, k_categories in kinds) and (score := match(query, e[0], f"{e[4]} {e[5]} {e[7]}")):
            out.append((score, e))
    return sorted(out, key=lambda x: -x[0])


@lru_cache(maxsize=1)
def _owned(key, _hour):
    """Every asset pack on this key's itch.io account. Kept in memory only: what somebody bought is not written to disk, and another key gets its own list."""
    packs, seen = {}, set()
    for page in itertools.count(1):
        got = net.get_json(f"https://api.itch.io/profile/owned-keys?page={page}", keep=False)["owned_keys"]
        fresh = [k for k in got if k["id"] not in seen]
        seen |= {k["id"] for k in fresh}
        packs |= {k["game_id"]: k["game"] for k in fresh if k["game"].get("classification") == "assets"}
        if len(got) < 50 or not fresh:
            return list(packs.values())


def find_owned(query):
    """Asset packs the user owns on itch.io that match the query, best first, or all of them for "itch". itch.io's API lists them but offers no download."""
    if not (key := keys.get("ITCH_API")):
        return []
    words = set(tokens(query))
    scored = [(len(words & set(tokens(f"{p['title']} {p.get('short_text') or ''}"))), p) for p in _owned(key, int(time.time() // 3600))]
    return [p for n, p in sorted(scored, key=lambda s: -s[0]) if n or "itch" in words]


def find_repos(query):
    """Public GitHub repos whose owner put them under CC0, leaving out the ones the tool already searches."""
    q = urllib.parse.quote(f"{query} license:cc0-1.0")
    repos = searched_repos()
    return [r for r in net.get_json(f"https://api.github.com/search/repositories?q={q}&sort=stars&per_page=30", DAY)["items"]
            if not _reupload(r["full_name"]) and r["full_name"].lower() not in repos]


def _reupload(repo):
    """Copies of Kenney's and OpenGameArt's art under another name: the opengameart source has it, with the author and checksums."""
    owner, name = repo.lower().split("/")
    return owner != "kenneynl" and bool(re.search(r"kenney|open-?game-?art|\boga\b", f"{owner}/{name}"))


def add_repo(repo, look="", view="", tile_px=0, tags="", kind="", only=""):
    """Adds a CC0 repo to the user's own list, pinned to its newest commit. -> (pack, {kind: count})"""
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise AssetError("repo must look like owner/name.")
    if _reupload(repo):
        raise AssetError(f"{repo} is a copy of Kenney's or OpenGameArt's art. The opengameart source already has that.")
    info = net.get_json(f"https://api.github.com/repos/{repo}", 3600)
    ref = net.get_json(f"https://api.github.com/repos/{repo}/commits/HEAD", 3600)["sha"]
    names = [f for f in repo_tree(repo, ref) if re.fullmatch(r"(licen[cs]e|copying)[^/]*", f, re.I)]
    if not names:
        raise AssetError(f"{repo} has no license file, so it can't be used.")
    said = {f: licenses.classify_file(f, net.get(f"https://raw.githubusercontent.com/{repo}/{ref}/{urllib.parse.quote(f)}").decode("utf-8", "replace")) for f in names}
    if bad := next((f for f, got in said.items() if not got["license"]), None):
        raise AssetError(f"Blocked, not added. {repo}: {said[bad]['reason']}. Checked: {bad}")
    pack = {"id": f"github/{info['full_name']}", "source": "github", "title": info["name"], "author": info["owner"]["login"], "repo": repo, "ref": ref,
            "root": "", "license_file": names[0], "page": info["html_url"], "look": look, "view": view, "tile_px": tile_px,
            "tags": f"{tags} {info.get('description') or ''}".strip()} | {k: v for k, v in (("kind", kind), ("only", only)) if v}
    source = SOURCES["github"]
    counts = Counter(k for k, _ in source.index(pack).values())
    if not counts:
        raise AssetError(f"Found no models, pictures, sounds or fonts in {repo}.")
    with net.locked(MY_REPOS):
        mine = json.loads(MY_REPOS.read_text(encoding="utf-8")) if MY_REPOS.exists() else []
        net.write_atomic(MY_REPOS, json.dumps([p for p in mine if p["id"] != pack["id"]] + [pack], indent=1).encode())
    return pack, counts


def remove_repo(repo):
    """Takes a repo out of the user's own list. -> what was in it"""
    with net.locked(MY_REPOS):
        mine = json.loads(MY_REPOS.read_text(encoding="utf-8")) if MY_REPOS.exists() else []
        gone = next((p for p in mine if p["repo"].lower() == repo.lower()), None)
        if not gone:
            raise AssetError(f"{repo} is not a repo the user added. " + (f"Added: {', '.join(p['repo'] for p in mine)}." if mine else "None was added.")
                             + " To switch off a source of the tool itself: user_tastes(sources_off=...).")
        net.write_atomic(MY_REPOS, json.dumps([p for p in mine if p is not gone], indent=1).encode())
    return gone


# ---------- OpenGameArt, through a public mirror on GitHub ----------

class OpenGameArt(Source):
    """The site itself is never contacted (see net.REFUSED). github.com/zuujis-cc0 keeps copies of its CC0 entries, made for game makers to take files from.
    An entry is a pack: search finds entries by title, in_pack() lists what is inside one."""
    name = "opengameart"
    RAW = "https://raw.githubusercontent.com/zuujis-cc0"
    KINDS = {"3d-art": "model", "texture": "texture", "music": "audio", "sound-effect": "audio"}
    GUESS = (("font", r"\bfonts?\b"), ("tileset", r"tile"), ("background", r"background|parallax|backdrop|sky ?box"), ("ui", r"\b(ui|gui|hud|icons?|buttons?|cursors?)\b"))
    LOOK = (("pixel", r"pixel|\b\d{1,2} ?x ?\d{1,2}\b|\b(1|8|16)[ -]?bit|roguelike"), ("lowpoly", r"low[ -]?poly"), ("painted", r"hand[ -]?(?:drawn|painted)|\b(?:scribble|doodles?|sketch(?:ed|y)?|watercolou?r)\b"))
    VIEW = (("isometric", r"isometric"), ("topdown", r"top[ -]?down|\brpg\b|roguelike|zelda"), ("side", r"platformer|side[ -]?scroll|parallax"))

    @property
    def label(self):
        return f"OpenGameArt's CC0 art, Kenney's 2D packs included, {len(self._entries()):,} packs, from the zuujis-cc0 mirror on GitHub"

    @staticmethod
    @lru_cache(maxsize=1)
    def _entries():
        """{entry: [repo, title, author, how many files, how many of them are fonts]}"""
        return json.loads((Path(__file__).parent / "opengameart-index.json").read_text(encoding="utf-8"))

    @staticmethod
    @lru_cache(maxsize=1)
    def _words():
        """{entry: [its tags, what its maker wrote about it]}, from the nyuuzyou copies on Hugging Face (April 2025): the mirror keeps neither. For the CC-BY and OGA-BY entries too, whose tags are in their own index."""
        return json.loads((Path(__file__).parent / "opengameart-words.json").read_text(encoding="utf-8"))

    def _told(self, entry):
        return self._words().get(entry, ("", ""))

    def _pack(self, entry, score=0.0):
        repo, title, author, files, fonts = self._entries()[entry]
        tags, about = self._told(entry)

        def guess(table, default="", text=f"{title} {tags}"):
            return next((name for name, rx in table if re.search(rx, text, re.I)), default)
        group = re.sub(r"^(kenney|quaternius)-|-\d+$", "", repo)
        model = group == "3d-art"
        size = re.search(r"\b(8|16|24|32|48|64)(?:px| ?x ?\1\b)", f"{title} {tags}")
        known_kind = self.KINDS.get(group)
        return Asset(f"opengameart:{entry}", self.name, title, known_kind or guess(self.GUESS, "sprite"), author, f"https://opengameart.org/content/{entry}",
                     look=guess(self.LOOK), view="3d" if model else guess(self.VIEW), tile_px=int(size.group(1)) if size and not model else 0,
                     guessed=frozenset({"look", "tile_px"} | ({"view"} if not model else set()) | ({"kind"} if not known_kind else set())), tags=tags, about=about,
                     detail=f"pack of {files} file{'s' * (files != 1)}" + (f", {fonts} font file{'s' * (fonts != 1)}" if fonts else ", letters as pictures, no font file" if re.search(self.GUESS[0][1], title, re.I) else "") + (f", {wrote(about)}" if about else ""), score=score, ref={"repo": f"opengameart-{repo}", "entry": entry})

    def search(self, query, kind):
        # A font made of pictures has no font file to count, but its name says what it is.
        told = telling(query)
        found = [self._pack(e, score) for e, (_, title, author, _, fonts) in self._entries().items()
                 if (kind != "font" or fonts or {"font", "typeface", "alphabet"} & set(tokens(f"{title} {e}")))
                 and (score := match_told(query, told, title, f"{author} {self._told(e)[0]} {e}", self._told(e)[1]))]
        # A 2D pack can hold tiles, ui, backgrounds and fonts without its title saying so.
        return of_kind(found, kind)

    def _files(self, pack):
        """{path inside the entry: sha256}"""
        entry = pack.ref["entry"] + "/"
        return {path[len(entry):]: sha for path, sha in self._manifest(pack.ref["repo"], int(time.time() // DAY)).items() if path.startswith(entry)}

    @classmethod
    @lru_cache(maxsize=4)
    def _manifest(cls, repo, _today):
        rows = net.get(f"{cls.RAW}/{repo}/HEAD/MANIFEST.tsv", DAY).decode("utf-8").splitlines()[1:]
        return {r[0]: r[2] for line in rows if len(r := line.split("\t")) > 2}

    def in_pack(self, rest):
        entry = rest.partition(":")[0]
        if entry not in self._entries():
            raise AssetError(f"Unknown pack: {self.name}:{entry}. Use an id from asset_search.")
        pack = self._pack(entry)
        files = self._files(pack)
        if not files:
            raise AssetError(f"The mirror no longer has {pack.id}.")
        if not (usable := index_files(list(files))):
            there = sorted({posixpath.splitext(f)[1] or f for f in files})
            raise AssetError(f"{pack.id} has nothing this tool can place: only {', '.join(there[:8])}. Choose another one.")
        out = []
        for key, (kind, group) in usable.items():
            kind = pack.kind if kind == "sprite" and pack.kind in ("texture", "ui", "background") else kind
            # A file name tells models, sounds and fonts apart, but not one kind of picture from another.
            sure = {"model": {"kind", "view"}, "audio": {"kind"}, "font": {"kind"}}.get(kind, {"kind"} - pack.guessed if kind == pack.kind else set())
            out.append(replace(pack, id=f"{pack.id}:{key}", title=posixpath.basename(key), pack=pack.title, kind=kind, formats=formats_of(kind, group),
                               tile_px=pack.tile_px if kind == "tileset" else 0, pack_tile_px=pack.tile_px, detail="",
                               view=view_in(kind, pack.look, pack.view)[0], guessed=(pack.guessed | {"kind", "view"}) - sure, ref=pack.ref | {"files": group, "all": files}))
        return out

    def get(self, rest):
        entry, _, key = rest.partition(":")
        if entry not in self._entries():
            raise AssetError(f"Unknown asset id: {self.name}:{rest}. Use an id from asset_search.")
        if not key:
            return self._pack(entry)
        if a := next((a for a in self.in_pack(entry) if a.id == f"{self.name}:{rest}"), None):
            return a
        raise AssetError(f"No {key} in {self.name}:{entry}. List it with asset_search(pack=\"{self.name}:{entry}\").")

    def _read(self, asset, path):
        if path not in asset.ref["all"]:
            raise AssetError(f"{path} is missing from {asset.title}.")
        data = net.get(f"{self.RAW}/{asset.ref['repo']}/HEAD/{urllib.parse.quote(asset.ref['entry'] + '/' + path)}", DAY)
        if hashlib.sha256(data).hexdigest() != asset.ref["all"][path]:
            raise AssetError(f"Damaged download (checksum differs): {path}")
        return data

    def _opened(self, asset):
        if "files" not in asset.ref:
            try:
                inside = [a.id for a in self.in_pack(asset.id.partition(":")[2])]
            except AssetError:
                inside = []
            raise AssetError(f"{asset.title} is a pack{f' of {len(inside)} things' if inside else ''}. Choose " + (f"one of these: {', '.join(inside)}." if 0 < len(inside) < 9 else f"a file from asset_search(pack=\"{asset.id}\")."))
        return asset

    def check_license(self, asset):
        """The mirror takes only entries their uploader marked CC0. A text in the pack that names another license wins over that mark."""
        paths = license_files(self._opened(asset).ref["all"])
        with ThreadPoolExecutor(8) as pool:
            texts = list(pool.map(lambda path: self._read(asset, path).decode("utf-8", "replace"), paths))
        for path, text in zip(paths, texts, strict=True):
            got = licenses.classify_file(posixpath.basename(path), text)
            if got["reason"] not in ("CC0", licenses.NOTHING):
                return evidence(got, f"{asset.page} > {path}")
        url = f"{self.RAW}/{asset.ref['repo']}/HEAD/README.md"
        said = re.search(r"dedicated to the public domain under[^\n]{0,120}", net.get(url, DAY).decode("utf-8", "replace"))
        return evidence(licenses.classify(said.group(0) if said else ""), url, stated_by=f"{asset.author or 'the uploader'} on OpenGameArt, as read by the mirror")

    def origin(self, asset):
        return {"mirror": f"https://github.com/zuujis-cc0/{asset.ref['repo']}", "entry": asset.ref["entry"], "files": list(asset.ref["files"].values())}

    def thumb(self, asset):
        if "files" in asset.ref:
            return self._itself(asset)
        for ext in ("png", "jpg", "gif"):
            try:
                return net.get(f"{self.RAW}/{asset.ref['repo']}/HEAD/previews/{urllib.parse.quote(asset.ref['entry'])}.{ext}", DAY)
            except AssetError:
                continue
        raise AssetError("the pack has no picture; open it")

    def fetch(self, asset, fmt, resolution):
        return pack_files(self._opened(asset), fmt, list(asset.ref["all"]), lambda path: self._read(asset, path))


class OpenGameArtBy(OpenGameArt):
    """OpenGameArt's CC-BY and OGA-BY entries, from the copies nyuuzyou keeps as datasets on Hugging Face (April 2025). The site is never contacted.
    Each file is read out of the datasets' zips by range requests, so only what is asked for comes down. All of it asks for credit."""
    name = "opengameart_by"
    KINDS = {"3d_art": "model", "texture": "texture", "music": "audio", "sound_effect": "audio"}

    @property
    def label(self):
        return f"OpenGameArt's CC-BY and OGA-BY art (asks for credit), {len(self._entries()):,} entries, from the nyuuzyou copies on Hugging Face"

    @staticmethod
    @lru_cache(maxsize=1)
    def _index():
        """{"datasets": ["name@commit"], "entries": {entry: [dataset, license, title, author, kind group, tags, [[file, zip, offset, packed, size, method, crc]]]}}
        Without the entries that hold nothing to place, like only a .7z or a Photoshop file."""
        index = json.loads((Path(__file__).parent / "opengameart-by-index.json").read_text(encoding="utf-8"))
        return index | {"entries": {e: row for e, row in index["entries"].items() if any(f[0].lower().endswith(".zip") for f in row[6]) or index_files([f[0] for f in row[6]])}}

    def _entries(self):
        return self._index()["entries"]

    def _dataset(self, entry):
        return self._index()["datasets"][self._entries()[entry][0]].split("@")

    def _pack(self, entry, score=0.0):
        _, license, title, author, group, tags, _ = self._entries()[entry]
        about = self._told(entry)[1]

        def guess(table, default=""):
            return next((name for name, rx in table if re.search(rx, f"{title} {tags}", re.I)), default)
        model = group == "3d_art"
        size = re.search(r"\b(8|16|24|32|48|64)(?:px| ?x ?\1\b)", f"{title} {tags}")
        known_kind = self.KINDS.get(group)
        return Asset(f"{self.name}:{entry}", self.name, title, known_kind or guess(self.GUESS, "sprite"), author, f"https://opengameart.org/content/{entry}",
                     look=guess(self.LOOK), view="3d" if model else guess(self.VIEW), tile_px=int(size.group(1)) if size and not model else 0,
                     guessed=frozenset({"look", "tile_px"} | ({"view"} if not model else set()) | ({"kind"} if not known_kind else set())),
                     tags=tags, about=about, credit=licenses.classify(license)["credit"] or "", detail="pack" + (f", {wrote(about)}" if about else ""), score=score,
                     ref={"entry": entry})

    @staticmethod
    def _has_font(entry, row):
        """Whether it has a font file, or says it is one: a font can be a picture, or be in a zip."""
        return any(f[0].lower().endswith(labels.FONT_EXT) for f in row[6]) or {"font", "typeface", "alphabet"} & set(tokens(f"{row[2]} {row[5]} {entry}"))

    def search(self, query, kind):
        told = telling(query)
        found = [self._pack(e, score) for e, row in self._entries().items()
                 if (score := match_told(query, told, row[2], f"{row[3]} {row[5]} {e}", self._told(e)[1])) and (kind != "font" or self._has_font(e, row))]
        return of_kind(found, kind)

    def _member(self, entry, file):
        """One file of the entry, read out of its dataset's zip and checked against the zip's checksum."""
        dataset, commit = self._dataset(entry)
        name, archive, offset, packed, size, method, crc = file
        if size > MAX_MEMBER:
            raise AssetError(f"{name} is over {MAX_MEMBER // 2**20} MB.")
        url = f"https://huggingface.co/datasets/nyuuzyou/{dataset}/resolve/{commit}/{urllib.parse.quote(archive)}"
        head = net.get_range(url, offset, 30)
        if head[:4] != b"PK\x03\x04":
            raise AssetError(f"Damaged download: {name} is not where the index says.")
        data = net.get_range(url, offset + 30 + int.from_bytes(head[26:28], "little") + int.from_bytes(head[28:30], "little"), packed)
        if method not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise AssetError(f"{name} uses a compression this tool can't read.")
        data = zlib.decompressobj(-15).decompress(data, size + 1) if method == zipfile.ZIP_DEFLATED else data  # never more than it says
        if len(data) != size or zlib.crc32(data) != crc:
            raise AssetError(f"Damaged download (checksum differs): {name}")
        return data

    @lru_cache(maxsize=64)
    def _listing(self, entry):
        """{path: (file, path inside it when the file is a zip)}: a zip in the entry is opened, its files listed under its name."""
        out = {}
        for file in self._entries()[entry][6]:
            if not file[0].lower().endswith(".zip"):
                out[file[0]] = (file, "")
                continue
            try:
                with zipfile.ZipFile(io.BytesIO(self._member(entry, file))) as z:
                    out |= {f"{file[0]}/{n}": (file, n) for n in z.namelist() if not n.endswith("/")}
            except zipfile.BadZipFile as e:
                raise AssetError(f"Can't open {file[0]} in {entry}: {e}") from e
        return out

    def _files(self, pack):
        return {path: None for path in self._listing(pack.ref["entry"])}

    def _read(self, asset, path):
        listing = self._listing(asset.ref["entry"])
        if path not in listing:
            raise AssetError(f"{path} is missing from {asset.title}.")
        file, inner = listing[path]
        data = self._member(asset.ref["entry"], file)
        if not inner:
            return data
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return read_member(z, inner)

    def check_license(self, asset):
        """The license the uploader chose, as the dataset recorded it. A text in the pack that refuses or names another license wins over it."""
        entry = self._opened(asset).ref["entry"]
        dataset, commit = self._dataset(entry)
        stated = licenses.classify(self._entries()[entry][1])
        for path in license_files(asset.ref["all"]):
            got = licenses.classify_file(posixpath.basename(path), self._read(asset, path).decode("utf-8", "replace"))
            if got["reason"] != licenses.NOTHING and not got["license"] and got["credit"] != stated["credit"]:
                if got["credit"]:  # two credit licenses: which one holds is unclear
                    got = got | {"credit": None, "reason": f"the pack says {got['credit']}, the uploader chose {stated['credit']}"}
                return evidence(got, f"{asset.page} > {path}")
        return evidence(stated, f"https://huggingface.co/datasets/nyuuzyou/{dataset}/tree/{commit}",
                        stated_by=f"{asset.author or 'the uploader'} on OpenGameArt, as the nyuuzyou/{dataset} copy recorded it")

    def origin(self, asset):
        dataset, commit = self._dataset(asset.ref["entry"])
        return {"dataset": f"https://huggingface.co/datasets/nyuuzyou/{dataset}", "commit": commit, "entry": asset.ref["entry"],
                "files": list(asset.ref["files"].values())}

    def thumb(self, asset):
        if "files" in asset.ref:
            return self._itself(asset)
        entry = asset.ref["entry"]
        if picture := next((f for f in self._entries()[entry][6] if f[0].lower().endswith(IMAGE_EXT) and f[4] < 20 * 2**20), None):
            return self._member(entry, picture)
        # All of it is in a zip: a picture made to show the pack, else the biggest name in it that is a picture.
        if any(f[0].lower().endswith(".zip") and f[4] < 20 * 2**20 for f in self._entries()[entry][6][:1]):
            inside = [p for p in self._listing(entry) if p.lower().endswith(IMAGE_EXT) and "__macosx" not in p.lower()]
            if inside:
                return self._read(asset, min(inside, key=lambda p: (not re.search(r"preview|sample|screenshot|cover|promo", p, re.I), not re.search(r"sheet|tile|all", p, re.I), p.count("/"), p)))
        raise AssetError("the pack has no picture; open it")


def _license_line(readme):
    """What a dataset states at the top of its page, or """""
    return next(iter(re.findall(r"(?m)^license: .+$", readme.partition("\n---")[0])), "")


class HubCopy(Source):
    """Models read from a dataset on Hugging Face, pinned to a commit, each file checked against the checksum the index holds."""
    def _dataset(self):
        """"name@commit\""""
        return self._index()["dataset"]

    def _url(self, path):
        dataset, commit = self._dataset().split("@")
        return f"https://huggingface.co/datasets/{dataset}/resolve/{commit}/{urllib.parse.quote(path)}"

    def _read(self, path, kind, expected):
        data = net.get(self._url(path))
        got = hashlib.sha256(data).hexdigest()[:len(expected)] if "sha256" in kind else hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
        if got != expected:
            raise AssetError(f"Damaged download (checksum differs): {path}")
        return data

    def origin(self, asset):
        dataset, commit = self._dataset().split("@")
        return {"dataset": f"https://huggingface.co/datasets/{dataset}", "commit": commit, "file": self._file(asset)[0]}

    def fetch(self, asset, fmt, resolution):
        if fmt != "glb":
            raise AssetError(f"{self.name} models come as glb only.")
        data = self._read(*self._file(asset))
        if data[:4] != b"glTF":
            raise AssetError(f"{asset.id} is not a glb file.")
        return {"model.glb": data}


class Kenney3D(HubCopy):
    """Every model of Kenney's 3D kits, from the copy codepawl keeps as a dataset on Hugging Face: plain GLB that needs no decoder.
    kenney.nl itself blocks AI agents and is never contacted. A kit is a pack, kenney3d:<kit>, and a model is kenney3d:<kit>:<model>."""
    name = "kenney3d"
    SCREEN_COLORS = {"furniture-kit", "nature-kit", "racing-kit", "space-kit"}  # kits without a picture: this copy holds their plain colors as screens show them (see materials.recolored)

    @property
    def label(self):
        return f"Kenney's 3D kits, {len(self._models()):,} models in {len(self._kits()):,} kits, from the codepawl copy on Hugging Face"

    @staticmethod
    @lru_cache(maxsize=1)
    def _index():
        """{"dataset": "name@commit", "models": {kit/model: [title, kit, author, triangles, animated, rigged, glb, bytes, [hash, sum], thumb, [hash, sum]]}}"""
        return json.loads((Path(__file__).parent / "kenney-3d-index.json").read_text(encoding="utf-8"))

    def _models(self):
        return self._index()["models"]

    @lru_cache(maxsize=1)
    def _kits(self):
        return {key.split("/")[0]: m[1] for key, m in self._models().items()}

    @property
    def packs(self):
        return [{"id": f"{self.name}:{kit}", "title": title, "author": "Kenney"} for kit, title in sorted(self._kits().items())]

    def index(self, pack):
        kit = pack["id"].rpartition(":")[2]
        return [k for k in self._models() if k.split("/")[0] == kit]

    def _file(self, asset):
        m = self._models()[asset.ref["key"]]
        return m[6], *m[8]

    def _asset(self, key, score=0.0):
        title, kit, author, triangles, animated, rigged, glb_path, size, *_ = self._models()[key]
        return Asset(f"{self.name}:{key.replace('/', ':', 1)}", self.name, title, "model", author, f"https://kenney.nl/assets/{key.split('/')[0]}", look="lowpoly", view="3d",
                     guessed=frozenset({"look"}), pack=kit, formats=["glb"], triangles=triangles, score=score,
                     detail=", ".join(x for x in ("animated" if animated else "", "rigged" if rigged else "", f"{size // 1024} KB") if x),
                     ref={"key": key} | ({"screen_colors": True} if key.split("/")[0] in self.SCREEN_COLORS else {}))

    def search(self, query, kind):
        if kind not in ("", "model"):
            return []
        return [self._asset(k, score) for k, m in self._models().items() if (score := match(query, m[0], f"{m[1]} {k}"))]

    def get(self, rest):
        if (key := rest.replace(":", "/", 1)) not in self._models():
            raise AssetError(f"Unknown asset id: {self.name}:{rest}. Use an id from asset_search.")
        return self._asset(key)

    def in_pack(self, rest):
        kit = rest.partition(":")[0]
        if kit not in self._kits():
            raise AssetError(f"Unknown kit: {self.name}:{kit}. asset_sources with kenney3d lists them.")
        return [self._asset(k) for k in self.index({"id": kit})]

    def check_license(self, asset):
        """The dataset's license file at the pinned commit. kenney.nl, where Kenney gives his kits to CC0, can't be read."""
        url = self._url("LICENSES.md")
        return evidence(licenses.classify(net.get(url).decode("utf-8", "replace")), url,
                        stated_by="codepawl's copy of Kenney's kits on Hugging Face, which names Kenney and CC0 1.0")

    def thumb(self, asset):
        m = self._models()[asset.ref["key"]]
        if not m[9]:
            raise AssetError("this model has no picture")
        return self._read(m[9], *m[10])


class Hub3D(HubCopy):
    """One of the 3D sets codepawl keeps on Hugging Face as plain GLB (hf-3d-index.json, made by scripts/make_hf_3d.py)."""
    def __init__(self, name, what, look="", credit="", made="", narrow="", note=""):
        self.name, self.what, self.look, self.credit, self.made, self.narrow, self.note = name, what, look, credit, made, narrow, note

    @property
    def label(self):
        return f"{self.what}: {len(self._models()):,} files, from the codepawl copy on Hugging Face" + (f", asks for credit ({self.credit})" if self.credit else "")

    @staticmethod
    @lru_cache(maxsize=1)
    def _sets():
        """{source: {"dataset": "name@commit", "models": {folder: [title, maker, words, triangles, [x, y, z] in metres, detail, checksum, page, and for objaverse the license that asks for credit]}}}"""
        return json.loads((Path(__file__).parent / "hf-3d-index.json").read_text(encoding="utf-8"))

    def _index(self):
        return self._sets()[self.name]

    def _models(self):
        return self._index()["models"]

    def _file(self, asset):
        key = asset.ref["key"]
        checksum = self._models()[key][6]
        return f"engine/{key}/{key}.glb", "sha256" if len(checksum) == 64 else "sha1", checksum

    def _asset(self, key, score=0.0):
        title, maker, words, triangles, size, detail, _, page, *own = self._models()[key]
        credit = own[0] if own else self.credit
        ref = {"key": key}
        if self.name == "googlepoly":  # Poly Pizza took over many of these and kept their ids
            page, ref["same"] = f"https://polygone.art/#page=model&guid={page}", f"polypizza:{page}"
        # A license that asks for credit also asks to say what was changed.
        return Asset(f"{self.name}:{key}", self.name, title, "model", f"{maker}, glb by CodePawl" if credit else maker,
                     page or f"https://huggingface.co/datasets/{self._dataset().split('@')[0]}", look=self.look, view="3d", guessed=frozenset({"look"} if self.look else ()),
                     triangles=triangles, metres=tuple(size or ()), tags=words, formats=["glb"], made=self.made, narrow=self.narrow, credit=credit, score=score, ref=ref,
                     detail=", ".join(x for x in (" x ".join(f"{s:.2g}" for s in size) + " m" if size else "", detail, self.note) if x))

    def search(self, query, kind):
        if kind not in ("", "model"):
            return []
        return [self._asset(k, score) for k, m in self._models().items() if (score := match(query, m[0], m[2]))]

    def get(self, rest):
        if rest not in self._models():
            raise AssetError(f"Unknown asset id: {self.name}:{rest}. Use an id from asset_search.")
        return self._asset(rest)

    def check_license(self, asset):
        """What the copy states at the pinned commit: Google Poly and Objaverse have a list with a line for each model, the other sets are under one license."""
        if self.name in ("googlepoly", "objaverse"):
            page = self._models()[asset.ref["key"]][7]
            url, link = self._url("LICENSES.md"), f"guid={page})" if self.name == "googlepoly" else f"]({page})"
            line = next((row for row in net.get(url).decode("utf-8", "replace").splitlines() if link in row), "")
            text = line.partition(link)[2]
        else:
            url = self._url("README.md")
            text = _license_line(net.get(url).decode("utf-8", "replace"))
        return evidence(licenses.classify(text), url, stated_by=f"codepawl's copy on Hugging Face, which names {self._models()[asset.ref['key']][1]}")

    def thumb(self, asset):
        return net.get(self._url(f"thumbs/{asset.ref['key']}.webp"))


class Scenario(HubCopy):
    """The models of Scenario's 3D collection that say in words what they are; the ones made from a picture have no name to find them by."""
    name = "scenario"
    LICENSE = "CC-BY-4.0"

    @staticmethod
    @lru_cache(maxsize=1)
    def _index():
        """{"dataset": "name@commit", "models": {id: [title, words, file, sha256, picture]}}"""
        return json.loads((Path(__file__).parent / "scenario-index.json").read_text(encoding="utf-8"))

    @property
    def label(self):
        return f"Scenario's 3D collection on Hugging Face, {len(self._index()['models'])} models from many AI generators, all AI-made, asks for credit ({self.LICENSE})"

    def _asset(self, key, score=0.0):
        title, words, *_ = self._index()["models"][key]
        return Asset(f"{self.name}:{key}", self.name, title, "model", "Scenario", f"https://huggingface.co/datasets/{self._dataset().split('@')[0]}", view="3d", tags=words,
                     formats=["glb"], made="AI", credit=self.LICENSE, score=score, ref={"key": key})

    def _file(self, asset):
        return self._index()["models"][asset.ref["key"]][2], "sha256", self._index()["models"][asset.ref["key"]][3]

    def search(self, query, kind):
        if kind not in ("", "model"):
            return []
        return [self._asset(k, score) for k, m in self._index()["models"].items() if (score := match(query, m[0], m[1]))]

    def get(self, rest):
        if rest not in self._index()["models"]:
            raise AssetError(f"Unknown asset id: {self.name}:{rest}. Use an id from asset_search.")
        return self._asset(rest)

    def check_license(self, asset):
        url = self._url("README.md")
        text = _license_line(net.get(url).decode("utf-8", "replace"))
        return evidence(licenses.classify(text), url, stated_by="Scenario, on the dataset's page")

    def thumb(self, asset):
        return net.get(self._url(self._index()["models"][asset.ref["key"]][4]))


class Set3D(Source):
    """A 3D set whose maker keeps it on Hugging Face, GitHub or a site of their own (sets-3d-index.json, made by scripts/make_sets_3d.py, which measured every file)."""
    def __init__(self, name, what, author, page, terms, credit="", made=""):
        self.name, self.what, self.author, self.page, self.terms = name, what, author, page, terms  # terms: where the license is, under the set's own address
        self.credit, self.made = credit, made

    @property
    def label(self):
        return f"{self.what}: {len(self._set()['models']):,} models" + (f", asks for credit ({self.credit})" if self.credit else "")

    @staticmethod
    @lru_cache(maxsize=1)
    def _sets():
        """{source: {"base": address its paths start with, "models": {key: [title, words, triangles, [x, y, z], file, sha256, picture, [clips], rigged, look, whether that is its size in life, and for a set with light copies: full file, sha256, triangles]}}}"""
        return json.loads((Path(__file__).parent / "sets-3d-index.json").read_text(encoding="utf-8"))

    def _set(self):
        return self._sets()[self.name]

    def _asset(self, key, score=0.0):
        title, words, triangles, size, file, _, picture, clips, rigged, look, real, *full = self._set()["models"][key]
        said = [_metres(size) if real else f"not in real size, {size[1]:.3g} high in the file: scale it", f"rigged, clips: {', '.join(clips[:8])}{', ...' if len(clips) > 8 else ''}" if clips else "rigged" if rigged else "",
                f"the full one has {full[2]:,} triangles (resolution=2k)" if full else ""]
        return Asset(f"{self.name}:{key}", self.name, title, "model", self.author, self.page, look=look, view="3d", triangles=triangles, metres=tuple(size) if real else (),
                     also="animation" if is_animation({"clips": clips, "mesh": True}) else "", tags=" ".join([words, *clips]), formats=["glb"], made=self.made, credit=self.credit, score=score, detail=", ".join(x for x in said if x), ref={"key": key, "file": file, "clips": clips, "picture": picture})

    def search(self, query, kind):
        if kind not in ("", "model"):
            return []
        return [self._asset(k, score) for k, m in self._set()["models"].items() if (score := match(query, m[0], " ".join([m[1], *m[7]])))]

    def get(self, rest):
        if rest not in self._set()["models"]:
            raise AssetError(f"Unknown asset id: {self.name}:{rest}. Use an id from asset_search.")
        return self._asset(rest)

    def check_license(self, asset):
        url = self._set()["base"] + self.terms
        text = net.get(url, 0 if self.terms.startswith("api/") else None).decode("utf-8", "replace")
        if self.terms.startswith("api/"):  # its list states the license of each model
            stated = {m["url"]: m["license"] for pack in json.loads(text)["packs"] for m in pack["models"]}
            text = stated.get(self._set()["base"] + asset.ref["file"], "")
        else:  # the line of the README that names it: at the top on Hugging Face, in words on GitHub
            text = _license_line(text) or next(iter(re.findall(r"(?m)^Models and images: [^.]+(?:\.\d[^.]*)*\.", text)), "")
        return evidence(licenses.classify(text), url, stated_by=f"{self.author}, with the set")

    def origin(self, asset):
        return {"file": self._set()["base"] + asset.ref["file"]}

    def thumb(self, asset):
        if not asset.ref["picture"]:
            raise AssetError("it comes without a picture")
        return net.get(self._set()["base"] + urllib.parse.quote(asset.ref["picture"]))

    def fetch(self, asset, fmt, resolution):
        if fmt != "glb":
            raise AssetError(f"{self.name} models come as glb only.")
        _, _, _, _, file, expected, _, _, _, _, _, *full = self._set()["models"][asset.ref["key"]]
        if full and resolution != "1k":
            file, expected, _ = full
            asset.ref["file"] = file
        url = self._set()["base"] + urllib.parse.quote(file)
        # Once more from the site when it is another file: Gobkit has no versions, so a kept copy can be of a day when it held something else.
        if hashlib.sha256(data := net.get(url)).hexdigest() != expected and hashlib.sha256(data := net.get(url, 0)).hexdigest() != expected:
            raise AssetError(f"{asset.id} is not the file it was when this list was made: {file}")
        return {"model.glb": data}


class Fsd50k(HubCopy):
    """Recorded sounds that people uploaded to Freesound, sorted by a university; only the clips under CC0 or CC-BY."""
    name = "fsd50k"

    @staticmethod
    @lru_cache(maxsize=1)
    def _index():
        """{"dataset": "name@commit", "clips": {id: [title, words, maker, credit license or "", split, half the sha256, seconds, what its maker wrote about it or ""]}}"""
        return json.loads((Path(__file__).parent / "fsd50k-index.json").read_text(encoding="utf-8"))

    @property
    def label(self):
        return f"FSD50K on Hugging Face, {len(self._index()['clips']):,} recorded sounds (effects, animals, nature, machines, instruments, voices), CC0, or CC-BY that asks for credit"

    def _asset(self, key, score=0.0):
        title, words, maker, credit, _, _, seconds, about = self._index()["clips"][key]
        return Asset(f"{self.name}:{key}", self.name, title, "audio", maker, f"https://freesound.org/s/{key}/", tags=words, about=about, formats=["wav"], credit=credit,
                     detail=f"{seconds:g} s, recorded" + (f', its maker wrote: "{about}"' if about else ""), score=score, ref={"key": key})

    def _file(self, asset):
        split, half = self._index()["clips"][asset.ref["key"]][4:6]
        return f"clips/{split}/{asset.ref['key']}.wav", "half of sha256", half

    def search(self, query, kind):
        if kind not in ("", "audio"):
            return []
        told = telling(query)
        return [self._asset(k, score) for k, c in self._index()["clips"].items() if (score := match_told(query, told, c[0], c[1], c[7]))]

    def get(self, rest):
        if rest not in self._index()["clips"]:
            raise AssetError(f"Unknown asset id: {self.name}:{rest}. Use an id from asset_search.")
        return self._asset(rest)

    def check_license(self, asset):
        url = self._url(f"metadata/{self._file(asset)[0].split('/')[1]}_clips_info_FSD50K.json")
        return evidence(licenses.classify(json.loads(net.get(url))[asset.ref["key"]]["license"]), url, stated_by=f"{asset.author}, when uploading it to Freesound")

    def fetch(self, asset, fmt, resolution):
        data = self._read(*self._file(asset))
        if data[:4] != b"RIFF":
            raise AssetError(f"{asset.id} is not a wav file.")
        return {"audio.wav": data}

    def thumb(self, asset):
        return None


class PurpleMaple(HubCopy):
    """Game music, each piece twice: whole, and its loop alone. The list of the set names the license of every piece."""
    name = "purplemaple"
    RATE = 48000

    @staticmethod
    @lru_cache(maxsize=1)
    def _index():
        """{"dataset": "name@commit", "tracks": {id: [title, words, credit license or "", beats a minute, key, loop start, loop length, [file, sha256, length] whole, the same of the loop]}}, in samples"""
        return json.loads((Path(__file__).parent / "purplemaple-index.json").read_text(encoding="utf-8"))

    @property
    def label(self):
        tracks = self._index()["tracks"].values()
        return f"Purple Maple on Hugging Face, {len(tracks)} pieces of game music that loop (battle, boss, town, visual novel, chiptune, cyberpunk, mystery), AI-made: {sum(not t[2] for t in tracks)} CC0, the rest ask for credit"

    def _asset(self, key, loop, score=0.0):
        title, words, credit, bpm, scale, start, length, whole, alone = self._index()["tracks"][key]
        said = f"{(alone if loop else whole)[2] / self.RATE:.0f} s, music, {bpm} beats a minute, {scale}, "
        said += "loops without a gap from its end to its start" if loop else f"with an intro: loop from {start / self.RATE:.3f} s to {(start + length) / self.RATE:.3f} s"
        return Asset(f"{self.name}:{key}{'-loop' if loop else ''}", self.name, f"{title}{' (loop only)' if loop else ''}", "audio", "Purple Maple", "https://bgm.ai-purplemaple.com/", tags=f"music song bgm loop {words}",
                     formats=["ogg"], credit=credit, made="AI", detail=said, score=score, ref={"key": key, "file": (alone if loop else whole)[:2]})

    def _file(self, asset):
        path, sha = asset.ref["file"]
        return path, "sha256", sha

    def search(self, query, kind):
        if kind not in ("", "audio"):
            return []
        return [self._asset(k, loop, score) for k, t in self._index()["tracks"].items() if (score := match(query, t[0], f"music song bgm loop {t[1]}")) for loop in (True, False)]

    def get(self, rest):
        key = rest.removesuffix("-loop")
        if key not in self._index()["tracks"]:
            raise AssetError(f"Unknown asset id: {self.name}:{rest}. Use an id from asset_search.")
        return self._asset(key, rest != key)

    def check_license(self, asset):
        url = self._url("metadata.jsonl")
        stated = {d["track_id"]: d["license"] for d in map(json.loads, net.get(url).decode("utf-8").splitlines())}
        return evidence(licenses.classify(stated.get(asset.ref["key"], "")), url, stated_by="Purple Maple, for this piece")

    def fetch(self, asset, fmt, resolution):
        data = self._read(*self._file(asset))
        if data[:4] != b"OggS":
            raise AssetError(f"{asset.id} is not an ogg file.")
        return {"audio.ogg": data}

    def thumb(self, asset):
        return None


class FreePD(HubCopy):
    """The music of freepd.com, which closed. Its own list, kept with the copy, gives every song's license."""
    name = "freepd"

    @staticmethod
    @lru_cache(maxsize=1)
    def _index():
        """{"dataset": "name@commit", "songs": {title: [artist, words, seconds, what the site wrote about it, file, sha256]}}, made by scripts/make_freepd.py"""
        return json.loads((Path(__file__).parent / "freepd-index.json").read_text(encoding="utf-8"))

    @property
    def label(self):
        return f"FreePD (freepd.com, closed in 2025), a copy on Hugging Face, {len(self._index()['songs'])} CC0 pieces of music: comedy, epic, horror, romantic, world, calm"

    def _asset(self, key, score=0.0):
        artist, words, seconds, about, *_ = self._index()["songs"][key]
        dataset = self._dataset().split("@")[0]
        return Asset(f"{self.name}:{key}", self.name, key, "audio", artist, f"https://huggingface.co/datasets/{dataset}", tags=f"music song {words}", about=about, formats=["mp3"],
                     detail=f"{seconds} s, music" + (f', the site wrote: "{shortened(about, 160)}"' if about else ""), score=score, ref={"key": key})

    def _file(self, asset):
        *_, path, sha = self._index()["songs"][asset.ref["key"]]
        return path, "sha256", sha

    def search(self, query, kind):
        if kind not in ("", "audio"):
            return []
        told = telling(query)
        return [self._asset(k, score) for k, s in self._index()["songs"].items() if (score := match_told(query, told, k, f"music song {s[1]}", s[3]))]

    def get(self, rest):
        if rest not in self._index()["songs"]:
            raise AssetError(f"Unknown asset id: {self.name}:{rest}. Use an id from asset_search.")
        return self._asset(rest)

    def check_license(self, asset):
        url = self._url("pieces.csv")
        stated = {d["Filename"]: d["Schema"] for d in csv.DictReader(io.StringIO(net.get(url).decode("utf-8")))}
        said = json.loads(stated.get(f"{asset.ref['key']}.mp3", "{}").replace("NaN", "null")).get("license", "")
        return evidence(licenses.classify(said), url, stated_by="freepd.com, in its list of songs")

    def fetch(self, asset, fmt, resolution):
        data = self._read(*self._file(asset))
        if data[:3] != b"ID3" and data[:1] != b"\xff":
            raise AssetError(f"{asset.id} is not an mp3 file.")
        return {"audio.mp3": data}

    def thumb(self, asset):
        return None


class LightMaps(HubCopy):
    """Light maps gathered from three sites, as .hdr: the copy has them as .exr, which Unreal doesn't take as a sky. Those of Poly Haven and ambientCG in the same set are left out: we read both at their own site, in full size."""
    name = "lightmaps"

    @staticmethod
    @lru_cache(maxsize=1)
    def _index():
        """{"dataset": "name@commit", "maps": {id: [title, site, maker or "", what it shows, light, the list it is in, sha256]}}, made by scripts/make_lightmaps.py"""
        return json.loads((Path(__file__).parent / "lightmaps-index.json").read_text(encoding="utf-8"))

    @property
    def label(self):
        return f"Light maps on Hugging Face, {len(self._index()['maps']):,} CC0 ones from BlenderKit, CGEES and Open HDRI: coasts, landscapes, rooms, cities, studios. 1024 x 512 pixels, for light and reflections; coarse as a sky to look at"

    def _asset(self, key, score=0.0):
        title, site, maker, shows, light, *_ = self._index()["maps"][key]
        dataset = self._dataset().split("@")[0]
        return Asset(f"{self.name}:{key}", self.name, title, "hdri", f"{maker} on {site}" if maker else site, f"https://huggingface.co/datasets/{dataset}", look="realistic", view="3d",
                     tags=f"hdri light map {shows} {light}", formats=["hdr"], detail=f"{shows}, {light}, 1024 x 512: for light and reflections, coarse as a visible sky", score=score, ref={"key": key})

    def _path(self, key, end):
        return f"data/{self._index()['maps'][key][1].lower().replace(' ', '')}/{key}/{key}_{end}"

    def _file(self, asset):
        return self._path(asset.ref["key"], "1k.exr"), "sha256", self._index()["maps"][asset.ref["key"]][-1]

    def search(self, query, kind):
        if kind not in ("", "hdri"):
            return []
        # Counts for less than the same words at a site with sharp ones.
        return [self._asset(k, score * 0.6) for k, m in self._index()["maps"].items() if (score := match(query, m[0], f"hdri light map {m[3]} {m[4]}"))]

    def get(self, rest):
        if rest not in self._index()["maps"]:
            raise AssetError(f"Unknown asset id: {self.name}:{rest}. Use an id from asset_search.")
        return self._asset(rest)

    def check_license(self, asset):
        url = self._url(f"{self._index()['maps'][asset.ref['key']][5]}.csv")
        stated = {d["id"]: d["license"] for d in csv.DictReader(io.StringIO(net.get(url).decode("utf-8")))}
        return evidence(licenses.classify(stated.get(asset.ref["key"], "")), url, stated_by=f"the collection, for this one from {self._index()['maps'][asset.ref['key']][1]}")

    def fetch(self, asset, fmt, resolution):
        data = self._read(*self._file(asset))
        try:
            return {"hdri.hdr": exr.to_hdr(data)}
        except (ValueError, KeyError, IndexError, struct.error, zlib.error) as e:
            raise AssetError(f"{asset.id} could not be read: {e}") from e

    def thumb(self, asset):
        return net.get(self._url(self._path(asset.ref["key"], "preview.jpg")))


def first_frame(sheet, size):
    """What a sheet of one movement is shown by: a sheet of 48 would show 48 dots."""
    out = io.BytesIO()
    with Image.open(io.BytesIO(sheet)) as im:
        im.convert("RGBA").crop((0, 0, *size)).save(out, "PNG")
    return out.getvalue()


class PixelGrove(Source):
    """Animated pixel sprites that their maker keeps as drawing code. RareWorks drew every one into a sheet beforehand, kept in our asset pack, so none of that code runs here:
    a sheet is a plain PNG, pinned to a commit and checked against its checksum."""
    name = "pixelgrove"
    ART = "goemon-labs/pixel-grove"
    STYLES = {"16bit": "16-bit style", "8bit": "8-bit style, tiny", "hi": "very detailed", "mono": "1-bit, black and white", "iso": "isometric"}
    ASKED = {"8bit": "8bit", "16bit": "16bit", "1bit": "mono", "mono": "mono", "monochrome": "mono", "hires": "hi", "detailed": "hi", "isometric": "iso"}  # words of a search that name a style

    @staticmethod
    @lru_cache(maxsize=1)
    def _index():
        """{"sheets": "repo@commit", "art": commit of the drawing code, "sprites": {key: [name, category, {style: [frame width, frame height, frames, start of the sha256]}]}}"""
        return json.loads((Path(__file__).parent / "pixelgrove-index.json").read_text(encoding="utf-8"))

    @property
    def label(self):
        sprites = self._index()["sprites"].values()
        return f"Pixel Grove (GitHub), {sum(len(s[2]) for s in sprites):,} animated pixel sprites, AI-made: {len(sprites):,} characters, monsters, animals, items, buildings, vehicles, effects and icons, each in 5 styles (16-bit, 8-bit, 1-bit, detailed, isometric)"

    def _url(self, path):
        return "https://raw.githubusercontent.com/{}/{}/{}".format(*self._index()["sheets"].split("@"), path)

    def _asset(self, key, style, score=0.0):
        title, category, styles = self._index()["sprites"][key]
        w, h, frames, _ = styles[style]
        return Asset(f"{self.name}:{key}-{style}", self.name, f"{title} ({self.STYLES[style].split(',')[0]})", "ui" if "icon" in category.split() else "sprite", "Goemon (Pixel Grove)",
                     f"https://goemon-labs.github.io/pixel-grove/s/{key}/", look="pixel", view="isometric" if style == "iso" else "", tags=f"{category} {key} {self.STYLES[style]} animated", formats=["png"], made="AI",
                     narrow="effect" if category == "effect" else "", score=score, ref={"key": key, "style": style, "frame": [w, h], "zoomed": True, "loop": frames},  # loop: all its frames are one movement, so one of them says what it looks like
                     detail=f"{frames} frames of {w}x{h}px that loop: place with cut='{w}x{h}' play='loop 1-{frames} at 12'; other styles: " + ", ".join(f"{self.name}:{key}-{s}" for s in styles if s != style))

    def search(self, query, kind):
        """Each subject once as it is seen from the front and once isometric; the other styles when the search names one."""
        words = re.sub(r"\b(\d+)[- ]bit\b", r"\1bit", query, flags=re.IGNORECASE).split()
        asked = {self.ASKED[w.lower()] for w in words if w.lower() in self.ASKED}
        plain = " ".join(w for w in words if w.lower() not in self.ASKED) if asked else query
        written = dict.fromkeys((plain, plain.lower()))  # capitals split a name: right for CapybaraPlain, wrong for WiFi
        return of_kind([self._asset(key, style, score) for key, (title, category, styles) in self._index()["sprites"].items() if (score := max(match(w, title, f"{category} {key}") for w in written))
                        for style in (asked or ("16bit", "iso")) if style in styles], kind)

    def get(self, rest):
        key, _, style = rest.rpartition("-")
        if style not in self._index()["sprites"].get(key, ["", "", {}])[2]:
            raise AssetError(f"Unknown asset id: {self.name}:{rest}. Use an id from asset_search.")
        return self._asset(key, style)

    def origin(self, asset):
        repo, commit = self._index()["sheets"].split("@")
        return {"repo": f"https://github.com/{self.ART}", "commit": self._index()["art"], "file": self._url(self._path(asset)), "sheet_by": f"https://github.com/{repo}", "sheet_commit": commit}

    def check_license(self, asset):
        url = f"https://raw.githubusercontent.com/{self.ART}/{self._index()['art']}/LICENSE"
        return evidence(licenses.classify_file("LICENSE", net.get(url).decode("utf-8", "replace")), url, stated_by="Goemon, for the whole repo")

    @staticmethod
    def _path(asset):
        return f"pixel-grove/sheets/{asset.ref['style']}/{asset.ref['key']}.png"

    def fetch(self, asset, fmt, resolution):
        data = net.get(self._url(self._path(asset)))
        if not hashlib.sha256(data).hexdigest().startswith(self._index()["sprites"][asset.ref["key"]][2][asset.ref["style"]][3]):
            raise AssetError(f"Damaged download (checksum differs): {asset.id}")
        return {"sprite.png": data}

    def thumb(self, asset):
        return first_frame(self.fetch(asset, "", "1k")["sprite.png"], asset.ref["frame"])


class Mesh2Motion(Source):
    """The CC0 models and clips of the Mesh2Motion app. It keeps every clip in a file of its own; here a model comes with the clips of its skeleton in one file,
    and the clips for people come as sets, by what they are for."""
    name = "mesh2motion"
    # What a person comes with by itself; the rest is in the sets.
    PEOPLE = ("idle-a", "walk", "jog", "jump-2", "interact", "punch-jab", "hit-chest", "death-a")
    UNDEAD = ("zombie-idle", "zombie-walk", "zombie-run", "zombie-scratch", "zombie-yell", "hit-chest", "death-a")
    # {id: (title, the model that shows them, the clips' tag)}
    SETS = {"animal-moves": ("Animations for Dogs, Cats, Foxes and Other Four-legged Animals", "fox", ""), "horse-moves": ("Animations for Horses and Other Hoofed Animals", "horse", "")} | {
        f"people-{tag.replace(' ', '-')}": (f"{what} Animations for People", "man", tag) for tag, what in {
            "locomotion": "Walking, Running, Jumping and Swimming", "idles": "Standing and Idle", "combat melee": "Sword, Staff and Spear Fighting", "combat ranged": "Bow, Pistol, Rifle and Throwing",
            "combat unarmed": "Punching and Kicking", "combat defense": "Blocking and Dodging", "combat reactions": "Getting Hit and Dying", "activities": "Work, Farming and Everyday", "abilities": "Magic and Superpower",
            "emotes": "Dance and Greeting", "emotions": "Emotion", "zombie": "Zombie", "motion-capture": "Fishing, Golf, Cheering and Turning"}.items()}

    @staticmethod
    @lru_cache(maxsize=1)
    def _index():
        """{"repo": "repo@commit", "models": {key: [title, rig, file, words, size of its steps, who made it, triangles, start of the sha256]}, "rigs": {rig: [start of the skeleton's sha256, [[clip, file, seconds, tag, start of the sha256]]]}}"""
        return json.loads((Path(__file__).parent / "mesh2motion-index.json").read_text(encoding="utf-8"))

    @property
    def label(self):
        rigs = self._index()["rigs"].values()
        return (f"Mesh2Motion (GitHub), {sum(len(clips) for _, clips in rigs)} clips and the {len(self._index()['models'])} models they were made for: a fox, dog, panda, horse, birds, dragon, T-Rex, spider, snake, shark and whale that move, "
                "retro people, and sets of clips for people and for animals on four legs")

    def _clips(self, key):
        """[its clips, as the index has them]"""
        if key in self.SETS:
            _, model, tag = self.SETS[key]
            return [c for c in self._index()["rigs"][self._index()["models"][model][1]][1] if tag in ("", c[3])]
        rig = self._index()["models"][key][1]
        clips = self._index()["rigs"][rig][1]
        if rig != "human":
            return clips
        by_file = {c[1]: c for c in clips}
        return [by_file[f] for f in (self.UNDEAD if key.startswith("monster") else self.PEOPLE)]

    def _asset(self, key, score=0.0):
        title, model, _ = self.SETS.get(key, ("", key, ""))
        own, rig, _, words, _, by, triangles, _ = self._index()["models"][model]
        names = [c[0] for c in self._clips(key)]
        moves = bool(title)
        return Asset(f"{self.name}:{key}", self.name, title or own, "model", by or "Mesh2Motion", f"https://github.com/{self._index()['repo'].partition('@')[0]}", look="lowpoly", view="3d", triangles=0 if moves else triangles, tags=f"{'' if moves else words} rigged animated {' '.join(names)}",
                     formats=["glb"], narrow="animation" if moves else "", also="" if moves else "animation", score=score, ref={"model": model, "key": key, "clips": names},
                     detail=(f"for asset_place moves=, shown on a {own.lower()}; " if moves else "") + f"{len(names)} clips: {', '.join(names[:20])}{', ...' if len(names) > 20 else ''}"
                     + ("; more with moves= from " + f"{self.name}:people-..." if rig == "human" and not moves else ""))

    def search(self, query, kind):
        index = self._index()["models"]
        found = [self._asset(key, score) for key in (*index, *self.SETS)
                 if (score := match(query, self.SETS[key][0] if key in self.SETS else index[key][0], f"{'' if key in self.SETS else index[key][3]} {' '.join(c[0] for c in self._clips(key))}"))]
        return of_kind(found, kind)

    def get(self, rest):
        if rest not in self.SETS and rest not in self._index()["models"]:
            raise AssetError(f"Unknown asset id: {self.name}:{rest}. Use an id from asset_search.")
        return self._asset(rest)

    def _url(self, path):
        return "https://raw.githubusercontent.com/{}/{}/{}".format(*self._index()["repo"].split("@"), path)

    def _file(self, path, expected):
        data = net.get(self._url(f"static/assets/{path}.glb"))
        if not hashlib.sha256(data).hexdigest().startswith(expected):
            raise AssetError(f"Damaged download (checksum differs): {self.name} {path}")
        return meshopt.unpacked(data)

    def origin(self, asset):
        repo, commit = self._index()["repo"].split("@")
        return {"repo": f"https://github.com/{repo}", "commit": commit, "file": self._url(f"static/assets/{self._index()['models'][asset.ref['model']][2]}.glb")}

    def check_license(self, asset):
        url = self._url("LICENSE-CC0.MD")
        return evidence(licenses.classify_file("LICENSE", net.get(url).decode("utf-8", "replace")), url, stated_by="Mesh2Motion, for all its models, rigs and animations")

    def thumb(self, asset):
        return None  # the preview draws it

    def fetch(self, asset, fmt, resolution):
        if fmt != "glb":
            raise AssetError(f"{self.name} models come as glb only.")
        _, rig, path, _, size, _, _, code = self._index()["models"][asset.ref["model"]]
        clips = self._clips(asset.ref["key"])
        with ThreadPoolExecutor(6) as pool:
            model, skeleton, *moves = pool.map(lambda f: self._file(*f), [(path, code), (f"{rig}/skeleton", self._index()["rigs"][rig][0]), *((f"{rig}/animations/{c[1]}", c[4]) for c in clips)])
        return {"model.glb": motion.same_rig(model, skeleton, [(c[0], data) for c, data in zip(clips, moves, strict=True)], size)}


class AutoSprite(Source):
    """The free library of AutoSprite: characters, props and effects drawn frame by frame, and 3D models, all made with its own AI tool (autosprite-index.json, made by scripts/make_autosprite.py, which measured every file).
    A character is one result. Each of its other sheets has an id of its own: autosprite:witch/walk-up."""
    name = "autosprite"
    SITE, FILES = "https://www.autosprite.io", "https://pub-63ab27389d044634a73e89c1a0c6d4a6.r2.dev/free-library/"
    HEAVY = 200_000

    @staticmethod
    @lru_cache(maxsize=1)
    def _index():
        """{key: {title, about, tags, page} and for a drawn one {folder, look, sheets: {name: [frame width, frame height, frames, how tall it is drawn, sha256, whether it loops]}},
        for a model {file, sha256, triangles, high, clips}}"""
        return json.loads((Path(__file__).parent / "autosprite-index.json").read_text(encoding="utf-8"))

    @property
    def label(self):
        pieces = self._index().values()
        drawn = [d for d in pieces if "sheets" in d]
        return f"AutoSprite (autosprite.io), its free library, all AI-made: {len(drawn)} animated characters, items, props, plants and effects ({sum(len(d['sheets']) for d in drawn)} sheets with their frames) and {len(pieces) - len(drawn)} 3D models"

    @staticmethod
    def _play(sheet, frames, loops):
        return f"play='{sheet} 1-{frames} at 12{'' if loops else ' once'}'"

    def _drawn(self, key, sheet, score):
        d = self._index()[key]
        w, h, frames, tall, _, loops = d["sheets"][sheet]
        turns = any(s.endswith("-up") for s in d["sheets"])  # drawn from five sides, and the other three are the same ones mirrored
        others = [f"{s} {n}{f' of {x}x{y}px' if x != w else ''}{f' ({t}px tall)' if turns else ''}{'' if again else ' once'}" for s, (x, y, n, t, _, again) in d["sheets"].items() if s != sheet]
        said = [f"{sheet}: {frames} frames of {w}x{h}px{'' if loops else ' that play once'}: place with cut='{w}x{h}' {self._play(sheet, frames, loops)}",
                f"drawn from 5 sides, 8-way when the game mirrors right, northeast and southeast; it is not as big in every sheet ({tall}px tall in this one), so scale each in the game" if turns else "",
                "pixel art with soft edges, on no clean pixel grid" if d["look"] == "pixel" else "",
                f"its other sheets and how many frames they have, each placed by its own id ({self.name}:{key}/<name>): {', '.join(others)}" if others else ""]
        side = "side" if sheet.endswith("-side") else "isometric" if turns else "side" if len(d["sheets"]) > 1 else "front" if sheet == "motion" else ""
        return Asset(f"{self.name}:{key}" + (f"/{sheet}" if sheet != next(iter(d["sheets"])) else ""), self.name, d["title"] + (f" ({sheet.replace('-', ' ')})" if others else ""), "sprite", "AutoSprite", f"{self.SITE}/{d['page']}",
                     look=d["look"], view=side, tags=" ".join([*d["tags"], "animated"]), about=d["about"], formats=["png"], made="AI", narrow="effect" if "effect" in d["tags"] else "", score=score,
                     detail="; ".join(s for s in said if s), ref={"key": key, "sheet": sheet, "frame": [w, h], "zoomed": True, "loop": frames, "once": not loops, "clips": list(d["sheets"]) if "character" in d["tags"] else None})

    def _model(self, key, score):
        d = self._index()[key]
        said = [f"not in real size, {d['high']:.3g} high in the file: scale it", f"rigged, clips: {', '.join(d['clips'])}" if d["clips"] else "",
                f"far too heavy for most games: asset_lod with ratios=[0.1] writes a copy of about {d['triangles'] // 10000},000 triangles beside it" if d["triangles"] > self.HEAVY else ""]
        return Asset(f"{self.name}:{key}", self.name, d["title"], "model", "AutoSprite", f"{self.SITE}/{d['page']}", view="3d", triangles=d["triangles"], also="animation" if is_animation({"clips": d["clips"], "mesh": True}) else "",
                     tags=" ".join([*d["tags"], *d["clips"]]), about=d["about"], formats=["glb"], made="AI", score=score, detail="; ".join(s for s in said if s), ref={"key": key, "clips": d["clips"]})

    def _asset(self, key, query="", score=0.0):
        if "file" in (d := self._index()[key]):
            return self._model(key, score)
        asked = set(tokens(query))
        return self._drawn(key, max(d["sheets"], key=lambda s: len(asked & set(tokens(s)))), score)  # the first of those that say as much of what was asked

    def search(self, query, kind):
        return of_kind([self._asset(k, query, score) for k, d in self._index().items() if (score := match(query, d["title"], " ".join([*d["tags"], d["about"], *d.get("clips", []), *d.get("sheets", [])])))], kind)

    def get(self, rest):
        key, _, sheet = rest.partition("/")
        d = self._index().get(key, {})
        if not d or sheet and sheet not in d.get("sheets", ()):
            raise AssetError(f"Unknown asset id: {self.name}:{rest}. Use an id from asset_search.")
        return self._drawn(key, sheet, 0.0) if sheet else self._asset(key)

    def _file(self, asset):
        """-> (its address, its sha256)"""
        d = self._index()[asset.ref["key"]]
        return (self.FILES + d["file"], d["sha256"]) if "file" in d else (f"{self.FILES}{d['folder']}/{asset.ref['sheet']}.png", d["sheets"][asset.ref["sheet"]][4])

    def origin(self, asset):
        return {"file": self._file(asset)[0]}

    def check_license(self, asset):
        url = f"{self.SITE}/free/license"
        text = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", net.get(url, 0).decode("utf-8", "replace"))).split())
        said = re.search(r"All (?:\d+ )?assets in the AutoSprite free library are released under [^.]+(?:\.\d[^.]*)?\.", text)
        return evidence(licenses.classify(said[0] if said else ""), url, stated_by="AutoSprite, for its whole free library")

    def fetch(self, asset, fmt, resolution):
        if asset.kind == "model" and fmt not in ("", "glb"):
            raise AssetError(f"{asset.title} comes as glb only.")
        url, expected = self._file(asset)
        if hashlib.sha256(data := net.get(url)).hexdigest() != expected and hashlib.sha256(data := net.get(url, 0)).hexdigest() != expected:  # once more from the site, for a damaged copy
            raise AssetError(f"{asset.id} is not the file it was when this list was made: {url}")
        return {"model.glb" if asset.kind == "model" else "sprite.png": data}

    def thumb(self, asset):
        if asset.kind == "model":
            raise AssetError("the picture on its page is the drawing the model was made from, not the model")
        return first_frame(self.fetch(asset, "", "1k")["sprite.png"], asset.ref["frame"])


def _measured(text):
    """The size of the real thing as a museum writes it, in cm: "Overall: 103.5 cm (40 3/4 in.); Quillions: 19.1 cm (7 1/2 in.)" -> "Overall: 103.5 cm". Only the first measure."""
    first = re.split(r"[;\r\n]", text or "")[0]
    if (inches := re.fullmatch(r"([^\d(]*)([^(]*)\(([^)]*cm)\)", first.strip())) and "in." in inches[2]:  # "H. 58 5/8 in. (148.8 cm)"
        first = f"{inches[1].strip(' .') if inches[2].count('in.') == 1 else ''} {inches[3]}"
    first = re.sub(r"\s*\([^)]*\)", "", first).strip()
    return first if "cm" in first and len(first) <= 60 else ""


class Cleveland(Source):
    """The Cleveland Museum of Art's open access: each object says in its own record whether it is CC0, and only those are searched.
    Paintings, prints and drawings come as backgrounds, textiles as textures, the rest as photos of objects (sprites); all guessed."""
    live = museum = True
    name = "cleveland"
    label = "The Cleveland Museum of Art (clevelandart.org), its CC0 images: paintings, prints, drawings, textiles and photos of objects, live; the best 100 matches of a search"
    API = "https://openaccess-api.clevelandart.org/api/artworks/"
    KINDS = {"Painting": "background", "Drawing": "background", "Print": "background", "Miniature": "background", "Textile": "texture", "Tapestry": "texture",
             "Lace": "texture", "Embroidery": "texture"}

    def _asset(self, d, score=0.0):
        kind = self.KINDS.get(d.get("type") or "", "sprite")
        author = ", ".join(c["description"].split(" (")[0] for c in d.get("creators") or []) or "The Cleveland Museum of Art"
        return Asset(f"cleveland:{d['id']}", self.name, d["title"], kind, author, d["url"], look="painted" if kind == "background" else "realistic",
                     view="front", guessed=frozenset({"kind", "look", "view"}), tags=f"{d.get('type') or ''} {' '.join(d.get('culture') or [])} {d.get('technique') or ''}",
                     about=shortened(d.get("description") or "", 300), detail=", ".join(x for x in (d.get("creation_date"), d.get("technique") or d.get("type"), _measured(d.get("measurements"))) if x), score=score, ref={"data": d})

    def search(self, query, kind):
        if kind not in ("",) + tuple(labels.PICTURES) or not query.strip():
            return []
        found = net.get_json(f"{self.API}?q={urllib.parse.quote(query)}&cc0=1&has_image=1&limit=100", DAY)["data"]  # like ambientCG and the Smithsonian: one call, the best 100
        out = [_by_name(query, self._asset(d), i) for i, d in enumerate(found) if d.get("share_license_status") == "CC0" and (d.get("images") or {}).get("web")]
        return of_museum(out, kind)

    def get(self, rest):
        if not rest.isdigit():
            raise AssetError(f"Unknown asset id: cleveland:{rest}. Use an id from asset_search.")
        return self._asset(net.get_json(f"{self.API}{rest}", DAY)["data"])

    def check_license(self, asset):
        """Read again from the museum's record, not from the search result."""
        url = f"{self.API}{asset.ref['data']['id']}"
        status = net.get_json(url, max_age=0)["data"].get("share_license_status") or "none"  # never a cached copy
        return evidence(licenses.classify("CC0" if status == "CC0" else f"Share license status: {status}"), url, stated_by="The Cleveland Museum of Art, in the object's record")

    def thumb(self, asset):
        return net.get(asset.ref["data"]["images"]["web"]["url"])

    def fetch(self, asset, fmt, resolution):
        images = asset.ref["data"]["images"]
        image = images.get("print") or images["web"]
        if not image["url"].lower().endswith((".jpg", ".jpeg")):
            raise AssetError(f"{asset.id} has no jpg to download.")
        return {f"{'color' if asset.kind == 'texture' else asset.kind}.jpg": net.get(image["url"])}


# ---------- whole catalogs published as one JSON file ----------

def checked(ref, name):
    """The file at ref's url, when it is the one its catalog names."""
    def right(data):
        return ref.get("sha256", "") in ("", hashlib.sha256(data).hexdigest())
    data = net.get(ref["url"])
    if not right(data):
        data = net.get(ref["url"], max_age=0)  # the site can have changed the file since it was cached
    if not right(data):
        raise AssetError(f"Damaged download (checksum differs): {name}")
    return data


class Catalog(Source):
    """Subclasses give load() -> [Asset] with the download link in ref."""
    MAX_AGE = DAY

    def __init__(self):
        self.forget()

    def forget(self):
        self._assets, self._loaded = {}, 0

    def all(self):
        if not self._assets or time.time() - self._loaded > self.MAX_AGE:
            self._assets, self._loaded = {a.id: a for a in self.load()}, time.time()
        return self._assets

    def search(self, query, kind):
        return [replace(a, score=score) for a in self.all().values() if kind in ("", a.kind) and (score := match(query, a.title, a.tags))]

    def get(self, rest):
        if a := self.all().get(f"{self.name}:{rest}"):
            return a
        raise AssetError(f"Unknown asset id: {self.name}:{rest}. Use an id from asset_search.")

    def check_license(self, asset):
        url = self.LICENSE
        return evidence(licenses.classify(net.get(url, DAY).decode("utf-8", "replace")), url)

    def origin(self, asset):
        return {"file": asset.ref["url"]}

    def thumb(self, asset):
        return net.get(asset.ref["thumb"]) if asset.ref["thumb"] else None

    def fetch(self, asset, fmt, resolution):
        if asset.kind == "model" and fmt != "glb":
            raise AssetError(f"{asset.title} comes as glb only.")
        data = checked(asset.ref, asset.id)
        if asset.kind == "model" and data[:4] != b"glTF":
            raise AssetError(f"{self.name} did not send a model for {asset.id}.")
        return {f"{'color' if asset.kind == 'texture' else asset.kind}.{asset.ref['ext']}": data}


class OpenAssets(Catalog):
    name = "openassets"
    label = "OpenAssets by Ant Games (openvfx.ai/assets), whole catalog: sprites, icons, UI, backgrounds, textures, models, music and sounds, most of it AI-made"
    REPO = "https://raw.githubusercontent.com/open-era/OpenAssets/main"
    LIST = "https://codeload.github.com/open-era/OpenAssets/tar.gz/refs/heads/main"  # a file per pack, over 2,900 of them: in one download
    THERE = "https://openvfx.ai/assets/index.json"  # their site's own list of packs. Over 1,300 packs of LIST aren't on it, and none of those files can be downloaded
    LICENSE = f"{REPO}/NOTICE.txt"  # the page their catalog names is gone
    TYPES = {"sprite": "sprite", "portrait": "sprite", "icon": "ui", "ui": "ui", "background": "background", "tileset": "tileset", "model": "model",
             "texture": "texture", "hdri": "hdri", "music": "audio", "sound": "audio", "ambience": "audio"}
    VIEWS = {"isometric": "isometric", "topdown": "topdown", "top-down": "topdown", "side-view": "side"}

    def forget(self):
        super().forget()
        self._alone = {}

    def in_pack(self, rest):
        """One of its groups, like adventure-sounds, which every result names."""
        group = rest.partition("/")[0]
        if not (inside := [a for a in self.all().values() if a.pack == group]):
            raise AssetError(f"Unknown pack: openassets:{group}. The group is the first part of an asset's id.")
        return inside

    def rows(self):
        """Every file in its list, with what the list leaves out because it follows from the pack or the id."""
        packs, library = [], None
        try:
            with tarfile.open(fileobj=io.BytesIO(net.get(self.LIST, DAY)), mode="r|gz") as tar:
                for member in tar:
                    folder, _, name = member.name.partition("/")[2].rpartition("/")
                    if folder != "catalog" or not member.isfile() or not name.endswith(".json") or member.size > net.MAX_BYTES:
                        continue
                    if name == "_library.json":
                        library = json.load(tar.extractfile(member))
                    elif not name.startswith("_"):
                        packs.append(json.load(tar.extractfile(member)))
        except (tarfile.TarError, EOFError, OSError, ValueError, zlib.error) as e:
            raise AssetError(f"The list of {self.name} can't be read: {e}. Try again later.") from e
        if not packs or not library:
            raise AssetError(f"The list of {self.name} isn't where it was. Look for a newer version of game-assets.")
        if len(library["licenses"]) != 1:  # which art the second one is for would be a guess
            raise AssetError(f"{self.name} has art under more than one license now, and doesn't say which. Look for a newer version of game-assets.")
        [free] = library["licenses"].values()
        try:
            there = {c["id"] for c in json.loads(net.get(self.THERE, DAY))["collections"]}
        except (AssetError, ValueError, LookupError, TypeError):
            there = set()
        there = there & {pack["id"] for pack in packs} or {pack["id"] for pack in packs}  # without that list: all of them, and one that is gone says so when it is fetched
        for pack in packs:
            if pack["id"] not in there:
                continue
            for d in pack["assets"]:
                item = d["id"].partition("/")[2]
                yield {"genre": pack["genre"], "type": pack["type"], "url": f"{library['library']}files/{d['id']}.{d['format']}", "page": f"{library['library']}{pack['id']}/#{item}",
                       "license": free["name"]} | d

    def load(self):
        rows = [d for d in self.rows() if d["type"] in self.TYPES]
        free = {text: bool(licenses.classify(text)["license"]) for text in {d["license"] for d in rows}}
        rows = {d["id"]: d for d in rows if free[d["license"]]}
        moving = {}  # {(pack, set): its frames}: a file each
        for d in rows.values():
            if d.get("group") and re.match(r"frame \d", d.get("part") or ""):
                moving.setdefault((d["id"].partition("/")[0], d["group"]), []).append(d)
        first = {}
        for frames in moving.values():
            if len(frames) > 1:
                frames.sort(key=lambda d: d["order"])
                first |= {d["id"]: frames for d in frames}
        out, alone = [], {}
        for d in rows.values():
            kind, maps, title = self.TYPES[d["type"]], {}, d["name"]
            stem, _, last = d["id"].rpartition("-")
            surface = kind == "texture" and d.get("related") and f"{stem}-albedo" in rows
            if surface and last == "albedo":
                maps = {what: rows[i] for i in d["related"] if i in rows and i.startswith(f"{stem}-") and (what := "orm" if i == f"{stem}-orm" else map_of(i.rpartition("-")[2]))}
            tags = {*d["tags"], d.get("style")}
            look = "" if kind in ("model", "audio") else "pixel" if "pixel" in tags else "realistic" if kind == "texture" and "realistic" in tags else "painted"
            size = f"{d['width']}x{d['height']}px" if d.get("width") else ", ".join(filter(None, [f"{d['seconds']:g} s" if d.get("seconds") else "", "loops" if d.get("loop") else "", f"{d['bpm']:g} bpm" if d.get("bpm") else "", d.get("key")]))
            # They don't say how each was made. All but the first 1,242 are filed under generated/, and what code drew or played under generated/procedural/.
            made = "AI" if d.get("localPath", "").startswith("generated/") and not d["localPath"].startswith("generated/procedural/") else ""
            asset = Asset(f"openassets:{d['id']}", self.name, title, kind, "Ant Games", d["page"], look=look,
                          view="3d" if kind == "model" else next((v for t, v in self.VIEWS.items() if t in tags), ""), guessed=frozenset({"look", "view"}), pack=d["id"].split("/")[0],
                          tags=" ".join([d["type"], d["genre"], *d["tags"], d["description"]]), formats=[d["format"]], triangles=d.get("triangles") or 0, made=made,
                          detail=size, ref={"url": d["url"], "ext": d["format"], "sha256": d["sha256"], "thumb": d.get("preview") or ("" if kind in ("audio", "model") else d["url"])} | ({"loops": bool(d["loop"])} if kind == "audio" and d.get("loop") is not None else {}))
            if frames := first.get(d["id"]):  # shown once, by its first frame. The others keep their own ids
                if frames[0] is not d:
                    alone[asset.id] = asset
                    continue
                asset = replace(asset, title=d.get("groupName") or title, detail=", ".join(filter(None, [size, f"frame 1 of {len(frames)}, a file each: the last is openassets:{frames[-1]['id']}"])))
            if surface:
                alone[asset.id] = asset
            else:
                out.append(asset)
            if maps:
                out.append(replace(asset, id=f"openassets:{stem}", title=re.sub(r",?\s+albedo( map)?$", "", title, flags=re.I), detail=f"{size}, with {', '.join(sorted(set(maps) - {'orm'}))}",
                                   ref=asset.ref | {"maps": {what: {"url": m["url"], "ext": m["format"], "sha256": m["sha256"]} for what, m in maps.items()}}))
        self._alone = alone
        return out

    def get(self, rest):
        """A search shows a surface as one texture, under its name without -albedo. Its maps keep their own ids: games have them in slots of one file."""
        self.all()
        return self._alone.get(f"openassets:{rest}") or super().get(rest)

    def fetch(self, asset, fmt, resolution):
        files = super().fetch(asset, fmt, resolution)
        maps = asset.ref.get("maps", {})
        for what, data in zip(maps, net.side_by_side(lambda m: checked(m, asset.id), maps.values(), 5), strict=True):
            if what == "orm":  # only this one says what is metal: its blue. The rest of it comes as maps of their own
                if metal := _metal(data):
                    files["metalness.png"] = metal
            else:
                files[f"{what}.{maps[what]['ext']}"] = data
        return files


def _metal(orm):
    """The metalness out of a picture that holds occlusion, roughness and metalness, or None when nothing in it is metal."""
    try:
        blue = Image.open(io.BytesIO(orm)).convert("RGB").getchannel("B")
    except (OSError, ValueError, Image.DecompressionBombError):
        return None
    if blue.getextrema()[1] < 26:
        return None
    out = io.BytesIO()
    blue.save(out, "PNG")
    return out.getvalue()


class Mint(Catalog):
    name = "mint"
    label = "Mint (mint.gg), over 8,500 models, all AI-made"
    REPO = "https://raw.githubusercontent.com/mintdotgg/free-3d-models/main"
    LICENSE = f"{REPO}/LICENSE"
    LOOKS = {"low-poly": "lowpoly", "realistic": "realistic"}
    # Its catalog doesn't say so, but none of the 37 looked at has one (2026-12-24).
    ALIVE = {"Generic characters, robots and creatures", "Wild animals", "Dinosaurs and prehistoric animals", "Sea life", "Pets", "Farm animals", "Birds", "Insects and bugs"}

    def load(self):
        return [Asset(f"mint:{d['slug']}", self.name, d["name"], "model", "Mint", d["url"], look=self.LOOKS.get(d["style"], ""), view="3d", detail="no skeleton" if d["categoryName"] in self.ALIVE else "",
                      tags=f"{d['categoryName']} {d['style']} {d.get('description') or ''}", formats=["glb"], triangles=d["triangles"], made="AI",
                      ref={"url": d["glbUrl"], "ext": "glb", "thumb": d["imageUrl"]}) for d in net.get_json(f"{self.REPO}/catalog.json", DAY)]


class Grab3D(Catalog):
    name = "grab3d"
    label = "Grab3D (grab3d.com), whole catalog: over 3,800 CC0 models in real-world size, built by AI-written code or, where marked, by AI"
    API = "https://grab3d.com/api/v1/models"
    LOOKS = {"low-poly": "lowpoly", "cartoon": "lowpoly", "realistic": "realistic"}

    def load(self):
        out = []
        for d in net.get_json(f"{self.API}.json", DAY)["models"]:
            specs, kit = d["specs"], d["kit"] or {}
            made = "AI" if d["origin"]["aiContent"] else "AI-written code"
            still = Asset(f"grab3d:{d['slug']}", self.name, d["name"]["en"], "model", "Grab3D", d["page"], look=self.LOOKS.get(d["style"], ""), view="3d", pack=kit.get("name") or "",
                          tags=f"{d['categoryName']} {' '.join(d['tags'])} {d['summary']}", formats=["glb"], made=made, ref={"slug": d["slug"], "ext": "glb", "thumb": d["media"]["thumbnailSmall"]})
            size = _metres(specs.get("dimensionsMeters"))
            for name, files, extra in ((still.id, d["files"], ""), (f"{still.id}~rigged", (d["rigged"] or {}).get("files", []), "rigged")):
                glbs = {f["variant"]: f["url"] for f in files if f["format"] == "glb"}
                if not glbs:
                    continue
                light = "light" in glbs
                clips = f"rigged, clips: {', '.join(d['rigged']['animations'])}" if extra else ""
                full = f"the full one has {specs['triangles']:,} triangles (resolution=2k)" if light else ""
                moving = [re.sub(r"[\W_]+", " ", part.rpartition("_")[2] if part.count("_") == 1 else part.partition("_")[2] or part) for part in specs.get("movingParts") or []]
                parts = f"parts that can move: {', '.join(moving[:6])}{', ...' if len(moving) > 6 else ''}" if moving and not extra else ""
                out.append(replace(still, id=name, title=f"{still.title} (rigged)" if extra else still.title, triangles=(specs.get("trianglesLight") if light else specs["triangles"]) or 0,
                                   metres=tuple(specs.get("dimensionsMeters") or ()), detail=", ".join(x for x in (size, clips, parts, full) if x), ref=still.ref | {"url": glbs.get("light") or glbs["full"], "full": glbs.get("full")}))
        return out

    def check_license(self, asset):
        """Read again from the model's own record."""
        url = f"{self.API}/{asset.ref['slug']}.json"
        d = net.get_json(url, max_age=0)
        return evidence(licenses.classify(d.get("model", d)["license"]), url, stated_by="Grab3D, in the model's record")

    def get(self, rest):
        a = super().get(rest)
        return replace(a, ref=dict(a.ref))  # its own copy: fetch notes in it which file it took

    def fetch(self, asset, fmt, resolution):
        if resolution != "1k" and asset.ref["full"]:
            asset.ref["url"] = asset.ref["full"]
        return super().fetch(asset, fmt, resolution)


class Avatars(Catalog):
    name = "avatars"
    label = "Open Source Avatars (opensourceavatars.com), the CC0 collections: rigged characters (VRM, saved as glb)"
    LICENSE = "https://raw.githubusercontent.com/ToxSam/open-source-avatars/main/data/projects.json"

    def _projects(self):
        return {p["id"]: p for p in net.get_json(self.LICENSE, DAY)}

    def load(self):
        out, base = [], self.LICENSE.rpartition("/")[0]
        for p in self._projects().values():
            if not licenses.classify(p["license"])["license"]:
                continue
            for d in net.get_json(f"{base}/{p['avatar_data_file']}", DAY):
                try:
                    net.check_url(d["model_file_url"])
                except AssetError:
                    continue
                out.append(Asset(f"avatars:{d['id']}", self.name, d["name"], "model", p["creator_id"], "https://www.opensourceavatars.com", view="3d",
                                 look="lowpoly", guessed=frozenset({"look"}), pack=p["name"], tags=f"character avatar person rigged vrm {p['description']} {d.get('description') or ''}",
                                 formats=["glb"], detail="rigged", ref={"url": d["model_file_url"], "ext": "glb", "thumb": d.get("thumbnail_url") or "",
                                                                       "project": p["id"]}))
        return out

    def check_license(self, asset):
        return evidence(licenses.classify(self._projects()[asset.ref["project"]]["license"]), self.LICENSE)


class Hoze(Catalog):
    name = "hoze"
    label = "Poly by Hoze (poly.hoze.studio), over 4,800 plain low-poly CC0 models in real-world size: shops, streets, rooms, farms, stations and what belongs in them"
    SITE = "https://poly.hoze.studio"
    LICENSE = f"{SITE}/llms.txt"

    def load(self):
        """Each model once: the list also has every one of them in other sizes and colors."""
        out = []
        for d in net.get_json(f"{self.SITE}/catalog.json", DAY)["items"]:
            if d.get("variant_of"):
                continue
            wide, deep, high = d["dims_m"]  # the list has z up, the files have y up
            kit = (d.get("kit") or "").replace("_", " ")
            out.append(Asset(f"hoze:{d['id']}", self.name, re.sub(r"\s*[\u2013\u2014]\s*", ", ", d["name"]), "model", "Hoze", f"{self.SITE}/library#/asset/{d['id']}", look="lowpoly", view="3d", pack=kit, tags=f"{kit} {d['family'].replace('_', ' ')} flat plain",
                             formats=["glb"], metres=(wide, high, deep), detail=f"{_metres((wide, high, deep))}, {d['faces']} faces", ref={"url": f"{self.SITE}/{d['glb']}", "ext": "glb", "thumb": f"{self.SITE}/{d['thumb']}"}))
        return out


class GameAssetsCo(Catalog):
    name = "gameassetsco"
    label = "GameAssets.co, the CC0 web versions of its 114 realistic North American street props in real-world size: lamps, signs, benches, roadworks, gas station, playground"
    SITE = "https://gameassets.co"

    def load(self):
        out = []
        for d in net.get_json(f"{self.SITE}/catalog.json", DAY)["assets"]:
            if not d.get("free"):  # its characters are only sold
                continue
            file, (wide, deep, high) = d["free"][0], d["dimensions_m"]
            out.append(Asset(f"{self.name}:{d['slug']}", self.name, d["name"], "model", "GameAssets.co", d["page_url"], look="realistic", view="3d", pack=d["collection"]["name"],
                             tags=f"{d['group']} street city {' '.join(d['tags'])}", about=d["description"], formats=["glb"], triangles=d["tris"][1], metres=(wide, high, deep), detail=_metres((wide, high, deep)),
                             ref={"slug": d["slug"], "url": file["url"], "sha256": file["sha256"], "ext": "glb", "thumb": d["renders"]["beauty_800"]}))
        return out

    def check_license(self, asset):
        """From the prop's own record: the free files have another license than the paid ones."""
        url = f"{self.SITE}/api/v1/assets/{asset.ref['slug']}"
        return evidence(licenses.classify(net.get_json(url, max_age=0)["license"]["free"]), url, stated_by="GameAssets.co, for the free files in the prop's record")


class Horrd(Catalog):
    """Its maker said yes to this in issue 243: the list and the pictures are free to read, and a model is fetched only when somebody places it."""
    name = "horrd"
    only_placed = True
    label = "Horrd (horrd.com), its own CC0 models in real-world size, all marked AI-made: furniture, kitchens, bathrooms, food, tools, street props, shops and buildings, very detailed"
    SITE = "https://horrd.com"
    SIZE = re.compile(r"(\d[\d.,]*?) [x×] (\d[\d.,]*?) [x×] (\d[\d.,]*)(?P<mm> mm)?")
    NOISE = re.compile(r"universal \w+|collection\d+|[A-Z]+\d+|floor|wall|ceiling|table|interior|archviz|gltf|pbr", re.I)  # tags that say nothing about the thing: "wall" and "table" are where it goes
    GARDEN = "-collection38-cc0"  # the 20 plants of the Horrd Garden pack, which has them lighter

    def load(self):
        out = []
        for d in net.get_json(f"{self.SITE}/assets/catalog.json", DAY)["items"]:
            file = d["files"].get("GLB") or {}
            if (d["provider"], d["kind"], d["license"]) != ("horrd", "Model", "CC0-1.0") or not file.get("path") or d["id"].endswith(self.GARDEN):
                continue
            *line, title = d["title"].replace(" — ", " · ").split(" · ")  # "Universal Home · Kitchen — Pan", "Universal City H183 · Bike share dock", or only the name
            kit = re.match(r"Universal [A-Z][a-z]+", d["title"])
            says, _, tags = d["description"].partition("Tags")
            tags = [t.strip() for t in tags.lstrip(":— ").split(".")[0].split(",")]
            size, triangles = self.SIZE.search(d["description"]), re.search(r"([\d,]+) triangles", d["description"])
            metres = tuple(float(n.rstrip(".,").replace(",", "")) / (1000 if size["mm"] else 1) for n in size.group(1, 3, 2)) if size else ()  # it has z up, the files have y up
            out.append(Asset(f"horrd:{d['id']}", self.name, title, "model", "Horrd", f"{self.SITE}/asset/{d['id']}", look="realistic", view="3d", pack=kit[0] if kit else "Horrd",
                             tags=" ".join([*(w for w in line if not w.startswith("Universal ") and not self.NOISE.fullmatch(w)), re.split(r"(?:Width × depth × height|Dimensions) ", says[:size.start()])[0] if size else "", *(t for t in tags if not self.NOISE.fullmatch(t))]),
                             formats=["glb"], triangles=int(triangles[1].replace(",", "")) if triangles else 0, metres=metres, detail=_metres(metres), made="AI",
                             ref={"key": d["id"], "url": f"{self.SITE}/assets/{file['path']}", "sha256": file["sha256"], "ext": "glb", "thumb": f"{self.SITE}/assets/{d['files']['Preview']['path']}" if "Preview" in d["files"] else ""}))
        return out

    def check_license(self, asset):
        url = f"{self.SITE}/v1/assets/{asset.ref['key']}"
        return evidence(licenses.classify(net.get_json(url, max_age=0)["license"]), url, stated_by="Horrd, in the model's record")


# ---------- libraries with an open JSON API, one record per asset ----------

def _metres(sizes):
    return " x ".join(f"{s:.2f}" for s in sizes) + " m" if sizes else ""


class Api(Source):
    """Subclasses give NAMES (what an id looks like), rows(query, kind), record_url(rest), _asset(record) and terms(record).
    A search is one call per kind. A placement reads the asset's record once, past the cache, and takes the license, the files and the AI mark from that one reading."""
    live = True

    def record(self, rest, max_age):
        return net.get_json(self.record_url(rest), max_age)

    def search(self, query, kind):
        found, told = {a.id: a for row in self.rows(query, kind) if (a := self._asset(row)) and kind in ("", a.kind)}, telling(query)
        return [replace(a, score=score) for a in found.values() if (score := match_told(query, told, a.title, a.tags, a.about))]

    def get(self, rest, max_age=DAY):
        if not self.NAMES.fullmatch(rest) or not (asset := self._asset(d := self.record(rest, max_age))):
            raise AssetError(f"Unknown asset id: {self.name}:{rest}. Use an id from asset_search.")
        asset.ref["terms"] = self.terms(d)
        return asset

    def now(self, rest):
        return self.get(rest, max_age=0)

    def check_license(self, asset):
        """asset comes from now(), so its terms were read a moment ago."""
        return evidence(licenses.classify(asset.ref["terms"]), self.record_url(asset.id.partition(":")[2]), stated_by=f"{self.site}, in the asset's record")

    def origin(self, asset):
        return {"file": asset.ref["url"]} if asset.ref.get("url") else {}

    def thumb(self, asset):
        return net.get(asset.ref["thumb"])

    def _file(self, asset, url, sha256=""):
        data = net.get(url)
        if sha256 and hashlib.sha256(data).hexdigest() != sha256:
            data = net.get(url, max_age=0)  # the site can have changed the file since it was cached
            if hashlib.sha256(data).hexdigest() != sha256:
                raise AssetError(f"Damaged download (checksum differs): {url}")
        if asset.kind == "model" and data[:4] != b"glTF":
            raise AssetError(f"{self.name} did not send a model for {asset.id}.")
        return data

    def fetch(self, asset, fmt, resolution):
        if asset.kind == "model" and fmt != "glb":
            raise AssetError(f"{asset.title} comes as glb only.")
        name = "model.glb" if asset.kind == "model" else f"{asset.kind}.png"
        return {name: self._file(asset, asset.ref["url"], asset.ref.get("sha256", ""))}


class ThreeDAssets(Api):
    name, site = "3dassets", "3dassets.dev"
    label = "3dassets.dev, CC0 models in real-world size, made with AI and checked by people, live; the best 100 matches of a search"
    API = "https://3dassets.dev/api/v1/assets"
    NAMES = re.compile(r"[a-z0-9-]+")

    def rows(self, query, kind):
        if kind not in ("", "model"):
            return []
        return net.get_json(f"{self.API}?{urllib.parse.urlencode({'q': query, 'limit': 100})}", DAY)["data"]

    def record_url(self, rest):
        return f"{self.API}/{rest}"

    def record(self, rest, max_age):
        return super().record(rest, max_age)["data"]

    def terms(self, d):
        return f"{d['license']['name']} {d['license']['url']}"

    def _asset(self, d):
        stats, tags = d["stats"], [t["slug"] for t in d["tags"]]
        packed = [what for flag, what in (("hasDraco", "Draco-compressed"), ("hasMeshopt", "meshopt-compressed"), ("hasKTX2", "KTX2 textures")) if stats.get(flag)]
        if "EXT_texture_webp" in stats.get("extensionsUsed", []):
            packed.append("WebP textures")
        return Asset(f"{self.name}:{d['slug']}", self.name, d["title"], "model", self.site, d["url"], look="lowpoly" if "low-poly" in tags else "realistic" if "realistic" in tags else "",
                     view="3d", tags=f"{d['category']['title']} {' '.join(tags)} {d.get('summary') or ''}", formats=["glb"], triangles=stats.get("triangles") or 0,
                     metres=tuple(stats.get("sizeMeters") or ()), detail=", ".join(x for x in (_metres(stats.get("sizeMeters")), "animated" if stats.get("animations") else "", *packed) if x),
                     made="AI" if d.get("aiGenerated") else "", ref={"url": d["cdnUrl"], "thumb": d["thumbnailUrl"]})


class Spritefetch(Api):
    name, site = "spritefetch", "Spritefetch"
    label = "Spritefetch (spritefetch.com), CC0 sprites, sprite sheets and tilesets with their frame sizes, live"
    API = "https://api.spritefetch.dev/v1"
    NAMES = re.compile(r"asset_[a-z0-9]+")
    TYPES = {"sprite_sheet": "sprite", "static": "sprite", "tileset": "tileset", "ui": "ui"}
    LOOKS = {"pixel-art": "pixel", "hand-drawn": "painted"}
    VIEWS = {"side": "side", "front": "front", "top-down": "topdown", "isometric": "isometric"}

    def rows(self, query, kind):
        types = [t for t, k in self.TYPES.items() if kind in ("", k)]
        if not types or not query.strip():
            return []
        return net.get_json(f"{self.API}/search?{urllib.parse.urlencode({'q': query[:200], 'type': ','.join(types), 'limit': 50})}", DAY)["results"]

    def record_url(self, rest):
        return f"{self.API}/assets/{rest}/latest"

    def terms(self, d):
        return d["license_spdx"]

    def _asset(self, d):
        kind, cut, size = self.TYPES.get(d["type"]), d.get("slicing") or {}, d.get("dimensions") or {}
        if not kind:
            return None
        frame = f"frames {cut['frame_width']}x{cut['frame_height']}px" if cut.get("frame_width") and cut.get("frame_height") else ""
        # A search row has no author, only the credit text: '<name> by <author>, <pack> (CC0, credit appreciated)'.
        author = d.get("author") or re.sub(r" \(CC0.*", "", d["attribution_text"].removeprefix(d["name"])).strip().removeprefix("by ").removeprefix("from ")
        return Asset(f"{self.name}:{d['id']}", self.name, d["name"], kind, author, d["page_url"],
                     look=self.LOOKS.get(d.get("style"), ""), view=self.VIEWS.get(d.get("perspective"), ""), tile_px=cut.get("tile_width") or 0 if kind == "tileset" else 0,
                     tags=" ".join([d["type"], d.get("category") or "", d.get("style") or "", *(d.get("tags") or [])]), formats=["png"],
                     about=shortened(d.get("description") or "", 300),  # only in the record, like its tags: its own search already looks through both
                     detail=", ".join(x for x in (f"{size['width']}x{size['height']}px" if size else "", frame) if x),
                     made="AI" if d.get("ai_generated") else "",  # only the record says it, not a search: a placement always reads the record
                     narrow="effect" if d.get("category") == "effects" and kind == "sprite" else "",
                     ref={"url": d["file_url"], "sha256": d["sha256"], "thumb": d["thumbnail_url"]}
                         | {"zoomed": True} | ({"frame": [cut["frame_width"], cut["frame_height"]]} if frame else {}))  # zoomed: its thumbnail is one frame, enlarged


class FreeGame3D(Api):
    name, site = "freegame3d", "Free Game 3D Assets"
    label = "Free Game 3D Assets (3d.freegameui.net), CC0 models, materials, decals, matcaps and sky pictures, live; the best 200 matches of each word"
    API = "https://3d-api.freegameui.net/v1/assets"
    KINDS = {"model": "model", "material": "texture", "matcap": "texture", "decal": "sprite", "skybox": "background"}
    NAMES = re.compile(rf"(?:{'|'.join(KINDS)})/[a-z0-9-]+")
    MAPS = {"basecolor": "color", "normal": "normal", "roughness": "roughness", "metallic": "metalness", "ao": "ao", "height": "height"}
    ABOUT = {"decal": "decal, see-through", "matcap": "matcap: a ball of light and color, not a surface", "skybox": "360 degree sky picture, does not light the scene"}

    def rows(self, query, kind):
        """Its search looks for the whole phrase, so each word is asked alone (the last ones first, usually the noun) and match() ranks what comes back."""
        words = [w for w in tokens(query) if w not in _STOP]
        named = [w for w in words if w in self.KINDS]  # "gold matcap"
        for theirs in named or ([k for k, ours in self.KINDS.items() if kind == ours] if kind else [""]):
            for word in [w for w in words if w not in named][-3:] or [""]:
                yield from net.get_json(f"{self.API}?{urllib.parse.urlencode({'q': word, 'limit': 200} | ({'kind': theirs} if theirs else {}))}", DAY)["items"]

    def record_url(self, rest):
        return f"{self.API}/{rest}"

    def terms(self, d):
        return d["license"]

    def _asset(self, d):
        theirs, meta, tags = d["kind"], d["meta"], [t.partition(":")[2] for t in d["tags"]]
        if theirs not in self.KINDS:
            return None
        stats = meta.get("stats") or {}
        size = "x".join(str(x) for x in meta["size_px"]) + "px" if meta.get("size_px") else f"{meta['resolution']}px" if meta.get("resolution") else ""
        return Asset(f"{self.name}:{d['id']}", self.name, d["name"], self.KINDS[theirs], self.site, f"https://3d.freegameui.net/en/{'skyboxes' if theirs == 'skybox' else theirs + 's'}/{d['slug']}",
                     look="realistic" if "style:realistic" in d["tags"] else "", view="" if theirs in ("decal", "skybox") else "3d", tags=f"{theirs} {d['slug']} {' '.join(tags)}",
                     formats=["glb"] if theirs == "model" else ["png"], triangles=stats.get("triangles") or 0,
                     metres=tuple(stats.get("size_m") or meta.get("size_m") or ()), detail=", ".join(x for x in (self.ABOUT.get(theirs, ""), size, _metres(stats.get("size_m") or meta.get("size_m"))) if x),
                     ref={"thumb": d["thumb_png_url"], "files": {f["role"]: f for f in d.get("files", []) if f["downloadable"]}})  # a search row has no files

    def origin(self, asset):
        return {"file": self.record_url(asset.id.partition(":")[2])}

    def fetch(self, asset, fmt, resolution):
        theirs, files = asset.id.partition(":")[2].split("/")[0], asset.ref["files"]
        if theirs == "model" and fmt != "glb":
            raise AssetError(f"{asset.title} is placed as glb only.")
        names = {f"map_{m}": f"{ours}.png" for m, ours in self.MAPS.items()} if theirs == "material" else \
            {"glb": "model.glb"} if theirs == "model" else {"image": "matcap.png" if theirs == "matcap" else f"{asset.kind}.png"}
        out = {name: self._file(asset, files[role]["download_url"], files[role]["sha256"]) for role, name in names.items() if role in files}
        if not out or theirs == "material" and "color.png" not in out:
            raise AssetError(f"Found no file to download for {asset.id}.")
        return out


def scaled(data, side):
    """A picture no larger than side, as png; it stays as it is when it already fits."""
    with Image.open(io.BytesIO(data)) as im:
        if max(im.size) <= side:
            return data
        if im.mode.startswith("I"):  # 16 bits of gray
            im = im.convert("I").point(lambda v: v * (1 / 256))
        im = im.convert("RGBA" if "A" in im.mode or "transparency" in im.info else "L" if im.mode[0] in "1LI" else "RGB")
        im.thumbnail((side, side), Image.LANCZOS)
        out = io.BytesIO()
        im.save(out, "PNG")
        return out.getvalue()


def map_of(word):
    """Which map a file is, however its maker spells it: "base_color", "baseColor" and "Diffuse" are color; "" for one we don't place."""
    return _MAPS.get(re.sub(r"[^a-z]", "", word.lower()).removeprefix("scificlassic"), "")


_MAPS = {spelled: ours for ours, words in {"color": "color basecolor diffuse albedo col diff", "normal": "normal normalopengl normalgl nrm nor", "roughness": "roughness rough", "ao": "ao ambientocclusion occ occlusion",
                                           "metalness": "metalness metallic", "opacity": "opacity alpha", "emission": "emission emissive emissiv",
                                           "height": "height displacement disp bump"}.items() for spelled in words.split()}


class LazyTextures(Source):
    name = "lazytextures"
    API = "https://lazytextures.net:3000"
    KINDS = {"materials": ("Materials", "texture"), "textures": ("Textures", "texture"), "hdris": ("HDRIs", "hdri"), "models": ("Models", "model")}
    label = "LazyTextures (lazytextures.com), CC0 materials, overlays like dust, grunge and window light, skies, and models for buildings, rooms, streets and nature, live"

    def _rows(self, theirs):
        """The whole list of one kind; it is short, and its own search guesses at spelling."""
        return net.get_list(f"{self.API}/previews{self.KINDS[theirs][0]}", DAY)["data"]

    def _asset(self, theirs, d, score=0.0):
        title = re.sub(r"(?<=[a-z])(?=[A-Z0-9])|_", " ", d["name"]).strip()
        kind = self.KINDS[theirs][1]
        return Asset(f"{self.name}:{theirs}/{d['name']}", self.name, title, kind, "Damongraphics (LazyTextures)", f"https://www.lazytextures.com/{self.KINDS[theirs][0]}", look="realistic", view="3d",
                     tags=" ".join(dict.fromkeys(t for t in d["tags"] if t != d["name"])), score=score, ref={"theirs": theirs, "name": d["name"], "base": d["basePath"]},
                     formats=["fbx"] if kind == "model" else [],
                     detail="8k exr, over 100 MB" if kind == "hdri" else "overlay" if theirs == "textures" or d["name"].startswith(("Scratch", "Waterdrops")) else "")

    def search(self, query, kind):
        found = (self._asset(t, d) for t, (_, ours) in self.KINDS.items() if kind in ("", ours) for d in self._rows(t))
        return [replace(a, score=score) for a in found if (score := match(query, a.title, a.tags))]

    def get(self, rest):
        theirs, _, name = rest.partition("/")
        row = next((d for d in self._rows(theirs) if d["name"] == name), None) if theirs in self.KINDS else None
        if not row:
            raise AssetError(f"Unknown asset id: {self.name}:{rest}. Use an id from asset_search.")
        return self._asset(theirs, row)

    def check_license(self, asset):
        url = "https://www.lazytextures.com/PublicAPI"
        text = licenses.plain(net.get(url, max_age=0).decode("utf-8", "replace"))
        start = text.find("All assets are published under")
        return evidence(licenses.classify(text[start:start + 150] if start >= 0 else ""), url)

    def _url(self, path):
        return self.API + urllib.parse.quote(path)

    def origin(self, asset):
        return {"file": f"{self.API}/Asset/{asset.ref['theirs']}/{urllib.parse.quote(asset.ref['name'])}"}

    def thumb(self, asset):
        return net.get(self._url(f"{asset.ref['base']}/Preview.png"))

    def fetch(self, asset, fmt, resolution):
        """Its maps start at 4k, so they are scaled down to the size asked for."""
        record = net.get_json(self.origin(asset)["file"], DAY)["data"]
        sizes = record["textures"]
        if asset.kind == "model":
            return self._model(asset, record, fmt, int(resolution[0]) * 1024)
        if not sizes:
            raise AssetError(f"Found no pictures to download for {asset.id}.")
        want, side = int(resolution[0]), lambda s: int(s[:-1] or 4)  # a few have no size written on them
        size = min(sizes, key=lambda s: (side(s) < want, abs(side(s) - want)))
        files = {made: f for made, maps in sizes[size].items() for f in maps[:1]}
        if asset.kind == "hdri":
            f = next((f for f in files.values() if f["name"].lower().endswith((".exr", ".hdr"))), None)
            if not f:
                raise AssetError(f"Found no sky to download for {asset.id}.")
            return {f"hdri.{f['name'].rpartition('.')[2].lower()}": net.get(self._url(f["path"]))}
        files = {made: f for made, f in files.items() if f["name"].lower().endswith((".png", ".jpg"))}  # exr heights are left out: up to 80 MB each
        picks = {}
        for made in sorted(files, key=lambda m: m.lower() == "bump"):  # a real height goes before a bump
            if map_of(made):
                picks.setdefault(map_of(made), files[made])
        if not picks and len(files) == 1:  # one picture: the light through a window
            picks = {"color": next(iter(files.values()))}
        if not picks or "color" not in picks and "overlay" not in asset.detail:
            raise AssetError(f"{asset.id} has no color map to download.")
        out = {}
        for ours, f in picks.items():
            data = scaled(net.get(self._url(f["path"])), want * 1024)
            out[f"{ours}.{'jpg' if data[:2] == b'\xff\xd8' else 'png'}"] = data
        return out


    def _model(self, asset, record, fmt, side):
        """The fbx doesn't name its pictures; they are called after its materials: Ground_Color.png."""
        mesh = next((f for f in record["models"] if f["name"].lower().endswith(".fbx")), None)
        if not mesh:
            raise AssetError(f"{asset.id} has no fbx to download.")
        files, sets = {"model.fbx": net.get(self._url(mesh["path"]))}, {}
        for maps in list(record["textures"].values())[:1]:
            for f in (f for group in maps.values() for f in group):
                stem, _, ext = f["name"].rpartition(".")
                material, _, made = stem.rpartition("_")
                made = map_of(made) or ("metalness" if made.lower() == "metal" else "")
                if made in ("color", "normal", "roughness", "metalness") and ext.lower() in ("png", "jpg"):
                    sets.setdefault(material, {})[made] = f["name"]
                    files[f["name"]] = scaled(net.get(self._url(f["path"])), side)
        if fmt == "fbx":
            return files
        if fmt != "glb":
            raise AssetError(f"No {fmt} version. This model comes as: fbx, or glb when Blender is installed.")
        return {"model.glb": convert.to_glb(files, sets)}


class TextureCan(Source):
    name, SITE = "texturecan", "https://www.texturecan.com"

    @staticmethod
    @lru_cache(maxsize=1)
    def _index():
        """{number: [title, name in its file names, tags, what its page says about it]}, made by scripts/make_texturecan.py"""
        return json.loads((Path(__file__).parent / "texturecan-index.json").read_text(encoding="utf-8"))

    @property
    def label(self):
        return f"TextureCan (texturecan.com), {len(self._index())} CC0 materials: walls, tiles, wood, fabric, metal, ground, food"

    def _asset(self, key, score=0.0):
        title, name, tags, about = self._index()[key]
        return Asset(f"{self.name}:{key}", self.name, title, "texture", "TextureCan", f"{self.SITE}/details/{key}/", look="realistic", view="3d", tags=tags, about=about, detail=wrote(about), score=score, ref={"name": name})

    def search(self, query, kind):
        if kind not in ("", "texture"):
            return []
        told = telling(query)
        return [self._asset(k, score) for k, (title, _, tags, about) in self._index().items() if (score := match_told(query, told, title, tags, about))]

    def get(self, rest):
        if rest not in self._index():
            raise AssetError(f"Unknown asset id: {self.name}:{rest}. Use an id from asset_search.")
        return self._asset(rest)

    def check_license(self, asset):
        url = f"{self.SITE}/terms/"
        text = licenses.plain(net.get(url, max_age=0).decode("utf-8", "replace"))
        start = text.find("All the PBR textures")
        return evidence(licenses.classify(text[start:start + 200] if start >= 0 else ""), url)

    def thumb(self, asset):
        return net.get(f"{self.SITE}/img/textures/{asset.ref['name']}/{asset.ref['name']}_sphere_600.png")

    def fetch(self, asset, fmt, resolution):
        page = net.get(asset.page, DAY).decode("utf-8", "replace")  # the links end in letters that can change
        links = {size: path for path, size in re.findall(rf'href="(/downloads/{asset.ref["name"]}/{asset.ref["name"]}_(\dk)_\w+\.zip)"', page)}
        if resolution not in links:
            raise AssetError(f"No {resolution} version of {asset.id}. Available: {', '.join(links) or 'none'}.")
        data, out = net.get(self.SITE + links[resolution]), {}
        if not zipfile.is_zipfile(io.BytesIO(data)):
            raise AssetError(f"{asset.id} did not come as a zip.")
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for n in z.namelist():
                stem, _, ext = posixpath.basename(n).lower().rpartition(".")
                made = stem.removeprefix(asset.ref["name"] + "_").removesuffix(f"_{resolution}")
                if map_of(made) and ext in ("png", "jpg"):
                    out[f"{map_of(made)}.{ext}"] = read_member(z, n)
        if not any(name.startswith("color.") for name in out):
            raise AssetError(f"Found no color map in the zip of {asset.id}.")
        return out


class CgBookcase(Source):
    """The textures of cgbookcase.com. Its downloads go through a page for people, so our own open repo has a checked copy: one zip per texture and size, with the changes written down."""
    name = "cgbookcase"
    USES = {"surface": "a surface that repeats", "single": "one thing on a plain ground, not a surface that repeats", "cutout": "cut out, with see-through around it, not a surface that repeats",
            "overlay": "one grey picture to lay over another material"}

    @staticmethod
    @lru_cache(maxsize=1)
    def _index():
        """{"repo": "owner/name@commit", "textures": {id: [title, tags, use, its maps, sha256 of the 1k zip, of the 2k zip]}}, made by scripts/make_cgbookcase.py"""
        return json.loads((Path(__file__).parent / "cgbookcase-index.json").read_text(encoding="utf-8"))

    @property
    def label(self):
        return f"cgbookcase (cgbookcase.com), a checked copy in our own repo, {len(self._index()['textures'])} CC0 textures from photos: walls, wood, stone, metal, cloth, bark, roads and their markings, single leaves, fingerprints and stains"

    def _raw(self, path):
        return "https://raw.githubusercontent.com/{}/{}/{}".format(*self._index()["repo"].split("@"), path)

    def _asset(self, key, score=0.0):
        title, tags, use, maps, *_ = self._index()["textures"][key]
        more = [said for word, said in (("back_color", "its back side too"), ("color_b", "in more colors")) if word in maps.split()]
        return Asset(f"{self.name}:{key}", self.name, title, "texture", "Dorian Zgraggen (cgbookcase)", f"https://www.cgbookcase.com/textures/{key}", look="realistic", view="3d", tags=tags,
                     detail=", ".join([self.USES[use], *more]), score=score, ref={"key": key})

    def search(self, query, kind):
        if kind not in ("", "texture"):
            return []
        return [self._asset(k, score) for k, (title, tags, *_) in self._index()["textures"].items() if (score := match(query, title, tags))]

    def get(self, rest):
        if rest not in self._index()["textures"]:
            raise AssetError(f"Unknown asset id: {self.name}:{rest}. Use an id from asset_search.")
        return self._asset(rest)

    def check_license(self, asset):
        url = self._raw("textures/textures.json")
        said = json.loads(net.get(url))
        return evidence(licenses.classify(said["said"] if asset.ref["key"] in said["textures"] else ""), url, stated_by=f"cgbookcase.com, on {said['read']}")

    def thumb(self, asset):
        return net.get(self._raw(f"textures/looks/{asset.ref['key']}.jpg"))

    def fetch(self, asset, fmt, resolution):
        key, sizes = asset.ref["key"], ("1k", "2k")
        if resolution not in sizes:
            raise AssetError(f"No {resolution} version of {asset.id}. Available: {', '.join(sizes)}. Its maker may have a bigger one: {asset.page}")
        url = f"https://github.com/{self._index()['repo'].split('@')[0]}/releases/download/cgbookcase-{resolution}/{key}.zip"
        known, data, out = self._index()["textures"][key][4 + sizes.index(resolution)], net.get(url), {}
        if hashlib.sha256(data).hexdigest() != known:
            data = net.get(url, max_age=0)  # the release can hold a better file since it was cached
            if hashlib.sha256(data).hexdigest() != known:
                raise AssetError(f"Damaged download (checksum differs): {url}")
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for n in z.namelist():
                if n.endswith(".png"):
                    _, back, made = n.removeprefix(f"{key}_").removesuffix(".png").rpartition("back_")
                    out[f"{back}{map_of(made) or made}.png"] = read_member(z, n)
        return out


class Polyfork(Api):
    """Only the free models, and only their glb: the site gives those CC-BY 4.0. Its paid HD models and its code modules have their own license and are never read."""
    name, site = "polyfork", "Polyfork"
    credit_only = True
    label = "Polyfork (polyfork.dev), its free low-poly models in real-world size, AI-made as code, ask for credit (CC-BY 4.0), live; the best 100 matches of a search"
    API = "https://polyfork.dev/api/assets"
    NAMES = re.compile(r"[a-z0-9-]+")

    def rows(self, query, kind):
        if kind not in ("", "model"):
            return []
        return net.get_json(f"{self.API}?{urllib.parse.urlencode({'q': query, 'free': 1, 'per_page': 100})}", DAY)["assets"]

    def in_pack(self, kit):
        """One of its kits, like cozy-farm-cc979f, which its results name."""
        rows = net.get_json(f"{self.API}?{urllib.parse.urlencode({'kit': kit, 'free': 1, 'per_page': 100})}", DAY)["assets"] if self.NAMES.fullmatch(kit) else []
        if not (inside := [a for d in rows if d.get("kit") == kit and (a := self._asset(d))]):
            raise AssetError(f"Unknown pack: {self.name}:{kit}. Use the kit that a result of asset_search names.")
        return inside

    def record_url(self, rest):
        return f"{self.API}/{rest}"

    def terms(self, d):
        """The record names two licenses: one for the free mesh files, one for the code and the HD models. Only the words about the mesh files count."""
        mesh = re.match(r"Mesh files \(GLB\b[^)]*\): (.*?), or the Polyfork licence", d["license"])
        return mesh[1] if mesh and d["free"] else ""

    def _asset(self, d):
        if not d["free"] or not d["download"].get("glb"):
            return None
        size = d.get("size_m") or {}
        return Asset(f"{self.name}:{d['id']}", self.name, d["title"], "model", self.site, d["page"], look="lowpoly", view="3d", tags=f"{d['class']} {d.get('kit') or ''}",
                     formats=["glb"], triangles=d.get("triangles") or 0, made="AI", credit="CC-BY-4.0",
                     metres=tuple(size[a] for a in "xyz") if size else (), detail=", ".join(x for x in (_metres([size[a] for a in "xyz"]) if size else "", "rigged" if d.get("has_skeleton") else "animated, with clips of its own" if d.get("has_rig") and d["class"] == "animal" else "has moving parts, maybe clips" if d.get("has_rig") else "", f"kit {self.name}:{d['kit']}" if d.get("kit") else "") if x),
                     ref={"url": d["download"]["glb"], "thumb": d["thumbnail"]})


# ---------- Smithsonian: official API ----------

class Smithsonian(Source):
    live = museum = True
    name = "smithsonian"
    few_searches = True  # about 10 an hour without a key, so it isn't asked again with related words
    label = "Smithsonian Open Access (3d.si.edu), 3D scans of museum objects, CC0 ones only, live"
    API = "https://api.si.edu/openaccess/api/v1.0"

    def _asset(self, row, score=0.0):
        info = row["content"]["descriptiveNonRepeating"]
        media = info.get("online_media", {}).get("media", [])
        for m in media:
            files = [r for r in m.get("resources", []) if r.get("url", "").endswith(".glb") and r["url"].startswith("https://3d-api.si.edu/")]
            if not m["type"].startswith("3d") or not files or m.get("usage", {}).get("access") != "CC0":
                continue
            # The plain file first: not every engine reads Draco compression.
            best = min(files, key=lambda r: ("draco" in r["url"].lower(), "thumb" in r["url"].lower(), r.get("category") != "Low resolution"))
            picture = next((x["idsId"] for x in media if x["type"] == "Images" and x.get("idsId")), "")
            return Asset(f"smithsonian:{row['url'].removeprefix('edanmdm:')}", self.name, row["title"], "model", info.get("data_source") or "Smithsonian Institution",
                         info.get("record_link") or "https://3d.si.edu", look="realistic", view="3d", tags="museum scan history", formats=["glb"],
                         detail="museum scan" + (", Draco-compressed" if "draco" in best["url"].lower() else ""), score=score,
                         ref={"url": best["url"], "usage": m["usage"], "thumb": f"https://ids.si.edu/ids/deliveryService?id={picture}&max=512" if picture else ""})
        return None

    def search(self, query, kind):
        if kind not in ("", "model") or not query.strip():
            return []
        q = urllib.parse.quote(f'{query.strip()} AND online_media_type:"3D Models"')
        rows = net.get_json(f"{self.API}/search?q={q}&rows=100", DAY)["response"]["rows"]
        return [a for r in rows if (a := self._asset(r, match(query, r["title"], "museum scan") * 0.8))]

    def get(self, rest):
        if not re.fullmatch(r"[\w.-]+", rest):
            raise AssetError(f"Not a Smithsonian id: {rest}")
        row = net.get_json(f"{self.API}/content/edanmdm:{rest}", DAY)["response"]
        if a := self._asset(row):
            return a
        raise AssetError(f"smithsonian:{rest} has no CC0 model.")

    def check_license(self, asset):
        return evidence(licenses.classify(asset.ref["usage"]["access"]), asset.page)

    origin, thumb = Catalog.origin, Catalog.thumb

    def fetch(self, asset, fmt, resolution):
        if fmt != "glb":
            raise AssetError("Smithsonian models come as glb only.")
        return {"model.glb": net.get(asset.ref["url"])}


# ---------- zips the user already has ----------

def nearest(roots, path):
    """The closest folder above path that is one of roots."""
    while (above := posixpath.dirname(path)) != path:  # "/" is its own parent
        path = above
        if path in roots:
            return path
    return ""


class _Remote(io.RawIOBase):
    """A file on a server, read in parts, so that zipfile can take one file out of a big zip."""
    PART = 2**18

    def __init__(self, url, size, known_as):
        self.url, self.size, self.known_as, self.at = url, size, known_as, 0

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.at

    def seek(self, to, whence=0):
        self.at = max(0, to + (0, self.at, self.size)[whence])
        return self.at

    def readinto(self, out):
        if self.at >= self.size:
            return 0
        start = self.at // self.PART * self.PART
        part = net.get_range(self.url, start, min(self.PART, self.size - start), self.known_as)[self.at - start:][:len(out)]
        out[:len(part)] = part
        self.at += len(part)
        return len(part)


class GodotStore(OpenGameArt):
    """The art packs in Godot's Asset Store that are CC0, over its official API. The list of them is ours (scripts/make_godot_store.py): most of the store is code.
    A pack's files are read out of its zip by range requests, so only what is asked for comes down."""
    name = "godotstore"
    API = "https://store.godotengine.org/api/v1"

    @property
    def label(self):
        return f"CC0 art packs from Godot's Asset Store, {len(self._entries())} of them, for any engine"

    @staticmethod
    @lru_cache(maxsize=1)
    def _entries():
        """{"publisher/pack": [title, author, kind, tags]}"""
        return json.loads((Path(__file__).parent / "godotstore-index.json").read_text(encoding="utf-8"))

    def _pack(self, entry, score=0.0):
        title, author, kind, tags = self._entries()[entry]
        words = f"{title} {tags.replace('pixelart', 'pixel art')}"

        def guess(table):
            return next((name for name, rx in table if re.search(rx, words, re.I)), "")
        size = re.search(r"\b(8|16|24|32|48|64) ?x ?\1\b", words)
        return Asset(f"{self.name}:{entry}", self.name, title, kind, author, f"https://store.godotengine.org/asset/{entry}/", look=guess(self.LOOK),
                     view="3d" if kind == "model" else guess(self.VIEW), tile_px=int(size.group(1)) if size and kind != "model" else 0,
                     guessed=frozenset({"look", "tile_px"} | ({"view"} if kind != "model" else set()) | ({"kind"} if kind in labels.PICTURES else set())), tags=tags,
                     detail="pack", score=score, ref={"entry": entry})

    def search(self, query, kind):
        found = [self._pack(e, score) for e, (title, author, _, tags) in self._entries().items() if (score := match(query, title, f"{author} {tags}"))]
        return of_kind(found, kind)

    def release(self, entry, number=None):
        """The newest finished download of a pack, or the one with this number. Its link is good for ten minutes."""
        files = [r for r in net.get_json(f"{self.API}/releases/{entry}/", 300) if r["stable"] and urllib.parse.urlsplit(r["download_url"]).path.lower().endswith(".zip")]
        if not files:
            raise AssetError(f"Godot's store has no zip of {entry} now.")
        if number is None:
            return max(files, key=lambda r: (r["created"], r["id"]))
        if found := next((r for r in files if r["id"] == number), None):
            return found
        raise AssetError(f"Godot's store just replaced this version of {entry}. Try again.")

    @contextmanager
    def _zip(self, entry, number=None):
        release = self.release(entry, number)
        name = f"{self.API}/releases/{entry}/{release['id']}"
        try:
            with zipfile.ZipFile(io.BufferedReader(_Remote(release["download_url"], net.size(release["download_url"], name), name), _Remote.PART)) as z:
                yield z
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError) as e:  # the last two: a password, an unknown compression
            raise AssetError(f"Can't open {entry} from Godot's store: {e}") from e

    def _files(self, pack):
        pack.ref["release"] = self.release(pack.ref["entry"])["id"]  # its files, license and record all come from this one, also when a newer one appears
        with self._zip(pack.ref["entry"], pack.ref["release"]) as z:
            return {i.filename: f"{i.CRC:08x}" for i in z.infolist() if not i.is_dir()}

    def _read(self, asset, path):
        with self._zip(asset.ref["entry"], asset.ref["release"]) as z:
            try:
                return read_member(z, path)
            except KeyError as e:
                raise AssetError(f"{path} is missing from {asset.title}.") from e

    def check_license(self, asset):
        """What the store says now. A pack with a text that names any other license is refused, also in a game that allows credit: one of the two is wrong."""
        entry = self._opened(asset).ref["entry"]
        for path in license_files(asset.ref["all"]):
            got = licenses.classify_file(posixpath.basename(path), self._read(asset, path).decode("utf-8", "replace"))
            if got["reason"] not in ("CC0", licenses.NOTHING):
                return evidence(got | {"license": None, "credit": None, "reason": f"the store says CC0, but a text in the pack does not: {got['reason']}"}, f"{asset.page} > {path}")
        url = f"{self.API}/assets/{entry}/"
        return evidence(licenses.classify(net.get_json(url, 0).get("license_type") or ""), url, stated_by=f"{asset.author} in Godot's Asset Store")

    def origin(self, asset):
        release = self.release(asset.ref["entry"], asset.ref["release"])
        return {"release": f"{asset.page}#{release['id']}", "version": release["version"], "files": list(asset.ref["files"].values())}

    def thumb(self, asset):
        if "files" in asset.ref:
            return self._itself(asset)
        raise AssetError("the pack has no picture; open it")


class Library(Source):
    name = "library"
    label = "Optional: packs the user already has. Zips, folders and Unity packages in the library folder, and folders added with `game-assets folder`"

    @staticmethod
    def folders():
        return [Path(p) for p in json.loads(FOLDERS.read_text(encoding="utf-8"))] if FOLDERS.exists() else []

    def add_folder(self, path):
        path = Path(path).expanduser().resolve()
        if not path.is_dir():
            raise AssetError(f"Not a folder: {path}")
        with net.locked(FOLDERS):
            net.write_atomic(FOLDERS, json.dumps(sorted({str(p) for p in [*self.folders(), path]}), indent=1, ensure_ascii=False).encode())
        return [key for key, p in self.zips().items() if p.is_relative_to(path)]

    def remove_folder(self, path):
        """Stops reading a folder the user added, also one that is gone by now. Nothing in it is touched. -> the folder"""
        path = Path(path).expanduser().resolve()
        with net.locked(FOLDERS):
            added = self.folders()
            if path not in added:
                raise AssetError(f"{path} is not a folder the user added. " + (f"Added: {', '.join(map(str, added))}." if added else "None was added."))
            net.write_atomic(FOLDERS, json.dumps([str(p) for p in added if p != path], indent=1, ensure_ascii=False).encode())
        return path

    def zips(self):
        return packs.find(LIBRARY, self.folders(), lambda name: bool(kind_of(name)) or bool(license_files([name])))

    @staticmethod
    @lru_cache(maxsize=512)
    def _scan(path, _changed):
        try:
            with packs.opened(Path(path), MAX_MEMBER) as z:
                names = [n for n in z.namelist() if not n.endswith("/")]
                texts = [(n, read_member(z, n).decode("utf-8", "replace")) for n in license_files(names)]
        except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError) as e:  # the last two: a password, an unknown compression
            raise AssetError(f"Can't open {path}: {e}") from e
        # A bundle holds many packs, each in a folder with its own license file. Index and license them one by one.
        roots = {posixpath.dirname(n) for n, _ in texts} | {""}
        inside, index = {}, {}
        for n in names:
            inside.setdefault(nearest(roots, n), []).append(n)
        for members in inside.values():
            index |= index_files(members)
        return names, index, [(posixpath.dirname(n), n, licenses.classify_file(posixpath.basename(n), t), "kenney.nl" in t.lower()) for n, t in texts]

    def scan(self, path):
        return self._scan(str(path), packs.changed(path))

    @staticmethod
    def note_path(path):
        inside = path.is_relative_to(LIBRARY)  # nothing is written in a folder the user keeps somewhere else
        return path.with_name(path.name + ".source.json") if inside else LIBRARY / f"{path.name}-{hashlib.sha256(str(path).encode()).hexdigest()[:8]}.source.json"

    def note(self, path):
        side = self.note_path(path)
        return json.loads(side.read_text(encoding="utf-8")) if side.exists() else {}

    def _license_text(self, path, inner):
        """-> (folder, the closest text above the asset that names a license), or ("", None). A readme that names none doesn't hide the one above it."""
        texts = self.scan(path)[2]
        folders = {t[0] for t in texts}
        while True:
            inner = nearest(folders, inner)
            here = [t for t in texts if t[0] == inner and t[2]["reason"] != licenses.NOTHING]
            if here:
                # A refusal wins over a credit license, and that over CC0, so no text that says more is ever hidden.
                return inner, min(here, key=lambda t: (bool(t[2]["license"]), bool(t[2].get("credit"))))
            if not inner:
                return "", None

    def pack_license(self, path, inner=""):
        """The license file in the pack decides. A recorded note only fills in when the pack says nothing."""
        _, text = self._license_text(path, inner)
        if text:
            return evidence(text[2], f"{path.name} > {text[1]}")
        note = self.note(path)
        if note.get("license"):
            return evidence(licenses.classify(note["license"]), note["page"], stated_by=note["stated_by"])
        return evidence({"license": None, "reason": "no license in the pack and none recorded; ask the user, then use library_note", "quote": ""}, path.name)

    def about(self, path, inner=""):
        root, text = self._license_text(path, inner)
        kenney = bool(text and text[3])
        name = posixpath.basename(root) or (path.name if path.is_dir() else path.stem)
        title = re.sub(r"[-_]+", " ", re.sub(r"^kenney[-_]", "", name, flags=re.I)).strip()
        return {"title": title, "author": "Kenney" if kenney else "unknown", "page": "https://kenney.nl/assets" if kenney else "",
                "look": "", "view": "", "tile_px": 0, "tags": ""} | {k: v for k, v in self.note(path).items() if v}

    def _asset(self, key, path, inner, entry, about, score=0.0):
        kind, files = entry
        view, guessed = view_in(kind, about["look"], about["view"])
        look = about["look"] or ("lowpoly" if kind == "model" else "pixel" if "pixel" in f"{path.stem} {about['title']}".lower() else "")
        if not about["look"]:
            guessed.add("look")
        if kind in NAMED_KINDS:
            guessed.add("kind")
        return Asset(f"library:{key}:{inner}", self.name, posixpath.basename(inner), kind, about["author"], about["page"], look=look,
                     view=view, guessed=frozenset(guessed), tile_px=about["tile_px"] if kind == "tileset" else 0, pack_tile_px=about["tile_px"],
                     pack=about["title"], tags=about["tags"], formats=formats_of(kind, files), credit=self.pack_license(path, inner)["credit"] or "",
                     score=score, ref={"zip": str(path), "files": files})

    def in_pack(self, key):
        path = self.zips().get(key)
        if not path:
            raise AssetError(f"Not in the library: {key}")
        return [self.get(f"{key}:{inner}") for inner in self.scan(path)[1]]

    def search(self, query, kind):
        out = []
        for key, path in self.zips().items():
            try:
                index = self.scan(path)[1]
            except AssetError:  # a damaged zip; asset_sources names it
                continue
            known = {}
            for inner, (k, files) in index.items():
                folder = posixpath.dirname(inner)
                if folder not in known:
                    known[folder] = self.about(path, inner)
                about = known[folder]
                context = f"{about['title']} {about['tags']} {key} {folder}"
                score = match(query, posixpath.basename(inner), context)
                if score:
                    out.append(self._asset(key, path, inner, (k, files), about, score))
        return of_kind(out, kind)

    def get(self, rest):
        key, _, inner = rest.partition(":")
        path = self.zips().get(key)
        if not path or inner not in self.scan(path)[1]:
            raise AssetError(f"Not in the library: {rest}")
        return self._asset(key, path, inner, self.scan(path)[1][inner], self.about(path, inner))

    def check_license(self, asset):
        return self.pack_license(Path(asset.ref["zip"]), next(iter(asset.ref["files"].values())))

    def origin(self, asset):
        path = Path(asset.ref["zip"])
        if path.is_dir():
            return {"folder": path.name, "file": next(iter(asset.ref["files"].values()))}
        with path.open("rb") as f:
            return {"zip": path.name, "zip_sha256": hashlib.file_digest(f, "sha256").hexdigest()}

    def _read(self, asset, name):
        with packs.opened(Path(asset.ref["zip"]), MAX_MEMBER) as z:
            try:
                return read_member(z, name)
            except KeyError as e:
                raise AssetError(f"{name} is missing from {Path(asset.ref['zip']).name}.") from e

    def thumb(self, asset):
        return self._itself(asset)

    def fetch(self, asset, fmt, resolution):
        path = Path(asset.ref["zip"])
        main = self._license_text(path, next(iter(asset.ref["files"].values())))

        def read(name):
            """A model can use files from another pack in the same zip, under another license."""
            if self._license_text(path, name) != main and not (got := self.pack_license(path, name))["license"]:
                raise AssetError(f"Blocked, nothing was added. The model uses {name}: {got['reason']}. Checked: {got['checked']}")
            return self._read(asset, name)
        return pack_files(asset, fmt, self.scan(path)[0], read)


class Icosa(Api):
    """Icosa Gallery took over what people uploaded to Google Poly. Each upload names its own license, and the ones that allow no changes are left out.
    Only models with a GLB file: the others are mostly brush paintings that need Open Brush's own shaders."""
    name, site = "icosa", "Icosa Gallery"
    few_searches = credit_only = True  # it refuses after a handful in a row
    label = "Icosa Gallery (icosa.gallery), over 100,000 models people uploaded, many from Google Poly, live; the best 50 matches of each word; nearly all ask for credit; anyone could upload, so look twice at what resembles a known game"
    API = "https://api.icosa.gallery/v1/assets"
    NAMES = re.compile(r"[A-Za-z0-9_-]{11}")

    def rows(self, query, kind):
        """Its search looks for the whole phrase, so each word is asked alone and match() ranks what comes back."""
        if kind not in ("", "model"):
            return
        for word in [w for w in tokens(query) if w not in _STOP][-3:]:
            ask = {"keywords": word, "license": "REMIXABLE", "orderBy": "BEST", "pageSize": 50}  # it holds back whoever asks for 90 and more: 12 times a minute
            yield from net.get_json(f"{self.API}?{urllib.parse.urlencode(ask)}", DAY)["assets"]

    def record_url(self, rest):
        return f"{self.API}/{rest}"

    def terms(self, d):
        by = d["license"] == "CREATIVE_COMMONS_BY"
        return f"CC-BY {d['licenseVersion']}" if by and d.get("licenseVersion") else d["license"].replace("_", " ")

    def _asset(self, d):
        files = {f["formatType"]: f["root"]["url"] for f in d["formats"] if f.get("root")}
        got = licenses.classify(self.terms(d))
        if "GLB" not in files or not (got["license"] or got["credit"]):
            return None
        there = d["assetId"]
        copy = _poly_ids().get(there)
        return Asset(f"{self.name}:{there}", self.name, d["displayName"] or "Untitled", "model", d.get("authorName") or self.site, f"https://icosa.gallery/view/{there}",
                     look="lowpoly" if "BLOCKS" in files else "", view="3d", guessed=frozenset({"look"}), tags=f"{' '.join(d.get('tags') or [])} {d.get('description') or ''}",
                     formats=["glb"], triangles=d.get("triangleCount") or 0, credit=got["credit"] or "",
                     ref={"url": files["GLB"], "thumb": (d.get("thumbnail") or {}).get("url")} | ({"same": f"googlepoly:{copy}"} if copy else {}))

    def thumb(self, asset):
        return net.get(asset.ref["thumb"]) if asset.ref["thumb"] else None

    def fetch(self, asset, fmt, resolution):
        try:
            files = super().fetch(asset, fmt, resolution)
        except AssetError as e:
            if "HTTP Error 503" not in str(e):
                raise
            time.sleep(3)  # most files are kept by the Internet Archive, which is often busy for a moment
            files = super().fetch(asset, fmt, resolution)
        if files["model.glb"][4:8] != b"\x02\0\0\0":
            raise AssetError(f"{asset.id} is in the first version of glTF, which today's engines don't read. Pick another one.")
        return files


class Sketchfab(Api):
    """Its terms ask that the user downloads with their own account, and that models tagged NoAI stay away from AI. Those are never shown, not even their picture."""
    name, site = "sketchfab", "Sketchfab"
    KEY = "SKETCHFAB_API"
    NO_KEY = "needs the user's own free API token. They run this in their own terminal: uvx game-assets key sketchfab"
    API = "https://api.sketchfab.com/v3"
    NAMES = re.compile(r"[0-9a-f]{32}")
    AI = {"createdwithai", "madewithai", "aigenerated", "generatedbyai", "genai"}

    @property
    def label(self):
        return ("Sketchfab (sketchfab.com), the CC0 and CC-BY models people uploaded, live; the best 24 matches of each license; most ask for credit; anyone could upload, "
                "so look twice at what resembles a known game") + ("" if keys.get(self.KEY) else f", OFF: {self.NO_KEY}")

    def rows(self, query, kind):
        if kind not in ("", "model") or not query.strip() or not keys.get(self.KEY):
            return
        for license in ("cc0", "by"):
            ask = {"type": "models", "q": query.strip(), "downloadable": "true", "license": license, "count": 24}
            yield from net.get_json(f"{self.API}/search?{urllib.parse.urlencode(ask)}", DAY)["results"]

    def record_url(self, rest):
        return f"{self.API}/models/{rest}"

    def terms(self, d):
        """A search only gives the license's label, the model's own record also its address."""
        it = d.get("license") or {}
        return it.get("url") or {"CC0 Public Domain": "CC0 1.0", "CC Attribution": "CC-BY 4.0"}.get(it.get("label"), "")

    def _asset(self, d):
        tags = [t["name"] for t in d.get("tags") or []]
        plain = {re.sub(r"[^a-z]", "", t.lower()) for t in tags}
        got = licenses.classify(self.terms(d))
        files = d.get("archives")  # only a search lists them
        if "noai" in plain or d.get("isAgeRestricted") or not d.get("isDownloadable") or not (got["license"] or got["credit"]) or files and not files.get("glb"):
            return None
        glb = (files or {}).get("glb") or {}
        size, sharp = glb.get("size") or 0, glb.get("textureMaxResolution") or 0
        thumbs = sorted((d.get("thumbnails") or {}).get("images") or [], key=lambda i: abs(i["width"] - 512))
        return Asset(f"{self.name}:{d['uid']}", self.name, d["name"] or "Untitled", "model", d["user"].get("displayName") or d["user"]["username"], f"https://sketchfab.com/3d-models/{d['uid']}",
                     look="lowpoly" if "lowpoly" in plain else "", view="3d", guessed=frozenset({"look"}), tags=" ".join([*tags, *(c["name"].replace("-", " ") for c in d.get("categories") or [])]), about=shortened(d.get("description") or "", 300), formats=["glb"], triangles=d.get("faceCount") or 0,
                     detail=", ".join(x for x in ("animated" if d.get("animationCount") else "", f"{max(size / 2**20, 0.1):.1f} MB" if size else "",
                                                   f"textures up to {sharp} px" if sharp else "") if x),
                     made="AI" if plain & self.AI else "", credit=got["credit"] or "", ref={"thumb": thumbs[0]["url"] if thumbs else ""})

    def _still(self, asset):
        """The asset as its record is right now: a maker can add the NoAI tag at any time, and a search is up to a day old."""
        return self.now(asset.id.partition(":")[2])

    def thumb(self, asset):
        link = self._still(asset).ref["thumb"]
        return net.get(link) if link else None

    def fetch(self, asset, fmt, resolution):
        if fmt != "glb":
            raise AssetError("Sketchfab models come as glb here.")
        if not keys.get(self.KEY):
            raise AssetError(f"Sketchfab {self.NO_KEY}")
        self._still(asset)
        try:
            links = net.get_json(f"{self.record_url(asset.id.partition(':')[2])}/download", keep=False)  # good for five minutes
        except AssetError as e:
            if "HTTP Error 401" in str(e) or "HTTP Error 403" in str(e):
                raise AssetError(f"Sketchfab refused the saved API token for {asset.id}. The user can save it again: uvx game-assets key sketchfab") from e
            raise
        if not links.get("glb"):
            raise AssetError(f"{asset.id} has no glb file. Pick another one.")
        data = net.get(links["glb"]["url"], keep=False)  # another address every time
        if data[:4] != b"glTF":
            raise AssetError(f"Sketchfab did not send a model for {asset.id}.")
        return {"model.glb": data}


@lru_cache(maxsize=1)
def _poly_ids():
    """{id on Google Poly: its name in the googlepoly source}: the same model there has a checked copy."""
    return {m[7]: key for key, m in Hub3D._sets()["googlepoly"]["models"].items()}


class TheMet(Source):
    """The Metropolitan Museum of Art's open access. Its search also returns objects that are not free, so each object's own record decides."""
    live = museum = True
    name = "themet"
    few_searches = True  # each search reads up to 20 records, and it blocks who asks too often
    label = "The Metropolitan Museum of Art (metmuseum.org), its CC0 images: armor, weapons, paintings, prints, textiles and other objects, live; the best 20 matches of a search"
    API = "https://collectionapi.metmuseum.org/public/collection"
    KINDS = {"painting": "background", "drawing": "background", "print": "background", "photograph": "background", "miniature": "background",
             "textile": "texture", "tapestr": "texture", "lace": "texture", "embroider": "texture"}

    def _record(self, rest, max_age=DAY):
        return net.get_json(f"{self.API}/v1/objects/{rest}", max_age)

    def _asset(self, d, score=0.0):
        if not d.get("isPublicDomain") or not d.get("primaryImage"):
            return None
        what = f"{d.get('classification') or ''} {d.get('objectName') or ''}"
        kind = next((k for word, k in self.KINDS.items() if word in what.lower()), "sprite")
        return Asset(f"{self.name}:{d['objectID']}", self.name, d["title"] or d["objectName"], kind, d.get("artistDisplayName") or "The Metropolitan Museum of Art", d["objectURL"],
                     look="painted" if kind == "background" else "realistic", view="front", guessed=frozenset({"kind", "look", "view"}),
                     tags=f"{what} {d.get('culture') or ''} {d.get('medium') or ''}", detail=", ".join(x for x in (d.get("objectDate"), d.get("objectName"), _measured(d.get("dimensions"))) if x), score=score, ref={"data": d})

    def search(self, query, kind):
        if kind not in ("",) + tuple(labels.PICTURES) or not query.strip():
            return []
        ask = {"q": query, "hasImages": "true", "isPublicDomain": "true", "limit": 20}  # one request for each match, and the museum blocks computers that ask too much
        ids = net.get_json(f"{self.API}/v1.1/search?{urllib.parse.urlencode(ask)}", DAY).get("objectIDs") or []

        refused = []

        def read(i):
            if refused:  # not one request more
                return {}
            try:
                return self._record(i)
            except AssetError as e:
                if "404" not in str(e):  # the search still lists a few objects that are gone
                    refused.append(e)
                return {}
        found = net.side_by_side(read, ids[:20], 5)
        if refused:
            raise refused[0]
        return of_museum([_by_name(query, a, i) for i, d in enumerate(found) if (a := self._asset(d))], kind)

    def get(self, rest):
        if not rest.isdigit() or not (asset := self._asset(self._record(rest))):
            raise AssetError(f"Unknown asset id: {self.name}:{rest}. Use an id from asset_search.")
        return asset

    def check_license(self, asset):
        """The museum puts CC0 on the images of the objects it marks as public domain; the mark is read again here."""
        rest = asset.id.partition(":")[2]
        free = self._record(rest, max_age=0).get("isPublicDomain") is True
        return evidence(licenses.classify("CC0" if free else "Not marked as public domain"), f"{self.API}/v1/objects/{rest}",
                        stated_by="The Metropolitan Museum of Art: the object's record says isPublicDomain, which its open access policy puts under CC0")

    def origin(self, asset):
        return {"file": asset.ref.get("file") or asset.ref["data"]["primaryImage"]}

    def thumb(self, asset):
        return net.get(asset.ref["data"].get("primaryImageSmall") or asset.ref["data"]["primaryImage"])

    def fetch(self, asset, fmt, resolution):
        d = asset.ref["data"]
        asset.ref["file"] = d["primaryImage"] if resolution != "1k" else d.get("primaryImageSmall") or d["primaryImage"]
        data = net.get(asset.ref["file"])
        if data[:2] != b"\xff\xd8":
            raise AssetError(f"{asset.id} has no jpg to download.")
        return {f"{'color' if asset.kind == 'texture' else asset.kind}.jpg": data}


class Iconify(Source):
    """The icon sets that Iconify collects on GitHub, only the ones under CC0 or CC-BY. iconify-index.json holds the names; the drawings of a set come as one file, pinned to a commit."""
    name = "iconify"
    REPO = "https://raw.githubusercontent.com/iconify/icon-sets"

    @staticmethod
    @lru_cache(maxsize=1)
    def _index():
        """{"commit": ..., "sets": {set: [title, maker, page, credit, words, note, checksum, "every icon name"]}}"""
        d = json.loads((Path(__file__).parent / "iconify-index.json").read_text(encoding="utf-8"))
        return d | {"sets": {k: [*v[:7], v[7].split()] for k, v in d["sets"].items()}}

    @property
    def label(self):
        sets = self._index()["sets"]
        return f"Icon sets from Iconify's GitHub, {sum(len(s[7]) for s in sets.values()):,} SVG icons in {len(sets)} sets; most ask for credit"

    def _asset(self, key, icon, score=0.0):
        title, maker, page, credit, words, note, _, _ = self._index()["sets"][key]
        return Asset(f"{self.name}:{key}:{icon}", self.name, icon, "ui", maker, page, look="", view="", pack=title, tags=f"icon {words}", formats=["svg"], credit=credit,
                     detail=note, score=score, ref={"set": key, "icon": icon})

    @property
    def packs(self):
        return [{"id": f"{self.name}:{key}", "title": s[0], "author": s[1]} for key, s in self._index()["sets"].items()]

    def index(self, p):
        return self._index()["sets"][p["id"].partition(":")[2]][7]

    def in_pack(self, rest):
        key, sets = rest.partition(":")[0], self._index()["sets"]
        if key not in sets:
            near = [k for k in sets if set(re.split("[-:]", k)) & set(re.split("[-:]", key))][:12]
            raise AssetError(f"Unknown icon set: {self.name}:{key}. " + (f"Close to it: {', '.join(f'{self.name}:{k}' for k in near)}. " if near else "") + f"asset_sources(source=\"{self.name}\") lists them all.")
        return [self._asset(key, icon) for icon in sets[key][7]]

    def search(self, query, kind):
        if kind not in ("", "ui"):
            return []
        words = [w for w in tokens(query) if w not in _STOP and w != "icon"]
        near = set(words).union(*(g for g in _SAME if g & set(words)))
        return [self._asset(key, icon, score) for key, s in self._index()["sets"].items() for icon in s[7]
                if (not words or any(w in icon for w in near)) and (score := match(" ".join(words), icon, f"{s[0]} {s[4]}"))]

    def get(self, rest):
        key, _, icon = rest.partition(":")
        if icon not in self._index()["sets"].get(key, [()] * 8)[7]:
            raise AssetError(f"Unknown asset id: {self.name}:{rest}. Use an id from asset_search.")
        return self._asset(key, icon)

    def check_license(self, asset):
        """Read again from the list as it is today: a set can change its license."""
        url = f"{self.REPO}/master/collections.json"
        told = net.get_json(url, max_age=0).get(asset.ref["set"], {}).get("license") or {}
        return evidence(licenses.classify(f"{told.get('spdx') or told.get('title') or ''} {told.get('url') or ''}"), url, stated_by=f"Iconify, for the set {asset.pack} by {asset.author}")

    @lru_cache(maxsize=4)
    def _drawings(self, key):
        data = net.get(self._url(key))
        if hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() != self._index()["sets"][key][6]:
            raise AssetError(f"Damaged download (checksum differs): {key}.json")
        return json.loads(data)

    def _url(self, key):
        return f"{self.REPO}/{self._index()['commit']}/json/{key}.json"

    def origin(self, asset):
        return {"repo": "https://github.com/iconify/icon-sets", "commit": self._index()["commit"], "file": f"json/{asset.ref['set']}.json"}

    def thumb(self, asset):
        d = self._drawings(asset.ref["set"])
        icon = d["icons"][asset.ref["icon"]]
        left, top, width, height = (icon.get(k, d.get(k, other)) for k, other in (("left", 0), ("top", 0), ("width", 16), ("height", 16)))
        return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{width}" height="{height}" '
                f'viewBox="{left} {top} {width} {height}">{icon["body"]}</svg>\n').encode()

    def fetch(self, asset, fmt, resolution):
        return {"ui.svg": self.thumb(asset)}


BRANDS = "can show a real brand"
SOURCES = {s.name: s for s in (
    PolyHaven(), AmbientCG(), PolyPizza(), OpenAssets(), Mint(), Avatars(), Smithsonian(), OpenGameArt(), OpenGameArtBy(), GodotStore(), Kenney3D(), Cleveland(),
    ThreeDAssets(), Spritefetch(), FreeGame3D(), Polyfork(), Grab3D(), Icosa(), Sketchfab(), TheMet(), Scenario(), Fsd50k(), PurpleMaple(), FreePD(), LightMaps(), CgBookcase(), PixelGrove(), Mesh2Motion(), AutoSprite(), LazyTextures(), TextureCan(), Hoze(), GameAssetsCo(), Horrd(),
    Hub3D("googlepoly", "Google Poly, the models its makers shared before it closed", look="lowpoly", credit="CC-BY-3.0"),
    Hub3D("abo", "Amazon Berkeley Objects, furniture and household products in real size", look="realistic", credit="CC-BY-4.0", note=BRANDS),
    Hub3D("simready", "NVIDIA SimReady, props, tools and food", look="realistic", credit="CC-BY-4.0", note=BRANDS),
    Hub3D("scannedobjects", "Google Scanned Objects, household things scanned in real size", look="realistic", credit="CC-BY-4.0", note=BRANDS),
    Hub3D("objaverse", "Objaverse, the best of what people shared on Sketchfab, sorted out by CodePawl: characters, props, vehicles and scenes; most ask for credit (CC-BY-4.0); anyone could upload, so look twice at what resembles a known game"),
    Hub3D("motion100", "The 100STYLE dataset, motion-captured walks, runs and idles in 100 styles on a rigged character", credit="CC-BY-4.0", narrow="animation"),
    Hub3D("worldfish", "World Fish, fish of real species", look="realistic"),
    Hub3D("pixelatlas", "Pixel Atlas, small voxel items made from AI-made pixel art", look="pixel", made="AI"),
    Hub3D("quaternius3d", "More of Quaternius: kits the quaternius source doesn't have, like cars, spaceships, turrets and animated people", look="lowpoly"),
    Set3D("lowpolyworld", "Lowpoly World by daftAI on Hugging Face, buildings, household, vehicles, clothes, food, plants and animals, built by scripts", "daftAI / Lowpoly World",
          "https://huggingface.co/datasets/daftAI2026/lowpoly-world-assets", "README.md", credit="CC-BY-4.0"),
    Set3D("scandihome", "Scandi Home by Tao on Hugging Face, furniture and household things for a whole house in one light wood look, in real size", "Tao / Low Poly Builder",
          "https://huggingface.co/datasets/TuTao/scandi-home-lowpoly", "README.md", credit="CC-BY-4.0"),
    Set3D("gobkit", "Gobkit's free packs (gobkit.com), people of many jobs, animals, dinosaurs, insects, orcs and robots, nearly all rigged with clips, and a nature kit", "Gobkit",
          "https://gobkit.com/freebies", "api/free"),
    Set3D("sint", "Sint (GitHub), small detailed worlds, buildings, vehicles and creatures, and weapons and army gear, all AI-made", "Sint.fyi",
          "https://github.com/inhabitants/sint-3d", "README.md", credit="CC-BY-4.0", made="AI"),
    GitPacks("quaternius", "Quaternius (files from a GitHub copy, license from quaternius.com)"), GitPacks("kaykit", "KayKit (the author's GitHub)"),
    GitPacks("superpowers", "Superpowers (the author's GitHub)"),
    GitPacks("gameicons", "game-icons.net (its GitHub): over 4,000 SVG icons, one pack per artist, most ask for credit (CC-BY 3.0)"), Iconify(),
    GitPacks("khronos", "Khronos glTF sample models (their GitHub): test scenes and props for 3D engines, one pack per model, about half ask for credit"),
    GitPacks("superrare", "super-rare-asset-pack (our GitHub): packs from itch.io, checked and cleaned, about half ask for credit (CC-BY 4.0)"),
    GitPacks("github", "CC0 art repos on GitHub", MY_REPOS), Library())}


# Whose word the license is where a placement checks it. "a copy": someone who passes the art on repeats what the maker said.
SAID_BY = {name: who for who, names in {
    "the maker": "polyhaven ambientcg openassets mint scenario lazytextures texturecan polyfork quaternius kaykit superpowers lowpolyworld scandihome gobkit sint purplemaple pixelgrove autosprite mesh2motion hoze gameassetsco horrd",
    "the uploader": "opengameart opengameart_by godotstore fsd50k icosa sketchfab",
    "the museum": "smithsonian cleveland themet",
    "the site": "polypizza avatars 3dassets spritefetch freegame3d grab3d iconify",
    "the repo": "gameicons khronos github",
    "a copy": "kenney3d googlepoly abo simready scannedobjects objaverse motion100 worldfish pixelatlas quaternius3d freepd lightmaps superrare cgbookcase",
    "": "library"}.items() for name in names.split()}  # library: the pack's own text or the user's note, or nothing yet


def _split(some_id):
    """-> (its source, the id as that source knows it)"""
    source = SOURCES.get(re.split(r"[:/]", some_id, maxsplit=1)[0])
    if not source:
        raise AssetError(f"Unknown asset id: {some_id}. Use an id from asset_search.")
    return source, some_id if isinstance(source, GitPacks) else some_id.split(":", 1)[-1]


def find(asset_id, now=False):
    source, inner = _split(asset_id)
    try:
        return source, source.now(inner) if now else source.get(inner)
    except AssetError:
        if not (own := _by_file(source, asset_id)):
            raise
        return source, source.now(_split(own)[1]) if now else source.get(_split(own)[1])


def _by_file(source, asset_id):
    """The id of the one file in its pack that is called like the end of asset_id, "" when that is none or several. A preview shows only the names of files, not their folders."""
    pack, _, name = asset_id.rpartition(":") if ":" in asset_id else (asset_id.partition("/")[0], "", asset_id)
    if pack in ("", source.name) and ":" in asset_id or not hasattr(source, "in_pack"):
        return ""
    try:
        inside = [a.id for a in source.in_pack(_split(pack)[1])]
    except AssetError:
        return ""
    name = posixpath.basename(name).strip().lower()
    for called in (lambda i: posixpath.basename(i).lower(), lambda i: posixpath.splitext(posixpath.basename(i))[0].lower()):
        if len(same := [i for i in inside if i != asset_id and called(i.rpartition(":")[2]) == name]) == 1:
            return same[0]
        if same:
            raise AssetError(f"{len(same)} files in {pack} are called {name}. Give the whole id of one: {', '.join(same[:8])}{', ...' if len(same) > 8 else ''}.")
    return ""


_NOT_PLACED = {"spec", "specular", "gloss", "glossiness", "arm", "orm", "ord"}  # maps of a surface that no engine here is given


def _one_surface(asset, inside):
    """A pack that holds one surface, a color map with its normal, roughness and so on, as one texture. None when it holds anything else."""
    maps, stems, seen = {}, set(), [a for a in inside if a.kind in ("texture", "sprite") and "files" in a.ref]
    if len(seen) < 2 or len(seen) != len(inside) or any("gif" in a.formats for a in seen):
        return None
    for a in seen:
        name = posixpath.splitext(a.title)[0]
        stem, _, last = re.sub(r"[-. ]", "_", name).rpartition("_")
        what = map_of(last) or ("" if last.lower() in _NOT_PLACED else None)
        if what is None or not stem:  # wood.png beside wood_normal.png
            stem, what = re.sub(r"[-. ]", "_", name), "color"
        stems.add(stem.lower())
        if what and what in maps:
            return None
        if what:
            maps[what] = a
    if len(stems) != 1 or "color" not in maps or len(maps) < 2:
        return None
    color, others = maps.pop("color"), {what: next(iter(a.ref["files"].values())) for what, a in maps.items()}
    return replace(color, id=asset.id, title=asset.title, pack="", kind="texture", ref=color.ref | {"maps": others})


def pack_of(asset, query, kind):
    """What else is in the pack of this asset and matches the query."""
    if not (asset.pack or asset.ref.get("pack")):
        return []
    try:
        return in_pack(asset.id.rpartition(":")[0], query)
    except AssetError:  # its source has no packs to open: then the pack's name is all there is
        return [a for k in base_kinds(kind) for a in SOURCES[asset.source].search(query, k) if a.pack == asset.pack]


def packs_with(picked, found):
    """The ids of up to three packs in which the maker of this asset has one of the same name: what an asset without a pack was made to go with."""
    if picked.pack or picked.ref.get("pack") or not picked.author:
        return []
    twins = [a for a in found if a.pack and a.author == picked.author and tokens(a.title) == tokens(picked.title)]
    return list(dict.fromkeys(a.id.rpartition(":")[0] for a in sorted(twins, key=lambda a: goes_with(picked, a), reverse=True)))[:3]


def sisters(picked):
    """The ids of up to three other packs by the same maker with the same first name: Scribble Platformer for Scribble Dungeons."""
    own, source = tokens(picked.pack or picked.title), SOURCES[picked.source]
    if len(own) < 2 or own[0] in _STOP or not picked.author or not hasattr(source, "in_pack") or getattr(source, "live", False):
        return []
    names = [(p["id"], p["title"], p["author"]) for p in source.packs] if hasattr(source, "packs") else [(a.id, a.title, a.author) for a in source.search(own[0], "") if "entry" in a.ref]
    return [i for i, title, author in names if author == picked.author and tokens(title)[:1] == own[:1] and tokens(title) != own][:3]


def goes_with(picked, a, packs=()):
    """How well an asset suits one the user already picked: the same pack, the same maker, then the same look and weight. packs: more packs that count as its own."""
    near = 4 if a.source == picked.source and a.pack and a.pack == picked.pack or a.id.rpartition(":")[0] in packs else 1.2 if a.author == picked.author else 0.3 if a.source == picked.source else 0
    # Kenney's Scribble Platformer goes with his Scribble Dungeons: the maker gave them the same first name.
    own, theirs = tokens(picked.pack or picked.title), tokens(a.pack or a.title)
    near += 1 if a.author == picked.author and len(own) > 1 and len(theirs) > 1 and own != theirs and own[0] == theirs[0] and own[0] not in _STOP else 0
    near += 1 if a.look and a.look == picked.look else -0.8 if a.look and picked.look else 0
    near += 0.4 if a.view and a.view == picked.view else 0
    if a.triangles and picked.triangles:  # a 300-triangle tree beside a 300,000-triangle one looks wrong
        near -= 0.5 * abs(math.log10(a.triangles / picked.triangles))
    return near + a.score


def labelable(some_id):
    """-> the asset, or None for a pack that is not listed as an asset itself. Raises when it is neither."""
    source, inner = _split(some_id)
    if isinstance(source, GitPacks) and source.pack(inner) or isinstance(source, Library) and inner in source.zips() \
            or isinstance(source, Kenney3D) and inner in source._kits():
        return None
    return source.get(inner)


def relabeled(known, kind, source_name):
    """-> (what was labeled as this kind while its source thinks it is another, so a search for the kind does not find it, {id: why it can't be read})"""
    out, failed = [], {}
    for i, label in known.items():
        if label.get("kind") == kind and re.split(r"[:/]", i)[0] == source_name:
            try:
                out += [asset] if (asset := labelable(i)) else in_pack(i)
            except AssetError as e:  # its art can be gone, like a zip that was removed
                failed[i] = str(e)
    return list({a.id: a for a in out if not is_kind(a, kind) and is_kind(labels.apply(a, known), kind)}.values()), failed


def _same_sound(file):
    """The name of a sound without its format. OpenGameArt puts _0 behind a name it has already."""
    return re.sub(r"_\d$", "", file.rpartition(".")[0].lower())


def only_one(source, asset):
    """-> (source, asset): a pack in which there is one thing to use is that thing, so it can be looked at and listened to at once."""
    if "entry" in asset.ref and "files" not in asset.ref and hasattr(source, "in_pack"):
        try:
            inside = source.in_pack(asset.id.partition(":")[2])
        except AssetError:
            inside = []
        if len(inside) == 1:
            return source, inside[0]
        if surface := _one_surface(asset, inside):
            return source, surface
        if inside and all(a.kind == "audio" for a in inside) and len({_same_sound(a.title) for a in inside}) == 1 and len({a.formats[0] for a in inside}) == len(inside):  # one sound in several formats
            return source, min(inside, key=lambda a: [e in a.formats for e in ("ogg", "mp3", "wav", "flac")][::-1])
    return source, asset


def has_list(source, asset):
    """Whether a .json lies beside a picture of a pack, named like it: the list of its frames."""
    if "files" not in asset.ref:
        return False
    ref = asset.ref
    paths = ref.get("all") or (source.scan(Path(ref["zip"]))[0] if "zip" in ref else pack_paths(ref["pack"]) if isinstance(ref.get("pack"), dict) else ())
    return bool(paths) and any(f"{path.rpartition('.')[0]}.json" in paths for path in asset.ref["files"].values())


SHEETS = ("sprite", "tileset", "ui", "background")  # the kinds that can be cut


def one_sheet(source, asset):
    """only_one, to cut it: a pack with a single picture in it is that picture, whatever else it holds."""
    got = only_one(source, asset)
    if "entry" not in got[1].ref or "files" in got[1].ref:
        return got
    try:
        seen, _ = one_size([a for a in source.in_pack(asset.id.partition(":")[2]) if a.kind in SHEETS])
    except AssetError:
        return got
    if len(seen) == 1:
        return source, seen[0]
    if seen:
        raise AssetError(f"{asset.title} is a pack with {len(seen)} pictures, and one can be cut at a time. Give the id of the picture: {', '.join(a.id for a in seen[:8])}{', ...' if len(seen) > 8 else ''}.")
    return got


def one_font(found):
    """A pack often has each font as ttf, otf and more: the first of them only. The same name in another folder is another font, unless the folder is named after the format."""
    seen, out = set(), []
    for a in found:
        path = re.sub(r"\.(?:ttf|otf|woff2?)$", "", a.id.lower()).replace(":", "/").split("/")
        key = tuple(part for part in path if not re.fullmatch(r"\W*(?:(?:open|true) ?type|otf|ttf|woff2?|web ?fonts?|fonts?)(?:\W*(?:otf|ttf|woff2?|fonts?|files?))*\W*", part))
        if a.kind != "font" or key not in seen:
            out.append(a)
        seen.add(key)
    return out


def named_in(pack_id, name, inside):
    """The ids of the files of a pack that are meant by a name: a whole path, only the end of one when just one file fits, or a numbered row like walk_000-018.
    inside: what in_pack gave."""
    ids = {a.id.lower(): a.id for a in inside}
    whole = f"{pack_id}:{name}"
    if not inside or whole.lower() in ids:
        return [ids.get(whole.lower(), whole)]
    fit = [a for a in inside if (low := a.id.lower()).endswith((f"/{name.lower()}", f":{name.lower()}")) or re.sub(r"\.\w{2,4}$", "", low).endswith((f"/{name.lower()}", f":{name.lower()}"))]
    fit, _ = one_size(fit)
    if len(fit) == 1:
        return [fit[0].id]
    if fit:
        raise AssetError(f"{len(fit)} files in the pack are called {name}. Say which: {', '.join(a.id.partition(':')[2] for a in fit[:6])}.")
    if (row := re.fullmatch(r"(.*?)(\d+)-(\d+)(\.\w+)?", name)) and 0 < int(row[3]) - int(row[2]) < 200:
        return [named_in(pack_id, f"{row[1]}{n:0{len(row[2])}}{row[4] or ''}", inside)[0] for n in range(int(row[2]), int(row[3]) + 1)]
    return [whole]


_SIZE = re.compile(r"/([^/]*(?:\d+ ?px|\b(?:default|retina|double|half)\b|@\dx)[^/]*)/", re.I)  # a folder with every drawing in one size


def one_size(found):
    """A pack often has each drawing in two sizes, in folders like Default (64px) and Double (128px). -> (the assets with the first size only, what to say about it)
    Only when both folders hold the same names."""
    names = {}  # {(what is before the folder): {folder: names in it}}
    for a in found:
        if m := _SIZE.search(a.id):
            names.setdefault(a.id[:m.start()], {}).setdefault(m[1], set()).add(a.id[m.end():])
    out, said = found, {}
    for before, folders in names.items():
        first, *more = folders
        same = [f for f in more if folders[f] == folders[first]]
        if same:
            out = [a for a in out if not a.id.startswith(tuple(f"{before}/{f}/" for f in same))]
            said[f"Every file in the folder {first} is also there in {' and '.join(same)}, not listed again: write that folder in the id to get it."] = 1
    return out, list(said)


def some_of(pack_id, most):
    """-> (up to so many assets that show what is in a pack, from each of its folders in turn, an animation of many files by its first; how many files it holds), or ([], 0) for what is no pack.
    Sounds and fonts only when there is nothing to see."""
    try:
        inside, files = in_pack(pack_id, shown=True), len(in_pack(pack_id))
    except AssetError:
        return [], 0
    if not all(a.id.startswith((f"{pack_id}:", f"{pack_id}/")) for a in inside):  # the id of one file: some sources open its pack for that too
        return [], 0
    seen, _ = one_size([a for a in inside if a.kind not in ("audio", "font")] or inside)
    folders = {}
    for a in seen:
        folders.setdefault(a.id.rpartition("/")[0], []).append(a)
    turns = [a for row in itertools.zip_longest(*map(_spread, folders.values())) for a in row if a]
    return sorted(turns[:most], key=lambda a: a.id), files


def _spread(row):
    """The first, the middle one, then those between: the first names of a folder are often one thing in every color."""
    out, parts = [], deque([(0, len(row))])
    while parts:
        low, high = parts.popleft()
        if low < high:
            middle = (low + high) // 2 if out else low
            out.append(row[middle])
            parts += [(low, middle), (middle + 1, high)]
    return out


def in_pack(pack_id, query="", shown=False):
    """shown: as a search shows it, an animation of many files as one result."""
    source, inner = _split(pack_id)
    if not hasattr(source, "in_pack"):
        raise AssetError(f"{source.name} has no packs to open, so not a pack: {pack_id}. Search there with source=\"{source.name}\".")
    found = source.in_pack(inner)
    known = source.as_shown(found) if shown and hasattr(source, "as_shown") else [(a, "") for a in found]
    return [replace(a, score=score) for a, more in known if (score := match(query, a.title, f"{a.id.partition(':')[2]} {more}"))]
