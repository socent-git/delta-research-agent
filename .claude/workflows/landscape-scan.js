export const meta = {
  name: 'landscape-scan',
  description: 'Harvest funder/fellowship portfolios, dedupe, screen every org on hard gates, deep-assess the shortlist, rank for outreach',
  whenToUse: 'The user wants to scan one or more funder/accelerator portfolios (or any list of organizations) for candidates that meet a 2- or 3-level criteria profile',
  phases: [
    { title: 'Frame', detail: 'turn the criteria into testable checks (once for the whole scan)' },
    { title: 'Harvest', detail: 'one agent per portfolio extracts the full organization list' },
    { title: 'Screen', detail: 'batched quick screen of every organization on the hard-gate checks' },
    { title: 'Assess', detail: 'assess-org (lite) on each shortlisted organization' },
    { title: 'Rank', detail: 'merge files, build ranked shortlist and scan summary' },
  ],
}

// ---------------------------------------------------------------------------
// args: {
//   scanId: string (required)              – e.g. "2026-12-act-drk-eg"
//   today: string YYYY-MM-DD (required)
//   criteria: string (required)            – criteria YAML path or plain-language conditions
//   funders?: Array<{id,name,portfolio_url,notes?}> – portfolios to harvest (see sources/funders.yaml)
//   orgs?: Array<{name,website?,funders?,context?}> – OR / ALSO a pre-built list of organizations (skips harvest for these)
//   harvestFilter?: string                 – listing-level pre-filter, e.g. "cohort year >= 2016"; excluded counts are logged
//   screenBatch?: number                   – orgs per screening agent (default 8)
//   deepLimit?: number                     – max orgs to assess in depth (default 12)
//   depth?: 'lite' | 'deep'                – depth of shortlist assessments (default 'lite')
//   maxPerFunder?: number                  – optional cap on orgs taken per funder (logged)
// }
// ---------------------------------------------------------------------------
const A = args || {}
for (const k of ['scanId', 'today', 'criteria']) if (!A[k]) throw new Error(`landscape-scan: args.${k} is required`)
if (!(A.funders && A.funders.length) && !(A.orgs && A.orgs.length)) throw new Error('landscape-scan: give args.funders and/or args.orgs')
const OUT = `outputs/landscapes/${A.scanId}`
const BATCH = A.screenBatch || 8
const DEEP_LIMIT = A.deepLimit == null ? 12 : A.deepLimit
const DEPTH = A.depth === 'deep' ? 'deep' : 'lite'

const WEB = 'Use WebSearch/WebFetch (load via ToolSearch "select:WebSearch,WebFetch"); for large or paginated listings you may use Bash with curl + python to fetch and parse HTML/JSON endpoints.'

// ---------------- Schemas ----------------
const FRAME_SCHEMA = {
  type: 'object',
  properties: {
    profile_id: { type: 'string' }, purpose: { type: 'string' },
    levels: { type: 'array', items: { type: 'object', properties: {
      level: { type: 'integer' }, name: { type: 'string' }, gate: { type: 'string', enum: ['hard', 'soft'] },
      checks: { type: 'array', items: { type: 'object', properties: {
        id: { type: 'string' }, question: { type: 'string' }, pass_definition: { type: 'string' },
        fail_definition: { type: 'string' }, evidence_needed: { type: 'string' } }, required: ['id', 'question', 'pass_definition'] } } },
      required: ['level', 'name', 'gate', 'checks'] } },
    decision_rule: { type: 'string' }, outreach_focus: { type: 'string' }, assumptions: { type: 'array', items: { type: 'string' } },
  },
  required: ['profile_id', 'purpose', 'levels', 'decision_rule', 'assumptions'],
}
const HARVEST_SCHEMA = {
  type: 'object',
  properties: {
    funder: { type: 'string' },
    source_urls: { type: 'array', items: { type: 'string' } },
    total_listed: { type: 'integer' },
    excluded_by_filter: { type: 'integer' },
    complete: { type: 'boolean' },
    coverage_note: { type: 'string' },
    orgs: { type: 'array', items: { type: 'object', properties: {
      name: { type: 'string' }, website: { type: 'string' }, profile_url: { type: 'string' },
      cohort_or_year: { type: 'string' }, sector: { type: 'string' }, location: { type: 'string' },
      description: { type: 'string' }, people: { type: 'string' } }, required: ['name'] } },
  },
  required: ['funder', 'source_urls', 'complete', 'coverage_note', 'orgs'],
}
const SCREEN_SCHEMA = {
  type: 'object',
  properties: {
    results: { type: 'array', items: { type: 'object', properties: {
      name: { type: 'string' }, website: { type: 'string' },
      founded: { type: 'string' }, hq: { type: 'string' }, one_liner: { type: 'string' },
      checks: { type: 'array', items: { type: 'object', properties: {
        id: { type: 'string' }, status: { type: 'string', enum: ['pass', 'partial', 'fail', 'unknown'] },
        note: { type: 'string' }, url: { type: 'string' } }, required: ['id', 'status', 'note'] } },
      screen: { type: 'string', enum: ['advance', 'reject', 'unclear'] },
      priority: { type: 'integer', minimum: 1, maximum: 5 },
      reason: { type: 'string' } },
      required: ['name', 'checks', 'screen', 'priority', 'reason'] } },
  },
  required: ['results'],
}

// ---------------- Helpers ----------------
const STOP = /\b(the|foundation|india|pvt|private|ltd|limited|inc|llc|llp|org|trust|society|technologies|technology|tech|labs?|solutions)\b/g
function normName(n) { return (n || '').toLowerCase().replace(/&/g, ' and ').replace(/[^a-z0-9 ]+/g, ' ').replace(STOP, ' ').replace(/\s+/g, ' ').trim() }
function domain(u) { const m = (u || '').toLowerCase().match(/^(?:https?:\/\/)?(?:www\.)?([^\/?#]+)/); return m && m[1] && m[1].includes('.') ? m[1] : '' }
function chunk(arr, n) { const out = []; for (let i = 0; i < arr.length; i += n) out.push(arr.slice(i, i + n)); return out }
function checksText(levels) {
  return levels.map(l => `LEVEL ${l.level}: ${l.name} [${l.gate} gate]\n` + l.checks.map(c =>
    `  - ${c.id}: ${c.question}\n      PASS if: ${c.pass_definition}${c.fail_definition ? `\n      FAIL if: ${c.fail_definition}` : ''}`).join('\n')).join('\n')
}

// ---------------- Frame ----------------
phase('Frame')
const frame = await agent(
  `Frame a research job. Convert the criteria into a precise, testable check structure.
CRITERIA INPUT: ${A.criteria}
(If it looks like a file path, Read it from the repository; otherwise treat it as the user's plain-language conditions.)
Keep the user's levels and intent; make every pass_definition concrete and observable; record each interpretation in "assumptions".
If no decision rule is given, use docs/methodology.md section 5. Today is ${A.today}.
Also save the framed result as JSON to ${OUT}/criteria-frame.json (create directories as needed).`,
  { label: 'frame-criteria', phase: 'Frame', schema: FRAME_SCHEMA })
if (!frame) throw new Error('landscape-scan: framing failed')
const HARD = frame.levels.filter(l => l.gate === 'hard')
const SCREEN_LEVELS = HARD.length ? HARD : [frame.levels[0]]

// ---------------- Harvest ----------------
phase('Harvest')
const harvests = await parallel((A.funders || []).map(f => () => agent(
  `You are harvesting the COMPLETE portfolio of one funder/fellowship/accelerator.
Funder: ${f.name} | Start URL: ${f.portfolio_url}${f.notes ? ` | Notes: ${f.notes}` : ''}

Find every organization in its portfolio (current and alumni, all cohorts/years/verticals): follow pagination, "load more" (look for the JSON/API
endpoint the page calls), filters, cohort/vertical sub-pages and sitemaps. ${WEB}
For each organization capture: name, website (if listed or obvious from the profile), the funder's profile URL, cohort/year funded,
sector, location, a short description, and named founders/fellows if listed. Record exactly what the listing says; do not guess.
${A.harvestFilter ? `PRE-FILTER: apply "${A.harvestFilter}" ONLY where the listing makes it unambiguous; count the excluded ones in excluded_by_filter and keep anything unclear.` : ''}
${A.maxPerFunder ? `Cap: return at most ${A.maxPerFunder} organizations (prefer the most recent cohorts) and say so in coverage_note.` : ''}
Set complete=false and explain in coverage_note if you could not get the full list (blocked pages, missing pagination, etc.).
Save your full structured result as JSON to ${OUT}/harvest/${f.id || normName(f.name).replace(/ /g, '-')}.json (create directories), then return it.`,
  { label: `harvest:${f.id || f.name}`, phase: 'Harvest', schema: HARVEST_SCHEMA })))

const coverage = []
const universe = new Map()
function addOrg(o, funderName) {
  const d = domain(o.website), n = normName(o.name)
  let key = null
  for (const [k, v] of universe) { if ((d && v.domain === d) || (n && v.norm === n)) { key = k; break } }
  if (!key) { key = d || n || o.name; universe.set(key, { name: o.name, website: o.website || '', domain: d, norm: n, funders: [], listing: [] }) }
  const u = universe.get(key)
  if (!u.website && o.website) { u.website = o.website; u.domain = d }
  for (const fn of [].concat(funderName || [], o.funders || [])) if (!u.funders.includes(fn)) u.funders.push(fn)
  u.listing.push({ funder: funderName || 'user-list', cohort: o.cohort_or_year, sector: o.sector, location: o.location, description: o.description, profile_url: o.profile_url, people: o.people || o.context })
}
harvests.forEach((h, i) => {
  const f = A.funders[i]
  if (!h) { coverage.push(`${f.name}: harvest FAILED`); return }
  coverage.push(`${h.funder || f.name}: ${h.orgs.length} orgs harvested${h.total_listed ? ` of ${h.total_listed} listed` : ''}${h.excluded_by_filter ? `, ${h.excluded_by_filter} excluded by pre-filter` : ''}; complete=${h.complete}. ${h.coverage_note}`)
  h.orgs.forEach(o => addOrg(o, f.name))
})
;(A.orgs || []).forEach(o => addOrg(o, null))
const orgs = [...universe.values()]
const multi = orgs.filter(o => o.funders.length > 1)
log(`Universe: ${orgs.length} unique organizations (${multi.length} appear in 2+ portfolios). ${coverage.join(' | ')}`)

// ---------------- Screen ----------------
const batches = chunk(orgs, BATCH)
const screened = await pipeline(batches,
  (batch, _b, bi) => agent(
    `You are screening organizations for a landscape scan. For EACH organization, quickly but honestly test the screening checks below.
Purpose: ${frame.purpose}

SCREENING CHECKS (hard gates):
${checksText(SCREEN_LEVELS)}

ORGANIZATIONS (with what the funder listing says):
${JSON.stringify(batch.map(o => ({ name: o.name, website: o.website, funders: o.funders, listing: o.listing })))}

Method per org: start from the listing, then check the org website (about/product) and at least one independent source (registry, funder profile,
reputable media) for the founding year and the core model. ${WEB}
Today is ${A.today}. Do not guess: use "unknown" when evidence is missing. Watch for name collisions.
screen = "reject" ONLY if a hard-gate check clearly fails on solid evidence; "advance" if all hard gates pass; otherwise "unclear".
priority 1-5 (5 = most promising) using the purpose and any soft-level signals you notice (e.g. multiple funders, recent activity, India presence).
Give the evidence URL for each check. Save your structured result as JSON to ${OUT}/screen/batch-${String(bi + 1).padStart(3, '0')}.json (create directories), then return it.`,
    { label: `screen:batch-${bi + 1}/${batches.length}`, phase: 'Screen', schema: SCREEN_SCHEMA }),
  (res, batch) => (res ? res.results : []).map(r => {
    const src = batch.find(o => normName(o.name) === normName(r.name)) || batch.find(o => o.domain && o.domain === domain(r.website)) || {}
    return { ...r, website: r.website || src.website, funders: src.funders || [], listing: src.listing || [] }
  }))

const results = screened.filter(Boolean).flat()
const missing = orgs.filter(o => !results.some(r => normName(r.name) === o.norm || (o.domain && domain(r.website) === o.domain)))
const advance = results.filter(r => r.screen === 'advance')
const unclear = results.filter(r => r.screen === 'unclear')
const rejected = results.filter(r => r.screen === 'reject')
log(`Screen: ${advance.length} advance, ${unclear.length} unclear, ${rejected.length} reject${missing.length ? `, ${missing.length} not returned by screeners: ${missing.map(m => m.name).join(', ')}` : ''}`)

// Rank: advance first, then unclear; by priority; multi-funder as a tie-break
const ranked = [...advance, ...unclear].sort((a, b) =>
  (a.screen === b.screen ? 0 : a.screen === 'advance' ? -1 : 1) || b.priority - a.priority || b.funders.length - a.funders.length)
const shortlist = ranked.slice(0, DEEP_LIMIT)
const notDeep = ranked.slice(DEEP_LIMIT)
if (notDeep.length) log(`Deep-assessment cap ${DEEP_LIMIT}: ${notDeep.length} screened-in orgs NOT deep-assessed (listed in summary): ${notDeep.map(r => r.name).join(', ')}`)

// ---------------- Assess ----------------
phase('Assess')
// Resolve the child workflow: saved name first, then file paths (named workflows are not always registered).
const ASSESS_REFS = ['assess-org', { scriptPath: '.claude/workflows/assess-org.js' }, { scriptPath: '/home/user/delta-research-agent/.claude/workflows/assess-org.js' }]
async function runAssess(childArgs) {
  let lastErr
  for (const ref of ASSESS_REFS) {
    try { return await workflow(ref, childArgs) } catch (e) {
      lastErr = e
      if (!/not found|unknown|unreadable|ENOENT|no such/i.test(String(e))) throw e
    }
  }
  throw lastErr
}
const assessments = await parallel(shortlist.map(r => () => runAssess({
  org: r.name,
  url: r.website,
  criteria: A.criteria,
  frame,
  funders: r.funders,
  context: `Screening notes: ${r.reason} | founded: ${r.founded || '?'} | hq: ${r.hq || '?'} | listing: ${JSON.stringify(r.listing).slice(0, 1200)}`,
  mode: DEPTH,
  today: A.today,
  outDir: `${OUT}/assessments`,
}).catch(e => ({ org: r.name, error: String(e) }))))

const done = assessments.filter(a => a && !a.error)
const failed = assessments.filter(a => a && a.error)
if (failed.length) log(`Assessment failed for: ${failed.map(f => f.org).join(', ')}`)

// ---------------- Rank ----------------
phase('Rank')
const summary = await agent(
  `Finish the landscape scan "${A.scanId}" (date ${A.today}). Do these steps in the repository:
1. Run: python3 tools/merge_scan.py ${OUT}   (combines harvest/ and screen/ files into universe.csv and screen.csv)
2. Run: python3 tools/render.py shortlist ${OUT}/assessments --out ${OUT}/shortlist
3. Write ${OUT}/README.md: a concise scan summary for a program team with
   - criteria used (${A.criteria}) and the framing assumptions: ${JSON.stringify(frame.assumptions)}
   - coverage per portfolio: ${JSON.stringify(coverage)}
   - funnel: ${orgs.length} unique orgs → screened ${results.length} → advance ${advance.length} / unclear ${unclear.length} / reject ${rejected.length} → deep-assessed ${done.length}${failed.length ? ` (${failed.length} failed: ${failed.map(f => f.org).join(', ')})` : ''}
   - orgs in 2+ portfolios: ${JSON.stringify(multi.map(m => `${m.name} (${m.funders.join(', ')})`))}
   - the ranked shortlist table (embed ${OUT}/shortlist.md content, fixing links to point into assessments/)
   - screened-in but NOT deep-assessed due to the cap: ${JSON.stringify(notDeep.map(r => `${r.name} (${r.screen}, p${r.priority}): ${r.reason}`))}
   - not returned by screeners: ${JSON.stringify(missing.map(m => m.name))}
   - top rejection reasons (brief, from screen.csv)
   - recommended next steps (who to contact first, which unclear orgs merit a deep look).
Return the README text.`,
  { label: 'rank-and-summarise', phase: 'Rank' })

return {
  scanId: A.scanId,
  outDir: OUT,
  universe: orgs.length,
  multi_portfolio: multi.length,
  screened: results.length,
  advance: advance.length, unclear: unclear.length, reject: rejected.length,
  deep_assessed: done.map(d => ({ org: d.org, verdict: d.verdict, confidence: d.confidence, report: d.md_path })),
  not_deep_assessed: notDeep.map(r => r.name),
  failed: failed.map(f => f.org),
  coverage,
  summary,
}
