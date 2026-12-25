"""Checks the shared labels in game_assets/labels/ against the art itself.
  uv run python -m scripts.check_labels                  every id must still be found at its source; lists the ones that are gone
  uv run python -m scripts.check_labels --sheets DIR --base REF
                                                          preview sheets of what the labels added or changed since REF (a branch or commit),
                                                          one per id: a reviewer looks at them before merging
CI runs the first on pull requests that touch the labels and once a week, and the second on pull requests."""
import argparse
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from game_assets import AssetError, labels, preview, sources


def files():
    return {p.name: json.loads(p.read_text(encoding="utf-8")) for p in sorted(labels.SHARED.glob("*.json"))}


# What the sources say when art is really gone. Any other failure (a timeout, a rate limit, a server error) proves nothing.
GONE = re.compile(r"^(?:Unknown |Not a |The mirror no longer has )|^Download failed: .*\b(?:404|410)\b"
                  r"| has no (?:asset|texture or HDRI) called |^No \S+ in \S+:")


def is_pack(some_id, asset):
    """A pack, also one that is listed as an asset itself (an OpenGameArt entry): its files are checked too."""
    return asset is None or "entry" in asset.ref and "files" not in asset.ref


def gone(some_id):
    """Why the id can't be found any more; 'could not check: ...' when that is unknown; '' when it is there."""
    try:
        asset = sources.labelable(some_id)
        if is_pack(some_id, asset) and not sources.in_pack(some_id):
            return "the pack is empty"
        return ""
    except AssetError as e:
        return str(e) if GONE.search(str(e)) else f"could not check: {e}"
    except Exception as e:  # noqa: BLE001 - a source that can't be reached right now is not a reason to drop a label
        return f"could not check: {e}"


def changed(base):
    """{id: labels} added or changed since base."""
    out = {}
    for name, entries in files().items():
        try:
            old = json.loads(subprocess.run(["git", "show", f"{base}:game_assets/labels/{name}"], capture_output=True, text=True, check=True).stdout)
        except subprocess.CalledProcessError:
            old = {}
        out |= {i: e for i, e in entries.items() if old.get(i) != e}
    return out


def pictures(some_id):
    """Up to 16 [(source, asset)] the labels on the id cover."""
    asset = sources.labelable(some_id)
    if not is_pack(some_id, asset):
        return [sources.find(some_id)]
    inside = [a for a in sources.in_pack(some_id) if a.kind in (*labels.PICTURES, "model")]  # fonts too: the sheet shows a sample
    return [sources.find(a.id) for a in inside[:16]]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sheets", type=Path)
    parser.add_argument("--base", default="origin/main")
    args = parser.parse_args()
    if args.sheets:
        args.sheets.mkdir(parents=True, exist_ok=True)
        lines, blind = [], 0
        for n, (i, entry) in enumerate(sorted(changed(args.base).items()), 1):
            name = f"{n:02d}.png"
            try:
                items = pictures(i)
                png, notes = preview.sheet(items)
                (args.sheets / name).write_bytes(png)
                if len(notes) >= len(items):  # not one picture to look at
                    blind += 1
                    lines.append(f"- **{name}: `{i}` has no picture to check** ({'; '.join(notes)})")
                else:
                    lines.append(f"- {name}: `{i}` labeled {json.dumps(entry)}" + (f" (missing: {'; '.join(notes)})" if notes else ""))
            except Exception as e:  # noqa: BLE001 - any failure leaves the reviewer nothing to look at
                blind += 1
                lines.append(f"- **`{i}`: no sheet** ({e})")
        print("\n".join(lines) or "No labels were added or changed.")
        if blind:
            print(f"\n{blind} label(s) can't be checked from here: a maintainer must make their sheet locally "
                  "(`uv run python -m scripts.check_labels --sheets sheets`, with Blender for models) before merging.")
        sys.exit(1 if blind else 0)
    ids = sorted(i for entries in files().values() for i in entries)
    with ThreadPoolExecutor(8) as pool:
        why = dict(zip(ids, pool.map(gone, ids), strict=True))
    missing = {i: w for i, w in why.items() if w and not w.startswith("could not check")}  # only art that is really gone fails
    unsure = {i: w for i, w in why.items() if w.startswith("could not check")}
    for i, w in sorted(missing.items()):
        print(f"- `{i}`: {w}")
    for i, w in sorted(unsure.items()):
        print(f"- `{i}`: {w} (kept)")
    print(f"{len(ids)} labeled ids, {len(missing)} gone.", file=sys.stderr)
    sys.exit(1 if missing else 0)


if __name__ == "__main__":
    main()
