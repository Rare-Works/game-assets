"""What the user likes and doesn't, across all of their games, and which packs those games used. Both stay in one file on this computer.
They change the order of a search. Only what the user said "never" to is left out, and what they ask for in the search itself always wins."""
import hashlib
import json
import re

from . import TASTES, AssetError, choices, net, sources

LISTS = ("likes", "dislikes", "never")
MOST, LONGEST = 40, 60
GAMES = 30  # earlier games that count
SEEN = ("model", "texture", "tileset", "sprite", "background", "ui", "font")  # what gives a game its look
_LOOKS = {"pixel": r"pixel(?:s|[ -]?art)?", "lowpoly": r"low[ -]?poly", "realistic": r"realistic|photo[ -]?real(?:istic)?", "painted": r"(?:hand[ -]?)?painted"}
_AI = r"(?:ai|a\.i\.)(?:[ -](?:made|art|generated|images?|pictures?))*(?: art)?|made by ai|generated art"


def load():
    """{likes, dislikes, never: words; games: {a game: {a pack it used: its name}}, the latest last; fresh: whether those count;
    one_by_one: whether the user looks at every set of cards before the next;
    off: sources that are never searched}"""
    try:
        data = json.loads(TASTES.read_text(encoding="utf-8"))
    except FileNotFoundError:
        data = {}
    except (OSError, ValueError) as e:
        raise AssetError(f"The user's tastes can't be read: {TASTES}. Fix or delete that file. ({e})") from e
    if isinstance(data, dict):
        data = {"likes": [], "dislikes": [], "never": [], "games": {}, "fresh": True, "one_by_one": False, "off": []} | data
        if all(isinstance(data[k], list) and all(isinstance(w, str) for w in data[k]) for k in (*LISTS, "off")) and isinstance(data["fresh"], bool) and isinstance(data["one_by_one"], bool) and isinstance(data["games"], dict) \
                and all(isinstance(packs, dict) and all(isinstance(name, str) for name in packs.values()) for packs in data["games"].values()):
            return data
    raise AssetError(f"The user's tastes can't be read: {TASTES}. Fix or delete that file.")


def _save(data):
    net.write_atomic(TASTES, (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode())


def _known():
    """The same, but nothing at all from a file that can't be read: a search must go on without it. user_tastes says what is wrong."""
    try:
        return load()
    except AssetError:
        return dict.fromkeys(LISTS, []) | {"games": {}, "fresh": True, "one_by_one": False, "off": []}


def off():
    """The sources the user never wants searched."""
    return set(_known()["off"])


def one_by_one():
    """Whether the user looks at every set of cards before the next one comes."""
    return _known()["one_by_one"]


def change(likes=(), dislikes=(), never=(), forget=(), fresh=None, one_by_one=None, off=None):
    new = {k: [" ".join(w.split()) for w in words if w.strip()] for k, words in (("likes", likes), ("dislikes", dislikes), ("never", never))}
    gone = {" ".join(w.lower().split()) for w in forget}
    if long := [w for words in new.values() for w in words if len(w) > LONGEST]:
        raise AssetError(f"A taste is a word or two, like 'neon' or 'scribbles'. Too long: {long[0]}")
    with net.locked(TASTES):
        data = load()
        if "everything" in gone:
            data |= {k: [] for k in LISTS} | {"games": {}}
        elif unknown := gone - {w.lower() for k in LISTS for w in data[k]}:
            raise AssetError(f"Not among the user's tastes: {', '.join(sorted(unknown))}.")
        moved = gone | {w.lower() for words in new.values() for w in words}  # what is said last counts
        for k in LISTS:
            data[k] = [w for w in data[k] if w.lower() not in moved] + list({w.lower(): w for w in new[k]}.values())
            if len(data[k]) > MOST:
                raise AssetError(f"At most {MOST} {k}. Take some out with forget.")
        if fresh is not None:
            data["fresh"] = fresh
        if off is not None:
            data["off"] = off
        if one_by_one is not None:
            data["one_by_one"] = one_by_one
        _save(data)
    return data


def _game(root):
    return hashlib.sha256(str(root).encode()).hexdigest()[:16]  # the file needn't say where a game is


def pack_of(asset):
    """What stands for its pack, the same for a pack in a search and for a file in it."""
    if entry := asset.ref.get("entry"):
        return f"{asset.source}:{entry}"
    before = asset.id.rpartition(":")[0]
    return before if "/" in before else f"{asset.source}:{(asset.pack or asset.author or asset.title).lower()}"


def used(root, asset):
    """Remembers that this game uses something of a pack. A file that can't be written never stops art from being placed."""
    if asset.kind not in SEEN:
        return
    try:
        with net.locked(TASTES):
            data, game, pack = load(), _game(root), pack_of(asset)
            packs = data["games"].pop(game, {})
            data["games"][game] = packs | {pack: asset.pack or asset.author or asset.title}
            data["games"] = dict(list(data["games"].items())[-GAMES:])
            _save(data)
    except (AssetError, OSError):
        pass


def earlier(root=None):
    """{pack: its name} of the user's other games, what the most of them use first; {} when the user switched that off."""
    data = _known()
    others = [packs for game, packs in data["games"].items() if not root or game != _game(root)] if data["fresh"] else []
    names = {p: name for packs in others for p, name in packs.items()}
    return {p: names[p] for p in sorted(names, key=lambda p: -sum(p in packs for packs in others))}


def _look_of(taste):
    """The look a taste names, like 'pixel art', else None."""
    return next((k for k, words in _LOOKS.items() if re.fullmatch(rf"(?:{words})(?: art| style| look| games?)?", taste.lower().strip())), None)


def _meets(taste, asset):
    """Whether an asset is what a taste is about: made by AI, a look, or named so, also its maker or pack."""
    low = taste.lower().strip()
    if re.fullmatch(_AI, low):
        return bool(asset.made)  # also a model that code written by an AI makes, as with no_ai
    if look := _look_of(taste):
        return asset.look == look
    has = set(sources.tokens(f"{asset.title} {asset.pack} {asset.tags} {asset.author}"))
    words = sources.tokens(taste)
    return bool(words) and all(w in has for w in words)


def sorter(query, style, root=None, new=False):
    """-> a function that gives an asset (how much it moves up or down, or None for what the user never wants).
    query: what is asked for now, which wins over any taste. style: the game's own, which wins too. new: the look is still open, so packs of earlier games come later."""
    data = _known()
    asked, asks_ai = set(sources.tokens(query)), bool(re.search(r"\b(?:ai|a\.i\.)(?!\w)", query.lower()))

    def named(words):
        """Whether the search says all of it: "pixel art" doesn't ask for AI-made art."""
        return bool(words := set(sources.tokens(words))) and words <= asked

    def counts(taste):
        if _look_of(taste) and style.get("look") in choices.LOOKS:
            return False  # the game has its look
        return not (asks_ai if re.fullmatch(_AI, taste.lower().strip()) else named(taste))
    likes, dislikes, never = ([t for t in data[k] if counts(t)] for k in LISTS)
    before = {p for p, name in earlier(root).items() if not named(name)} if new else ()  # a pack asked for by name stays where it is

    def move(asset):
        if any(_meets(t, asset) for t in never):
            return None
        return 0.5 * any(_meets(t, asset) for t in likes) - 0.7 * any(_meets(t, asset) for t in dislikes) - (0.6 if before and pack_of(asset) in before else 0)
    return move if likes or dislikes or never or before else None


def told():
    """The user's tastes in one line, "" when there are none."""
    data = _known()
    return "; ".join(f"{name} {', '.join(data[k])}" for k, name in (("likes", "likes"), ("dislikes", "is tired of"), ("never", "never wants")) if data[k])


def fresh_line(root):
    """What to tell an agent that is about to make looks to choose from."""
    if not (packs := earlier(root)):
        return ""
    names = list(dict.fromkeys(packs.values()))[:12]
    return f"The user's other games already use {', '.join(names)}. Make at least one of the looks from other packs, unless the user asked for these."
