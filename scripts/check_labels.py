"""Checks the shared labels in game_assets/labels/ against the art itself.
  uv run python -m scripts.check_labels                  every id must still be found at its source; lists the ones that are gone
  uv run python -m scripts.check_labels --sheets DIR --base REF
                                                          preview sheets of what the labels added or changed since REF (a branch or commit),
                                                          one per id: a reviewer looks at them before merging
CI runs the first on pull requests that touch the labels and once a week, and the second on pull requests."""
import argparse
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from game_assets import AssetError, labels, preview, sources


def files():
    return {p.name: json.loads(p.read_text(encoding="utf-8")) for p in sorted(labels.SHARED.glob("*.json"))}


def gone(some_id):
    """Why the id can't be found any more, or ''."""
    try:
        if sources.labelable(some_id) is None and not sources.in_pack(some_id):
            return "the pack is empty"
        return ""
    except AssetError as e:
        return str(e)
    except Exception as e:  # a source that can't be reached right now is not a reason to drop a label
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
    if asset is not None:
        return [sources.find(some_id)]
    inside = [a for a in sources.in_pack(some_id) if labels.is_picture(a) or a.kind == "model"]
    return [sources.find(a.id) for a in inside[:16]]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sheets", type=Path)
    parser.add_argument("--base", default="origin/main")
    args = parser.parse_args()
    if args.sheets:
        args.sheets.mkdir(parents=True, exist_ok=True)
        lines = []
        for n, (i, entry) in enumerate(sorted(changed(args.base).items()), 1):
            name = f"{n:02d}.png"
            try:
                png, notes = preview.sheet(pictures(i))
                (args.sheets / name).write_bytes(png)
                lines.append(f"- {name}: `{i}` labeled {json.dumps(entry)}" + (f" ({'; '.join(x for x in notes if x)})" if any(notes) else ""))
            except AssetError as e:
                lines.append(f"- `{i}`: no sheet ({e})")
        print("\n".join(lines) or "No labels were added or changed.")
        return
    ids = sorted(i for entries in files().values() for i in entries)
    with ThreadPoolExecutor(8) as pool:
        why = dict(zip(ids, pool.map(gone, ids), strict=True))
    missing = {i: w for i, w in why.items() if w and not w.startswith("could not check")}
    unsure = {i: w for i, w in why.items() if w.startswith("could not check")}
    for i, w in sorted(missing.items()):
        print(f"- `{i}`: {w}")
    for i, w in sorted(unsure.items()):
        print(f"- `{i}`: {w} (kept)")
    print(f"{len(ids)} labeled ids, {len(missing)} gone.", file=sys.stderr)
    sys.exit(1 if missing else 0)


if __name__ == "__main__":
    main()
