"""Rebuilds fsd50k-index.json, the clips of FSD50K that are CC0 or CC-BY, from a copy on Hugging Face at its newest commit.

    uv run python -m scripts.make_fsd50k   (then run the tests)
"""
import csv
import html
import io
import json
import re
import urllib.request
from collections import Counter
from pathlib import Path

from game_assets import licenses, net
from scripts.make_packs import write_lines

DATASET = "Fhrozen/FSD50k"
OUT = Path(__file__).parent.parent / "game_assets" / "fsd50k-index.json"


# Their own description goes against the license they chose: parts or all of it non-commercial, no passing on, no use in some works. Unclear is refused.
MIXED = frozenset("321139 181316 268928 395238 371224 241991 320262 320263 320264 320265 320266 320267 320268 320269 320273 320274 320277 320278".split())
# Any new clip that says one of these is printed, to be read by a person.
LIMITS = re.compile(r"(?:.{0,60}(?:non[- ]?commercial|not (?:be )?(?:for|used).{0,20}commercial|personal use only|do not (?:use|redistribute|sell)|aren't allowed|without my permission|use.{0,30}contact me).{0,40})", re.I)
# Sentences that say nothing about the sound: thanks, links, names, terms, and what it was recorded with.
ASIDE = re.compile(r"""https?:|www\.|\.(com|org|net|de|jp)\b|\S@\S|(?<!\S)@[a-z]{3}|\b(thanks?|thankyou|thx|hope|enjoy|donat\w*|paypal|patreon|support me|feel free|free to|use (it|this|them)|credits?|licen[cs]\w*|commercial\w*|copyright|royalt\w+|download\w*|upload\w*|comments?|messages?|e-?mail|contact|let me know|please|youtube|soundcloud|facebook|twitter|instagram|bandcamp|website|my name|follow|subscribe|visit|check(ed)? (it|out)|by the way|rate|your (project|game|film|video|music)s?|if you|you can|freesound|pack|samples? library|sound library|discount|cheers|welcome|request\w*)\b""", re.I)
GEAR = re.compile(r"""\b(\d+ ?k?hz|\d+[ -]?bits?|mics?|microphones?|recorders?|preamps?|zoom h\w+|h[1-6]n?|tascam|rode|neumann|shure|akg|sennheiser|schoeps|sony|olympus|edirol|marantz|audacity|audition|pro ?tools|reaper|logic|ableton|cubase|fl studio|soundforge|sound forge|iphone|samsung|dr-?\d+\w*|sm ?5[78]|nt\d\w*|condenser|xlr|daw|wav|mp3|wavelab\d?|encoded|recording chain|sound ref|gear chain|aiff?|flac|mono|normali[sz]ed|xy pair|equitek|::)\b|::""", re.I)
LONGEST = 220


def sentences(text):
    text = html.unescape(html.unescape(text))
    text = re.sub(r"<a\b.*?</a>", " http: ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", re.sub(r"<br\s*/?>|</?p>", "\n", text, flags=re.I))
    return [re.sub(r"\s+", " ", s).strip(" -*_=~") for s in re.split(r"(?<=[.!?])\s+|[\r\n]+", text)]


def about_the_sound(parts, known, often, asides=(ASIDE, GEAR)):
    """What the uploader wrote about the sound itself, without what the name and labels already say or what stands under many clips."""
    known, kept = set(re.findall(r"[a-z]+", known.lower())) | {"a", "the", "of", "in", "on", "and", "is", "this", "sound", "my"}, []
    for part in parts:
        words = re.findall(r"[^\W\d_]+", part.lower())
        if len(words) > 1 and set(words) - known and often[part.lower()] <= 25 and not any(a.search(part) for a in asides):
            kept.append(part)
    text = " ".join(kept).replace('"', "'")
    return text if len(text) <= LONGEST else re.sub(r"\W*\s\S*$", "", text[:LONGEST]) + "..."


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": net.USER_AGENT}), timeout=120) as r:
        return r.read(), r.headers.get("Link") or ""


def files(commit, folder):
    """-> {clip id: (sha256, bytes)}"""
    url, found = f"https://huggingface.co/api/datasets/{DATASET}/tree/{commit}/{folder}?limit=1000", {}
    while url:
        data, link = get(url)
        found |= {Path(f["path"]).stem: (f["lfs"]["oid"], f["size"]) for f in json.loads(data) if f["path"].endswith(".wav") and f.get("lfs")}
        url = next(iter(re.findall(r'<([^>]+)>; rel="next"', link)), "")
    return found


def main():
    commit = json.loads(get(f"https://huggingface.co/api/datasets/{DATASET}")[0])["sha"]
    base = f"https://huggingface.co/datasets/{DATASET}/resolve/{commit}"
    clips, written, limits, seen = {}, {}, {}, Counter()
    for split in ("dev", "eval"):
        about = json.loads(get(f"{base}/metadata/{split}_clips_info_FSD50K.json")[0])
        heard = {r["fname"]: r["labels"].replace("_", " ").replace(",", " ") for r in csv.DictReader(io.StringIO(get(f"{base}/labels/{split}.csv")[0].decode()))}
        there = files(commit, f"clips/{split}")
        for key, clip in sorted(about.items(), key=lambda x: int(x[0])):
            got = licenses.classify(clip["license"])
            seen[clip["license"]] += 1
            if not (got["license"] or got["credit"]) or key not in there or not clip["uploader"] or key in MIXED:
                continue
            for said in LIMITS.findall(re.sub(r"\s+", " ", clip["description"])):
                limits.setdefault((clip["uploader"], said.lower()), f"{key}: ...{said}...")
            title = re.sub(r"\.(wav|aiff?|flac|ogg|mp3|m4a)$", "", re.sub(r"\s+", " ", clip["title"]).strip(), flags=re.I)[:80]
            words = " ".join(dict.fromkeys(f"{heard.get(key, '')} {' '.join(clip['tags'][:10])}".lower().replace("-", " ").split()))
            sha, size = there[key]
            # Half the checksum is still 128 bits. The clips are mono, 16 bit, 44.1 kHz, so the size gives the length.
            clips[key] = [title or key, words[:160], clip["uploader"], got["credit"] or "", split, sha[:32], round((size - 44) / 88200, 1)]
            written[key] = sentences(clip["description"])
    often = Counter(s for parts in written.values() for s in {p.lower() for p in parts})
    for key, clip in clips.items():
        clip.append(about_the_sound(written[key], f"{clip[0]} {clip[1]}", often))
    print("Read these, and add the ones that go against their license to MIXED:", *limits.values(), sep="\n")
    write_lines(OUT.name, {"dataset": f"{DATASET}@{commit}", "clips": clips})
    print(seen.most_common())
    print(f"{len(clips)} of {seen.total()}, {OUT.stat().st_size // 1024:,} KB, {Counter(c[3] or 'CC0' for c in clips.values())}")


if __name__ == "__main__":
    main()
