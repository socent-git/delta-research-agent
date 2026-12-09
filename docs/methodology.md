# Research Methodology: Landscape Assessment Standard

This is the standard every assessment produced by this repo must meet. It is
deliberately strict: a verdict is only as good as the evidence behind it.

## 1. The model: criteria profile → levels → checks

Every research job is defined by a **criteria profile** (see `criteria/`):

| Concept | Meaning |
|---|---|
| **Level** | A tier of qualification. Usually 2 or 3. Level 1 is typically a hard eligibility gate; later levels test fit and readiness. |
| **Check** | One testable question inside a level, with an explicit pass definition. ("Founded in or after 2016" — not "is it young?") |
| **Gate** | `hard` = failing this level disqualifies, no matter what. `soft` = contributes to the score, a failure lowers the verdict but does not kill it. |
| **Decision rule** | How level outcomes combine into a final verdict. |

If the user gives conditions in plain language ("these are my 3 levels…"),
the Frame step converts them into this structure first and records any
interpretation it had to make as an **assumption**.

## 2. Source tiers

Each piece of evidence is tagged with a tier. Tier drives how much a claim can carry.

| Tier | Type | Examples | Can it decide a check alone? |
|---|---|---|---|
| **T1 Primary / official record** | Government & regulatory registries, audited financials, legal filings | MCA / Zauba Corp company master data, NGO Darpan, 12A/80G records, Companies House, IRS 990 / Candid, SEC filings | Yes |
| **T2 Reputable independent** | Funder/portfolio profiles, established media, award bodies, research reports | DRK / Echoing Green / ACT portfolio pages, Economic Times, Mint, YourStory, Inc42, TechCrunch, Forbes, Devex, Skoll, Schwab | Yes, if specific |
| **T3 Self-reported** | The organization's own website, annual reports, founder LinkedIn, press releases, social posts | About page, team page, impact report, LinkedIn "Company size / Founded" | Only together with a second source, or if the fact is something only the org can state (mission, product description) |
| **T4 Weak / aggregator** | Unattributed aggregators, SEO directories, AI-generated summaries, forums | Random directory listings, Wikipedia without citations | Never alone; context only |

**Rules**
- **Triangulate hard facts** (founding year, legal form, location, funding,
  headcount, beneficiaries reached): ≥2 independent sources, or 1 × T1.
- **Conflicts must be shown, not hidden.** If the website says 2014 and
  MCA says 2017, record both, prefer T1, and explain.
- **Recency matters.** Note the date of every source. A claim older than
  24 months about traction or activity is flagged as possibly stale.
- **Every claim in a report carries a citation number** that resolves to a
  URL in the sources list. No citation → it is not a finding, it is an open question.
- **Never fabricate.** "Unknown — not found in N sources searched" is a
  valid, useful answer. A guess presented as a fact is a failure.

## 3. Depth standard: what "not surface level" means

A deep assessment must, at minimum:

1. **Read the organization's own site properly**: about/story, team,
   product/solution, impact/annual reports, blog/news, careers. Not just the homepage.
2. **Find independent corroboration**: funder profiles, media, awards, registries.
3. **Profile the people**: founders and key leaders, including background,
   founding story, prior ventures, public interviews or talks.
4. **Establish current status and traction**: activity in the last 12
   months, scale metrics, funding history, partnerships, product signals
   (app store, GitHub, platform usage).
5. **Test each check against evidence**, with reasoning, not keyword matching.
   "Uses an app" ≠ "tech-first". The question is whether technology is the
   core delivery mechanism and source of leverage.
6. **Survive a challenge round**: independent skeptics re-open cited URLs,
   look for contradicting evidence, and may overturn a verdict.

## 4. Check statuses & confidence

| Status | Meaning |
|---|---|
| `pass` | Evidence meets the pass definition. |
| `partial` | Some evidence supports it; meets part of the definition or with caveats. |
| `fail` | Evidence shows the definition is not met. |
| `unknown` | Not enough evidence either way after a real search. |

Confidence: `high` (triangulated / T1), `medium` (one good T2 or consistent
T3s), `low` (thin, dated, or conflicting).

## 5. Verdicts (default decision rule)

| Verdict | Rule of thumb |
|---|---|
| **Strong Fit** | All hard gates pass with ≥ medium confidence; all soft levels pass. |
| **Fit** | All hard gates pass; soft levels mostly pass / partial. |
| **Maybe — needs a call** | Hard gates pass or are `unknown` (not failed); material open questions remain. |
| **Not a Fit** | Any hard-gate check clearly fails. |
| **Insufficient Evidence** | Cannot determine hard gates after a full search. |

A criteria profile can override this with its own `decision_rule`.

## 6. Outputs

Each assessment produces:
- `outputs/assessments/<slug>.json` — structured, machine-readable record
- `outputs/assessments/<slug>.md` — human-readable report: verdict, level
  scorecard, key insights, outreach angle, red flags, open questions, sources

Each landscape scan produces, under `outputs/landscapes/<scan-id>/`:
- `universe.json` — every organization found in the scanned portfolios
- `screen.json` — the quick Level-1 screen result for each
- `assessments/` — deep assessments for the shortlisted organizations
- `shortlist.csv` / `shortlist.md` — the ranked outreach list

## 7. Ethics & privacy

- Use only **publicly available** information. Do not attempt to bypass
  logins, paywalls or LinkedIn auth walls; use what search engines and public pages show.
- For contacts, record organizational emails, public LinkedIn profile URLs
  and roles. Do not dig up personal phone numbers or home addresses.
- Assessments are internal working documents for outreach targeting, not public ratings.
