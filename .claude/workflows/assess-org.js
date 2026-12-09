export const meta = {
  name: 'assess-org',
  description: 'Deep, source-backed assessment of one organization against a 2- or 3-level criteria profile',
  whenToUse: 'The user names an organization or website and gives a criteria profile or plain-language conditions/levels to check it against',
  phases: [
    { title: 'Frame', detail: 'turn the criteria into testable checks; confirm org identity' },
    { title: 'Gather', detail: 'parallel evidence sweep: official, independent, people, traction' },
    { title: 'Assess', detail: 'judge every check against evidence; fill gaps on unknowns' },
    { title: 'Challenge', detail: 'skeptics re-open sources and hunt for contrary evidence' },
    { title: 'Report', detail: 'apply decision rule, write JSON + Markdown report' },
  ],
}

// ---------------------------------------------------------------------------
// args: {
//   org: string (required)            – organization name
//   url?: string                      – website, if known
//   criteria: string (required)       – path to criteria YAML, OR plain-language conditions
//   context?: string                  – extra hints: founder names, LinkedIn URLs, funder it came from, notes
//   funders?: string[]                – portfolios it was found in (landscape mode)
//   mode?: 'deep' | 'lite'            – default 'deep'
//   today: string (YYYY-MM-DD)        – required for recency judgements
//   outDir?: string                   – default 'outputs/assessments'
//   frame?: object                    – pre-framed criteria (landscape mode passes this to skip Frame)
// }
// ---------------------------------------------------------------------------

const A = args || {}
if (!A.org) throw new Error('assess-org: args.org is required')
if (!A.criteria && !A.frame) throw new Error('assess-org: args.criteria (path or text) is required')
const MODE = A.mode === 'lite' ? 'lite' : 'deep'
const TODAY = A.today || 'unknown (ask the user)'
const OUT = (A.outDir || 'outputs/assessments').replace(/\/$/, '')
const slug = (A.org || 'org').toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 60)
const P = { phase: undefined }

const EVIDENCE_RULES = `
EVIDENCE RULES (from docs/methodology.md, follow strictly):
- Today is ${TODAY}. Record the date (or best estimate, YYYY or YYYY-MM) of every source.
- Tag each item with a tier: T1 = government/regulatory registry, audited filing (MCA/Zauba Corp, NGO Darpan, Companies House, IRS/Candid, SEC);
  T2 = reputable independent (funder/fellowship portfolio page, established media, award body, research report);
  T3 = self-reported (org website, annual report, founder LinkedIn, press release, social posts);
  T4 = weak (SEO directories, unattributed aggregators, AI summaries). T4 never decides anything.
- Only record what a page actually says. Put a short verbatim excerpt (<= 40 words) in "excerpt". Never invent URLs, dates, numbers or names.
- Use WebSearch and WebFetch (load them via ToolSearch "select:WebSearch,WebFetch" if not loaded). If a page will not load, try the
  search snippet, a cached or alternate URL, or curl via Bash. Do NOT try to bypass logins/paywalls; LinkedIn info may come from search snippets.
- Watch for NAME COLLISIONS: confirm every source is about THIS organization (same website, founders, location), not a namesake.
- Public professional information only (no personal phone numbers or home addresses).`

const ORG_LINE = `Organization: "${A.org}"${A.url ? ` | Website: ${A.url}` : ''}${A.funders && A.funders.length ? ` | Found in portfolios of: ${A.funders.join(', ')}` : ''}${A.context ? `\nExtra context from the user: ${A.context}` : ''}`

// ---------------- Schemas ----------------
const FRAME_SCHEMA = {
  type: 'object',
  properties: {
    profile_id: { type: 'string' },
    purpose: { type: 'string' },
    levels: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          level: { type: 'integer' },
          name: { type: 'string' },
          gate: { type: 'string', enum: ['hard', 'soft'] },
          checks: {
            type: 'array',
            items: {
              type: 'object',
              properties: {
                id: { type: 'string' },
                question: { type: 'string' },
                pass_definition: { type: 'string' },
                fail_definition: { type: 'string' },
                evidence_needed: { type: 'string' },
              },
              required: ['id', 'question', 'pass_definition'],
            },
          },
        },
        required: ['level', 'name', 'gate', 'checks'],
      },
    },
    decision_rule: { type: 'string' },
    outreach_focus: { type: 'string' },
    assumptions: { type: 'array', items: { type: 'string' } },
  },
  required: ['profile_id', 'purpose', 'levels', 'decision_rule', 'assumptions'],
}

const IDENTITY_SCHEMA = {
  type: 'object',
  properties: {
    name: { type: 'string' },
    website: { type: 'string' },
    aliases: { type: 'array', items: { type: 'string' } },
    one_liner: { type: 'string' },
    confident: { type: 'boolean' },
    note: { type: 'string' },
  },
  required: ['name', 'website', 'confident', 'note'],
}

const EVIDENCE_ITEM = {
  type: 'object',
  properties: {
    claim: { type: 'string' },
    excerpt: { type: 'string' },
    url: { type: 'string' },
    title: { type: 'string' },
    tier: { type: 'string', enum: ['T1', 'T2', 'T3', 'T4'] },
    date: { type: 'string' },
    checks: { type: 'array', items: { type: 'string' } },
  },
  required: ['claim', 'url', 'tier', 'checks'],
}

const EVIDENCE_SCHEMA = {
  type: 'object',
  properties: {
    items: { type: 'array', items: EVIDENCE_ITEM },
    people: {
      type: 'array',
      items: {
        type: 'object',
        properties: { name: { type: 'string' }, role: { type: 'string' }, background: { type: 'string' }, public_url: { type: 'string' } },
        required: ['name'],
      },
    },
    gaps: { type: 'array', items: { type: 'string' } },
    searches_run: { type: 'integer' },
    pages_read: { type: 'integer' },
  },
  required: ['items', 'gaps', 'searches_run', 'pages_read'],
}

const ASSESS_SCHEMA = {
  type: 'object',
  properties: {
    checks: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          id: { type: 'string' },
          status: { type: 'string', enum: ['pass', 'partial', 'fail', 'unknown'] },
          confidence: { type: 'string', enum: ['high', 'medium', 'low'] },
          finding: { type: 'string' },
          evidence_urls: { type: 'array', items: { type: 'string' } },
        },
        required: ['id', 'status', 'confidence', 'finding', 'evidence_urls'],
      },
    },
  },
  required: ['checks'],
}

const GAPFILL_SCHEMA = {
  type: 'object',
  properties: {
    items: { type: 'array', items: EVIDENCE_ITEM },
    proposals: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          id: { type: 'string' },
          status: { type: 'string', enum: ['pass', 'partial', 'fail', 'unknown'] },
          confidence: { type: 'string', enum: ['high', 'medium', 'low'] },
          finding: { type: 'string' },
          evidence_urls: { type: 'array', items: { type: 'string' } },
        },
        required: ['id', 'status', 'finding'],
      },
    },
  },
  required: ['items', 'proposals'],
}

const CHALLENGE_SCHEMA = {
  type: 'object',
  properties: {
    reviews: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          id: { type: 'string' },
          original_status: { type: 'string' },
          revised_status: { type: 'string', enum: ['pass', 'partial', 'fail', 'unknown'] },
          revised_confidence: { type: 'string', enum: ['high', 'medium', 'low'] },
          upheld: { type: 'boolean' },
          reason: { type: 'string' },
          evidence_urls: { type: 'array', items: { type: 'string' } },
        },
        required: ['id', 'original_status', 'revised_status', 'upheld', 'reason'],
      },
    },
    new_items: { type: 'array', items: EVIDENCE_ITEM },
    bad_sources: { type: 'array', items: { type: 'string' } },
    conflicts: { type: 'array', items: { type: 'string' } },
    red_flags: { type: 'array', items: { type: 'string' } },
  },
  required: ['reviews', 'new_items', 'bad_sources', 'conflicts', 'red_flags'],
}

const REPORT_SCHEMA = {
  type: 'object',
  properties: {
    org: { type: 'string' },
    verdict: { type: 'string', enum: ['Strong Fit', 'Fit', 'Maybe — needs a call', 'Not a Fit', 'Insufficient Evidence'] },
    confidence: { type: 'string', enum: ['high', 'medium', 'low'] },
    verdict_reason: { type: 'string' },
    level_summary: { type: 'string' },
    json_path: { type: 'string' },
    md_path: { type: 'string' },
    validated: { type: 'boolean' },
  },
  required: ['org', 'verdict', 'confidence', 'verdict_reason', 'json_path', 'md_path', 'validated'],
}

// ---------------- Helpers ----------------
function checksText(frame) {
  return frame.levels.map(l =>
    `LEVEL ${l.level}: ${l.name} [${l.gate} gate]\n` +
    l.checks.map(c => `  - ${c.id}: ${c.question}\n      PASS if: ${c.pass_definition}` +
      (c.fail_definition ? `\n      FAIL if: ${c.fail_definition}` : '') +
      (c.evidence_needed ? `\n      Evidence needed: ${c.evidence_needed}` : '')).join('\n')
  ).join('\n')
}
function allCheckIds(frame) { return frame.levels.flatMap(l => l.checks.map(c => c.id)) }
function mergeEvidence(lists) {
  const seen = new Map()
  for (const it of lists.flat().filter(Boolean)) {
    const key = (it.url || '') + '|' + (it.claim || '').slice(0, 80)
    if (!seen.has(key)) seen.set(key, it)
  }
  return [...seen.values()]
}

// ---------------- Phase: Frame ----------------
phase('Frame')
const framePromise = A.frame ? Promise.resolve(A.frame) : agent(
  `You are framing a research job. Convert the user's criteria into a precise, testable check structure.

CRITERIA INPUT: ${A.criteria}
(If this looks like a file path, Read it from the repository. Otherwise treat it as the user's plain-language conditions.)

Rules:
- Keep the user's levels and intent exactly; do not invent extra levels. If the user gave a flat list of conditions with no levels,
  make Level 1 = the conditions that are clearly must-haves (hard gate), Level 2 = the rest (soft).
- Each check must have a concrete pass_definition (years, numbers, geographies, observable facts). Rewrite vague words like "good",
  "innovative", "tech" into observable tests, and record each such interpretation in "assumptions".
- If no decision rule is given, use the default from docs/methodology.md section 5.
- Today is ${TODAY} (use it for relative terms like "under 10 years").`,
  { label: 'frame-criteria', phase: 'Frame', schema: FRAME_SCHEMA })

const identityPromise = A.url ? Promise.resolve({ name: A.org, website: A.url, confident: true, note: 'website given by user', aliases: [] }) : agent(
  `Identify this organization precisely before research begins.
${ORG_LINE}
Find its official website and a one-line description. If several organizations share the name, use the context to pick the right one;
if still ambiguous, pick the most likely one, set confident=false and explain the alternatives in "note".
Use WebSearch/WebFetch (load via ToolSearch "select:WebSearch,WebFetch").`,
  { label: 'identify-org', phase: 'Frame', schema: IDENTITY_SCHEMA })

const [frame, identity] = await Promise.all([framePromise, identityPromise])
if (!frame || !frame.levels) throw new Error('assess-org: could not frame criteria')
const CHECKS = checksText(frame)
const IDS = allCheckIds(frame)
const ORG = `${ORG_LINE}\nConfirmed identity: ${identity ? `${identity.name} | ${identity.website} | ${identity.one_liner || ''} | confident=${identity.confident} (${identity.note})` : 'not confirmed'}`
log(`Framed ${frame.levels.length} levels / ${IDS.length} checks for ${A.org} (${MODE} mode)`)

// ---------------- Phase: Gather ----------------
const LENSES = MODE === 'deep' ? [
  { key: 'official', brief: `OFFICIAL FOOTPRINT. Read the organization's own website thoroughly, not just the homepage: about/story, team, product or solution pages,
impact or annual reports (PDFs too), blog/news, careers, contact. Capture: what they actually do and how (is technology the delivery mechanism?), founding date as stated,
legal entity name, locations, programs, impact metrics, team and leadership, recent updates and their dates, partners, funders they list.` },
  { key: 'independent', brief: `INDEPENDENT CORROBORATION. Find third-party sources: funder/fellowship/accelerator portfolio profiles (e.g. DRK, Echoing Green, ACT Grants, Villgro, Acumen, Ashoka, Skoll, Schwab, MIT Solve),
awards, reputable media, research reports, and OFFICIAL REGISTRIES for founding/incorporation date and legal form (India: MCA data via Zauba Corp/Tofler/thecompanycheck, NGO Darpan;
UK: Companies House; US: IRS/Candid/ProPublica Nonprofit Explorer). Also Tracxn/Crunchbase-style records for funding/stage (label them T2 or T4 based on attribution).` },
  { key: 'people', brief: `PEOPLE. Identify founders and key leaders: names, roles, backgrounds, prior ventures, education, founding story, public interviews, podcasts, talks, fellowships
(LinkedIn via search snippets, media profiles, fellowship pages). Note who would be the best outreach contact and their public professional channel (LinkedIn URL, org email/contact page).` },
  { key: 'traction', brief: `TRACTION & CURRENT STATUS. Establish what is happening NOW: news and activity in the last 12-24 months, scale metrics (users, beneficiaries, revenue, geographies),
funding rounds/grants, partnerships, hiring, product signals (app store listing & last update, GitHub activity, platform stats), and any signs of shutdown, pivot or controversy.` },
] : [
  { key: 'all', brief: `FULL SWEEP (lite mode). Cover, in order of priority: (1) the official website beyond the homepage (about, team, product, impact); (2) at least two independent sources
(funder/portfolio profile, registry for founding date, reputable media); (3) founders and the best outreach contact; (4) a dated sign of activity in the last 12 months.
Prioritise evidence for the hard-gate checks first.` },
]

const evidenceSets = await parallel(LENSES.map(L => () => agent(
  `You are a research analyst gathering EVIDENCE (not verdicts) about one organization.
${ORG}

YOUR LENS: ${L.brief}

The evidence will be used to test these checks. Tag each item with the check ids it bears on (use "general" if it is useful context only):
${CHECKS}
${EVIDENCE_RULES}

Depth expectations: ${MODE === 'deep' ? 'run at least 6 distinct searches and read at least 6 pages for your lens' : 'run at least 6 searches and read at least 6 pages in total'}.
Prefer quality and specificity over volume. In "gaps", list what you looked for and could not find (and where you looked).`,
  { label: `gather:${L.key}`, phase: 'Gather', schema: EVIDENCE_SCHEMA })))

let evidence = mergeEvidence(evidenceSets.filter(Boolean).map(e => e.items))
const people = evidenceSets.filter(Boolean).flatMap(e => e.people || [])
const gaps = evidenceSets.filter(Boolean).flatMap(e => e.gaps || [])
const stats = evidenceSets.filter(Boolean).reduce((s, e) => ({ searches: s.searches + (e.searches_run || 0), pages: s.pages + (e.pages_read || 0) }), { searches: 0, pages: 0 })
log(`Gathered ${evidence.length} evidence items (${stats.searches} searches, ${stats.pages} pages read)`)

// ---------------- Phase: Assess ----------------
const levelGroups = MODE === 'deep' ? frame.levels.map(l => [l]) : [frame.levels]
const assessed = await parallel(levelGroups.map(group => () => agent(
  `You are an assessor. Judge each check below strictly against the evidence provided. Do not research further; reason carefully.
${ORG}
Purpose of this research: ${frame.purpose}

CHECKS TO JUDGE:
${checksText({ levels: group })}

EVIDENCE (JSON):
${JSON.stringify(evidence)}

PEOPLE: ${JSON.stringify(people)}
GAPS REPORTED BY RESEARCHERS: ${JSON.stringify(gaps)}

Rules:
- status: pass / partial / fail / unknown, judged against the PASS/FAIL definitions, not keywords. (Example: "uses an app" is not "tech-first";
  the question is whether tech is the core delivery and source of leverage.)
- Hard facts (founding year, location, legal form, funding, headcount) need >= 2 independent sources or 1 T1 source for high confidence.
  T3-only means medium at best; T4 alone means unknown.
- If sources conflict, say so in the finding, prefer T1 > T2 > T3, and lower confidence.
- "unknown" is correct when the evidence is not there. Never guess.
- evidence_urls must be URLs from the evidence list that support your finding.`,
  { label: `assess:${group.map(l => 'L' + l.level).join('+')}`, phase: 'Assess', schema: ASSESS_SCHEMA })))

let judgements = assessed.filter(Boolean).flatMap(a => a.checks)
const weak = judgements.filter(j => j.status === 'unknown' || j.confidence === 'low')

// Gap-fill: targeted follow-up on unknown / low-confidence checks
let gapfill = null
if (weak.length) {
  log(`Gap-fill on ${weak.length} weak check(s): ${weak.map(w => w.id).join(', ')}`)
  gapfill = await agent(
    `You are a specialist investigator doing TARGETED follow-up research. The checks below are unknown or low-confidence after a first sweep.
${ORG}

WEAK CHECKS (with current findings):
${JSON.stringify(weak)}

Full check definitions:
${CHECKS}

What researchers already tried / could not find: ${JSON.stringify(gaps)}
${EVIDENCE_RULES}

Think about WHERE this fact would be recorded (for example founding year: registry, funder profile, earliest press, domain registration (WHOIS via search), LinkedIn "founded";
tech-first: product pages, app stores, GitHub, job posts for engineers, CTO on team) and go there directly. Run at least 5 targeted searches.
Return new evidence items, and a proposed status per weak check (keep "unknown" if still not found).`,
    { label: 'gap-fill', phase: 'Assess', schema: GAPFILL_SCHEMA })
  if (gapfill) evidence = mergeEvidence([evidence, gapfill.items || []])
}

// ---------------- Phase: Challenge ----------------
const CHALLENGERS = MODE === 'deep' ? [
  { key: 'source-audit', brief: `SOURCE AUDITOR. Re-open the cited URLs for every pass/fail/partial judgement (at least the hard-gate ones and any that decide the verdict).
Confirm each page exists, is about THIS organization (not a namesake), and actually says what is claimed. Check tiers are labelled honestly. List any bad sources.` },
  { key: 'contrarian', brief: `CONTRARIAN. Assume the current verdicts are wrong. Actively search for contradicting evidence: an earlier founding date (an older entity,
a predecessor org, an earlier domain), signs that technology is peripheral rather than core, inactivity, a shutdown or pivot, controversies, a different HQ, or late-stage scale.
Also challenge "unknown"s: can you settle them?` },
] : [
  { key: 'skeptic', brief: `SKEPTIC. Re-open the cited URLs behind the hard-gate judgements to confirm they say what is claimed and are about THIS org,
then search briefly for contradicting evidence (earlier founding date, tech being peripheral, inactivity).` },
]

const challenges = await parallel(CHALLENGERS.map(C => () => agent(
  `You are an independent reviewer trying to REFUTE an assessment. Default to skepticism: a judgement survives only if the evidence really holds.
${ORG}

YOUR ROLE: ${C.brief}

CHECK DEFINITIONS:
${CHECKS}

CURRENT JUDGEMENTS:
${JSON.stringify(judgements)}
${gapfill ? `GAP-FILL PROPOSALS (not yet accepted): ${JSON.stringify(gapfill.proposals)}` : ''}

EVIDENCE BASE:
${JSON.stringify(evidence)}
${EVIDENCE_RULES}

Return a review for EVERY check id (${IDS.join(', ')}): upheld=true if the judgement stands, otherwise give revised_status and confidence with your reason and evidence URLs.
Put newly found evidence in new_items.`,
  { label: `challenge:${C.key}`, phase: 'Challenge', schema: CHALLENGE_SCHEMA })))

const ch = challenges.map((c, i) => c && { reviewer: CHALLENGERS[i].key, ...c }).filter(Boolean)
evidence = mergeEvidence([evidence, ...ch.map(c => c.new_items || [])])
const overturned = ch.flatMap(c => (c.reviews || []).filter(r => !r.upheld).map(r => `${c.reviewer}: ${r.id} ${r.original_status} → ${r.revised_status}`))
log(overturned.length ? `Challenge round revised: ${overturned.join('; ')}` : 'Challenge round upheld all judgements')

// ---------------- Phase: Report ----------------
const jsonPath = `${OUT}/${slug}.json`
const report = await agent(
  `You are the lead analyst writing the final assessment. Reconcile everything below into one record, then save and render it.
${ORG}
Assessment date: ${TODAY} | Depth: ${MODE} | Criteria: ${A.frame ? (A.criteria || frame.profile_id) : A.criteria}

FRAMED CRITERIA (levels, gates, decision rule, outreach focus):
${JSON.stringify(frame)}

FIRST-PASS JUDGEMENTS: ${JSON.stringify(judgements)}
GAP-FILL PROPOSALS: ${JSON.stringify(gapfill ? gapfill.proposals : [])}
CHALLENGE REVIEWS: ${JSON.stringify(ch)}
EVIDENCE BASE: ${JSON.stringify(evidence)}
PEOPLE: ${JSON.stringify(people)}
RESEARCH GAPS: ${JSON.stringify(gaps)}

Reconciliation rules:
1. For each check pick the final status. A challenger revision backed by evidence beats the first pass. Accept gap-fill proposals only where their evidence holds up.
   If the reviewers disagree and the evidence is balanced, choose the more conservative status and note it in "conflicts".
2. Drop any evidence a reviewer flagged as a bad source (wrong org, dead link, or the page does not say it).
3. Apply the decision rule EXACTLY to get the verdict. Verdict must be one of: Strong Fit | Fit | Maybe — needs a call | Not a Fit | Insufficient Evidence.
4. Number the sources you actually cite as 1..N; every pass/partial/fail check needs >= 1 citation. Unknown checks may have none.
5. Insights must be non-obvious and decision-relevant (e.g. "co-founder previously built X", "pivoted from B2C to B2G in 2023", "only India entity was set up in 2022").
6. Outreach: per the outreach focus, give the angle, a personalised hook grounded in a cited fact, why now, and public contacts (name, role, public URL).
7. challenge_notes: say plainly what the skeptics changed or confirmed. Include framing "assumptions" from the criteria.

Write the record as JSON matching docs/assessment-schema.md (Read that file), with slug "${slug}", mode "${MODE}", assessed_on "${TODAY}",
funders ${JSON.stringify(A.funders || [])} (plus any other portfolios found in the evidence), criteria_profile "${A.frame ? (A.criteria || frame.profile_id) : A.criteria}".
Save it to ${jsonPath} (create the directory if needed; write it with Python's json module, ensure_ascii=False, indent=2).
Then run: python3 tools/render.py validate ${jsonPath} and fix any problems until it passes; then run: python3 tools/render.py report ${jsonPath}
Return the summary fields (validated = whether validate passed).`,
  { label: 'report', phase: 'Report', schema: REPORT_SCHEMA })

return {
  ...report,
  mode: MODE,
  evidence_items: evidence.length,
  searches: stats.searches,
  pages_read: stats.pages,
  overturned,
}
