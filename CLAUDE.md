# Delta Research Agent: operating manual

This repo is a **reusable research engine for landscape assessments**: given
organizations (or portfolios to discover them from) and a **2- or 3-level
criteria profile**, it produces deep, source-cited assessments and a ranked
outreach shortlist. The first use case is sourcing incubator applicants for
The Delta from the portfolios of peer and better funders (ACT Grants, DRK
Foundation, Echoing Green, …). The engine works for any criteria.

Read `docs/methodology.md` before any research. It is the evidence standard
(source tiers, triangulation, depth, verdict rules). Never lower it.

## How to route a request

| The user gives… | Do this |
|---|---|
| One organization or website (plus conditions or a profile name) | Run the **`assess-org`** workflow (`mode: deep`). |
| A list of organizations | Run **`landscape-scan`** with `args.orgs` (no harvest). |
| One or more funders / portfolios / "scan the landscape" | Run **`landscape-scan`** with `args.funders` (entries from `sources/funders.yaml`). |
| Conditions in plain language ("my 3 levels are…", 5–6 keywords or match cases) | Pass the text as `criteria`. The Frame step turns it into testable checks. If they will reuse it, also save it as `criteria/<name>.yaml` (copy `_template.yaml`). |
| A quick question about an org already assessed | Answer from `outputs/…/<slug>.json` and its sources; re-run only if the report is stale (> 90 days) or the criteria changed. |

Always pass `today` (YYYY-MM-DD) in workflow args; scripts cannot read the clock.

### Invocations

```js
// one organization, deep
Workflow({ scriptPath: '/home/user/delta-research-agent/.claude/workflows/assess-org.js', args: {
  org: 'Example Org', url: 'https://example.org',
  criteria: 'criteria/delta-incubator-2026.yaml',   // or the user's plain-language conditions
  context: 'founder names / LinkedIn URLs / where we heard of them',
  mode: 'deep', today: '2026-12-06' } })

// portfolio landscape scan
Workflow({ scriptPath: '/home/user/delta-research-agent/.claude/workflows/landscape-scan.js', args: {
  scanId: '2026-12-act-grants', today: '2026-12-06',
  criteria: 'criteria/delta-incubator-2026.yaml',
  funders: [{ id: 'act-grants', name: 'ACT Grants', portfolio_url: 'https://www.actgrants.in' }],
  harvestFilter: 'cohort/selection year >= 2016',   // optional, listing-level only
  deepLimit: 12, depth: 'lite' } })
```

Saved names may not be registered: if `name` is not found, call with `scriptPath: '/home/user/delta-research-agent/.claude/workflows/<name>.js'` (absolute path to this repo).

## Pipeline at a glance

- **assess-org:** Frame criteria and confirm identity → Gather (4 parallel lenses: official site,
  independent sources and registries, people, traction) → Assess each level →
  Gap-fill unknowns → Challenge (source auditor + contrarian) → Report
  (decision rule, JSON + Markdown, validated). `lite` mode runs 1 gatherer and 1 skeptic.
- **landscape-scan:** Frame once → Harvest each portfolio in full → combine duplicates by
  domain or name (orgs in 2+ portfolios are flagged as a quality signal) → batched
  hard-gate screen of *every* org → `assess-org` on the top `deepLimit` →
  ranked `shortlist.csv/.md` + `README.md` scan summary. Caps and anything dropped
  are always logged and reported, never silent.

## Outputs

- `outputs/assessments/<slug>.{json,md}`: single-org assessments
- `outputs/landscapes/<scan-id>/`: `harvest/`, `screen/`, `universe.csv`,
  `screen.csv`, `assessments/`, `shortlist.{csv,md}`, `README.md`
- `python3 tools/render.py report|shortlist|validate …` re-renders anything.

## Rules of conduct

- Every claim cites a source; hard facts need ≥2 independent sources or 1 registry record.
- "Unknown" beats a guess. Conflicts are shown, not smoothed over.
- Public information only; no bypassing logins or paywalls; no personal phone numbers or addresses.
- When reporting back to the user: lead with the verdict and funnel numbers, link the
  report files, and say plainly what could not be verified or was capped.
- Criteria marked `[ASSUMPTION]` in a profile are unconfirmed. Mention them when
  they decide a verdict.
