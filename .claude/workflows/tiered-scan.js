export const meta = {
  name: 'tiered-scan',
  description: 'Sequential multi-level screening of funder portfolios: harvest → Level 1 → Level 2 (eliminating) → independent verify → Level 3 + founders, plus a similar-funders study',
  whenToUse: 'Criteria are applied in order and failing an early level eliminates (e.g. L1 legal status, L2 age, L3 quality + founder profiling) across one or more portfolios',
  phases: [
    { title: 'Similar funders', detail: 'discover and score funders similar to the reference set (>=70% match)' },
    { title: 'Harvest', detail: 'extract complete portfolios not yet on disk' },
    { title: 'Gate', detail: 'batched Level 1 then Level 2 checks; failures are eliminated' },
    { title: 'Level 2+', detail: 'remaining Level 2 checks (e.g. not an incubator, Schedule VII area) on age-passers' },
    { title: 'Verify', detail: 'independent skeptic re-checks every survivor on L1 and all of L2' },
    { title: 'Deep', detail: 'Level 3 + founder research per verified survivor' },
  ],
}

// ---------------------------------------------------------------------------
// args: {
//   scanId, today (YYYY-MM-DD), criteriaPath   – required
//   batchFiles: string[]        – repo paths of pre-built org batches (JSON arrays of {name, website, funders, listing, source_url})
//   excludeNames?: string[]     – orgs never to advance (e.g. the program team's own alumni/portfolio)
//   filePrefix?: string        – label prefix for batchFiles groups (default 'file')
//   knownNames: string[]        – names already in batchFiles (for de-duplication of harvested orgs)
//   harvest: [{id, name, portfolio_url, notes}] – portfolios to harvest in this run
//   gateBatch: number           – orgs per gate agent for harvested orgs (default 8)
//   similarFunders: { references: string[], exclude?: string[] } – optional similar-funders study
//   survivors?: object[]        – RESUME MODE: gate results of orgs that passed L1 + L2.age in an earlier run;
//                                 skips similar funders, harvest and gate, and runs Level 2+ -> Verify -> Deep on them
//   survivorBatch?: number      – orgs per Level 2+ / verify agent in resume mode (default 4)
//   reAge?: object[]            – RE-AGE MODE: orgs eliminated on age under an older rule; re-dated by registration, passers continue to Level 2+ -> Verify -> Deep
//   reAgeBatch?: number         – orgs per re-age agent (default 10)
//   labelPrefix?: string        – file-name prefix for resume-mode groups (default 'resume'); use a new one for a re-check run
// }
// Every agent writes its own result file under outputs/landscapes/<scanId>/ so the run is auditable
// and tools/build_excel.py can assemble the workbook.
// ---------------------------------------------------------------------------
const A = args || {}
for (const k of ['scanId', 'today', 'criteriaPath']) if (!A[k]) throw new Error(`tiered-scan: args.${k} required`)
const OUT = `outputs/landscapes/${A.scanId}`
const GB = A.gateBatch || 8
const WEB = 'Load WebSearch/WebFetch with ToolSearch "select:WebSearch,WebFetch". You may also use Bash (curl + python) to fetch and parse pages. Do not bypass logins or paywalls; for LinkedIn use search-result snippets.'
const RULES = `Today is ${A.today}. Evidence standard (docs/methodology.md): record a URL for every finding; tier sources T1 (registry: MCA via Zauba Corp/Tofler/thecompanycheck, NGO Darpan, Gates grants database), T2 (funder portfolio page, reputable media), T3 (the organization's own site or LinkedIn), T4 (weak directories, which never decide anything). Never guess or invent; prefer the most authoritative and most recent source; watch for namesakes.`
const CRIT = `Read the criteria file ${A.criteriaPath} first. Apply its definitions and [INTERPRETATION] notes exactly.`

const SCHEDULE_CALIBRATION = `CALIBRATION FOR SCHEDULE VII (set by the program team): read items (i)-(iii) by WHO BENEFITS and HOW, not by the headline sector.
Organizations in the program team's current cohort, e.g. Farmers for Forests (forest restoration that pays smallholder farmers) and Adalat AI (court tech that
speeds justice for undertrials and poor litigants), PASS. So: work whose end beneficiaries are socially or economically disadvantaged people and which reduces
inequalities they face (access to justice, citizen voice in welfare schemes, digital public goods for public services) counts under (iii); environmental work whose
core mechanism raises farmer or community incomes counts under (i)/(ii); air-pollution and environmental-health work counts as preventive health care under (i).
FAIL only when there is no plausible, direct link to beneficiaries under (i)-(iii) (for example pure philanthropy infrastructure). If it is borderline, PASS with a flag explaining the link.`
const STATUS = { type: 'string', enum: ['Pass', 'Fail', 'Unclear', 'Not checked'] }
const GATE_SCHEMA = {
  type: 'object',
  properties: {
    results: { type: 'array', items: { type: 'object', properties: {
      name: { type: 'string' }, website: { type: 'string' },
      org_type: { type: 'string', description: 'implementer | tech platform | grantmaker/intermediary | research/think-tank | academic | network/association | CSR foundation | for-profit | government | international org | other' },
      L1: STATUS, L1_legal_form: { type: 'string' }, L1_evidence: { type: 'string' }, L1_source: { type: 'string' }, L1_tier: { type: 'string' },
      L2: STATUS, L2_founded: { type: 'string' }, L2_evidence: { type: 'string' }, L2_source: { type: 'string' }, L2_tier: { type: 'string' },
      hq: { type: 'string' }, one_liner: { type: 'string' },
      outcome: { type: 'string', enum: ['Advance', 'Eliminated at L1', 'Eliminated at L2'] },
      reason: { type: 'string' } },
      required: ['name', 'L1', 'L1_evidence', 'L2', 'outcome', 'reason'] } },
  },
  required: ['results'],
}
const VERIFY_SCHEMA = {
  type: 'object',
  properties: { reviews: { type: 'array', items: { type: 'object', properties: {
    name: { type: 'string' }, upheld: { type: 'boolean' },
    L1: STATUS, L1_legal_form: { type: 'string' }, L1_note: { type: 'string' }, L1_source: { type: 'string' },
    L2: STATUS, L2_founded: { type: 'string' }, L2_note: { type: 'string' }, L2_source: { type: 'string' },
    reason: { type: 'string' } }, required: ['name', 'upheld', 'L1', 'L2', 'reason'] } } },
  required: ['reviews'],
}
const CHECK = { type: 'object', properties: { status: { type: 'string' }, finding: { type: 'string' }, sources: { type: 'array', items: { type: 'string' } } }, required: ['status', 'finding', 'sources'] }
const DEEP_SCHEMA = {
  type: 'object',
  properties: {
    name: { type: 'string' }, website: { type: 'string' }, one_liner: { type: 'string' }, hq: { type: 'string' },
    sector: { type: 'string' }, product: { type: 'string' },
    tech_first: CHECK, tested: CHECK, responsible_ai: CHECK,
    reach_metrics: { type: 'string' }, funding_backers: { type: 'string' }, team_size: { type: 'string' },
    L3_rating: { type: 'string', enum: ['Strong', 'Good', 'Weak', 'Flagged'] }, L3_reason: { type: 'string' },
    founders: { type: 'array', items: { type: 'object', properties: {
      name: { type: 'string' }, role: { type: 'string' }, linkedin: { type: 'string' }, background: { type: 'string' },
      full_time: { type: 'string', enum: ['Yes', 'Likely', 'Unclear', 'No'] }, full_time_evidence: { type: 'string' }, sources: { type: 'array', items: { type: 'string' } } },
      required: ['name', 'role', 'background', 'full_time'] } },
    contact: { type: 'string' }, recent_activity: { type: 'string' },
    red_flags: { type: 'array', items: { type: 'string' } }, insights: { type: 'array', items: { type: 'string' } },
  },
  required: ['name', 'tech_first', 'tested', 'responsible_ai', 'L3_rating', 'L3_reason', 'founders'],
}
const HARVEST_SCHEMA = {
  type: 'object',
  properties: {
    funder: { type: 'string' }, source_urls: { type: 'array', items: { type: 'string' } },
    complete: { type: 'boolean' }, coverage_note: { type: 'string' },
    orgs: { type: 'array', items: { type: 'object', properties: {
      name: { type: 'string' }, website: { type: 'string' }, profile_url: { type: 'string' }, cohort_or_year: { type: 'string' },
      sector: { type: 'string' }, location: { type: 'string' }, description: { type: 'string' }, people: { type: 'string' },
      funder_says_nonprofit: { type: 'string', enum: ['yes', 'no', 'not stated'] },
      india_presence: { type: 'string', enum: ['yes', 'no', 'unclear'] } }, required: ['name', 'india_presence'] } },
  },
  required: ['funder', 'source_urls', 'complete', 'coverage_note', 'orgs'],
}
const CAND_SCHEMA = { type: 'object', properties: { candidates: { type: 'array', items: { type: 'object', properties: {
  name: { type: 'string' }, website: { type: 'string' }, why: { type: 'string' } }, required: ['name', 'why'] } } }, required: ['candidates'] }
const SCORE_SCHEMA = { type: 'object', properties: { funders: { type: 'array', items: { type: 'object', properties: {
  name: { type: 'string' }, website: { type: 'string' }, hq: { type: 'string' }, type: { type: 'string' },
  portfolio_url: { type: 'string' }, portfolio_public: { type: 'string' },
  scores: { type: 'array', items: { type: 'object', properties: { attribute: { type: 'string' }, score: { type: 'number', enum: [0, 0.5, 1] }, evidence: { type: 'string' }, source: { type: 'string' } }, required: ['attribute', 'score', 'evidence'] } },
  total: { type: 'number' }, summary: { type: 'string' } }, required: ['name', 'scores', 'total', 'summary'] } } }, required: ['funders'] }

const STOP = /\b(the|foundation|india|trust|society|org|pvt|ltd|limited|inc|association)\b/g
const norm = n => (n || '').toLowerCase().replace(/&/g, ' and ').replace(/[^a-z0-9 ]+/g, ' ').replace(STOP, ' ').replace(/\s+/g, ' ').trim()
const dom = u => { const m = (u || '').toLowerCase().match(/^(?:https?:\/\/)?(?:www\.)?([^\/?#@]+)/); return m && m[1].includes('.') ? m[1] : '' }
const chunk = (a, n) => { const o = []; for (let i = 0; i < a.length; i += n) o.push(a.slice(i, i + n)); return o }
const pad = (i, n = 3) => String(i).padStart(n, '0')
const EXCL = new Set((A.excludeNames || []).map(norm).filter(Boolean))
const isExcluded = o => EXCL.has(norm(o.name)) || (o.also_listed_as || []).some(n => EXCL.has(norm(n)))

// ---------------- Similar funders (runs alongside everything else) ----------------
const RUBRIC = [
  'Gives grant / philanthropic capital to non-profits',
  'Actively funds organizations in India (India office or India portfolio)',
  'Emphasises tech-first, digital or AI solutions in its funding',
  'Backs early-stage or growth-stage, relatively young organizations',
  'Focused on scale and measurable, evidence-backed impact',
  'Funds social sectors such as health, education, livelihoods, climate, justice or governance',
  'Provides non-financial support (capacity building, tech, mentoring, networks)',
  'Publishes its portfolio or grantee list publicly (scannable)',
  'Provides multi-year, unrestricted or catalytic funding',
  'Engages with responsible AI, digital public goods or tech-for-good ecosystems',
]
async function similarFunders() {
  if (!A.similarFunders) return null
  const refs = A.similarFunders.references
  const lenses = [
    'Indian philanthropies, family foundations, venture philanthropy funds, CSR-backed platforms and incubators/accelerators that fund Indian non-profits, especially tech-led ones',
    'global foundations and funders with India programs that back tech-for-good / AI-for-good / digital public goods non-profits (e.g. via grants, fellowships, accelerators)',
  ]
  const found = await parallel(lenses.map((l, i) => () => agent(
    `Find funders that are similar to this reference set: ${refs.join(', ')}. Focus lens: ${l}.
First understand what the reference funders have in common (read their sites briefly). Then list 15-25 candidate funders that resemble them.
Exclude: ${[...refs, ...(A.similarFunders.exclude || [])].join(', ')}. ${WEB} Return name, website and why it resembles the set.`,
    { label: `similar:discover-${i + 1}`, phase: 'Similar funders', schema: CAND_SCHEMA })))
  const seen = new Map()
  found.filter(Boolean).flatMap(f => f.candidates).forEach(c => { const k = dom(c.website) || norm(c.name); if (k && !seen.has(k)) seen.set(k, c) })
  const cands = [...seen.values()]
  log(`Similar funders: ${cands.length} candidates to score`)
  const scored = await parallel(chunk(cands, 5).map((b, i) => () => agent(
    `Score each candidate funder against a 10-attribute similarity rubric derived from the reference set (${refs.join(', ')}).
Score each attribute 1 (clearly true, with evidence), 0.5 (partly or unclear) or 0 (not true). The total is out of 10; >= 7 means at least a 70% match.
RUBRIC:\n${RUBRIC.map((r, j) => `${j + 1}. ${r}`).join('\n')}
CANDIDATES: ${JSON.stringify(b)}
Verify each score on the funder's own website or reputable sources (give a URL). Find their portfolio/grantee page URL if one exists. ${WEB} ${RULES}
Save your structured result to ${OUT}/similar-funders/batch-${pad(i + 1, 2)}.json (create directories), then return it.`,
    { label: `similar:score-${i + 1}`, phase: 'Similar funders', schema: SCORE_SCHEMA })))
  const all = scored.filter(Boolean).flatMap(s => s.funders)
  log(`Similar funders: ${all.filter(f => f.total >= 7).length} of ${all.length} score >= 7/10`)
  return all
}

// ---------------- Gate / Verify / Deep pipeline helpers ----------------
function gatePrompt(src) {
  return `You are screening organizations in strict order: Level 1, then Level 2. ${CRIT}
LEVEL 1 – registered Indian non-profit (Trust / Society / Section 8 company). Pass only with an explicit statement or record: the funder listing
says non-profit, or the org states its Indian registration (12A/80G/FCRA/CSR-1/Section 8/trust or society registration/NGO Darpan), or a registry shows it.
If no such statement is found -> L1 = Fail ("not stated as a registered non-profit") and outcome "Eliminated at L1"; set L2 = "Not checked".
Government bodies, universities, public research institutes, for-profit companies and foreign entities without an Indian non-profit entity fail L1.
LEVEL 2 AGE (only if L1 = Pass) – the REGISTRATION date of the Indian non-profit entity must be on or after 1 Jan 2016. Find it in a registry (MCA incorporation date via
Zauba Corp/Tofler/thecompanycheck for Section 8 companies, NGO Darpan, trust/society registration, 12A/80G records) or the org's legal page/annual report.
Earlier informal operations, student projects, volunteer phases, foreign parent entities and pilots do NOT count. A renamed or re-registered continuation of
the same entity keeps the original date; if the work is legally hosted by an older Indian non-profit, the host's date counts.
If the registration date cannot be established -> L2 = "Unclear" and outcome "Eliminated at L2" (flag "registration date not verifiable").
Also classify org_type (implementer, tech platform, grantmaker/intermediary, research/think-tank, academic, network/association, CSR foundation, for-profit, government, international org, other).
ORGANIZATIONS: ${src}
Method: for each org, check the funder listing, the org's website (About/Legal/Donate/Annual report pages usually state registration and founding year),
and a registry or independent source for the founding date. ${WEB} ${RULES}`
}

async function gate(batch, label) {
  const src = batch.file
    ? `Read the JSON array in ${batch.file} (repository path). Screen EVERY organization in it.`
    : JSON.stringify(batch.orgs)
  const res = await agent(`${gatePrompt(src)}
Save your structured result to ${OUT}/gate/${label}.json (create directories), then return it.`,
    { label: `gate:${label}`, phase: 'Gate', schema: GATE_SCHEMA })
  if (!res) throw new Error(`gate ${label} returned no result`)
  return res.results
}

async function verify(survivors, label) {
  if (!survivors.length) return []
  const res = await agent(`You are an independent skeptic. Each organization below PASSED Level 1 (registered Indian non-profit) and ALL Level 2 checks
in a first screen (operating since 2016 or later, and every other Level 2 check in the criteria file, e.g. not an incubator/accelerator and work under
Schedule VII items (i)-(iii)). Try hard to REFUTE those passes. ${CRIT}
- L1: confirm an Indian non-profit entity actually exists (registry, registration numbers, legal page, funder statement). Is it really a for-profit, a program of an older org, a foreign entity, or a government body?
- L2 age: the REGISTRATION date of the Indian non-profit entity must be 2016 or later. Look for an older registration of the same entity (earlier name, re-registration),
  or an older Indian non-profit that legally hosts the work. Earlier informal operations, student projects, volunteer phases, foreign parents and pilots do NOT count.
- L2 incubator: is its primary model actually incubating/accelerating/investing in other ventures? If so, it fails.
- Schedule VII items (i)-(iii) is a FLAG ONLY (the program team reviews it later): comment on it in L2_note, but NEVER overturn or set L2 = Fail because of it. ${SCHEDULE_CALIBRATION}
L1 (registered Indian non-profit) and age (registration 2016+) are HARD gates; the incubator check also eliminates. Set L2 = "Pass" unless age or incubator fails.
upheld = true only if L1, age and the incubator check survive. Put the reason for any L2 failure in L2_note. Otherwise give the corrected L1/L2 status with the source.
FIRST-SCREEN RESULTS: ${JSON.stringify(survivors)}
${A.survivorsFile ? `Full first-screen evidence (L1/L2 age) is in ${A.survivorsFile} (repository path).` : ''}
${WEB} ${RULES}
Save your structured result to ${OUT}/verify/${label}.json (create directories), then return it.`,
    { label: `verify:${label}`, phase: 'Verify', schema: VERIFY_SCHEMA })
  if (!res) throw new Error(`verify ${label} returned no result; not treating survivors as verified`)
  return res.reviews
}

async function deep(org) {
  const slug = (org.name || 'org').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 60)
  return agent(`Deep research on one organization that passed the hard gates: Level 1 (registered Indian non-profit) and Level 2 (Indian entity registered 2016 or later, not an incubator). Its Schedule VII (i)-(iii) fit is a separate flag reviewed later; do not let it affect the Level 3 rating. ${CRIT}
ORGANIZATION: ${JSON.stringify(org)}

PART A – LEVEL 3 (rate it; this RANKS, it never removes):
1. tech_first: is the organization BUILDING in the technology space alongside its social-sector work? Understand what they actually do; do not
   keyword-match on words like "product", "AI" or "platform" in a portfolio blurb. Look for real signals: an in-house app/platform/software/data system
   or digital public good they build and maintain, open-source repositories (GitHub), a tech/engineering team or CTO, engineering job postings,
   product documentation, app-store listings, government or partner deployments of their tech. A product need not be AI.
   status must start with one of: "Tech-first (core)" = technology they build is the core delivery mechanism; "Tech-building" = substantial in-house
   tech built alongside programs; "Tech-enabled only" = uses off-the-shelf tools (WhatsApp, Excel, CRM) without building tech; "Not evident" = no tech building found.
2. tested: is the solution already tested, with meaningful reach (not small or low-impact)? Give concrete numbers (users, beneficiaries, states,
   institutions, government adoption), pilots, evaluations, with dates. status: "Pass" / "Partial" / "Not evident".
3. responsible_ai: does it use AI? If yes, find public evidence of responsible-AI commitment (AI/ethics principles, privacy and consent policy, bias
   or safety evaluation, human-in-the-loop, open-source/openness, responsible-AI partnerships). status: "Pass" / "Partial" / "No evidence" / "N/A (no AI)".
   Organizations that do not use AI are NOT penalised.
   L3_rating: "Strong" = Tech-first (core) or Tech-building + tested Pass + (responsible AI Pass/Partial, or N/A); "Good" = tech-first/building + tested
   Pass/Partial, but uses AI with no responsible-AI evidence, or testing only Partial; "Weak" = Tech-enabled only, or tech present but not yet tested;
   "Flagged" = tech building not evident (kept on the list for a human look; explain what you checked).
PART B – FOUNDERS: every founder/co-founder: name, role, public LinkedIn URL, background (education, prior roles/ventures), full_time (Yes / Likely / Unclear / No)
   with the evidence (current role is the only role listed, statements in bios or interviews). Also the best public contact (org email or contact page).
Also capture: funding/backers, team size, a dated sign of recent activity (last 12 months), red flags, and 2-3 non-obvious insights useful for outreach.
Depth: read the website beyond the homepage (About, Team, Product, Impact/Annual report, Careers, Blog), plus at least 3 independent sources. ${WEB} ${RULES}
Every finding needs source URLs. Save your structured result to ${OUT}/deep/${slug}.json (create directories), then return it.`,
    { label: `deep:${org.name}`, phase: 'Deep', schema: DEEP_SCHEMA })
}


const L2X_SCHEMA = {
  type: 'object',
  properties: { results: { type: 'array', items: { type: 'object', properties: {
    name: { type: 'string' },
    not_incubator: STATUS, incubator_note: { type: 'string' },
    schedule_vii: { type: 'string', enum: ['Pass', 'Pass (flagged: secondary area)', 'Fail', 'Unclear'] },
    schedule_items: { type: 'string' }, schedule_note: { type: 'string' },
    other_checks: { type: 'string' },
    sources: { type: 'array', items: { type: 'string' } },
    outcome: { type: 'string', enum: ['Advance', 'Eliminated at L2'] }, reason: { type: 'string' } },
    required: ['name', 'not_incubator', 'schedule_vii', 'outcome', 'reason'] } } },
  required: ['results'],
}

async function level2plus(orgs, label) {
  if (!orgs.length) return []
  const res = await agent(`These organizations passed Level 1 and the Level 2 AGE check. ${CRIT}
HARD GATES (decided by the program team): Level 1 (registered Indian non-profit) and the AGE check are the only hard eliminations, plus L2.not_incubator.
Schedule VII is NOT an elimination: it is a FLAG the program team will review later. Now apply the remaining Level 2 checks:
- L2.not_incubator: FAIL if the organization's primary model is incubating, accelerating or investing in other ventures/organizations
  (incubators, accelerators, venture-philanthropy platforms, technology business incubators, including government-promoted ones). Running its own
  fellowship or capacity-building program for its own beneficiaries is not incubation.
- L2.schedule_vii (FLAG ONLY, never eliminates): "Pass" if a core program substantially falls under Schedule VII (Companies Act, 2013) item (i) hunger/poverty/malnutrition/health care/
  sanitation/safe drinking water, (ii) education/special education/vocational skills/livelihood enhancement, or (iii) gender equality/women's
  empowerment/homes and hostels for women, orphans and seniors/reducing inequalities faced by socially and economically backward groups.
  "Flag: outside (i)-(iii)" if the work is only under other items (environment/agroforestry/water conservation (iv), heritage (v), research & incubators (ix), rural development (x), etc.)
  or outside Schedule VII (philanthropy infrastructure, think-tank only). Use "Pass (flagged: secondary area)" when (i)-(iii) is a significant but secondary area.
  Name the exact item(s) in schedule_items (e.g. "(i) preventive health care; (iii) inequalities") and justify from what the organization actually does.
${SCHEDULE_CALIBRATION}
Understand each organization's actual programs from its website and reliable sources; do not keyword-match. outcome = "Advance" unless the organization is clearly an incubator/accelerator
("Eliminated at L2" with the reason). Schedule VII results of any kind (Pass, secondary area, outside (i)-(iii), unclear) ALWAYS advance; record the flag and
reasoning in schedule_vii/schedule_note so the team can review it. If the incubator question is genuinely unclear, advance and flag it in the reason.
ORGANIZATIONS: ${JSON.stringify(orgs)}
${A.survivorsFile ? `Full first-screen evidence for these organizations is in ${A.survivorsFile} (repository path).` : ''}
${WEB} ${RULES}
Save your structured result to ${OUT}/level2plus/${label}.json (create directories), then return it.`,
    { label: `level2+:${label}`, phase: 'Level 2+', schema: L2X_SCHEMA })
  if (!res) throw new Error(`level2+ ${label} returned no result`)
  return res.results
}

const REAGE_SCHEMA = {
  type: 'object',
  properties: { results: { type: 'array', items: { type: 'object', properties: {
    name: { type: 'string' }, website: { type: 'string' },
    entity_name: { type: 'string' }, entity_type: { type: 'string' }, registration_date: { type: 'string' },
    L2: { type: 'string', enum: ['Pass', 'Fail', 'Unclear'] }, evidence: { type: 'string' }, source: { type: 'string' }, tier: { type: 'string' },
    earlier_operations_note: { type: 'string' } },
    required: ['name', 'L2', 'registration_date', 'evidence'] } } },
  required: ['results'],
}
async function reAge(orgs, label) {
  const res = await agent(`These organizations were eliminated in an earlier screen on the Level 2 AGE check under an older rule that counted earlier operations
and predecessor projects. The rule is now: the REGISTRATION date of the Indian non-profit entity (trust, society or Section 8 company) must be on or after 1 Jan 2016. ${CRIT}
For EACH organization, identify its Indian non-profit legal entity and that entity's registration/incorporation date: MCA incorporation date (Zauba Corp, Tofler,
thecompanycheck; the CIN contains the year, e.g. U85300MH2017NPL...), NGO Darpan, trust/society registration, 12A/80G records, legal page or annual report.
Earlier informal operations, student projects, volunteer phases, foreign parent entities and pilots do NOT count. A renamed or re-registered continuation of the same
entity keeps the original date; if the work is legally hosted by an older Indian non-profit, that host's date counts. L2 = Pass (registered 2016 or later),
Fail (registered before 2016), or Unclear (registration date not found). Note earlier operations in earlier_operations_note for transparency.
Many of these are long-established organizations: confirm quickly from the registry, but do not guess.
ORGANIZATIONS (with what the earlier screen found): ${JSON.stringify(orgs)}
${WEB} ${RULES}
Save your structured result to ${OUT}/reage/${label}.json (create directories), then return it.`,
    { label: `re-age:${label}`, phase: 'Gate', schema: REAGE_SCHEMA })
  if (!res) throw new Error(`re-age ${label} returned no result`)
  return res.results
}

async function processBatch(batch, label) {
  const gated = await gate(batch, label)
  const ageOk = gated.filter(r => r.outcome === 'Advance' && r.L1 === 'Pass' && r.L2 === 'Pass')
  return afterGate(ageOk, label, gated.length)
}

async function afterGate(ageOk0, label, screenedCount) {
  // The program team's own portfolio (alumni and current cohorts) is never an outreach target.
  const ageOk = ageOk0.filter(a => !isExcluded(a))
  const alumni = ageOk0.filter(a => isExcluded(a)).map(a => a.name)
  if (alumni.length) log(`${label}: skipped (already in the program team's portfolio): ${alumni.join(', ')}`)
  const l2 = await level2plus(ageOk, label)
  const adv = ageOk.filter(a => { const r = l2.find(x => norm(x.name) === norm(a.name)); return r && r.outcome === 'Advance' })
    .map(a => ({ ...a, level2plus: l2.find(x => norm(x.name) === norm(a.name)) }))
  const l2out = ageOk.length - adv.length
  if (l2out) log(`${label}: ${l2out} eliminated by the other Level 2 checks`)
  const reviews = await verify(adv, label)
  const verified = adv.filter(a => {
    const r = reviews.find(v => norm(v.name) === norm(a.name))
    return !r || (r.upheld && r.L1 === 'Pass' && r.L2 === 'Pass')
  })
  const dropped = adv.filter(a => !verified.includes(a)).map(a => a.name)
  if (dropped.length) log(`${label}: verifier overturned ${dropped.join(', ')}`)
  const deepRes = await parallel(verified.map(o => () => deep(o)))
  return { label, screened: screenedCount, ageOk: ageOk.length, advanced: adv.length, verified: verified.map(v => v.name), overturned: dropped, deep: deepRes.filter(Boolean).map(d => ({ name: d.name, L3: d.L3_rating })) }
}

// ---------------- Run ----------------
if (A.deepOnly) {
  // Orgs already verified through L1 + L2 whose Level 3 / founders step did not finish.
  log(`Deep-only mode: ${A.deepOnly.length} verified organizations`)
  const res = await parallel(A.deepOnly.map(o => () => deep(o)))
  const failed = A.deepOnly.filter((o, i) => !res[i]).map(o => o.name)
  if (failed.length) log(`Deep runs that failed and need a re-run: ${failed.join(', ')}`)
  return { scanId: A.scanId, mode: 'deep-only', failed, deep: res.filter(Boolean).map(d => ({ name: d.name, L3: d.L3_rating })) }
}
if (A.reAge) {
  const groups = chunk(A.reAge, A.reAgeBatch || 10).map((orgs, i) => ({ orgs, label: `${A.labelPrefix || 'reage'}-${pad(i + 1)}` }))
  log(`Re-age mode: ${A.reAge.length} organizations re-checked on registration date, in ${groups.length} groups`)
  const res = await pipeline(groups,
    g => reAge(g.orgs, g.label),
    (r, g) => {
      const passed = (r || []).filter(x => x.L2 === 'Pass').map(x => ({ ...(g.orgs.find(o => norm(o.name) === norm(x.name)) || {}), name: x.name,
        founded: `registered ${x.registration_date}`, entity: x.entity_name }))
      if (passed.length) log(`${g.label}: now pass age: ${passed.map(p => p.name).join(', ')}`)
      return passed.length ? afterGate(passed, g.label, g.orgs.length) : { label: g.label, screened: g.orgs.length, ageOk: 0, advanced: 0, verified: [], overturned: [], deep: [] }
    })
  const ok = res.filter(Boolean)
  const failedGroups = groups.filter((g, i) => !res[i]).map(g => g.label)
  if (failedGroups.length) log(`Groups that failed and need a re-run: ${failedGroups.join(', ')}`)
  return { scanId: A.scanId, mode: 're-age', groups: groups.length, failedGroups,
    nowPassAge: ok.reduce((n, r) => n + r.ageOk, 0), passedLevel2: ok.reduce((n, r) => n + r.advanced, 0),
    verified: ok.flatMap(r => r.verified), overturned: ok.flatMap(r => r.overturned), deep: ok.flatMap(r => r.deep) }
}
if (A.survivors) {
  const sb = A.survivorBatch || 4
  const groups = chunk(A.survivors, sb).map((orgs, i) => ({ orgs, label: `${A.labelPrefix || 'resume'}-${pad(i + 1)}` }))
  log(`Resume mode: ${A.survivors.length} organizations that passed L1 + L2 age, in ${groups.length} groups`)
  const res = await pipeline(groups, g => afterGate(g.orgs, g.label, g.orgs.length))
  const ok = res.filter(Boolean)
  const failedGroups = groups.filter((g, i) => !res[i]).map(g => g.label)
  if (failedGroups.length) log(`Groups that failed and need a re-run: ${failedGroups.join(', ')}`)
  return {
    scanId: A.scanId, mode: 'resume', groups: groups.length, failedGroups,
    ageOk: ok.reduce((n, r) => n + r.ageOk, 0), passedLevel2: ok.reduce((n, r) => n + r.advanced, 0),
    verified: ok.flatMap(r => r.verified), overturned: ok.flatMap(r => r.overturned), deep: ok.flatMap(r => r.deep),
  }
}
const similarP = similarFunders()

phase('Harvest')
const known = new Set((A.knownNames || []).map(norm))
const harvests = await parallel((A.harvest || []).map(f => () => agent(
  `Harvest the COMPLETE portfolio (current and alumni grantees/partners) of ${f.name}. Start: ${f.portfolio_url}. ${f.notes || ''}
Follow pagination, "load more" endpoints, filters, sub-pages, sitemaps and annual reports if the site lists partners there. ${WEB}
For each org: name, website, funder profile URL, cohort/year, sector, location, description, named founders/leaders,
funder_says_nonprofit (yes/no/not stated, i.e. does the FUNDER's page describe it as a non-profit?) and india_presence (yes/no/unclear: does it have an Indian entity or operations?).
Record what the pages say; do not guess. Set complete=false and explain if you could not get everything.
Save your structured result to ${OUT}/harvest/${f.id}.json (create directories), then return it.`,
  { label: `harvest:${f.id}`, phase: 'Harvest', schema: HARVEST_SCHEMA })))

const fresh = [], skippedNonIndia = [], dupes = []
harvests.forEach((h, i) => {
  const f = A.harvest[i]
  if (!h) { log(`Harvest FAILED for ${f.name}`); return }
  log(`${f.name}: ${h.orgs.length} orgs, complete=${h.complete}. ${h.coverage_note}`)
  for (const o of h.orgs) {
    const k = norm(o.name)
    if (known.has(k) || fresh.some(x => norm(x.name) === k || (dom(x.website) && dom(x.website) === dom(o.website)))) { dupes.push(`${o.name} (${f.name})`); continue }
    if (o.india_presence === 'no') { skippedNonIndia.push({ name: o.name, funder: f.name }); continue }
    fresh.push({ name: o.name, website: o.website || '', funders: [f.name], source_url: o.profile_url || f.portfolio_url,
      listing: `${f.name} portfolio (${o.cohort_or_year || ''}, ${o.sector || ''}, ${o.location || ''}; funder says non-profit: ${o.funder_says_nonprofit || 'not stated'}): ${(o.description || '').slice(0, 350)}`, people: o.people || '' })
  }
})
log(`Harvested orgs to screen: ${fresh.length}; duplicates of known orgs: ${dupes.length}; no Indian presence per funder listing (eliminated at L1): ${skippedNonIndia.length}`)

const batches = [
  ...(A.batchFiles || []).map((file, i) => ({ file, label: `${A.filePrefix || 'file'}-${pad(i + 1)}` })),
  ...chunk(fresh, GB).map((orgs, i) => ({ orgs, label: `${A.labelPrefix || 'harvest'}-${pad(i + 1)}` })),
]
log(`Gate batches: ${batches.length}`)
const results = await pipeline(batches, b => processBatch(b, b.label))
const similar = await similarP

const ok = results.filter(Boolean)
const tot = ok.reduce((s, r) => ({ screened: s.screened + r.screened, advanced: s.advanced + r.advanced, verified: s.verified + r.verified.length, overturned: s.overturned + r.overturned.length }), { screened: 0, advanced: 0, verified: 0, overturned: 0 })
const failedBatches = batches.filter((b, i) => !results[i]).map(b => b.label)
if (failedBatches.length) log(`Batches that failed and need a re-run: ${failedBatches.join(', ')}`)
return {
  scanId: A.scanId, outDir: OUT, batches: batches.length, failedBatches,
  ...tot, nonIndiaSkipped: skippedNonIndia, duplicates: dupes,
  deep: ok.flatMap(r => r.deep),
  similarFunders: similar ? similar.map(f => ({ name: f.name, total: f.total })).sort((a, b) => b.total - a.total) : null,
}
