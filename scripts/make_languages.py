"""Builds game_assets/languages.json: what everyday things are called in other languages, so "Schwert" and "剣" find swords. From Wikidata, whose data is CC0.

    uv run python -m scripts.make_languages <folder for the answers, so a stopped run goes on where it was>
"""
import json
import math
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

from game_assets import languages, sources

HERE = Path(__file__).parent.parent / "game_assets"
OFTEN = 40  # the same for a word that isn't in the English list of related-words.json, like barrel
USED = 10  # an asset word used this often is never read as another language
LANGUAGES = "es fr de pt it nl pl cs sk hu ro sv da nb fi tr id vi ru uk bg el ar fa he hi th ja zh ko".split()
SEEN, KNOWN, MEANINGS, READ = 12, 15, 4, 2  # how often assets use a word; Wikipedias with a page on the thing; things for each word; English words for each foreign one
ALSO = {  # everyday words Wikidata has under another name, and words of games
    "sword": "剑, espadas", "house": "ev, 房屋", "table": "mesa", "wood": "madera, madeira", "car": "سيارة, 车, voiture, coche, araba, машина, macchina", "tree": "पेड़, 樹", "dragon": "용, 龍",
    "tank": "Panzer", "palace": "istana", "grass": "grama", "treasure": "tesoro, tesouro, trésor", "treasure_chest": "보물상자, 보물 상자, cofre del tesoro, baú do tesouro, coffre au trésor, Schatztruhe, 宝箱, сундук с сокровищами",
    "health_potion": "Heiltrank, potion de soin, poción de vida, poção de vida, pozione curativa, зелье здоровья", "footsteps": "Schritte, bruit de pas, bruits de pas, pasos, passos, passi, шаги, 足音, 脚步声, 발소리",
    "wooden_table": "Holztisch", "wooden_sword": "Holzschwert, 木剣, 木の剣", "wooden_box": "Holzkiste", "wooden_door": "Holztür", "stone_wall": "Steinmauer"}
# English words that are also something in another language or in Wikidata, picked by hand: "ember" is no human (Hungarian) and "frisbee" not the sport it is played in.
ENGLISH = set("""aberration affliction allium alternator analyse angst anonymous ape apex apron arbalest ark armada artisan asp assistant asterisk atelier aubergine aura aurora axel
baguette ballerina banknote baton batteries been beeper beholder bengal berserk bonbon bonnet boogie bootstrap bossfight bouncer bout boutique bovine brat breakdance brim
bruin bungalow bureau busker butte cacao caldera calibre cannabis cantina capacitor capitol cartel cauldrons cavalier cent chai champignons chapel char chariot charlie
chassis chatbot checkmark chevalier chin chips chorizo chorus chute client coating cod commode compilation condensed condition condom conquest cornice corolla cosmonaut
cosmos coupe cowgirl cranium crochet crunches curing cutie cutscene daemon dale damp debris delta detritus digeridoo dike director diskette dissolve distribution doublet
doughnuts drake drape duchess duplex duvet dynamo eclair effigies elderberry ember emoticons essence etudes euphonium euphoria existence familiar fandom fare fasten
feature ferret fiddling fineliner fingering fjord flak flapper flashbang flue foreshortening formal freezers frisbee fungus furries gag gig glossiness government grilling
grunts gut habit habitat haha handy haptic harddisk hasp haste homepage honing hosting hovel hug hummer hundred identifier imperator infusion injection intention intern
intrigue invoice ire jab jacuzzi jello jest jut kaboom kale kobold lad lager lancer lap lapis latter leggings legumes lens letting libraries liftoff lint llama lob lolly
loon lots maces mad magi magnitude mane marksman marquise mascara mashup maxima mechs megamix merman microchip miniboss minus modal modding modes modulation morphology
motivation motive motte mover muse naga nano necropolis nightstick nod noir nori offline ohm okay ork orks ovation pacifier pals panning paragon paragraph particular
patches pennies pens periodic pike piping pivot placard platter plectrum plot plugins plumb plume plumes plus ponies pram precipice president profanity prominent
prosciutto protocol prototyping province prune punker quads quay quiz radical ragu rapping recital rehearsal remixes representation reservoir respawn reunion revenant
reverberation rhombus rimshot roc rollercoaster rotunda rung rupture sable sangria seeding sense sepia shawl shinobi shuttle shuttlecock sigil sigma signet sin singular
sinkhole sip siphon sitar sizing sketches skiff skit slag slats slinger smelting smileys smilies snapshot snaredrum sonar spectacle spectre spite spur stab steamboat
steelpan stele strain strangeness stretcher submersible sump sure sweatshirt switchblade synagogue tableau talent talisman talon tamtam tang tarmac tarn tartan taste
teller terrier tint toboggan toll tomtom tonic toque torrent trekking trend trimming trolleybus trucker tshirt tuner tutorials vapour vat vertex vigilante vip vista
vizier vulcan wig zed""".split())
AGENT = {"User-Agent": "asset-word-list/1.0 (python-urllib)"}


def ask(url, data, kept):
    if kept.exists():
        return json.loads(kept.read_text(encoding="utf-8"))
    for wait in (30, 60, 120, 0):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, urllib.parse.urlencode(data).encode(), AGENT), timeout=90) as r:
                found = json.load(r)
            if "error" in found:  # busy: wait and ask again
                raise ValueError(found["error"]["info"])
            kept.write_text(json.dumps(found), encoding="utf-8")
            time.sleep(6)  # it allows about ten a minute
            return found
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            print(kept.name, e, flush=True)
            if not wait:
                raise
            time.sleep(wait)


def main(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    count = Counter()
    for path in HERE.glob("*-index.json"):
        count.update(w for text in path.read_text(encoding="utf-8").split('"') if "://" not in text for w in set(sources.tokens(text)))
    english = sorted(w for w, n in count.items() if n >= SEEN and len(w) > 2 and w in sources._related())
    others = sorted(w for w, n in count.items() if n >= OFTEN and len(w) > 2 and w.isalpha() and w not in sources._related() and w not in sources._STOP)
    things = defaultdict(list)  # {word: [(how known, id)]}
    for part, words in (("", english), ("more-", others)):
        for i in range(0, len(words), 150):
            values = " ".join(f'"{w}"@en' for w in words[i:i + 150])
            rows = ask("https://query.wikidata.org/sparql", {"format": "json", "query": "SELECT ?w ?item ?n ?p WHERE { hint:Query hint:optimizer 'None'. "
                       f"VALUES ?w {{ {values} }} VALUES ?p {{ rdfs:label skos:altLabel }} ?item ?p ?w. ?item wikibase:sitelinks ?n. FILTER(?n >= {KNOWN}) }}"}, folder / f"things-{part}{i}.json")
            for row in rows["results"]["bindings"]:
                known = int(row["n"]["value"]) // (3 if row["p"]["value"].endswith("altLabel") else 1)
                things[row["w"]["value"]].append((known, row["item"]["value"].rsplit("/", 1)[1]))
    of = {}  # {id: (its English word, how known)}
    for known, item, word in sorted((n, item, w) for w, found in things.items() for n, item in sorted(found, reverse=True)[:MEANINGS]):
        of[item] = (word, known)  # the word it is best known by
    names = {}
    for path in folder.glob("names-*.json"):
        names |= json.loads(path.read_text(encoding="utf-8"))["entities"]
    missing = sorted(set(of) - set(names))
    print(len(english) + len(others), "words,", len(of), "things,", len(missing), "to ask for", flush=True)
    for i in range(0, len(missing), 50):
        names |= ask("https://www.wikidata.org/w/api.php", {"action": "wbgetentities", "format": "json", "ids": "|".join(missing[i:i + 50]), "props": "labels|aliases", "languages": "|".join(LANGUAGES)},
                     folder / f"names-{missing[i]}.json")["entities"]
    said = defaultdict(Counter)  # {foreign words: {English word: how known}}, with and without their accents
    for item, (word, known) in of.items():
        d = names[item]
        for language in LANGUAGES:
            label = [d["labels"][language]["value"]] if language in d.get("labels", {}) else []
            for n, name in enumerate(label + [a["value"] for a in d.get("aliases", {}).get(language, [])][:6]):
                key = languages.plain(name)
                if language == "vi" and key.isascii() and len(key) < 4:
                    key = ""  # without its accents it could be anything
                for form in {key, languages.lower(name)} - {""}:
                    if len(form) <= 40 and len(form.split()) <= 3 and not any(c.isdigit() or c in "()[]/,:;.\"" for c in form):
                        said[form][word] = max(said[form][word], known if n == 0 else known // 3)  # its real name counts more than another name for it
    out = {}
    for form, found in said.items():
        best = Counter({w: n * math.log2(count[w] + 1) for w, n in found.items()}).most_common(READ)  # a car before the rook of a chess game
        if form not in found and not sources.is_english(form) and not (form.isascii() and len(form) < 3) and sources.tokens(form) != sources.tokens(best[0][0]):
            out[form] = " ".join(w for w, n in best if n * 2 >= best[0][1])
    out = {form: words for form, words in out.items() if form == languages.plain(form) or words != out.get(languages.plain(form))}
    out |= {form: words for words, forms in ALSO.items() for name in forms.split(", ") for form in {languages.plain(name), languages.lower(name)}}
    # Words our assets are named with stay as they are: "barrel" is no plural of something else.
    # But a few Spanish titles don't make "madera" English: wood is what far more are named with.
    own = [w for w, n in sorted(count.items()) if n >= USED and w.isalpha() and not sources.is_english(w)
           and w not in {languages.plain(name) for forms in ALSO.values() for name in forms.split(", ")} and (n * 20 >= count[out[w].split()[0]] if w in out else languages.near(w, out) or languages.near(w + "s", out))]
    own = sorted({*own, *ENGLISH})
    out = {key: words for key, words in out.items() if key not in own}
    (HERE / "languages.json").write_text(json.dumps({"names": dict(sorted(out.items())), "own": " ".join(w for word in own for w in (word, word + "s"))}, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    print(len(out), "names", (HERE / "languages.json").stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main(sys.argv[1])
