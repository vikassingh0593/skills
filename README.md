# Claude Skills

Ready-to-use skills for Claude (claude.ai, the Claude desktop and mobile apps, Claude Code and the Claude API). Each skill is a folder of instructions and scripts that Claude loads when a task needs it.

## Skills

| # | Skill | What it does | Download |
|---|---|---|---|
| 1 | [arch-diagram](#1-arch-diagram) | Architecture, data-flow and agent diagrams with **real vendor logos** (Databricks, Azure, GCP, AWS, Snowflake, AI/agent tools) → PNG, SVG and editable draw.io | [arch-diagram.zip](dist/arch-diagram.zip) |
| 2 | [grill-me](#2-grill-me) | Stress-tests a plan, design or decision: Claude interviews you in rounds of numbered questions, each with its recommended answer, until nothing is left assumed | [grill-me.zip](dist/grill-me.zip) |

New skills are added at the bottom of this table, numbered in order, each with its own section below.

---

## How to use a skill

### In the Claude app (claude.ai, desktop, mobile)
Requires a Pro, Max, Ultra, Team or Enterprise plan with code execution turned on.

1. Download the skill's zip from the table above (open the file on GitHub → **Download raw file**). Don't unzip it.
2. In Claude, open **Customize → Skills**, click **+**, choose **Create skill → Upload a skill**, and pick the zip.
3. Make sure the skill is toggled on.
4. Ask for the task normally (e.g. *"Draw the architecture of …"*). Claude loads the skill when it fits; you can also name it: *"use arch-diagram"*.

Team and Enterprise owners can make a skill available to everyone in the organization under **Organization settings → Plugins & skills**.

### In Claude Code
```bash
git clone https://github.com/vikassingh0593/skills
cp -r skills/skills/arch-diagram ~/.claude/skills/                 # for you, in every project (any skill folder works the same way)
# or
cp -r skills/skills/arch-diagram /path/to/project/.claude/skills/  # for one project, shared via git
```

### Through the Claude API
Upload the zip with the Skills API (`/v1/skills`), then reference the returned `skill_id` in `container.skills` on Messages requests. See the [Agent Skills guide](https://platform.claude.com/docs/en/build-with-claude/skills-guide).

---

## 1. arch-diagram

Turns a description, a repo or an old diagram into a clean architecture diagram that uses the **actual logos** of each service. Claude never draws a logo: every logo is a real icon file from the bundled pack.

**Grid layout with cards** (the default for slides and docs): every component gets a card with a description, a role colour and the steps that happen inside it, plus a numbered walk-through that says what each step stops.

![Agentic control tower runtime](docs/arch-diagram/agentic_control_tower_runtime.png)

![Agentic control tower ingestion](docs/arch-diagram/agentic_control_tower_ingestion.png)

**Graph layout** (automatic placement, for large systems or quick sketches):

| Deck (1920×1080, left → right) | LinkedIn (1080×1350, top → bottom) |
|---|---|
| ![Control tower example](docs/arch-diagram/control_tower_databricks.png) | ![Agent example](docs/arch-diagram/capstone_agentic_gcp.png) |

### What you get
| Output | Use it for |
|---|---|
| `.png` (2× resolution) | Slides, LinkedIn, docs |
| `.svg` | Sharp at any size; web pages and READMEs |
| `.drawio` | Editing in [draw.io / diagrams.net](https://app.diagrams.net), icons embedded |

Options:
- **Layout:** `grid` (you place cards on rows and columns) or `graph` (Graphviz places them).
- **Canvas:** `deck` 1920×1080, `linkedin` 1080×1350, `readme` 1600×900, or `auto` (fits the content).
- **Theme:** `light` or `dark`.
- **Cards:** title, description, a role colour from your key, and step numbers on the card.
- **Steps:** a numbered walk-through with a red "Stops: …" line or a bold outcome per step.
- **Boundaries:** cloud, workspace and medallion (bronze/silver/gold), with per-group colour overrides.
- **Header:** byline at top right, run facts under the title, and a highlighted "hero" component.

### Ask Claude like this
- *"Draw the architecture: SAP and WMS land in ADLS, Auto Loader into bronze, Lakeflow to silver and gold, gold syncs to Lakebase for a Databricks App, Power BI on a SQL warehouse."*
- *"Make a LinkedIn diagram of my agent: user → Cloud Run ADK root agent → Gemini, plus tools for BigQuery text-to-SQL, Vector Search RAG, MCP and A2A. Number the steps."*
- *"Here's my repo / my old diagram, redraw it with real logos, dark theme."*
- *"Slide for my control tower: show the 12 ADK callbacks as numbered steps, what each one stops, and colour-code code vs model vs Google Cloud."*

Claude maps each component to an icon, lays out the diagram, checks the image itself (overlaps, stray arrows, labels too small to read), then sends all three files. If an icon is missing, it shows a stand-in and gives you a table of what's missing.

### Icon coverage
About 250 real icons plus generic line icons:

| Group | Examples |
|---|---|
| Databricks | Databricks, Azure Databricks, Delta Lake, Unity Catalog, MLflow, Spark |
| Azure (official Microsoft set) | ADLS Gen2, Data Factory, Synapse, Event Hubs, Key Vault, Functions, AKS, App Service, Azure OpenAI, AI Foundry, AI Search, Entra ID, Purview, Cosmos DB, Azure SQL, DevOps, Monitor, Power BI |
| Google Cloud | BigQuery, Cloud Storage, Pub/Sub, Dataflow, Dataproc, Composer, Cloud Run, GKE, Vertex AI, Gemini, ADK, Firestore, Cloud SQL, Looker |
| AWS (official set) | S3, Glue, Lambda, Redshift, Kinesis, EMR, Athena, Bedrock, SageMaker, DynamoDB, Step Functions, EventBridge, IAM |
| Snowflake | Snowflake, Streamlit |
| Data & DevOps tools | Airflow, Kedro, dbt, Kafka, Flink, Fivetran, Python, pandas, Polars, DuckDB, Postgres, MongoDB, Redis, SAP, Salesforce, Docker, Kubernetes, Terraform, GitHub Actions, Tableau, Excel, Teams, Slack, Jira |
| AI & agents | OpenAI, Claude, Anthropic, Gemini, LangChain, LangGraph, LlamaIndex, CrewAI, MCP, A2A, Hugging Face, Mistral, Ollama, vLLM, NVIDIA |
| Generic | user, server, database, file, API, queue, bot, LLM, search, dashboard, warehouse, truck, factory… |

**Known gaps** (shown as a stand-in with the vendor's badge until a real icon is added): Databricks Lakebase, Lakeflow/DLT, Lakeflow Jobs, Databricks SQL, Model Serving, Vector Search, Databricks Apps, AI/BI Genie, AI/BI Dashboards, Agent Bricks, Auto Loader, Feature Store, Delta Sharing · Microsoft Fabric · Vertex AI Agent Engine, Vertex AI Search, Vertex AI Vector Search, Document AI, AlloyDB, Dataplex · Snowpark, Cortex, Snowpipe.

### Add a missing icon
- **With Claude:** send the icon (SVG preferred, or a transparent PNG of at least 256 px) in the chat. Claude adds it, redraws the diagram, and can open a PR here that adds it to the pack.
- **By hand:**
  ```bash
  cd skills/arch-diagram
  python3 scripts/add_icon.py databricks.lakebase ~/Downloads/lakebase.svg --label "Lakebase"
  python3 scripts/package_skill.py --out /tmp/arch-diagram.skill --write-pack icons/pack.json
  cd ../.. && python3 tools/build.py arch-diagram
  ```
  Then open a PR with `skills/arch-diagram/icons/pack.json` and `dist/arch-diagram.zip`.

### Run it without Claude
Requirements: Python 3.9+, Graphviz, librsvg (`rsvg-convert`), PyYAML, Pillow. Claude's cloud workspace already has them.
```bash
# macOS
brew install graphviz librsvg && pip install pyyaml pillow
# Ubuntu / Debian (Windows: use WSL)
sudo apt-get install -y graphviz librsvg2-bin && pip install pyyaml pillow

cd skills/arch-diagram
python3 scripts/find_icon.py "event hubs" "unity catalog"          # look up icon keys
python3 scripts/render.py examples/control_tower_databricks.yaml --out-dir out
python3 scripts/render.py examples/capstone_agentic_gcp.yaml --out-dir out --theme dark
python3 scripts/render.py examples/agentic_control_tower_runtime.yaml --out-dir out     # grid + cards
python3 scripts/render.py examples/agentic_control_tower_ingestion.yaml --out-dir out   # grid, fan-out routing
```
The spec format is documented in [references/spec.md](skills/arch-diagram/references/spec.md).

### Icon sources
Microsoft Azure architecture icons (via draw.io), AWS architecture icons and brand logos (via Iconify `logos`), Google Cloud product icons (via the `diagrams` package), Simple Icons (CC0), LobeHub icons, and Lucide (ISC) for generic icons. Delta Lake, Unity Catalog, MLflow, A2A and ADK logos come from their own GitHub repositories. Each icon's source is recorded in `icons/pack.json`. Vendor logos are trademarks of their owners and are used unmodified to depict their products.

---

## 2. grill-me

Before you build something, Claude grills you on it. It maps your plan as a tree of decisions and asks every question it can answer *now* in one numbered round, each with its recommended answer, so "yes" accepts the recommendation. Your answers unlock the next round. Facts it can look up itself (your repo, files, connected tools, the web) it looks up rather than asking you. It stops when every branch is settled and waits for you to confirm before acting.

### Ask Claude like this
- *"/grill-me my plan to move the supply chain pipelines from ADF to Lakeflow Jobs."*
- *"Grill me on this design doc before I send it to the client."*
- *"Grill me: should the agent harness use one router agent or one agent per tool family?"*

Adapted from [mattpocock/skills](https://github.com/mattpocock/skills) (MIT): his `grill-me` and `grilling` skills merged into one self-contained file. The licence ships in the skill folder.

---

## Repository layout
```
skills/<name>/       one folder per skill: SKILL.md + scripts/, references/, examples/ …
dist/<name>.zip      upload-ready build of each skill
docs/<name>/         screenshots and extra docs (not shipped inside the skill)
tools/build.py       validates every skill and rebuilds dist/
```

## Adding a new skill
1. Create `skills/<kebab-name>/SKILL.md`. Its frontmatter needs `name` (same as the folder, at most 64 characters) and `description` (what it does and when to use it, at most 200 characters).
2. Add scripts, references and examples inside that folder. Keep it to 200 files or fewer: bundle many small assets into one file, as arch-diagram does with its icons.
3. Run `python3 tools/build.py <kebab-name>`. It checks the limits and writes `dist/<kebab-name>.zip`.
4. Add the next numbered row to the **Skills** table and a numbered section (`## N. <kebab-name>`) above **Repository layout**.
5. Commit the source, the zip and the README together on a branch and open a PR.
