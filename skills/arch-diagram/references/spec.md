# Diagram spec reference (YAML)

One file describes one diagram. Ids are free text without spaces; a node and a group cannot share an id.

```yaml
title: Supply Chain Control Tower          # optional
subtitle: Databricks on Azure              # optional
footer: Author · project                   # optional, small grey text bottom-left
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

groups:               # boxes; nest with parent
  - id: azure
    label: Azure subscription
    style: azure      # see styles below
    icon: azure.azure # optional 18px header icon
    parent: null      # id of the enclosing group
    padding: 16

nodes:
  - id: adls
    label: ADLS Gen2           # keep to 1-3 words; wraps at label_width
    sublabel: landing zone     # optional grey caption
    icon: azure.adls_gen2      # key from find_icon.py | none (text box) | file:/path/x.svg (one-off)
    group: azure               # optional
    emphasis: false            # true = accent card: the hero component (one or two per diagram)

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

steps:                         # numbered legend under the diagram, matches edge `step`
  - Sources land in ADLS
  - Auto Loader ingests to bronze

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
