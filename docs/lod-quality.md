# Checking a lighter model

Start with `asset_lod(project=..., slot="knight", ratio=0.5, quality_check=True)`. The reply gives
the largest outline difference and the strongest local color change, including the camera and pose
for each. The picture puts the original on the left. When a color change triggers a warning, the
two close-ups show the boxed area in the same order. Only the reply contains the pictures.

If a level is flagged, try a higher ratio or add `retry=True`. The retry starts from the original,
halfway between the flagged target and the previous retained target (1 for the original). The new
copy has to pass the check, keep more triangles than the suspect copy and still save triangles
compared with the previous level. The manifest records the target actually used. Check the reported
status before switching models in the game. A failed retry leaves the flagged candidate in the new set.

## What Blender sees

The check reopens the exact GLBs in a temporary directory. The original sets the orthographic
camera for each view. Blender looks from three directions at 12 degrees above horizontal and
uses flat base color for opaque Principled materials to reduce changes caused by shading.
Animated models get two samples, at 45% of an idle clip and 80% of a run or walk when available.
Other clips stand in when necessary. With one clip both samples use that clip. A missing, empty
or mismatched view makes the level unchecked.

At 512 × 512 pixels, either of these changes in any view flags a level.

* At least 2% of the combined foreground appears in only one picture. Alpha of 128 or higher
  counts as foreground.
* In a 9 × 9 patch, at least 20 interior pixels have an RGB channel at least 80 steps outside
  the range of that channel in the original 5 × 5 neighborhood. The two-pixel margin around
  the outline is excluded. This can catch a hole in a helmet even when its outline is unchanged.

These thresholds are heuristics. A warning can come from an intentional change to a small detail.
Small or low-contrast patches, parts hidden by other meshes, shading errors and unsampled frames
can slip through. Check the model in motion at the distance where the game will use it.

## Regression checks

Run `uv run pytest -k lod_quality` for the offline fixtures. Set `GAME_ASSETS_BLENDER` to the
Blender executable to include two animated GLBs. On the painted grid, dropping every other row
preserves each remaining vertex's UV, but interpolation across the missing waist row moves a
two-color boundary. On the skinned grid, both meshes start flat. Only the second pose exposes the
difference in where the joint bends. The [saved close-ups](../tests/lod/README.md) also run in CI
without Blender.

On the [Knight and Skeleton Mage examples](https://github.com/Rare-Works/game-assets/issues/246),
the check caught the Knight's exposed cheek at an experimental error limit of 0.02 and the rear
helmet and hat gaps at 0.03. At the usual 50% target and default error limits, neither character,
the chest nor the decorated barrel triggered warnings. These examples helped set the thresholds.

For a separate painted-boundary experiment, eight two-color grids from 6 × 6 to 48 × 48 used
different UV scales above and below the waist. Each method started with 9,008 triangles across
the eight grids. The reference measurement intersected each triangle edge with the texture's
color boundary. A maximum displacement of at least 1% of model height counted as a defect.

| Method | Triangles retained | Defects | Flagged |
| --- | ---: | ---: | ---: |
| Standard, 50% | 4,498 | 5 | 4 |
| Standard, 75% | 6,749 | 5 | 4 |
| Lock mesh borders, 50% | 4,504 | 1 | 1 |
| Weight both UV channels by 0.5, 50% | 4,500 | 0 | 0 |
| Same UV weights and lock the waist row, 50% | 4,502 | 0 | 0 |

Blender 5.2.2, glTF Transform 4.5.1 and meshoptimizer 1.2.0 produced 9 detections, 2 misses
and 0 false positives among 29 clean exports. Both misses were 1.56% shifts on the 32 × 32 grid.
These are related synthetic examples. The UV methods deserve testing on production textures
and rigs before changing the simplifier. Locking a painted row also requires knowing where it is.

To reproduce the table, run these commands from the checkout with Blender available. The optional
experiment keeps its Node packages, generated GLBs, PNGs and `paint.csv` in a new temporary directory.

```sh
study=$(mktemp -d)
cp scripts/lod_quality/*.* "$study/"
npm install --prefix "$study" @gltf-transform/cli@4.5.1 @gltf-transform/core@4.5.1 @gltf-transform/functions@4.5.1 meshoptimizer@1.2.0 sharp@0.35.6
repo="$PWD"
(cd "$study" && PATH="$study/node_modules/.bin:$PATH" PYTHONPATH="$repo" uv run --project "$repo" python measure.py)
echo "$study"
```
