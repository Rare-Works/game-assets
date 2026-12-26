"""Reads a search in another language: "Schwert" and "剣" are swords. The names come from Wikidata (CC0), see scripts/make_languages.py."""
import functools
import json
import re
import unicodedata
from pathlib import Path


def lower(text):
    return " ".join(unicodedata.normalize("NFC", text).lower().split())


def plain(text):
    """Lower case, without accents, so "Épée" and "epee" are the same."""
    text = unicodedata.normalize("NFKD", text.replace("ı", "i").replace("ł", "l").replace("Ł", "l").replace("ø", "o").replace("ß", "ss")).lower()
    return " ".join(unicodedata.normalize("NFC", re.sub("[\u0300-\u036f\u064b-\u0652]", "", text)).split())


@functools.cache
def _names():
    return json.loads((Path(__file__).parent / "languages.json").read_text(encoding="utf-8"))


# "mesa de madera": the small words between two that were read.
_BETWEEN = set("a al la le les lo il el los las un una une uno der die das den dem ein eine einen de del della des di do da dos du von mit aus en et e y i und og och na con com".split())
_ENGLISH = set("a an the in on at of to for from with and or by is it i".split())  # "in an" is English beside English words, although Vietnamese prints with it
_PARTICLES = set("のにとをはがでやもへない的之和与")  # small words and endings in Japanese and Chinese
_JOINED = re.compile("[\u0e00-\u0e7f\u3040-\u30ff\u3400-\u9fff]")  # Thai, Japanese and Chinese write words without spaces


def near(key, names):
    """The name that differs only in its ending, like the plural "espadas", or "". Plain letters get little room: English has words that look alike."""
    if key.startswith("ال") and key[2:] in names:  # Arabic: the
        return key[2:]
    if " " in key or len(key) < 5:
        return ""
    if key.isascii():
        ends = [key[:-2]] * key.endswith(("es", "en")) + [key[:-1]] * key.endswith(("s", "n"))
    else:
        ends = [key[:-1], key[:-2], *(key[:-1] + end for end in "аояь"), *(key[:-2] + end for end in "аоя")]
    return next((k for k in ends if len(k) > 2 and k in names), "")


def _look_up(said, english):
    """The English words for one name."""
    key, names = plain(said), _names()["names"]
    if english(key) and said.isascii() or key in _own():
        return ""
    if lower(said) in names:  # Tür is a door; without the accent it is also Turkish
        return names[lower(said)]
    if english(key):
        return ""
    if key in names:
        return names[key]
    if not said.isascii() and key.isascii():  # Bäume: the accent shows it isn't English, so more endings can be tried
        found = next((k for k in (key[:-1], key[:-2] if key.endswith(("er", "es", "en")) else "") if len(k) > 3 and k in names), "")
    else:
        found = near(key, names)
    return names.get(found, "")


@functools.cache
def _own():
    """Words the assets themselves are named with."""
    return set(_names()["own"].split())


def _pieces(word):
    """A word in a script without spaces -> ([(the longest name that fits, its English words)], [what is left between them])"""
    names, out, left, i = _names()["names"], [], [""], 0
    while i < len(word):
        size = next((n for n in range(min(len(word) - i, 12), 0, -1) if word[i:i + n] in names and (n > 1 or "\u3400" <= word[i] <= "\u9fff")), 0)
        if size:
            out.append((word[i:i + size], names[word[i:i + size]]))
            left.append("")
        else:
            left[-1] += word[i]
        i += size or 1
    return out, [rest for rest in left if set(rest) - _PARTICLES and re.search(r"\w", rest)]


def read(query, english, names=False):
    """names: the pictures searched carry names and titles as they were given, like those of a museum, so a word is also looked for as it was typed.
    english: tells whether a word is one the assets are named with. -> (the query in English, [(what was said, how it was read)], [words that could not be read])"""
    done, read_as, unread = [], [], []
    for part in re.split("[,、，،]", query):
        words, out, small = part.split(), [], []
        # "ember particles" is English, so a word that looks like another language's stays. "table en bois" isn't: English has no "en".
        in_english = any(w.isascii() and not _look_up(w, english) for w in words if w[0] != "-" and plain(w) not in _BETWEEN) and not any(plain(w) in _BETWEEN - {"a", "i", "y", "e", "com"} for w in words)
        i = 0
        while i < len(words):
            minus = "-" if words[i][0] == "-" and len(words[i]) > 1 else ""
            for n in (3, 2, 1):
                said = " ".join(words[i:i + n])[len(minus):]
                kept = in_english and said.isascii() and (n == 1 or all(english(w) or w in _ENGLISH for w in plain(said).split()))  # "pozione curativa" is a name as a whole
                if i + n <= len(words) and not kept and (found := _look_up(said, english) or minus and _names()["names"].get(plain(said))):  # "Fahrzeug -Panzer": the rest shows which language
                    out.append((minus, said, found))
                    break
            else:
                n, key = 1, plain(words[i][len(minus):])
                found, left = _pieces(key) if _JOINED.search(key) else ([], [])
                if found:
                    out += [("", said, word) for said, word in found] if not minus else [(minus, words[i][1:], "_".join(word.split()[0] for _, word in found))]
                    unread += left
                elif re.search("[a-z0-9]", key) or not re.search(r"\w", key):
                    out.append((minus, "", words[i][len(minus):]))
                    small.append(len(out) - 1) if key in _BETWEEN else None
                else:
                    unread.append(words[i][len(minus):])
            i += n
        told = [o for o in out if o[1]]
        read_as += [(said, found) for _, said, found in told]
        if told:
            out = [o for n, o in enumerate(out) if n not in small]
        if len(out) == 1 and told and not out[0][0]:
            done += [word.replace("_", " ") for word in out[0][2].split()]  # two meanings: search both
            if out[0][1].isascii() and (names or not re.search("[,、，،]", query)):
                done.insert(len(done) - len(out[0][2].split()) if names else len(done), out[0][1])  # it could be a rare English word after all, or a name
        else:
            done.append(" ".join(minus + (found.split()[0].replace("_", "-" if minus else " ") if said else found) for minus, said, found in out))
    if not read_as and not unread:
        return query, [], []
    return ", ".join(d for d in done if d), list(dict.fromkeys(read_as)), unread
