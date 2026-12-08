# Diagram spec reference (YAML)

One file describes one diagram. Ids are free text without spaces; a node and a group cannot share an id.

```yaml
title: Supply Chain Control Tower          # optional
subtitle: Databricks on Azure              # optional; good place for run facts (latency, calls, counts)
byline: Author · project                   # optional, top-right
footer: Author · project                   # optional, small grey text bottom-left
layout: graph         # graph (Graphviz places nodes, default) | grid (you place nodes with at:, cards by default)
preset: deck          # deck 1920x1080 | linkedin 1080x1350 | readme 1600x900 | auto (canvas fits content)
theme: light          # light | dark
direction: LR         # LR | TB. Default: LR (deck, readme, auto), TB (linkedin)
edges_style: ortho    # ortho (right angles, default) | spline | polyline
background: solid     # solid | transparent
icon_size: 48         # px; 40-56 sensible
label_width: 140      # px before a node label wraps
spacing: {nodesep: 14, ranksep: 70}   # px; LR nodesep default 14, TB 40
max_scale: 1.5        # cap when a small diagram is enlarged to fill a fixed canvas
scale: 1.0            # only for preset auto
card_width: 300       # default card width (px)
group_headers: caps   # caps (default in grid) | normal
step_color: '#111827' # step badges; default near-black (light theme)
grid: {col_gap: 48, row_gap: 36, padding: 16, header: 30}   # grid layout spacing (px)

roles:                # optional colour code for what each component is; drawn as a key at the bottom
  code:  {label: code that checks or decides, color: '#E8710A'}
  model: {label: the model and LLM agents, color: '#0E8C7F'}
  cloud: {label: Google Cloud services, color: '#1A73E8'}
  risk:  {label: the wrong decision it stops, color: '#C5221F'}   # 'risk' also colours the "Stops:" lines
roles_legend: true

groups:               # boxes; nest with parent
  - id: azure
    label: Azure subscription
    style: azure      # see styles below
    icon: azure.azure # optional 18px header icon
    parent: null      # id of the enclosing group
    padding: 16
    fill: '#FFFFFF'           # optional overrides of the style (light theme)
    fill_dark: '#0F172A'      # optional fill for the dark theme
    stroke: '#E8710A'
    dashed: true
    header_color: '#B45309'   # lightened automatically in the dark theme

nodes:
  - id: adls
    label: ADLS Gen2           # keep to 1-3 words; wraps at label_width
    sublabel: landing zone     # optional grey caption
    icon: azure.adls_gen2      # key from find_icon.py | none (text box) | file:/path/x.svg (one-off)
    group: azure               # optional
    emphasis: false            # true = accent card: the hero component (one or two per diagram)
    style: card                # card (default in grid): icon tile + title + desc | icon: logo with label below
    desc: what it does          # card description, 1-3 short lines (falls back to sublabel)
    role: code                 # key from roles:, tints the icon tile
    at: [1, 0]                 # grid layout: [col, row], 0-based
    span: [2, 1]               # grid layout: columns, rows to cover
    w: 300                     # card width (columns take the widest card)
    steps: [3, 5, 7]           # step numbers that happen inside this component (pill on the card's top edge)

edges:
  - from: adls                 # node id or group id
    to: raw
    label: Auto Loader         # optional, keep short
    step: 2                    # optional number badge; pair with `steps:` legend
    style: solid               # solid | dashed | dotted
    both: false                # arrow at both ends
    color: default             # default | accent | muted | #hex
    constraint: true           # false = arrow does not affect layout (feedback loops)
    minlen: 1                  # ranks to span; raise to push a node further away
    weight: 1                  # raise to straighten the main path
    tailport: e                # spline mode only: n s e w ne ...
    headport: w

same_rank: [[lakebase, sqlwh]] # force nodes onto the same column (LR) / row (TB)

steps_title: The 12 steps, in order
steps:                         # numbered walk-through under the diagram; matches edge `step` and node `steps`
  - Sources land in ADLS       # plain text
  - {title: before_tool, text: 'allowlist, repeats, order scope', stops: guessed orders}   # stops: red "Stops: ..." line
  - {title: Gemini, text: the only model call, note: 'Draft said FULFILABLE: yes'}         # note: bold outcome line

legend:                        # optional line-style key
  - {style: dashed, text: async / scheduled}
```

## Group styles

| style | use for |
|---|---|
| `azure` `gcp` `aws` | cloud account / subscription / project boundary (dashed, vendor colour) |
| `databricks` `snowflake` | platform workspace / account |
| `bronze` `silver` `gold` | medallion layers |
| `zone` | logical layer: sources, consumers, tools (soft fill, no border) |
| `boundary` | VPC, resource group, app, cluster (thin border) |
| `cloud` | neutral dashed boundary |
| `onprem` | on-premises / customer network (dotted) |
| `accent` | highlight one area |
| `plain` | header text only |

## Edges to or from groups
`from: src` where `src` is a group draws one connector from the group's border, e.g. all sources feeding ADLS. Use it instead of an arrow from every member.

## Layout levers, in the order to try
1. Unconnected nodes sit beside the first connected node of their group automatically. Use `same_rank` to place others.
2. `direction` LR vs TB: pick the one that matches the canvas shape.
3. `minlen` / `weight` on edges to straighten the main path.
4. `spacing` to loosen or tighten.
5. `edges_style: spline` if right-angle routing tangles.
6. Split into two diagrams (e.g. ingestion and serving) when the label size drops under ~10 px.

## Report (`<name>.report.json`, also printed)
`scale`, `effective_label_px` (keep ≥ 10), `missing_icons` (key → stand-in used), `unknown_icon_keys` (typos, with suggestions), `warnings` (label overlaps, density, graphviz).

## Grid layout (`layout: grid`)
- Columns and rows size to their widest card and tallest card. Cards stretch to fill their cell, so a column reads as one block.
- Groups wrap their members automatically. Spacing for group borders and headers is added between columns and rows. A group's members must form a rectangle of cells, with no non-member inside; the renderer warns if one is.
- Each arrow takes the shortest right-angle route with the fewest bends around cards, step pills and group headers, and prefers the middle of open space over hugging card edges. Two arrows between the same pair (a request and its reply) are drawn side by side.
- A step badge can hold text such as `'2 · 4'` (quote it) for one arrow that serves several steps.
- Arrows can start or end on a group (`to: runner`) to mean "into this service".
- Order columns the way the request travels. Put cloud services in the last column(s) and the user in the first.

## YAML gotcha
In inline `{...}` mappings, a comma separates keys. `desc: context, budgets, trace` becomes `desc: context` plus two empty keys. Quote such values: `desc: 'context, budgets, trace'`. The renderer reports these as `unknown key(s)` warnings.
