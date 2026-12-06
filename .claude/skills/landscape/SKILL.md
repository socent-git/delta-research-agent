---
name: landscape
description: Scan funder, fellowship or accelerator portfolios (or a given list of organizations) and produce a screened, deep-assessed, ranked outreach shortlist against a 2- or 3-level criteria profile. Use for "scan the landscape", "go through X's portfolio", or "find candidates from these funders".
---

1. Resolve the portfolios from `sources/funders.yaml` (add new ones there with status `candidate`). Confirm the criteria profile (default `criteria/delta-incubator-2026.yaml`).
2. Pick a `scanId` like `YYYY-MM-<short-name>`. Consider a `harvestFilter` that is safe at listing level (for example, when the age gate is "founded 2016+", a cohort year before 2016 means the org is too old).
3. Run `Workflow({ name: 'landscape-scan', args: { scanId, today, criteria, funders, harvestFilter, deepLimit: 12, depth: 'lite' } })` (fallback: `scriptPath: '.claude/workflows/landscape-scan.js'`).
4. Report back: the funnel numbers, coverage gaps per portfolio, the top of the shortlist with verdicts, orgs found in 2+ portfolios, what was capped or not deep-assessed, and the files (`outputs/landscapes/<scanId>/README.md`, `shortlist.csv`).
5. Offer: a deep (`mode: 'deep'`) re-assessment of the top candidates, or deep runs on the "unclear" ones.
