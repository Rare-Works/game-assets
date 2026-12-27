"""Optional visual checks on the final GLB bytes, before replacing the project's LOD set."""
import io
import json
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from . import AssetError, convert, glb, lod

# At 512 px, allow two pixels of boundary motion and ignore isolated specks.
OUTLINE = .02
PATCH = 20  # changed pixels in a 9 by 9 window


@dataclass
class Check:
    status: str
    reason: str
    picture: bytes | None = None


def _measure(original, copy):
    a, b = [im.getchannel("A").point(lambda x: 255 if x >= 128 else 0) for im in (original, copy)]
    if not a.getbbox() or not b.getbbox():
        raise AssetError("Blender returned an empty view.")
    both = ImageChops.darker(a, b)
    union = ImageChops.lighter(a, b)
    outline = 1 - both.histogram()[255] / union.histogram()[255]

    # A pixel is suspect if a channel is far outside the original neighbourhood's
    # range. Exclude the silhouette itself so a moving edge doesn't count twice.
    source, target = original.convert("RGB"), copy.convert("RGB")
    darker = ImageChops.subtract(source.filter(ImageFilter.MinFilter(5)), target)
    lighter = ImageChops.subtract(target, source.filter(ImageFilter.MaxFilter(5)))
    red, green, blue = ImageChops.lighter(darker, lighter).split()
    change = ImageChops.lighter(red, ImageChops.lighter(green, blue)).point(lambda x: 255 if x >= 80 else 0)
    interior = ImageChops.darker(change, both.filter(ImageFilter.MinFilter(5)))
    density = interior.filter(ImageFilter.BoxBlur(4))
    peak = density.getextrema()[1]
    # Use one actual maximum, even if several distant patches tie.
    index = density.tobytes().index(peak)
    return outline, round(peak * 81 / 255), (index % density.width, index // density.width)


def _picture(original, copy, title, focus):
    sheet = Image.new("RGB", (880 if focus else 524, 308), "#202731")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(16)
    draw.text((10, 9), title, font=font, fill="white")
    for i, image in enumerate((original, copy)):
        x = i * 264
        tile = image.resize((256, 256), Image.Resampling.LANCZOS)
        sheet.paste(tile, (x, 43), tile)
        if focus:
            left, top = (min(max(v - 32, 0), 448) for v in focus)
            box = (left, top, left + 64, top + 64)
            zoom = image.crop(box).resize((168, 168))
            sheet.paste(zoom, (532 + i * 174, 87), zoom)
            draw.rectangle((x + left // 2, 43 + top // 2, x + left // 2 + 32, 75 + top // 2), outline="#ffcc58", width=2)
    out = io.BytesIO()
    sheet.save(out, format="PNG")
    return out.getvalue()


def _views(job, why):
    path = Path(job["out"])
    if not path.is_file():
        raise AssetError(f"Blender could not finish the views ({why}).")
    labels = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(labels, list) or len(labels) != (6 if job["animated"] else 3)
            or not all(isinstance(label, str) for label in labels) or len(set(labels)) != len(labels)):
        raise AssetError("Blender returned incomplete views.")
    views = {}
    for i, label in enumerate(labels):
        frame = Path(f"{path}-{i}.png")
        if not frame.is_file():
            raise AssetError("Blender did not finish every view.")
        with Image.open(frame) as im:
            if im.size != (512, 512) or "A" not in im.getbands():
                raise AssetError("Expected 512 px views with transparency.")
            views[label] = im.convert("RGBA")
    return views


def _compare(original, copy, ratio):
    if original.keys() != copy.keys():
        raise AssetError("The camera or pose labels do not match.")
    measures = {key: _measure(image, copy[key]) for key, image in original.items()}
    edge = max(measures, key=lambda k: measures[k][0])
    color = max(measures, key=lambda k: measures[k][1])
    outline = measures[edge][0]
    _, pixels, focus = measures[color]
    reasons = []
    if outline >= OUTLINE:
        reasons.append("silhouette changed")
    if pixels >= PATCH:
        reasons.append("local color changed (possible exposed surface or paint crossing a boundary)")
    status = "flagged" if reasons else "checked"
    detail = ", ".join(reasons) or "no large changes detected"
    reason = (f"{detail}. Across {len(measures)} views, largest silhouette difference {outline:.2%} ({edge}), "
              f"largest color patch {pixels}/81 pixels ({color}).")
    key = color if pixels >= PATCH else edge
    title = f"Original    /    ratio {ratio:g}    /    {key}"
    return Check(status, reason, _picture(original[key], copy[key], title, focus if pixels >= PATCH else None))


def check(source, candidates):
    """Render the original once per batch. A failed view must never count as a pass."""
    exe = convert.blender()
    if not exe:
        return [Check("unchecked", "Blender was not found.")] * len(candidates)
    try:
        with TemporaryDirectory(prefix="game-assets-check-") as tmp:
            jobs = []
            for i, data in enumerate([source, *(result for result, _ in candidates)]):
                model = Path(tmp).resolve() / f"{i}.glb"
                model.write_bytes(data)
                jobs.append({"model": str(model), "out": str(model.with_suffix(".json")),
                             "animated": bool(glb.document(data).get("animations"))})
            why = convert.run(exe, "blender_lod.py", jobs, tmp)
            original = _views(jobs[0], why)
            results = []
            for job, (_, level) in zip(jobs[1:], candidates, strict=True):
                try:
                    results.append(_compare(original, _views(job, why), level["ratio"]))
                except (AssetError, OSError, ValueError) as error:
                    results.append(Check("unchecked", str(error)))
            return results
    except (AssetError, OSError, ValueError) as error:
        return [Check("unchecked", str(error))] * len(candidates)


class Review:
    def __init__(self, retry):
        self.retry = retry
        self.notes = []
        self.pictures = []

    def record(self, level, result):
        level["quality"] = result.status
        self.notes.append(f"Ratio {level['ratio']:g} ({level['triangles']:,} triangles) {result.status}: {result.reason}")
        if result.picture:
            self.pictures.append(result.picture)

    def _replacement(self, source, level, target, limit):
        try:
            data, _, after = lod.simplify(source, target)
        except AssetError as error:
            self.notes.append(f"Retry at {target:g} failed. {error}")
            return None
        if not level["triangles"] < after < limit:
            self.notes.append(f"Rejected retry at {target:g} ({after:,} triangles, no distinct intermediate level).")
            return None
        candidate = level | {"ratio": target, "bytes": len(data), "triangles": after}
        [result] = check(source, [(data, candidate)])
        self.record(candidate, result)
        if result.status != "checked":
            self.notes.append(f"Rejected retry at {target:g} ({result.status}).")
            return None
        return data, candidate

    def apply(self, source, copies):
        """Keep a flagged export unless a checked replacement fits between adjacent levels."""
        recommended = None
        for i, result in enumerate(check(source, copies)):
            _, level = copies[i]
            ratio = level["ratio"]
            self.record(level, result)
            if result.status == "checked":
                recommended = ratio
            if result.status != "flagged":
                continue
            upper = copies[i - 1][1]["ratio"] if i else 1
            target = (ratio + upper) / 2
            if self.retry and ratio < target < upper:
                limit = copies[i - 1][1]["triangles"] if i else level["original_triangles"]
                replacement = self._replacement(source, level, target, limit)
                if replacement:
                    copies[i] = replacement
                    recommended = target
                    self.notes.append(f"Used checked ratio {target:g} in place of {ratio:g}.")
                    continue
            advice = f"Prefer checked ratio {recommended:g}." if recommended else "Prefer the original."
            if not self.retry and ratio < target < upper:
                advice += f" Try ratio {target:g} with quality_check=True."
            self.notes.append(f"Kept flagged ratio {ratio:g} for review. {advice}")
