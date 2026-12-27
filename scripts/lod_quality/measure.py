"""Run from this directory with the checkout on PYTHONPATH and gltf-transform on PATH."""
import csv
import subprocess
from pathlib import Path

from game_assets import glb, lod, lod_quality


def displacement(data):
    """Measure the v=0.5 contour independently of the rendered score."""
    doc, blob = glb.split(data)
    prim = doc["meshes"][0]["primitives"][0]
    points = glb._values(doc, blob, prim["attributes"]["POSITION"])
    uv = glb._values(doc, blob, prim["attributes"]["TEXCOORD_0"])
    indices = [i for i, in glb._values(doc, blob, prim["indices"])]
    worst = 0
    for start in range(0, len(indices), 3):
        triangle = indices[start:start + 3]
        for a, b in zip(triangle, triangle[1:] + triangle[:1]):
            u, v = uv[a][1], uv[b][1]
            if u != v and min(u, v) <= .5 <= max(u, v):
                y = points[a][1] + (.5 - u) * (points[b][1] - points[a][1]) / (v - u)
                worst = max(worst, abs(y - .5))
    return worst


with open("paint.csv", "x", newline="", encoding="utf-8") as out:
    table = csv.writer(out)
    table.writerow(["grid", "method", "source_triangles", "export_triangles", "max_shift_percent", "expected", "status", "reason"])
    for n in (6, 8, 10, 12, 16, 24, 32, 48):
        folder = Path(f"grid-{n}")
        folder.mkdir()
        subprocess.run(["node", "../paint.mjs", str(n)], cwd=folder, check=True)
        source = (folder / "source.glb").read_bytes()
        for name, target in [("half", .5), ("retry", .75)]:
            (folder / f"{name}.glb").write_bytes(lod.simplify(source, target)[0])
        subprocess.run([*lod._command(), "simplify", "source.glb", "border.glb", "--ratio", "0.5", "--error", "0.01",
                        "--lock-border", "true"], cwd=folder, check=True)
        methods = ["half", "retry", "border", "uv", "locked"]
        levels = [((folder / f"{name}.glb").read_bytes(), {"ratio": .75 if name == "retry" else .5}) for name in methods]
        for name, (data, _), result in zip(methods, levels, lod_quality.check(source, levels), strict=True):
            shift = displacement(data)
            expected = "flagged" if shift >= .01 else "checked"
            table.writerow([n, name, 2*n*n, sum(glb.triangles(data)), round(100*shift, 4), expected, result.status, result.reason])
            if not result.picture:
                raise RuntimeError(result.reason)
            (folder / f"{name}.png").write_bytes(result.picture)
        out.flush()
