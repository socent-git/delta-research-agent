# delta-research-agent

A research and scanning agent for **landscape assessments** in the social-enterprise sector.
Give it an organization or a set of funder portfolios, plus your 2- or 3-level
qualification checks, and it returns **deep, source-cited assessments** and a
**ranked outreach shortlist**.

First use case: sourcing high-quality, tech-first social enterprises (under 10 years old) for The
Delta's incubator, drawn from the portfolios of ACT Grants, DRK Foundation, Echoing Green and similar funders.

## How to use it (in Claude Code)

- **Assess one organization:** "Assess *Org X* (orgx.org) against my incubator criteria", or `/assess`.
  You can also give your own conditions: "check it on: 1) founded after 2016, 2) AI is core to the product, 3) works with farmers in India".
- **Scan a landscape:** "Scan the DRK and ACT Grants portfolios for incubator candidates", or `/landscape`.

## What makes it "not surface-level"

- Multiple **independent research lenses** in parallel: the official site in depth, registries and funder profiles, founders, current traction.
- A **source-tier system** (registry > independent > self-reported > weak). Hard facts need triangulation.
- A **gap-fill** round on unknowns, then a **challenge round** where skeptics re-open sources and hunt for contrary evidence.
- Every claim is cited. "Unknown" is reported honestly rather than guessed.

See [`docs/methodology.md`](docs/methodology.md) for the full standard.

## Layout

```
CLAUDE.md                         operating manual (routing, invocations, rules)
docs/methodology.md               evidence standard, tiers, verdict rules
docs/assessment-schema.md         JSON record format
criteria/                         criteria profiles (_template.yaml, delta-incubator-2026.yaml)
sources/funders.yaml              portfolio registry (core + candidate funders)
.claude/workflows/assess-org.js   single-organization deep assessment
.claude/workflows/landscape-scan.js  portfolio harvest → combine duplicates → screen → assess → rank
.claude/skills/{assess,landscape} /assess and /landscape commands
tools/render.py                   JSON → Markdown reports, ranked shortlist, validation
tools/merge_scan.py               scan raw files → universe.csv / screen.csv
outputs/                          all research results
```
