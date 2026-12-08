# skills

Claude skills, one folder each. Sources live in `skills/`, upload-ready builds in `dist/`.

| Skill | What it does | Build |
|---|---|---|
| [arch-diagram](skills/arch-diagram/SKILL.md) | Architecture, data-flow and agent diagrams with real vendor logos (Databricks, Azure, GCP, AWS, Snowflake, AI/agent tools) → PNG, SVG, editable draw.io | [dist/arch-diagram.skill](dist/arch-diagram.skill) |

## Layout

```
skills/<name>/          one skill per folder
  SKILL.md              frontmatter: name (= folder name) + description
  scripts/ references/ examples/ ...   anything the skill uses
dist/<name>.skill       zip of the folder, ready to add to Claude
tools/build.py          validates every skill and rebuilds dist/
```

## Use a skill
Download `dist/<name>.skill` and add it as a skill in Claude. In Claude Code, copy `skills/<name>/` into `~/.claude/skills/`.

## Add or change a skill
1. Create or edit `skills/<kebab-name>/SKILL.md` (and its files).
2. `python3 tools/build.py <kebab-name>` — checks the frontmatter and the 200-file limit, then writes `dist/<kebab-name>.skill`.
3. Add a row to the table above, then commit the source and the build together.

## arch-diagram notes
- Needs Graphviz (`dot`), `rsvg-convert`, PyYAML and Pillow. Claude's cloud workspace has them.
- Icons ship in one file, `skills/arch-diagram/icons/pack.json`, and are unpacked to a cache on first use. Icons added during a session are folded back in with `scripts/package_skill.py --write-pack`.
- Sources and licences: Microsoft Azure architecture icons (via draw.io), AWS architecture icons and brand logos (via Iconify `logos`), Google Cloud product icons (via the `diagrams` package), Simple Icons (CC0), LobeHub icons, Lucide (ISC). Upstream GitHub repos supplied Delta Lake, Unity Catalog, MLflow, A2A and ADK. Each icon's source is recorded in `pack.json`. Vendor logos are trademarks of their owners and are used unmodified to depict their products.
