# Which change would bring this scene under budget?

With the editor panel on, ask for a breakdown even when there is no warning.
The report reads the models without changing the scene, project files or credits.

```python
project_style(project=..., draw_budget=400)
scene_look(project=..., budget=True, picture=False)
```

For 13 identical sets of 40 books, the estimate looks like this.

```text
  Draws: 520 / 400 (120 over)
  books · 13 × 40 parts · 520 draws · 6,240 triangles
  books · instance 13 compatible static copies together (same triangles): save up to 480 draws → 40 (360 to spare).
```

Here each book has 12 triangles. All 6,240 triangles still need drawing. To reduce
draws this far, each part must share geometry and material across all 13 sets.
On a large level, [batch nearby sets together](web-instancing.md) so offscreen
areas can be skipped. Each extra batch adds another 40 draws when in view.

## Choose the limits

- By default, the short warning appears above 600 estimated draws or 2,000,000
  triangles per pass. Exactly at either limit there is no warning for that metric.
- Set either `draw_budget` or `triangle_budget` in `project_style`. Omit one to keep
  it. Read the overrides with `project_style(project=...)` and the effective limits
  with `scene_look(project=..., budget=True)`.
- Set a limit to zero to restore its default, for example
  `project_style(project=..., draw_budget=0)`. The `max_triangles` search filter
  still applies separately to individual models.

## Read the alternatives

The report starts with the original models for the slots the editor identified,
all visible in one pass. It uses slot counts even beyond the displayed rows.
A partial report says how many objects in the editor’s result were left out.
For example, if 26 draws are identified and a camera, light and ground plane
have no slot, the report shows “3 things not counted” and “at most 574 to spare”
against a 600-draw budget. Uncounted objects could use some or all of that margin.
If the known draws already exceed the limit by 20, it reports “at least 20 over”.

The same bounds apply to triangles and proposed changes. Older panels may
truncate their results. With `find`, the editor reports only matching objects,
so the omitted count excludes objects outside the filter. Partial reports
avoid claiming how many LOD switches would bring the whole scene under budget.

Each alternative starts from the same totals. Compare the savings within each
metric, largest first. Adding two options for the same copies can double count
the same work.

- **Draws.** The report considers repeated static GLBs for instancing and checks
  existing copies made by `asset_atlas`, including joined meshes. An atlas only
  appears as a saving if the copy actually has fewer parts.
- **Triangles.** For each existing level from `asset_lod`, the report counts the
  triangles in the file. The maximum saving assumes every copy switches. For
  example, if the scene is 150 triangles over and a level saves 96 per copy,
  at least two copies must switch. Check how many are far enough away.
  If you ran a visual check, the report shows its saved result. Inspect a
  flagged level before using it, even when it offers the largest saving.

If the original has changed since placement, the report counts the current
model and skips its generated copies because they may lack those edits.
Missing, edited or unreadable alternatives are also skipped. The editor may already
be batching or using an atlas or LOD. Visibility and shadow passes also affect
the runtime cost. Check the engine profiler before changing the art.
