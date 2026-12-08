---
name: arch-diagram
description: Architecture, data-flow and agent diagrams with real vendor logos (Databricks, Azure, GCP, AWS, Snowflake, AI tools) as PNG, SVG and draw.io. Use for any architecture or pipeline diagram.
---

# Architecture diagrams with real logos

Claude never draws a logo. Every logo comes from the bundled icon pack (`icons/pack.json`, unpacked to a cache on first use): vendor-published architecture icons and open icon sets, used unmodified. `scripts/render.py` takes a YAML spec, places everything on a grid you define (or lets Graphviz place it), and draws the diagram itself with the real icon files embedded.

Paths below are relative to this skill's base directory (shown when the skill loads). Write specs and outputs in the working directory, never inside the skill folder.

## 0. Check tools (once per session)
`which dot rsvg-convert && python3 -c "import yaml, PIL"`
If something is missing: `apt-get install -y graphviz librsvg2-bin` and `pip install pyyaml pillow` (add `--break-system-packages` if pip refuses). Without rsvg-convert, render with `--formats svg,drawio`.

## 1. Understand the architecture from its real source
Read the actual source before drawing: the repo, design doc, trace or existing diagram. A diagram is only as informative as what goes into it.
- Pull out the components, what each one does, what flows between them (with direction), the boundaries (cloud account, workspace, VPC, layers), the main path a reader should follow, and any facts worth showing (latency, counts, versions).
- If the system has checks or controls (callbacks, guards, validations), capture for each one what it does and what failure it stops.
- Never invent a component, tool or service that isn't in the source. If the source is only a short description, draw just what it says and list your assumptions in one line.
Ask at most 3 questions, and only for gaps that change the picture (which cloud, which flow to highlight).

## 2. Map every component to an icon key, in one call
`python3 scripts/find_icon.py "azure data factory" "unity catalog" lakebase "vector search" ...`
- `ok`: real logo.
- `MISSING -> x + badge`: no logo in the pack yet. The renderer uses the stand-in automatically (e.g. Postgres logo with a Databricks badge for Lakebase). Keep the real key in the spec so it switches to the real logo once one is added.
- No match: use the closest `generic.*` icon (`find_icon.py --list generic`) and note it as missing in the report to the user.
- Never use one vendor's logo for another vendor's product.
- Use the cloud's own service icon over the generic brand: `azure.adls_gen2`, not `azure.azure`.
- `find_icon.py --list gcp` lists a group; `--missing` lists all known gaps.

## 3. Write the spec
Full format: `references/spec.md`. Worked examples:
- `examples/agentic_control_tower_runtime.yaml`: grid + cards, the default style for explainers and slides.
- `examples/agentic_control_tower_ingestion.yaml`: grid, one script fanning out to many services, nested folders.
- `examples/control_tower_databricks.yaml`: graph layout, medallion layers.
- `examples/capstone_agentic_gcp.yaml`: graph layout, LinkedIn preset.

Defaults unless the user says otherwise: `preset: deck`, `theme: light`. Use `preset: linkedin` for LinkedIn posts and `readme` for GitHub.

**Pick the layout:**
- `layout: grid` with card nodes (the default for slides, posts and design docs, up to ~20 components). Give each node `at: [col, row]` (and `span` if it should stretch). Lay components out left→right in the order the request flows. Every card has a `label` and a `desc` that says what the component does in the reader's terms.
- `layout: graph` (the default when `layout` is unset) with icon nodes, for big systems or when exact placement doesn't matter. Graphviz places and routes.

**Carry the information, not just the boxes:**
- `roles:` colour-codes what each component is (e.g. code that decides / model / cloud service / what it stops). Set `role:` on nodes. A key appears at the bottom.
- `steps:` is a numbered walk-through. Each step takes `title` (the hook or actor), `text` (what happens), and `stops` (the failure it prevents, shown in red) or `note` (an outcome, shown in bold). Put `step:` on the arrow it travels on, and `steps: [3, 5, 7]` on a component where steps happen inside it.
- Use `subtitle` for run facts (latency, calls, counts) and `byline` for author · project.
- In `{...}` inline YAML, quote any value that contains a comma or a colon, or the text gets cut. The renderer warns about unknown keys, which is the symptom.

**General:**
- Graph layout: node labels are 1–3 words; detail goes in `sublabel`.
- Group styles carry meaning: vendor style for cloud and platform boundaries, `bronze/silver/gold` for medallion layers, `zone` for logical layers, `boundary` for VPC/app/cluster.
- Use `emphasis: true` on one or two hero components only.
- Show a flow's order with `step` on edges plus a `steps:` legend. Use `style: dashed` for async, scheduled or optional paths.
- Use a group-to-node edge (`from: sources`) instead of an arrow from every member.
- Aim for at most ~25 nodes. Split bigger systems into two diagrams, e.g. ingestion and query path.
- For a series (e.g. two slides), use the same preset, theme and node ids.

## 4. Render
`python3 scripts/render.py spec.yaml --out-dir out`
Optional flags: `--theme dark`, `--preset linkedin`, `--formats svg,png,drawio`, `--png-scale 2`, `--name file_base`.
The script prints a report (also saved as `out/<name>.report.json`).

## 5. Review the PNG before delivering
Open the PNG with Read and check:
1. `unknown_icon_keys` is empty. Fix typos using the suggestions.
2. `warnings` has no `unknown key(s)` lines. If it does, quote the value that contains a comma or colon.
3. `effective_label_px` is ≥ 10. If lower: grid → narrower cards (`card_width`), fewer columns or a split; graph → switch direction, tighten `spacing`, drop or merge nodes, or split the diagram.
4. Information check: every component in the source is on the diagram, and nothing on the diagram is missing from the source.
5. Every arrow ends at an icon or card edge, and no arrow runs through a label.
6. No label pills overlap (see `warnings`).
7. The main path reads left→right (LR) or top→bottom (TB).
8. No large dead areas.
Fix through the spec (see "Layout levers" in `references/spec.md`) and re-render. Stop after 3 rounds and deliver the best version, naming any blemish left.

## 6. Deliver
Send the PNG with SendUserFile (`display: render`), then the SVG and `.drawio` (`display: attach`) in the same call or right after.
- PNG: slides and posts.
- SVG: scalable, for docs and READMEs.
- `.drawio`: editable in draw.io / diagrams.net, with icons embedded.
Add one line of context; don't describe the diagram back in prose.
Then, if any icon was missing or unknown, give a table:

| Component | Icon key | Shown as now |
|---|---|---|

Ask the user to send the real icon as SVG (best) or a transparent PNG of at least 256 px. The vendors' official architecture-icon pages are the best source. Microsoft's icon download page is blocked from this workspace, so the user has to fetch Azure icons themselves.

## 7. When the user sends an icon
`python3 scripts/add_icon.py databricks.lakebase /path/to/file.svg --label "Lakebase" --aliases "lakebase postgres"`
This writes to `./arch-icons-local/`. render.py and find_icon.py pick it up at once (or set `ARCH_ICONS_LOCAL=/path`). Re-render and deliver the updated files.
For a one-off logo that shouldn't join the library (a client's own logo), use `icon: file:/path/logo.svg` in the spec instead.

## 8. Update the icon library
The installed skill is read-only. Added icons live only in this session until they are saved back.
Source of truth: GitHub `vikassingh0593/skills`, folder `skills/arch-diagram/`, with ready-to-upload builds in `dist/<name>.zip`.
When icons were added and the user asks to update the library (or at the end of the session, offer once):
1. If the repo can be attached to this session with push access: clone it, then run
   `python3 scripts/package_skill.py --out arch-diagram.skill --write-pack <repo>/skills/arch-diagram/icons/pack.json`
   then `python3 <repo>/tools/build.py arch-diagram` to refresh `dist/arch-diagram.zip`. Commit on a new branch, push, and open a PR that lists the icons added.
2. Otherwise run `python3 scripts/package_skill.py --out arch-diagram.skill`.
Either way, send `arch-diagram.skill` with SendUserFile and say the user can download it, or save it as a skill from the file card if their organization allows it. Bundle several icons into one update rather than one file per icon.

## Pack contents
About 250 icons, plus 24 known gaps that use stand-ins:
- `databricks.*`: platform, Delta Lake, Unity Catalog, MLflow, Spark; product features (Lakebase, Lakeflow, SQL, Serving, Vector Search, Apps, Genie...) are stand-ins with a Databricks badge.
- `azure.*`: official Microsoft service icons.
- `gcp.*`: Google Cloud product icons, Gemini, ADK.
- `aws.*`: official AWS architecture icons.
- `snowflake.*`
- `tool.*`: Airflow, Kedro, dbt, Kafka, Python, databases, BI, DevOps, SaaS.
- `ai.*`: OpenAI, Claude, LangChain/LangGraph, MCP, A2A, ADK, Hugging Face...
- `generic.*`: Lucide line icons for users, services, files, queues, agents and so on.
Sources per icon are in `icons/pack.json`.
