"""Contact sheets, so an agent picks by looking at the art next to the game it has to fit."""
import base64
import hashlib
import io
import json
import math
import re
import struct
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import miniaudio
import resvg_py
from PIL import Image, ImageDraw, ImageFont

from . import CACHE, AssetError, convert, fonts, fourlegs, glb, joins, labels, lod, materials, motion, net, packs, play, sheets, skeleton, sources, twolegs
from .project import inside

CELL, LABEL, COLUMNS = 256, 34, 4


DRAWN = 3  # goes up when models are drawn or put right in another way, so no old picture of them is shown


def _model_key(asset, behind=False):
    """ref names the exact files (a commit, checksums, a link); a zip can be replaced in place, so its date counts too."""
    changed = packs.changed(Path(asset.ref["zip"])) if "zip" in asset.ref else ""
    path = CACHE / "renders" / (hashlib.sha256(f"{DRAWN}|{asset.id}|{asset.ref}|{changed}{'|behind' if behind else ''}".encode()).hexdigest() + ".png")
    net.used(path)
    return path


def _render_models(todo, behind=False):
    """todo: [(source, asset)]. behind: their backs. One Blender run renders them all. Returns {asset id: why it failed}."""
    exe, failed = convert.blender(), {}
    if not exe:
        return {a.id: "no Blender on this computer" for _, a in todo}

    def prepare(item):
        source, asset = item
        fmt = next((f for f in ("glb", "fbx", "obj") if f in asset.formats), None)
        if not fmt:
            return asset, None, f"only comes as {', '.join(asset.formats)}" if asset.formats else "a pack with no picture; open it to see its models"
        try:
            return asset, {f: materials.fixed(asset, glb.healed(c)) if f.endswith(".glb") else c for f, c in sources.peek(source, asset, fmt, "1k").items()}, ""
        except AssetError as e:
            return asset, None, str(e)
        except Exception as e:  # as in pictures(): one odd record must not take the others with it
            return asset, None, f"it can't be read: {e!r}"

    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(6) as pool:
        jobs = []
        for n, (asset, files, why) in enumerate(pool.map(prepare, todo)):
            if files is None:
                failed[asset.id] = why
                continue
            folder = Path(tmp).resolve() / str(n)
            try:
                for name, data in files.items():
                    net.write_atomic(inside(folder, name), data)  # names come from the pack
            except AssetError as e:
                failed[asset.id] = str(e)
                continue
            main = next(name for name in files if name.startswith("model."))
            jobs.append({"model": str(folder / main), "out": f"{folder}.png", "id": asset.id, "keep": str(_model_key(asset, behind)), "behind": behind})
        if jobs:
            why = convert.run(exe, "blender_render.py", jobs, tmp)
            for job in jobs:
                if (made := Path(job["out"])).exists():
                    net.write_atomic(Path(job["keep"]), made.read_bytes())  # in one step: another request may look for it while Blender still writes
                else:
                    failed[job["id"]] = why
    return failed


def lod_comparison(models, counts):
    """Render the exact GLBs from one simplification with the same camera. Keep no preview files."""
    exe = convert.blender()
    if not exe:
        raise AssetError("Blender was not found on this computer.")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve()
        jobs = []
        for i, data in enumerate(models):
            name = f"lod{i}" if i else "original"
            model = folder / f"{name}.glb"
            model.write_bytes(data)
            jobs.append({"model": str(model), "out": str(model.with_suffix(".png")), "match_previous": i > 0})
        why = convert.run(exe, "blender_render.py", jobs, tmp)
        columns = min(COLUMNS, len(jobs))
        rows = math.ceil(len(jobs) / columns)
        sheet = Image.new("RGB", (CELL * columns, (CELL + LABEL) * rows), "#24272d")
        draw, font = ImageDraw.Draw(sheet), ImageFont.load_default(15)
        for i, (job, count) in enumerate(zip(jobs, counts, strict=True)):
            label = f"LOD {i}" if i else "Original"
            x, y = i % columns * CELL, i // columns * (CELL + LABEL)
            if not Path(job["out"]).is_file():
                raise AssetError(f"Blender could not render the {label.lower()} ({why}).")
            with Image.open(job["out"]) as image:
                tile = image.convert("RGBA")
                if not tile.getbbox():
                    raise AssetError(f"Blender returned an empty picture for the {label.lower()}.")
                sheet.paste(tile, (x, y), tile)
            draw.text((x + 12, y + CELL + 6), f"{label}   {count:,} triangles", fill="white", font=font)
            if x:
                draw.line((x, y, x, y + CELL + LABEL), fill="#606570")
        return _png(sheet)


def _fit(im, cell=CELL):
    """Scales into a cell. Small pixel art grows by whole steps so its pixels stay square."""
    if max(im.size) * 2 <= cell:
        step = cell // max(im.size)
        return im.resize((im.width * step, im.height * step), Image.NEAREST)
    im.thumbnail((cell, cell), Image.LANCZOS)
    return im


def _font_sample(data):
    im = Image.new("RGBA", (CELL, CELL))
    draw = ImageDraw.Draw(im)
    # Every letter and digit: in some fonts one of them is another sign.
    for y, size, text in ((2, 46, "0123456789"), (58, 34, "Aa QO 1Il7"), (100, 26, "Play Again? x3"), (136, 24, "ABCDEFGHIJKLM"), (164, 24, "NOPQRSTUVWXYZ"), (192, 24, "abcdefghijklm"), (220, 24, "nopqrstuvwxyz")):
        font = ImageFont.truetype(io.BytesIO(data), size)
        if (wide := font.getlength(text)) > CELL - 12:  # a wide font gets smaller letters instead of losing the last ones
            font = ImageFont.truetype(io.BytesIO(data), max(int(size * (CELL - 12) / wide), 6))
        draw.text((6, y), text, fill="white", font=font)
    return im, im.size


def _font_at(data, px):
    """Digits and a line of words as the game would draw them, so many pixels high."""
    font = ImageFont.truetype(io.BytesIO(data), px)
    lines, step = [], math.ceil(px * 1.3)
    for text in ("0123456789", "HP 80 Level 3 Gold"):
        while text:  # as much as fits under the big picture, the rest below it
            many = next((n for n in range(len(text), 1, -1) if font.getlength(text[:n]) <= CELL - 4), 1)
            lines.append(text[:many])
            text = text[many:].lstrip()
    im = Image.new("RGBA", (max(math.ceil(font.getlength(t)) for t in lines) + 2, step * len(lines)))
    for n, text in enumerate(lines):
        ImageDraw.Draw(im).text((0, n * step), text, fill="white", font=font)
    return im


def _open(data):
    # A PNG can carry an <svg in its notes about who made it, so look at how the file starts.
    if isinstance(data, bytes) and data.removeprefix(b"\xef\xbb\xbf").lstrip()[:1] == b"<" and b"<svg" in data[:2000]:
        data = bytes(resvg_py.svg_to_bytes(svg_string=data.decode("utf-8"), width=CELL))
    im = Image.open(io.BytesIO(data) if isinstance(data, bytes) else data)
    if im.format == "GIF" and im.is_animated:
        im.info["gif_frames"] = im.n_frames
    return im.convert("RGBA"), im.size


def _waveform(data):
    """-> (picture, "1.4 s"). A flat line is a silent file, a block a loop or music, a spike with a tail a single hit."""
    sound = miniaudio.decode(data, output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1, sample_rate=8000)
    samples, im = sound.samples, Image.new("RGBA", (CELL, CELL))
    draw, step = ImageDraw.Draw(im), max(len(samples) / CELL, 1)
    for x in range(min(CELL, len(samples))):
        part = samples[int(x * step):max(int((x + 1) * step), int(x * step) + 1)]
        top, low = (max(-1, min(1, v / 32768)) for v in (max(part), min(part)))
        draw.line((x, CELL / 2 - top * 120, x, CELL / 2 - low * 120), fill="#7fd1ff")
    draw.line((0, CELL // 2, CELL, CELL // 2), fill="#7fd1ff")
    seconds = len(samples) / 8000
    return im, _seconds(seconds) + _heard(samples)


ANIMALS = re.compile(r"\b(?:animal|cat|kitten|dog|puppy|hound|cow|calf|bull|ox|bison|buffalo|horse|pony|foal|donkey|mule|zebra|camel|llama|alpaca|pig|piglet|boar|sheep|lamb|ram|goat|wolf|fox|bear|panda|lion|lioness|tiger|leopard|cheetah|jaguar|panther|puma|lynx|hyena|deer|doe|stag|elk|moose|reindeer|antelope|gazelle|giraffe|elephant|mammoth|rhino|rhinoceros|hippo|hippopotamus|badger|raccoon|skunk|beaver|otter|capybara|unicorn|triceratops|stegosaurus)s?\b", re.I)
PEOPLE = re.compile(r"\b(?:character|hero|soldier|zombie|knight|man|woman|guard|warrior|wizard|orc|goblin|skeleton|monster|enemy|robot|person|human|survivor|pirate|ninja)\b", re.I)
HELD = re.compile(r"sword|shield|axe|bow|staff|wand|dagger|knife|spear|hammer|mace|gun|rifle|pistol|quiver|spellbook|mug|crossbow|arrow", re.I)


def _pace(samples):
    """How many notes or beats start in a second: a moment that is clearly louder than the ones just before it. 8000 samples a second."""
    loud = [sum(map(abs, samples[i:i + 160])) for i in range(0, len(samples) - 159, 160)]
    top, starts, last = max(loud, default=0), 0, -5
    for i in range(3, len(loud)):
        before = sum(loud[i - 3:i]) / 3
        if i - last >= 5 and loud[i] > before * 1.35 and loud[i] - before > top * 0.06:
            starts, last = starts + 1, i
    return starts / max(len(samples) / 8000, 0.01)


def _apart(samples, peak):
    """Where each sound in a file starts, in seconds, when at least 0.3 s of silence lies between them. 8000 samples a second."""
    starts, quiet = [], 15
    for i in range(0, len(samples), 160):
        if max(map(abs, samples[i:i + 160])) > peak * 0.03:
            if quiet >= 15:
                starts.append(i / 8000)
            quiet = 0
        else:
            quiet += 1
    return starts


def _heard(samples):
    """How it sounds, in words that were measured: an agent can't listen."""
    peak = max(map(abs, samples), default=0) / 32768
    if peak < 0.02:
        return ", almost silent: check it before using it"
    tenth = peak * 3277  # of its loudest
    first = next(i for i, v in enumerate(samples) if abs(v) > tenth)
    last = len(samples) - 1 - next(i for i, v in enumerate(reversed(samples)) if abs(v) > tenth)
    said = []
    if len(samples) - last > 2400 and last - first < 64000:
        said.append(f"the sound itself ends at {last / 8000:.1f} s")
    if 1 < len(starts := _apart(samples, peak * 32768)) <= 20 and len(samples) < 240000:
        said.append(f"{len(starts)} sounds with silence between, starting at {', '.join(f'{s:.1f}' for s in starts)} s: play a part of it, or they all play")
    said += ["very quiet"] if peak < 0.1 else ["quiet"] if peak < 0.3 else []
    if first > 1600:
        said.append(f"starts after {first / 8000:.1f} s of silence (asset_place with sound=trim cuts it)")
    body = samples[first:min(last + 1, first + 80000)]  # ten seconds tell enough
    music = len(samples) > 64000  # over eight seconds
    if music:
        body = samples[first:min(last + 1, first + 160000)]
        pace = _pace(body)
        said.append(f"{'calm' if pace < 1.4 else 'busy' if pace > 2.8 else 'an even pace'} ({pace:.1f} notes or beats a second)")
    turns = sum((a < 0) != (b < 0) for a, b in zip(body, body[1:])) / max(len(body) / 8000, 0.01) / 2  # how often it swings: about its pitch
    # Music is a mix of high and low, so it is never far from the middle.
    said.append("dark sound" if music and turns < 340 else "bright sound" if music and turns > 560 else "warm sound" if music else "low pitch or dull" if turns < 300 else "high pitch or bright" if turns > 1500 else "medium pitch")
    return ", " + ", ".join(said)


_MOVES = (("idle", r"idle|breath|sit|stand"), ("walk and run", r"walk|run|sprint|jog|strafe|crouch|crawl|sneak"), ("jump and dodge", r"jump|dodge|roll|dash|climb|fall|land"),
          ("attack", r"attack|slash|slice|stab|chop|punch|kick|shoot|throw|cast|spell|melee|ranged|swing|aim|reload"), ("block and hit", r"block|hit|hurt|react|damage|stun"), ("death", r"death|die|dead|lie|spawn|resurrect"))


def grouped(clips):
    """The names of clips, by what they are when there are too many to read through."""
    if len(clips) <= 16:
        return ", ".join(clips)
    groups = {}
    for clip in clips:
        words = re.sub(r"([a-z])([A-Z])", r"\1_\2", clip).lower()
        groups.setdefault(next((name for name, moves in _MOVES if re.search(rf"(?<![a-z])(?:{moves})", words)), "other"), []).append(clip)
    return "; ".join(f"{name.upper()} {', '.join(groups[name])}" for name in (*(n for n, _ in _MOVES), "other") if name in groups)


def _seconds(seconds):
    return f"{int(seconds // 60)}:{int(seconds % 60):02} min" if seconds >= 60 else f"{seconds:.1f} s"


HEAVY = 200_000  # bytes of a wav from which an mp3 is worth it: a second and more
PIECES = 240  # of one cut sheet in one picture
ONE_FRAME = "one frame of the sheet, enlarged"
TO_DRAW = "still to be drawn by Blender"


def pictures(items, draw=True, seconds=None, whole=False):
    """items: [(source, asset)]. -> [(picture or None, its real size or None, length of a sound, why there is no picture; ONE_FRAME when it is not the whole sheet)]
    Without draw, a model that Blender has to draw first gets TO_DRAW as the reason. seconds: how long to wait for all the downloads together.
    whole: a sheet of which the site shows one frame, enlarged, comes as the whole file, unless all its frames are one loop."""
    items = list(items)

    def thumb(item):
        source, asset = item
        try:
            if asset.kind == "audio":
                return next(iter(source.fetch(asset, "", "1k").values())), ""
            if whole and asset.ref.get("frame") and asset.ref.get("zoomed") and not asset.ref.get("loop"):
                try:
                    return next(data for name, data in source.fetch(asset, "", "1k").items() if name.endswith(".png")), ""
                except (AssetError, StopIteration):
                    pass  # then its one frame
            if asset.ref.get("screen_colors") and convert.blender():
                return None, ""  # its own picture is as pale as the file
            return source.thumb(asset), ONE_FRAME if asset.ref.get("zoomed") else ""
        except AssetError as e:
            return None, str(e)
        except Exception as e:  # one record that is not as expected must not take the others with it
            return None, f"it can't be read: {e!r}"

    thumbs = [got or (None, "its site did not answer in time") for got in net.side_by_side(thumb, items, 6, seconds)]
    models = [item for item, (data, _) in zip(items, thumbs, strict=True) if item[1].kind == "model" and data is None and not _model_key(item[1]).exists()]
    failed = {} if not models else _render_models(models) if draw else {a.id: TO_DRAW for _, a in models}
    out = []
    for (_, asset), (data, why) in zip(items, thumbs, strict=True):
        im = size = None
        length = ""
        try:
            if data is not None:
                if asset.kind == "audio":
                    im, length = _waveform(data)
                    if data[:4] == b"RIFF" and len(data) > HEAVY:
                        length += f", {len(data) / 2**20:.1f} MB: format=mp3 makes it much smaller for a web game"
                else:
                    im, size = _font_sample(data) if {"ttf", "otf"} & set(asset.formats) else _open(data)
                    if asset.kind == "font":
                        length = fonts.warning(data)
            elif asset.kind == "model" and asset.id not in failed:
                im, size = _open(_model_key(asset))
        except (OSError, ValueError, miniaudio.MiniaudioError) as e:  # ValueError: a broken svg
            why = "this sound can't be read here" if isinstance(e, miniaudio.MiniaudioError) else str(e)
        out.append((im, size, length, failed.get(asset.id) or why))
    return out


def each(items, folder, draw=True):
    """One small picture for each asset, for a program that shows them itself. -> {asset id: path, or why there is none}"""
    Path(folder).mkdir(parents=True, exist_ok=True)
    out = {}
    for (_, asset), (im, _, _, why) in zip(items, pictures(items, draw), strict=True):
        path = Path(folder).resolve() / f"{hashlib.sha256(asset.id.encode()).hexdigest()[:24]}.png"
        if im:
            _fit(im).save(data := io.BytesIO(), "PNG")
            net.write_atomic(path, data.getvalue())
        out[asset.id] = {"picture": str(path)} if im else {"why": why}
    return out


def small(made):
    """made: what pictures() gave. -> each picture small, as a data: link, "" when there is none. For a page that may load nothing."""
    out = []
    for im, *_ in made:
        if im:
            _fit(im).save(data := io.BytesIO(), "WEBP", quality=85)
        out.append("data:image/webp;base64," + base64.b64encode(data.getvalue()).decode() if im else "")
    return out


def _as_drawn(asset, im, size, frame, height):
    """-> (the picture as the game shows it, this many pixels high, or None when a size on screen says nothing; what goes wrong at that size)"""
    if asset.kind not in ("model", "sprite", "ui"):
        return None, ""
    wrong = ""
    if asset.kind == "model":  # the render has room around the model
        im = im.crop(im.getchannel("A").getbbox())
    elif frame:
        im = im.crop((0, 0, *frame[:2]))
    own = im.height
    pixels = asset.look == "pixel" or not asset.look and asset.kind != "model" and own <= 64
    if asset.kind != "model" and (size == im.size or frame):
        if pixels and height % own:
            low = max(height // own, 1) * own
            wrong = f"{own}px high, so its pixels come out uneven at {height}px; {low} or {low + own}px look clean"
        elif not pixels and "svg" not in asset.formats and height > own * 1.25:
            wrong = f"only {own}px high, so it is blurry at {height}px"
    return im.resize((max(round(im.width * height / own), 1), height), Image.NEAREST if pixels else Image.LANCZOS), wrong


def _backs(models):
    """{asset id: a picture of its back}, for the models Blender can draw. The picture of a model is mostly its front, but a game often looks at its back."""
    if todo := [(s, a) for s, a in models if not _model_key(a, True).exists()]:
        _render_models(todo, True)
    out = {}
    for _, a in models:
        try:
            out[a.id] = _open(_model_key(a, True))[0]
        except (OSError, ValueError):
            continue  # it is drawn in gray then
    return out


def _seen_from(asset, source, back=None):
    """Drawings of a model that show which way it points: from above and from its side, then its back: the picture given, or one in gray. A list of (picture, where it is seen from, what it shows)."""
    try:
        data = next(c for f, c in sources.peek(source, asset, "glb", "1k").items() if f.endswith(".glb"))
        faces = glb.solid(glb.healed(data))
    except (AssetError, OSError, StopIteration, ValueError, LookupError, TypeError, struct.error):
        faces = []
    behind = ", from behind", "its back"
    if not faces:  # over MOST_DRAWN triangles: too many to draw here, but not for Blender
        return [(back, *behind)] if back else []
    out = []
    # (what goes right, what goes down, what comes nearer): from above with +z down, from +x with +z left, and from -z
    for right, down, near, arrow in (((0, 1), (2, 1), (1, 1), "down"), ((2, -1), (1, -1), (0, 1), "left"), ((0, -1), (1, -1), (2, -1), "")):
        if back and not arrow:
            out.append((back, *behind))
            continue
        flat = [[(p[right[0]] * right[1], p[down[0]] * down[1], p[near[0]] * near[1]) for p in face] for face in faces]
        low = [min(p[k] for f in flat for p in f) for k in (0, 1)]
        size = max(max(p[k] for f in flat for p in f) - low[k] for k in (0, 1)) or 1
        room, im = CELL - 40, Image.new("RGBA", (CELL * 2, CELL * 2))
        draw, scale = ImageDraw.Draw(im), room * 2 / size
        off = [(CELL * 2 - (max(p[k] for f in flat for p in f) - low[k]) * scale) / 2 for k in (0, 1)]
        for a, b, c in sorted(flat, key=lambda f: sum(p[2] for p in f)):
            u, v = [b[k] - a[k] for k in range(3)], [c[k] - a[k] for k in range(3)]
            normal = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
            long = math.sqrt(sum(n * n for n in normal)) or 1
            light = int(90 + 120 * abs(normal[2]) / long + 30 * normal[0] / long)
            draw.polygon([(off[0] + (p[0] - low[0]) * scale, off[1] + (p[1] - low[1]) * scale) for p in (a, b, c)], fill=(light, light, min(255, light + 12), 255))
        im = im.resize((CELL, CELL), Image.LANCZOS)
        draw, font = ImageDraw.Draw(im), ImageFont.load_default(13)
        if arrow == "down":
            draw.line((12, CELL - 40, 12, CELL - 8), fill="#ffd24a", width=2)
            draw.polygon([(7, CELL - 12), (17, CELL - 12), (12, CELL - 3)], fill="#ffd24a")
            draw.text((8, CELL - 58), "+z", fill="#ffd24a", font=font)
            draw.line((12, CELL - 40, 42, CELL - 40), fill="#ffd24a", width=2)
            draw.polygon([(40, CELL - 45), (40, CELL - 35), (49, CELL - 40)], fill="#ffd24a")
            draw.text((54, CELL - 48), "+x", fill="#ffd24a", font=font)
        elif arrow:
            draw.line((8, CELL - 12, 40, CELL - 12), fill="#ffd24a", width=2)
            draw.polygon([(12, CELL - 17), (12, CELL - 7), (3, CELL - 12)], fill="#ffd24a")
            draw.text((46, CELL - 20), "+z", fill="#ffd24a", font=font)
        out.append((im, *{"down": (", from above", "which way it points"), "left": (", from +x", "which way it points")}.get(arrow, behind)))
    return out


def _can_stand(data, person=False):
    """What moves would do for an animal or a person without a skeleton."""
    try:
        skeleton.plan(lod.unpacked(data), twolegs.Person if person else skeleton.Plan)
    except AssetError as e:
        return f"asset_place with moves won't work on it: it {e}"
    except (ValueError, LookupError, TypeError, ZeroDivisionError, struct.error):
        return "no skeleton, and its body can't be read to make one"
    if person:
        return "no skeleton, but its arms and legs can be told apart: asset_place with moves of a person, like 'mesh2motion:people-locomotion', gives it one"
    return "no skeleton, but it stands on four legs: asset_place with moves='mesh2motion:animal-moves' gives it one, so it can walk"


def _measured(asset, data):
    """How big a model is in its file, when its maker states no size. Those are seldom metres: some sites make every model as long as the next, a cat and a car alike."""
    if asset.metres:
        return []
    try:
        reach = glb.bounds(data, True)
    except (ValueError, LookupError, TypeError, struct.error):
        return []
    if not reach:
        return []
    wide, high, deep = (f"{b - a:.3g}" for a, b in zip(*reach, strict=True))
    return [f"measured in its file: {wide} wide, {high} high, {deep} deep. Its maker states no real size, so don't take those for metres: scale it to what it shows"]


def _inside(source, asset):
    """Lines on the parts and clips of a model, which its picture doesn't show."""
    if not {"glb", "gltf"} & set(asset.formats):
        return []
    if sources.too_soon(source, asset):
        return [f"{asset.author} sends the model only when it is placed, so this is its picture alone"]
    try:
        came = next(c for f, c in source.fetch(asset, "glb", "1k").items() if f.endswith(".glb"))
        whole = glb.healed(came)
        data = materials.fixed(asset, whole)
        parts, clips = glb.parts(data), [f"{name} ({seconds:g} s)" for name, seconds in glb.motion(data)["clips"]]
    except (AssetError, OSError, StopIteration, ValueError, LookupError, TypeError, struct.error):
        return []  # only extra: the picture is there
    if motion.boneless(data) and not clips and ANIMALS.search(asset.title):  # before PEOPLE: a guard dog is a dog
        first = [_can_stand(data)]
    elif motion.boneless(data) and PEOPLE.search(asset.title):
        first = [_can_stand(data, person=True)]
    else:
        first = [f"faces {faces}"] if (faces := glb.facing(data)) else []
    if glb.moving_face(data):
        first.append("its face can move")
    if bones := glb.motion(data)["joints"]:
        first.append(f"rigged, {len(bones)} bones")
        try:
            if isinstance(motion.rigged(data), fourlegs.Animal):
                first.append("goes on four legs: asset_place puts more moves on it with those of an animal, like moves='mesh2motion:animal-moves'")
        except (AssetError, ValueError, LookupError, TypeError, ZeroDivisionError, struct.error) as e:
            if PEOPLE.search(asset.title):
                first.append(f"asset_place with moves won't work on it: it {e if isinstance(e, AssetError) else 'has bones that cannot be read here'}")
    elif (thin := glb.thin_end(data)) and (thin[1] != "y" or HELD.search(asset.title)):
        first.append(f"{'stands upright' if thin[1] == 'y' else f'long along {thin[1]}'}, with its thinner end at {thin}: on a gun that is mostly the muzzle, but check the drawings")
    if len(names := glb.materials(data)) > 1:
        first.append(f"{len(names)} materials: {', '.join(names[:12])}{', ...' if len(names) > 12 else ''}")
    if whole != came:
        first.append("some of its points are broken, and a game would not draw it; asset_place puts them right")
    if materials.mended(whole) != whole:
        first.append("its materials are of an old kind that three.js no longer reads; asset_place turns them into today's")
    first += _measured(asset, data) + glb.needs(data) + glb.costs(data)
    said = first + ([f"{len(parts)} parts: {', '.join(parts[:30])}{', ...' if len(parts) > 30 else ''}"] if len(parts) > 1 else [])
    held = [p for p in parts if HELD.search(p)]
    if len(held) > 1 and clips:
        said.append(f"holds all of these at once: {', '.join(held)}. In the game's code, hide the ones it should not carry")
    return said + ([f"{len(clips)} clips: {grouped(clips)}"] if clips else [])


_told = set()  # the assets whose long list of clips was given since this program started


def sheet(items, references=(), drawn=0, made=None, closer=True):
    """items: [(source, asset)]; references: image paths from the game; drawn: also show each one this many pixels high, 0: don't.
    made: what pictures(items) gave, when that is there already. closer: say and show more of each when they are few. -> (png bytes, notes)"""
    few = closer and len(items) <= 4
    cells, notes, small, labeled = [], [], {}, labels.load() if drawn else {}
    clips = {}  # {a list of clips: the number of the model that had it first}
    for path in references:
        try:
            im, size = _open(path)
            cells.append((im, "YOUR GAME", Path(path).name))
        except OSError as e:
            notes.append(f"Can't open reference {path}: {e}")

    for n, ((source, asset), (im, size, length, why)) in enumerate(zip(items, made or pictures(items), strict=True), 1):
        if im is None:
            notes.append(f"{n}. {asset.id}: no preview ({why})")
        real_size = f" {size[0]}x{size[1]}px" if size and asset.kind in ("tileset", "sprite", "background", "ui") else ""
        known = sheets.hint(asset)
        cut = sheets.frame_of(im, known) if im and size == im.size and asset.kind in ("sprite", "tileset") and why != ONE_FRAME else None
        if im and asset.ref.get("loop"):
            notes.append(f"{n}. {asset.title}: the first of {asset.ref['loop']} frames, which are one {'movement that plays once' if asset.ref.get('once') else 'loop of it moving'}")
        elif made and im and why == ONE_FRAME and asset.ref.get("frame"):
            notes.append(f"{n}. {asset.title}: only {ONE_FRAME}: the sheet could not be fetched, so look at it again before cutting it")
        if cut and cut[2] * cut[3] < 2:
            cut = None
        if size and max(size) >= 1500 and asset.kind in ("tileset", "sprite", "ui"):
            notes.append(f"{n}. {asset.title}: {size[0]}x{size[1]}px, so its details are lost here. " + (f"asset_search with pack='{asset.id}' names its files; one of those with cut='zoom 0,0 1000,1000' shows a part of it" if "entry" in asset.ref and "files" not in asset.ref else
                         f"asset_preview with ids=['{asset.id}'] and cut='zoom 0,0 {min(size[0], 1000)},{min(size[1], 1000)}' shows a part of it"))
        if im and "svg" in asset.formats and im.mode == "RGBA" and all(im.getpixel((x, y))[3] == 255 for x in (0, im.width - 1) for y in (0, im.height - 1)):
            notes.append(f"{n}. {asset.title}: has a solid background, so it covers what is behind it; asset_place with format=clear takes out a plain square")
        if im and size == im.size and asset.kind in ("sprite", "ui", "tileset") and (times := sheets.enlarged(im)) > 1:
            notes.append(f"{n}. {asset.title}: saved {times} times bigger than it was drawn, so its real size is {size[0] // times}x{size[1] // times}px. Beside art that isn't, draw it at 1/{times}, or its pixels look bigger")
        if im and size == im.size and asset.kind in ("sprite", "ui", "background", "tileset"):
            for side, many in sheets.strips(im).items():
                notes.append(f"{n}. {asset.title}: a plain white strip of {many}px along its {side} side, probably a mistake in the file: cut='around ...' leaves it out")
        if asset.kind == "model" and few:
            for line in _inside(source, asset):
                if (first := clips.setdefault(line, n)) != n and " clips: " in line:
                    line = f"the same {line.partition(':')[0]} as {first}"
                elif " clips: " in line and len(line) > 400:
                    if len(items) > 1 and asset.id in _told:
                        line = f"{line.partition(':')[0]}, listed when you looked before; look at this one alone to see them again"
                    _told.add(asset.id)
                notes.append(f"{n}. {asset.title}: {line}")
        if im and "gif" in asset.formats and (count := im.info.get("gif_frames")):
            notes.append(f"{n}. {asset.title}: first of {count} frames. Place it for the sheet and its timing, or preview with cut='frames' to see them separately.")
        elif im and asset.kind in ("sprite", "tileset", "ui") and sources.has_list(source, asset):
            notes.append(f"{n}. {asset.title}: a list of its frames comes with it, and cut='frames' goes by that")
        elif cut:
            notes.append(f"{n}. {asset.title}: looks like {cut[2]} x {cut[3]} frames of {cut[0]}x{cut[1]}px ({'a guess: check it' if isinstance(known, int) else 'its source states that size'})")
        if length:
            notes.append(f"{n}. {asset.title}: {length}")
        cells.append((im, f"{n}. {asset.title}", f"{length + ', ' if length and asset.kind != 'font' else ''}{asset.pack or asset.source}{real_size}"))
        if drawn and im and asset.ref.get("zoomed"):  # its thumbnail says nothing about the size: take the file itself
            try:
                im, size = _open(next(data for name, data in source.fetch(asset, "", "1k").items() if name.endswith(".png")))
                cut = sheets.frame_of(im, sheets.hint(asset))
            except (AssetError, OSError, StopIteration) as e:
                notes.append(f"{n}. {asset.title}: can't show its size in the game ({str(e) or 'no picture in it'})")
                im = None
        if drawn and im and {"ttf", "otf"} & set(asset.formats):
            try:
                small[len(cells) - 1] = _font_at(source.thumb(asset), drawn)
            except (AssetError, OSError, ValueError) as e:
                notes.append(f"{n}. {asset.title}: can't show it {drawn}px high ({e})")
        elif drawn and im:
            small[len(cells) - 1], wrong = _as_drawn(labels.apply(sources.narrowed(asset), labeled), im, size, cut, drawn)
            if wrong:
                notes.append(f"{n}. {asset.title}: {wrong}")

    if closer and not few and any(a.kind == "model" for _, a in items):
        notes.append("Which of these models have a skeleton, clips or parts is only said for up to 4 at a time: look at the ones you like again.")
    if few:
        models = [(source, asset) for source, asset in items if asset.kind == "model" and {"glb", "gltf"} & set(asset.formats)]
        backs = _backs(models)
        for n, (source, asset) in enumerate(items, 1):
            if (source, asset) in models:
                cells += [(im, f"{n}. {asset.title}"[:22] + where, what) for im, where, what in _seen_from(asset, source, backs.get(asset.id))]
    # A few sheets get twice the room: what is on them is small.
    cell, columns = (CELL * 2, 2) if len(cells) <= 4 and items and all(a.kind in ("sprite", "tileset", "ui") for _, a in items) else (CELL, COLUMNS)
    rows, high = (len(cells) + columns - 1) // columns, cell + LABEL + (max([drawn, *(t.height for t in small.values() if t)]) + 8 if drawn else 0)
    out = Image.new("RGB", (min(len(cells), columns) * (cell + 8), rows * (high + 8)), "#3a3d42")
    draw, font = ImageDraw.Draw(out), ImageFont.load_default(13)
    for i, (im, top, bottom) in enumerate(cells):
        x, y = i % columns * (cell + 8) + 4, i // columns * (high + 8) + 4
        if top == "YOUR GAME":
            draw.rectangle((x - 3, y - 3, x + cell + 2, y + high), outline="#ffd24a", width=2)
        if im is None:
            draw.text((x + 80, y + 120), "no preview", fill="#999", font=font)
        else:
            im = _fit(im, cell)
            out.paste(im, (x + (cell - im.width) // 2, y + (cell - im.height) // 2), im)
        draw.text((x, y + cell + 1), top[:36], fill="white", font=font)
        draw.text((x, y + cell + 16), bottom[:40], fill="#b8bec8", font=font)
        if tiny := small.get(i):
            tiny = tiny.crop((0, 0, min(tiny.width, cell), tiny.height))
            out.paste(tiny, (x, y + cell + LABEL + 4), tiny)
    buffer = io.BytesIO()
    out.save(buffer, "PNG")
    return buffer.getvalue(), notes


def _rooms(shown, take, swap):
    """What goes where among pieces that join up. -> (sample rooms built from them, {number: its open sides}, notes)"""
    pictures = {n: take(numbers) for n, numbers in shown}
    shapes, wall, other = joins.read(pictures, swap)
    if joins.mixed(pictures, wall, other):
        apart = [g for g in joins.split(pictures) if len(g) > 3]
        return None, dict.fromkeys(pictures, ""), [
            "These pieces have more than two materials on their borders, so they look like two sets in one, like a floor and a wall, and no rooms were built. LOOK at the numbers below and name one set."
            + (" By their colors these belong together: " + " and ".join(f"pieces='{', '.join(map(str, g))}'" for g in apart) + "." if len(apart) > 1 else "")]
    rooms, missing = joins.sample(pictures, shapes, wall)
    colors = ["see-through" if joins.see_through(c) else "#" + "".join(f"{round(v):02x}" for v in c) for c in (wall, other)]
    notes = [f"What goes on into the next piece is {colors[0]}, and it ends in {colors[1]}. The wrong way round? joins='swap'.",
             "Open sides and corners, and the pieces for them. n+w: it ends above and on the left. se: only the corner below right is open. all: it goes on everywhere.",
             json.dumps({key or "all": numbers for key, numbers in sorted(shapes.items(), key=lambda s: (s[0].count("+"), s[0]))}),
             "To choose a piece: a side is open when the neighbor there is no wall. A corner counts only when both sides beside it go on. No piece for that? Take one with the same open sides and no other corner open.",
             "The rooms on top are built that way from these pieces: LOOK whether the lines go on from piece to piece. Read from the borders, so a stray piece gets a wrong place: leave it out of pieces."]
    if "" in missing:
        notes.append(f"No piece is wall on every side: fill those places with {colors[0]}.")
    if others := [m for m in missing if m]:
        notes.append("The rooms also needed, and these pieces don't have (outlined in red): " + ", ".join(others) + ".")
    return rooms, {n: key or "all" for key, numbers in shapes.items() for n in numbers}, notes


def _png(im):
    im.save(data := io.BytesIO(), "PNG")
    return data.getvalue()


def _zoomed(im, title, cut):
    """A part of a big picture, as large as it can be read. -> (png bytes, notes)"""
    m = re.fullmatch(r"zoom (\d{1,5}),(\d{1,5}) (\d{1,5}),(\d{1,5})", " ".join(cut.lower().split()))
    left, top, right, bottom = map(int, m.groups()) if m else (0, 0, 0, 0)
    right, bottom = min(right, im.width), min(bottom, im.height)
    if right - left < 1 or bottom - top < 1:
        raise AssetError(f"zoom takes two corners inside the picture of {im.width}x{im.height}px, like zoom 0,0 {im.width // 2},{im.height // 2}.")
    im = im.crop((left, top, right, bottom))
    big, most = max(im.size), 1500
    im = im.resize((im.width * (most // big), im.height * (most // big)), Image.NEAREST) if big * 2 <= most else im
    im.thumbnail((most, most))
    out = Image.new("RGB", im.size, "#3a3d42")
    out.paste(im, (0, 0), im)
    return _png(out), [f"{title}: from {left},{top} to {right},{bottom}, {im.width / (right - left):.2g} times its size. A point here divided by that, plus {left},{top}, is its place in the picture."]


ACROSS, HIGH = 40, 1600  # how many places fit side by side with a number that can be read, and how high the picture gets


def _laid(found, take, text):
    """Pieces laid out the way the game would, from rows of numbers. -> (png bytes, notes)"""
    rows = [[0 if w in ("0", ".", "_") else w for w in row.replace(",", " ").split()] for row in re.split(r"[/\n]", text) if row.strip()]
    if not rows or any(w and not (str(w).isdigit() and int(w) in found) for row in rows for w in row):
        raise AssetError("pieces with / lays them out: rows of piece numbers, 0 for nothing there, like '1 2 3 / 4 0 5 / 6 7 8'.")
    rows = [[int(w) for w in row] for row in rows]
    across, used = max(map(len, rows)), sorted({n for row in rows for n in row if n})
    if not used or across > 40 or len(rows) > 40:
        raise AssetError("A layout holds 1 to 40 pieces across and 1 to 40 rows.")
    pictures = {n: take([n]) for n in used}
    if len({p.size for p in pictures.values()}) > 1:
        raise AssetError("A layout needs pieces of one size: cut the sheet on its grid, like 16x16.")
    width, height = pictures[used[0]].size
    scale = min(1200 / (across * width), 640 / (len(rows) * height))
    scale = int(scale) if scale >= 1 else scale
    w, h = max(1, int(width * scale)), max(1, int(height * scale))
    room = Image.new("RGB", (across * w, len(rows) * h), "#3a3d42")
    for y, row in enumerate(rows):
        for x, n in enumerate(row):
            if n:
                piece = pictures[n].resize((w, h), Image.NEAREST if scale >= 1 else Image.BOX)
                room.paste(piece, (x * w, y * h), piece)
    marked = room.copy()
    draw, font = ImageDraw.Draw(marked), ImageFont.load_default(max(9, min(16, w // 3)))
    bad = [(y, x, side) for y, x, side, much in joins.seams(pictures, rows) if much > 0.3]
    for y, x, side in bad:
        draw.line(((x + 1) * w, y * h, (x + 1) * w, (y + 1) * h) if side == "e" else (x * w, (y + 1) * h, (x + 1) * w, (y + 1) * h), fill="#ff2d44", width=3)
    for y, row in enumerate(rows):
        for x, n in enumerate(row):
            if n:
                draw.text((x * w + 2, y * h + 1), str(n), fill="#ffe45e", stroke_width=1, stroke_fill="black", font=font)
    out = Image.new("RGB", (room.width, room.height * 2 + 8), "#3a3d42")
    out.paste(room, (0, 0))
    out.paste(marked, (0, room.height + 8))
    pairs = list(dict.fromkeys(f"{rows[y][x]} {'right of it' if side == 'e' else 'below it'} {rows[y][x + 1] if side == 'e' else rows[y + 1][x]}" for y, x, side in bad))
    return _png(out), ["Laid out as asked, and once more with the numbers. LOOK at the bends and doorways first.",
                       "Nowhere do the colors jump between two neighbors." if not bad else
                       "Red lines: the colors jump there. Right where two things meet, like a wall and a floor, wrong inside one wall: " + ", ".join(pairs[:20]) + (f" and {len(pairs) - 20} more" if len(pairs) > 20 else "") + "."]


def _in_place(found, take, across, wanted, notes):
    """The sheet as it is, with a number on each piece: neighbors stay together and its own labels can be read."""
    left, top, right, bottom = found[wanted[0]]
    cell = max(36, min(160, 1280 // across))
    high = max(1, round(cell * (bottom - top) / (right - left)))
    first, last = (wanted[0] - 1) // across, (wanted[-1] - 1) // across
    rows = min(last - first + 1, max(1, HIGH // high))
    shown = [n for n in wanted if (n - 1) // across < first + rows]
    notes.append("The sheet as it is, with the numbers on it. Words in it are its own labels, no pieces.")
    if len(shown) < len(wanted):
        notes.append(f"Shown: up to number {shown[-1]}. For the next rows: pieces='{wanted[len(shown)]}-{wanted[-1]}'.")
    out = Image.new("RGB", (across * cell, rows * high), "#3a3d42")
    draw, font = ImageDraw.Draw(out), ImageFont.load_default(max(10, min(14, cell // 5)))
    for n in shown:
        x, y, piece = (n - 1) % across * cell, ((n - 1) // across - first) * high, take([n])
        piece = piece.resize((cell, high), Image.NEAREST if piece.width <= cell else Image.LANCZOS)
        out.paste(piece, (x, y), piece)
    for n in shown:
        x, y = (n - 1) % across * cell, ((n - 1) // across - first) * high
        draw.rectangle((x, y, x + cell - 1, y + high - 1), outline="#8a5fc0")
        draw.text((x + 2, y), str(n), fill="#ffe45e", stroke_width=1, stroke_fill="black", font=font)
    return _png(out), notes


def cut_up(source, asset, cut, pieces="", join=""):
    """The pieces a sheet falls into, each with its number under it. join: also which goes where, 'sides' or 'swap'. -> (png bytes, notes)"""
    if asset.kind not in ("sprite", "tileset", "ui", "background"):
        raise AssetError(f"Only a picture can be cut, and this is a {asset.kind}.")
    files = play.from_gif(source.fetch(asset, "", "1k"))
    im, own = sheets.picture_in(files), sheets.stated(files)
    known = own[0] if own else sheets.hint(asset)
    if cut.strip().lower().startswith("zoom"):
        return _zoomed(im, asset.title, cut)
    uneven, names = None, []
    if " ".join(cut.lower().split()) == "frames" and (uneven := sheets.by_list(files, im.size)) and uneven[0]:
        cut, names = uneven[:2]
    found, take = sheets.cut_up(im, cut, known)
    if "/" in pieces:
        if join:
            raise AssetError("Rows of pieces show your own layout, joins builds one: give one of the two.")
        png, notes = _laid(found, take, pieces)
        return png, [asset.title + ":", *notes]
    wanted = sheets.chosen(found, pieces)
    shown = list(wanted.items())[:PIECES]
    sizes = sorted({(b[2] - b[0], b[3] - b[1]) for b in found.values()})
    notes = [f"{asset.title}: {im.width}x{im.height}px, {len(found)} pieces" + (f" of {sizes[0][0]}x{sizes[0][1]}px" if len(sizes) == 1 else f", {sizes[0][0]}x{sizes[0][1]} to {sizes[-1][0]}x{sizes[-1][1]}px")]
    if uneven:
        notes.append((f"Cut by the frame list that comes with it: {len(names)} frames" + (", " + ", ".join(f"{n} {name}" for n, name in enumerate(names[:60], 1) if name) + (", ..." if len(names) > 60 else "") if any(names) else "") + "." if names else
                      "A frame list comes with it that doesn't fit this picture, so the size is a guess.")
                     + (f" WATCH OUT: {uneven[2]} frames in the list lie outside this picture, so it can belong to another version of the sheet: check the others by eye." if uneven[2] else ""))
    if cut.strip().lower() == "drawings" and (bits := sheets.specks(found)):
        notes.append("Probably loose bits of the drawing beside them, not things of their own: " + ", ".join(f"{n} (of {near})" for n, near in list(bits.items())[:20])
                     + (", ..." if len(bits) > 20 else "") + f". Leave them out, or join them: pieces='{next(iter(bits.values()))}+{next(iter(bits))}'.")
    across = sheets.columns_of(im, cut, known)
    if across and own and next(iter(sizes)) == tuple(own[0]) and len(sizes) == 1:
        rows = {}
        for x, y, name in own[1]:
            rows.setdefault(re.sub(r"[ _.-]?\d+(?:\.\w+)?$", "", name) or "all", []).append(y // own[0][1] * across + x // own[0][0] + 1)
        notes.append("The frame list that comes with it names them: " + "; ".join(f"{name}: {', '.join(map(str, numbers)) if len(numbers) < 3 or numbers != list(range(numbers[0], numbers[0] + len(numbers))) else f'{numbers[0]}-{numbers[-1]}'}" for name, numbers in list(rows.items())[:20]))
    if across:
        notes.append(f"{across} places in a row, and empty ones have a number too: the piece in row r, column c (both from 1) is number (r - 1) x {across} + c.")
        if across <= ACROSS and not join and re.fullmatch(r"|\d+\s*-\s*\d+", pieces.strip()):
            return _in_place(found, take, across, list(wanted), notes)
    if len(shown) < len(wanted):
        notes.append(f"Shown: {len(shown)} of {len(wanted)}. For the next ones: pieces='{list(wanted)[PIECES]}-{max(wanted)}'.")
    rooms, sides, more = _rooms(list(wanted.items()), take, join == "swap") if join else (None, {}, [])
    notes += more
    columns = min(len(shown), max(8, math.ceil(math.sqrt(len(shown) * 1.5))))
    cell, line = max(32, min(160, 1280 // columns)), 34 if join else 20
    top = rooms.height + 8 if rooms else 0
    out = Image.new("RGB", (max(columns * (cell + 6), rooms.width if rooms else 0), top + math.ceil(len(shown) / columns) * (cell + line)), "#3a3d42")
    if rooms:
        out.paste(rooms, (0, 0))
    draw, font = ImageDraw.Draw(out), ImageFont.load_default(12)
    for i, (n, numbers) in enumerate(shown):
        x, y, piece = i % columns * (cell + 6) + 3, top + i // columns * (cell + line) + 3, take(numbers)
        big = max(piece.size)
        size = [max(1, side * (cell // big) if big <= cell else round(side * cell / big)) for side in piece.size]
        piece = piece.resize(size, Image.NEAREST if big <= cell else Image.LANCZOS)
        draw.rectangle((x - 1, y - 1, x + cell, y + cell), outline="#565b63")
        out.paste(piece, (x + (cell - piece.width) // 2, y + (cell - piece.height) // 2), piece)
        draw.text((x, y + cell + 1), "+".join(map(str, numbers)), fill="white", font=font)
        if join:
            draw.text((x, y + cell + 15), sides[n], fill="#b8bec8", font=font)
    return _png(out), notes
