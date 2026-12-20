# Changelog
Version numbers follow [Semantic Versioning](https://semver.org): while it starts with 0, the middle number goes up for new features and the last one for fixes.

## 0.5.0 - 2026-12-20
### Added
- Filters in `asset_search`: only one look, view or tile size, nothing AI-made, or models up to a number of triangles (#2).
- `project_style` can keep those filters for the whole game. With `no_ai` on, `asset_place` refuses AI-made art too.
- `asset_label`: the agent looks at art that doesn't say what it is and saves what it sees. Every later search on that computer uses it.
- `page` in `asset_search`, so every result can be reached.

### Changed
- Art that doesn't state what you filter by is never left out. It is shown and marked NOT SURE, and the results say how many were left out and why.
- Poly Haven no longer stops at 40 results, and the Smithsonian gives up to 100.
- OpenGameArt packs whose kind was only guessed from the title are found when you search for another kind, like a font.

## 0.4.0 - 2026-12-20
### Added
- "What to ask for" in the README: looks, views, kinds, themes that find a lot, and prompts to copy (#1).
- `asset_choices`: the same list, for when you ask your AI "what can I ask for?".

## 0.3.0 - 2026-12-19
First public version.
