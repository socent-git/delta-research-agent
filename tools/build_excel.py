#!/usr/bin/env python3
"""Assemble a tiered-scan's result files into a clean Excel workbook.

Usage: python3 -I tools/build_excel.py outputs/landscapes/<scan-id> <criteria.yaml> <out.xlsx>

Reads: prejudged.json, universe/*.json, harvest/*.json, gate/*.json, verify/*.json,
       deep/*.json, similar-funders/*.json (any may be missing).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

root, criteria_path, out_path = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])

FONT = "Arial"
HDR_FILL = PatternFill("solid", fgColor="1F3864")
HDR_FONT = Font(name=FONT, bold=True, color="FFFFFF", size=10)
BODY = Font(name=FONT, size=10)
BOLD = Font(name=FONT, size=10, bold=True)
LINK = Font(name=FONT, size=10, color="1155CC", underline="single")
TITLE = Font(name=FONT, size=16, bold=True, color="1F3864")
SUB = Font(name=FONT, size=11, bold=True, color="1F3864")
THIN = Side(style="thin", color="D9D9D9")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")
FILLS = {
    "green": PatternFill("solid", fgColor="E2EFDA"), "red": PatternFill("solid", fgColor="FBE2E2"),
    "amber": PatternFill("solid", fgColor="FFF2CC"), "grey": PatternFill("solid", fgColor="EDEDED"),
    "blue": PatternFill("solid", fgColor="DDEBF7"),
}


def load(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def results(p: Path, key: str = "results") -> list:
    d = load(p)
    return d if isinstance(d, list) else (d or {}).get(key, [])


def files(sub: str):
    d = root / sub
    return sorted(d.glob("*.json"), key=lambda p: p.stat().st_mtime) if d.exists() else []  # later runs override earlier ones


STOP = re.compile(r"\b(the|foundation|india|trust|society|org|pvt|ltd|limited|inc|association)\b")


def aliases(n: str) -> set[str]:
    """Normalised forms of a name: the name without brackets, and each bracketed alias (e.g. 'Ekho Foundation (Rocket Learning)')."""
    out = {norm(n)}
    for a in re.findall(r"\(([^)]+)\)", n or ""):
        if len(norm(a)) >= 4:
            out.add(norm(a))
    return {x for x in out if x}


def norm(n: str) -> str:
    n = re.sub(r"\([^)]*\)", " ", n or "")
    n = n.lower().replace("&", " and ")
    n = re.sub(r"[^a-z0-9 ]+", " ", n)
    return re.sub(r"\s+", " ", STOP.sub(" ", n)).strip()


def dom(u: str) -> str:
    m = re.match(r"^(?:https?://)?(?:www\.)?([^/?#@]+)", (u or "").lower().strip())
    return m.group(1) if m and "." in m.group(1) else ""


# ---------------- assemble organization records ----------------
orgs: dict[str, dict] = {}
SHARED_DOMAINS = {"tatatrusts.org", "gatesfoundation.org", "linkedin.com", "facebook.com", "give.do", "csrbox.org", "guidestar.org", "ngodarpan.gov.in"}


def key_for(name: str, website: str = "") -> str:
    n, d, al = norm(name), dom(website), aliases(name)
    for k, o in orgs.items():  # a name/alias match wins over a shared domain (e.g. two Tata Trusts share tatatrusts.org)
        if al & o["_aliases"]:
            o["_aliases"] |= al
            return k
    for k, o in orgs.items():
        if d and o["_dom"] == d and not (n and o["_norm"] and n != o["_norm"] and d in SHARED_DOMAINS):
            o["_aliases"] |= al
            return k
    return n or d or name


def upsert(name: str, website: str = "", **fields) -> dict:
    k = key_for(name, website)
    o = orgs.setdefault(k, {"Organization": name, "Website": website, "_norm": norm(name), "_dom": dom(website), "_aliases": aliases(name), "funders": []})
    if website and not o["Website"]:
        o["Website"], o["_dom"] = website, dom(website)
    for f in fields.pop("funders", []) or []:
        base = re.sub(r"\s*\(.*\)$", "", f)
        if not any(re.sub(r"\s*\(.*\)$", "", x) == base for x in o["funders"]):
            o["funders"].append(f)
    for kk, v in fields.items():
        if v not in (None, ""):
            o[kk] = v
    return o


for f in files("universe"):
    for r in load(f) or []:
        upsert(r["name"], r.get("website", ""), funders=r.get("funders"), Listing=r.get("listing"), ListingSource=r.get("source_url"))

for r in load(root / "prejudged.json") or []:
    upsert(r["name"], r.get("website", ""), funders=r.get("funders"), Listing=r.get("listing"), ListingSource=r.get("source_url"),
           L1=r.get("L1", ""), L2=r.get("L2", "Not checked"), Outcome=f"Eliminated at {r['eliminated_at']}",
           Reason=r["reason"], L1_source=r.get("source_url") if r["eliminated_at"] == "L1" else "",
           L2_source=r.get("source_url") if r["eliminated_at"] == "L2" else "", Method="Rule (official listing)")

harvest_meta = []
for f in files("harvest"):
    h = load(f)
    if not h:
        continue
    harvest_meta.append({"funder": h.get("funder", f.stem), "count": len(h.get("orgs", [])), "complete": h.get("complete"),
                         "note": h.get("coverage_note", ""), "sources": ", ".join(h.get("source_urls", [])[:3])})
    if f.stem == "act-grants":
        continue  # ACT rows already came via universe/prejudged
    for o in h.get("orgs", []):
        rec = upsert(o["name"], o.get("website", ""), funders=[h.get("funder", f.stem)],
                     ListingSource=o.get("profile_url"), Listing=(o.get("description") or "")[:400])
        if o.get("india_presence") == "no" and "Outcome" not in rec:
            rec.update(L1="Fail", L2="Not checked", Outcome="Eliminated at L1",
                       Reason=f"No Indian entity or operations per the {h.get('funder', f.stem)} portfolio listing ({o.get('location') or 'location outside India'}).",
                       L1_source=o.get("profile_url") or "", Method="Rule (funder listing)")

for f in files("gate"):
    for r in results(f):
        upsert(r["name"], r.get("website", ""), OrgType=r.get("org_type"), L1=r.get("L1"), L1_form=r.get("L1_legal_form"),
               L1_evidence=r.get("L1_evidence"), L1_source=r.get("L1_source"), L1_tier=r.get("L1_tier"),
               L2=r.get("L2"), Founded=r.get("L2_founded"), L2_evidence=r.get("L2_evidence"), L2_source=r.get("L2_source"),
               L2_tier=r.get("L2_tier"), HQ=r.get("hq"), OneLiner=r.get("one_liner"),
               Outcome=r.get("outcome"), Reason=r.get("reason"), Method="Researched")

for f in files("reage"):
    for r in results(f):
        o = upsert(r["name"], r.get("website", ""))
        o.update(L2=r.get("L2"), Founded=f"Registered {r.get('registration_date', '')}" + (f" ({r['entity_name']})" if r.get("entity_name") else ""),
                 L2_evidence=r.get("evidence", "") + (f" · Earlier operations: {r['earlier_operations_note']}" if r.get("earlier_operations_note") else ""),
                 L2_source=r.get("source", ""), Method="Researched (re-dated by registration)")
        if r.get("L2") == "Pass":
            o.update(Outcome="Eliminated at L2", Reason="Passes age by registration date; see the other Level 2 checks.")
        else:
            o.update(Outcome="Eliminated at L2",
                     Reason=("Indian entity registered before 2016." if r.get("L2") == "Fail" else "Registration date of the Indian entity not verifiable (flag).") + f" {r.get('evidence', '')}")

for f in files("level2plus"):
    for r in results(f):
        o = upsert(r["name"])
        o.update(L2_incubator=r.get("not_incubator", ""), L2_schedule=r.get("schedule_vii", ""),
                 L2_items=f"{r.get('schedule_items', '')} {('· ' + r['schedule_note']) if r.get('schedule_note') else ''}".strip(),
                 L2_incubator_note=r.get("incubator_note", ""))
        # Since 2026-12-08 only the incubator check eliminates here; Schedule VII is a flag reviewed later by the program team.
        if r.get("outcome") != "Advance" and str(r.get("not_incubator", "")).startswith("Fail"):
            o.update(L2="Fail", Outcome="Eliminated at L2 (incubator / accelerator)", Reason=r.get("reason", ""), Method="Researched")
        else:
            o.update(L2="Pass", Outcome="Passed L2; awaiting independent re-check", Reason=r.get("reason", ""))

for f in files("verify"):
    for r in results(f, "reviews"):
        o = upsert(r["name"])
        if r.get("upheld") and r.get("L1") == "Pass" and r.get("L2") == "Pass":
            o["Verified"] = "Upheld"
            o["Outcome"], o["Reason"] = "Passed L1 + L2 (re-checked); awaiting Level 3", r.get("reason", "")
        elif r.get("L1") == "Pass" and re.search(r"schedule", r.get("L2_note", "") + r.get("reason", ""), re.I) \
                and not re.search(r"age (fails|challenged)|before 2016|incubat|accelerat", r.get("L2_note", "") + r.get("reason", ""), re.I):
            o["Verified"] = "Upheld (Schedule VII flagged)"  # Schedule VII no longer eliminates
            o["Outcome"], o["Reason"] = "Passed L1 + L2 (re-checked); awaiting Level 3", f"Schedule VII flag from re-check: {r.get('L2_note', '')}"
        else:
            o["Verified"] = "Overturned"
            o.update(L1=r.get("L1") or o.get("L1"), L2=r.get("L2") or o.get("L2"))
            if r.get("L2_founded"):
                o["Founded"] = r["L2_founded"]
            stage = "L1" if r.get("L1") != "Pass" else "L2"
            o["Outcome"] = f"Eliminated at {stage} (on verification)"
            o["Reason"] = f"Verifier: {r.get('reason', '')}"
            if r.get("L1_source"):
                o["L1_source"] = r["L1_source"]
            if r.get("L2_source"):
                o["L2_source"] = r["L2_source"]

LNK = {}  # (org, person) -> (url, confidence, source) from the LinkedIn gap-fill pass
for f in files("founders-linkedin"):
    for r in results(f, "people"):
        if r.get("confidence") in ("High", "Medium") and "linkedin.com/" in (r.get("linkedin") or ""):
            LNK[(norm(r["org"]), norm(r["name"]))] = (r["linkedin"], r["confidence"], r.get("source", ""))
            for nm in re.split(r"\s+and\s+", r["name"]):  # same person founding several shortlisted orgs (e.g. Ashish Dhawan)
                LNK.setdefault(("*", norm(nm)), (r["linkedin"], r["confidence"], r.get("source", "")))

founders_rows = []
for f in files("deep"):
    d = load(f)
    if not d:
        continue
    slug = lambda n: re.sub(r"[^a-z0-9]+", "-", (n or "org").lower()).strip("-")[:60]
    hit = next((k for k, r in orgs.items() if slug(r["Organization"]) == f.stem), None)  # deep/<slug>.json is named from the screened org's name
    o = orgs[hit] if hit else upsert(d["name"], d.get("website", ""))
    o.update(Deep=d, L3=d.get("L3_rating"), Outcome="Qualified (L1 + L2 pass)")
    if d.get("name") and len(d["name"]) <= 70 and len(d["name"]) > len(o["Organization"]) and not o["Organization"].startswith(("Centre", "Health")):
        o["Organization"] = d["name"]  # fuller, more recognisable name from the deep research (e.g. "Generation" -> "Generation: You Employed (Generation India Foundation)")
    if d.get("one_liner"):
        o["OneLiner"] = d["one_liner"]
    if d.get("hq"):
        o["HQ"] = d["hq"]
    for p in d.get("founders", []):
        li = p.get("linkedin") or ""
        if "linkedin.com/" not in li:
            fill = LNK.get((norm(o["Organization"]), norm(p.get("name", "")))) or LNK.get(("*", norm(p.get("name", ""))))
            li = f"{fill[0]}" if fill else "Not found publicly"
        founders_rows.append([o["Organization"], p.get("name"), p.get("role"), li, p.get("background"),
                              p.get("full_time"), p.get("full_time_evidence"), " | ".join(p.get("sources", [])[:3])])

# ---- consolidate records that turned out to be the same organization (shared alias or own domain) ----
PROGRESS = ["Qualified", "Passed L1 + L2", "Passed L2", "Eliminated at L2", "Eliminated at L1", "Advance"]


def prog(o):
    out = o.get("Outcome", "")
    return min([i for i, p in enumerate(PROGRESS) if out.startswith(p)] or [len(PROGRESS)])


keys = list(orgs)
parent = {k: k for k in keys}


def find(k):
    while parent[k] != k:
        parent[k] = parent[parent[k]]
        k = parent[k]
    return k


owner: dict[str, str] = {}
for k in keys:
    o = orgs[k]
    for t in {*(("a:" + a) for a in o["_aliases"] | {o["_norm"]} if a), *([("d:" + o["_dom"])] if o["_dom"] and o["_dom"] not in SHARED_DOMAINS else [])}:
        if t in owner:
            parent[find(k)] = find(owner[t])
        else:
            owner[t] = k
groups: dict[str, list] = {}
for k in keys:
    groups.setdefault(find(k), []).append(k)
for g in groups.values():
    if len(g) < 2:
        continue
    best = min(g, key=lambda k: prog(orgs[k]))
    b_ = orgs[best]
    for k in g:
        if k == best:
            continue
        o = orgs.pop(k)
        for f in o["funders"]:
            if f not in b_["funders"]:
                b_["funders"].append(f)
        b_["_aliases"] |= o["_aliases"]
        for kk, v in o.items():
            if kk not in b_ or b_[kk] in (None, ""):
                b_[kk] = v

SCH = {"Fail": "Flag: outside (i)-(iii)", "Unclear": "Flag: unclear"}
for o in orgs.values():
    if o.get("L2_schedule") in SCH:
        o["L2_schedule"] = SCH[o["L2_schedule"]]
    o.setdefault("Outcome", "Not screened (no result returned)")
    if o["Outcome"] == "Advance":
        o["Outcome"] = "Passed L1 + L2 age; not checked further"

# ---------------- current cohort (the^delta pragati) ----------------
COHORT = load(Path(__file__).resolve().parent.parent / "sources" / "delta-pragati-cohort.json") or {"cohort": [], "aliases": {}}
cohort_keys = {}
for c in COHORT["cohort"]:
    for a in [c, *COHORT.get("aliases", {}).get(c, [])]:
        cohort_keys[norm(a)] = c


def cohort_of(o) -> str:
    for a in o["_aliases"] | {norm(o["Organization"])}:
        if a in cohort_keys:
            return cohort_keys[a]
    return ""


for o in orgs.values():
    o["Cohort"] = cohort_of(o)

# ---------------- the^delta's own portfolio (alumni + current cohorts): never outreach targets ----------------
SRC = Path(__file__).resolve().parent.parent / "sources"
PORTFOLIO = load(SRC / "delta-portfolio.json") or []
EXTRA_ALIASES = {  # portfolio name -> legal / alternate names seen in funder portfolios
    "Farmers for Forests": ["Efficient Ecosystem Protection Association", "Farmers4Forest"], "I Stem": ["ISTEM", "I-Stem", "Inclusive STEM"],
    "Civis": ["Civic Innovation Foundation"], "Rocket Learning": ["Ekho Foundation"], "MakerGhat": ["Jagritresearch Foundation"],
    "FMCH": ["Foundation for Mother and Child Health"], "Energy Harvest": ["Energy Harvest Charitable Trust"], "IDR": ["India Development Review"],
    "Labhya Foundation": ["Labhya"], "i-Saksham": ["i-Saksham Education and Learning Foundation"],
}
squash = lambda x: x.replace(" ", "")
port_keys = {}
for p in PORTFOLIO:
    for a in [p["name"], *EXTRA_ALIASES.get(p["name"], [])]:
        for k in aliases(a):
            port_keys[squash(k)] = f"Delta portfolio ({p.get('year') or 'year not shown'})"
for c in COHORT["cohort"]:
    for a in [c, *COHORT.get("aliases", {}).get(c, [])]:
        port_keys[squash(norm(a))] = "Current Pragati cohort"
for o in orgs.values():
    hits = [port_keys[squash(a)] for a in o["_aliases"] | {norm(o["Organization"])} if squash(a) in port_keys]
    if o.get("Cohort"):
        hits.insert(0, "Current Pragati cohort")
    if hits:
        o["Delta"] = hits[0]
        if not o["Outcome"].startswith("Eliminated"):
            o["ResultBeforeExclusion"] = o["Outcome"]
            o["Outcome"] = "Excluded: already in the^delta portfolio"

NOTES = load(root / "review-notes.json") or {}
NOTE_BY = {norm(n["org"]): n for n in NOTES.get("orgs", [])}


def note_for(o):
    return NOTE_BY.get(norm(o["Organization"])) or next((NOTE_BY[a] for a in o["_aliases"] if a in NOTE_BY), {})


# ---------------- workbook helpers ----------------
wb = Workbook()


def table(ws, headers, rows, widths, start_row=1, link_cols=(), status_cols=()):
    for j, h in enumerate(headers, 1):
        c = ws.cell(row=start_row, column=j, value=h)
        c.font, c.fill, c.alignment, c.border = HDR_FONT, HDR_FILL, Alignment(wrap_text=True, vertical="center"), BORDER
    for i, r in enumerate(rows, start_row + 1):
        for j, v in enumerate(r, 1):
            if isinstance(v, list):
                v = "; ".join(map(str, v))
            c = ws.cell(row=i, column=j, value=v)
            c.font, c.alignment, c.border = BODY, WRAP, BORDER
            if j in link_cols and isinstance(v, str) and v.startswith("http"):
                c.hyperlink, c.font = v, LINK
    for j, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(j)].width = w
    ws.row_dimensions[start_row].height = 32
    last = start_row + max(len(rows), 1)
    ws.auto_filter.ref = f"A{start_row}:{get_column_letter(len(headers))}{last}"
    ws.freeze_panes = ws.cell(row=start_row + 1, column=3)
    for j in status_cols:
        col = get_column_letter(j)
        rng = f"{col}{start_row + 1}:{col}{last}"
        for txt, fill in [("Pass", "green"), ("Strong", "green"), ("Good", "blue"), ("Fail", "red"), ("Unclear", "amber"),
                          ("Weak", "amber"), ("Partial", "amber"), ("Flagged", "red"), ("Tech-first", "green"), ("Tech-building", "green"), ("Tech-enabled", "amber"), ("Not evident", "red"), ("Yes", "green"), ("Likely", "blue"), ("No evidence", "amber"),
                          ("Not checked", "grey"), ("N/A", "grey")]:
            ws.conditional_formatting.add(rng, FormulaRule(formula=[f'LEFT({col}{start_row + 1},{len(txt)})="{txt}"'], fill=FILLS[fill]))
    return last


def ck(d, k):
    v = (d or {}).get(k) or {}
    return v.get("status", ""), v.get("finding", ""), v.get("sources", [])


RANK = {"Strong": 0, "Good": 1, "Weak": 2, "Flagged": 3, "Fail": 3, None: 4}

# ---------------- Shortlist ----------------
ws = wb.active
ws.title = "Shortlist"
qual = sorted([o for o in orgs.values() if o.get("Outcome", "").startswith("Qualified")],
              key=lambda o: (RANK.get(o.get("L3")), o["Organization"].lower()))
rows = []
for i, o in enumerate(qual, 1):
    d = o.get("Deep", {})
    tf, tested, rai = ck(d, "tech_first"), ck(d, "tested"), ck(d, "responsible_ai")
    fnd = d.get("founders", [])
    srcs = list(dict.fromkeys([*tf[2], *tested[2], *rai[2], o.get("L1_source", ""), o.get("L2_source", "")]))
    rows.append([
        i, o["Organization"], note_for(o).get("action", ""), o.get("Website", ""), ", ".join(o["funders"]), o.get("HQ", ""), o.get("OneLiner", ""),
        o.get("L1_form", ""), o.get("Founded", ""), o.get("L2_schedule", "") or "Not assessed", o.get("L2_items", ""), d.get("L3_rating", ""), d.get("L3_reason", ""),
        f"{tf[0]}: {tf[1]}", f"{tested[0]}: {tested[1]}", d.get("reach_metrics", ""), f"{rai[0]}: {rai[1]}",
        "\n".join(f"{p.get('name')} ({p.get('role')})" for p in fnd),
        "\n".join(f"{p.get('name')}: {p.get('full_time')}" for p in fnd),
        d.get("contact", ""), d.get("funding_backers", ""), d.get("team_size", ""), d.get("recent_activity", ""),
        "\n".join(d.get("insights", [])), "\n".join(d.get("red_flags", [])), "\n".join(s for s in srcs if s)[:2000],
    ])
hdr = ["#", "Organization", "Suggested action", "Website", "Portfolio(s)", "HQ", "What they do", "Legal form (L1)", "Founded / registered (L2)", "Schedule VII flag (review later)", "Schedule VII item(s)",
       "L3 rating", "L3 reasoning", "Tech-first", "Solution tested", "Reach / scale", "Responsible AI",
       "Founders", "Full-time?", "Contact", "Funding / backers", "Team size", "Recent activity", "Insights for outreach",
       "Red flags", "Key sources"]
table(ws, hdr, rows, [5, 24, 20, 26, 18, 16, 40, 18, 16, 16, 30, 11, 40, 40, 40, 30, 36, 28, 20, 26, 28, 12, 28, 40, 28, 50],
      link_cols=(4,), status_cols=(10, 12, 14, 15, 17))
_last = len(rows) + 1
for txt, fill in [("Priority", "green"), ("Outreach", "blue"), ("Review", "amber"), ("Likely poor", "grey")]:
    ws.conditional_formatting.add(f"C2:C{_last}", FormulaRule(formula=[f'LEFT(C2,{len(txt)})="{txt}"'], fill=FILLS[fill]))

# ---------------- Founders ----------------
ws = wb.create_sheet("Founders")
qual_names = {o["Organization"] for o in qual}
founders_rows = [f for f in founders_rows if f[0] in qual_names]
founders_rows.sort(key=lambda f: [o["Organization"] for o in qual].index(f[0]))
table(ws, ["Organization", "Founder", "Role", "LinkedIn", "Background", "Full-time?", "Full-time evidence", "Sources"],
      founders_rows, [26, 24, 22, 36, 60, 11, 45, 50], link_cols=(4,), status_cols=(6,))

# ---------------- All organizations ----------------
ws = wb.create_sheet("All Organizations")
order = {"Qualified": 0, "Excluded": 1, "Eliminated at L2": 2, "Eliminated at L1": 3, "Not screened": 4}
allrows = []
for o in sorted(orgs.values(), key=lambda o: (min([v for k, v in order.items() if o["Outcome"].startswith(k)] or [1]), o["Organization"].lower())):
    allrows.append([o["Organization"], o.get("Website", ""), ", ".join(o["funders"]), o.get("OrgType", ""),
                    o.get("L1", ""), o.get("L1_form", ""), o.get("L1_evidence", ""), o.get("L1_source", ""),
                    o.get("L2", ""), o.get("Founded", ""), o.get("L2_evidence", ""), o.get("L2_source", ""),
                    o.get("L2_incubator", ""), o.get("L2_schedule", ""), o.get("L2_items", ""),
                    o.get("Verified", ""), o.get("L3", ""), o["Outcome"], o.get("Reason", ""), o.get("Method", ""),
                    o.get("ListingSource", ""), o.get("Delta", "")])
ALL_LAST = table(ws, ["Organization", "Website", "Portfolio(s)", "Org type", "L1 Indian non-profit", "Legal form", "L1 evidence", "L1 source",
                      "L2 overall", "Founded", "L2 age evidence", "L2 age source", "L2 Not an incubator", "L2 Schedule VII (i)-(iii)",
                      "Schedule VII item(s)", "Independent re-check", "L3 rating", "Outcome", "Reason", "How decided", "Portfolio listing", "In the^delta portfolio"],
                 allrows, [28, 26, 18, 16, 11, 18, 40, 34, 11, 12, 40, 34, 12, 14, 36, 13, 10, 26, 50, 16, 34, 18],
                 link_cols=(2, 8, 12, 21), status_cols=(5, 9, 13, 14, 17))

# ---------------- the^delta portfolio found in the scan (excluded from outreach; doubles as a calibration check) ----------------
ws = wb.create_sheet("Delta Portfolio (excluded)")
drow = []
dl = sorted([o for o in orgs.values() if o.get("Delta")], key=lambda o: (o["Delta"] != "Current Pragati cohort", o["Organization"].lower()))
for o in dl:
    drow.append([o["Organization"], o["Delta"], ", ".join(o["funders"]), o.get("L1", ""), o.get("L2", ""), o.get("Founded", ""), o.get("L2_schedule", ""),
                 o.get("L3", ""), o.get("ResultBeforeExclusion", o["Outcome"]), o.get("Reason", "")])
found_cohort = {o.get("Cohort") for o in dl if o.get("Cohort")}
for c in COHORT["cohort"]:
    if c not in found_cohort:
        drow.append([c, "Current Pragati cohort", "Not in the scanned portfolios", "", "", "", "", "", "Not assessed (not found in any scanned portfolio)", ""])
table(ws, ["Organization", "the^delta link", "Found in portfolio(s)", "L1", "L2", "Founded / registered", "Schedule VII flag", "L3 rating",
           "Result under this scan's levels", "Reason"], drow, [30, 22, 26, 9, 9, 26, 18, 10, 34, 70], status_cols=(4, 5, 7, 8))
n = len(drow) + 3
ws.cell(row=n, column=1, value=f"These organizations are already in the^delta portfolio (thedelta.org.in/portfolio, {len(PORTFOLIO)} organizations; and the current Pragati cohort, {COHORT.get('source', '')}), so they are excluded from the Shortlist. Their results show how the levels treat organizations the^delta has already selected.").font = Font(name=FONT, size=9, italic=True)
# ---------------- Similar funders ----------------
ws = wb.create_sheet("Similar Funders")
sim = []
for f in files("similar-funders"):
    sim.extend((load(f) or {}).get("funders", []))
seen, simu = set(), []
for s in sim:
    keys = {x for x in (dom(s.get("website", "")), norm(s["name"])) if x}
    if not keys & seen:
        seen |= keys
        simu.append(s)
attrs = ["Gives grant / philanthropic capital to non-profits", "Actively funds organizations in India (India office or India portfolio)",
         "Emphasises tech-first, digital or AI solutions in its funding", "Backs early-stage or growth-stage, relatively young organizations",
         "Focused on scale and measurable, evidence-backed impact", "Funds social sectors such as health, education, livelihoods, climate, justice or governance",
         "Provides non-financial support (capacity building, tech, mentoring, networks)", "Publishes its portfolio or grantee list publicly (scannable)",
         "Provides multi-year, unrestricted or catalytic funding", "Engages with responsible AI, digital public goods or tech-for-good ecosystems"]


def by_index(sf):
    """Scores keyed 0-9 by the rubric number at the start of each attribute label (labels were worded differently across batches), else by position."""
    out = {}
    for pos, x in enumerate(sf.get("scores", [])):
        m = re.match(r"\s*(\d+)", x.get("attribute", ""))
        out[int(m.group(1)) - 1 if m and 1 <= int(m.group(1)) <= 10 else pos] = x
    return out


simu.sort(key=lambda s: -sum(float(x.get("score", 0)) for x in by_index(s).values()))
sh = ["Funder", "Website", "HQ", "Type", "Portfolio page", *[f"A{i + 1}" for i in range(len(attrs))], "Score /10", "Match %", "≥70% match?", "Summary", "Evidence"]
srows = []
first_attr_col = 6
for i, s in enumerate(simu, 2):
    bi = by_index(s)
    vals = [float(bi.get(j, {}).get("score", 0)) for j in range(len(attrs))]
    a0, a1 = get_column_letter(first_attr_col), get_column_letter(first_attr_col + len(attrs) - 1)
    tot_col = get_column_letter(first_attr_col + len(attrs))
    pct_col = get_column_letter(first_attr_col + len(attrs) + 1)
    ev = "\n".join(f"A{j + 1}: {bi.get(j, {}).get('evidence', '')} {bi.get(j, {}).get('source', '')}" for j in range(len(attrs)))
    own = " (the^delta's own Pragati funder; shown for reference)" if "pragati" in s["name"].lower() else ""
    srows.append([s["name"] + own, s.get("website", ""), s.get("hq", ""), s.get("type", ""), s.get("portfolio_url", ""), *vals,
                  f"=SUM({a0}{i}:{a1}{i})", f"={tot_col}{i}/10", f'=IF({pct_col}{i}>=0.7,"Yes","No")', s.get("summary", ""), ev])
last = table(ws, sh, srows, [26, 26, 14, 18, 30, *[6] * len(attrs), 9, 9, 10, 50, 70], link_cols=(2, 5))
pct_letter = get_column_letter(first_attr_col + len(attrs) + 1)
yes_letter = get_column_letter(first_attr_col + len(attrs) + 2)
for r in range(2, last + 1):
    ws[f"{pct_letter}{r}"].number_format = "0%"
ws.conditional_formatting.add(f"{yes_letter}2:{yes_letter}{last}", CellIsRule(operator="equal", formula=['"Yes"'], fill=FILLS["green"]))
ws.conditional_formatting.add(f"{yes_letter}2:{yes_letter}{last}", CellIsRule(operator="equal", formula=['"No"'], fill=FILLS["grey"]))
key_row = last + 2
ws.cell(row=key_row, column=1, value="Attribute key (1 = clearly true, 0.5 = partly, 0 = not true)").font = BOLD
for j, a in enumerate(attrs, 1):
    ws.cell(row=key_row + j, column=1, value=f"A{j}").font = BOLD
    ws.cell(row=key_row + j, column=2, value=a).font = BODY

# ---------------- Summary (first sheet) ----------------
ws = wb.create_sheet("Summary", 0)
ws.column_dimensions["A"].width = 46
ws.column_dimensions["B"].width = 16
ws.column_dimensions["C"].width = 90
ws["A1"] = "the^delta Incubator: Landscape Scan of Indian Non-Profits"
ws["A1"].font = TITLE
meta = load(root / "gates-meta.json") or {}
ws["A2"] = f"Scan: {root.name}  ·  Criteria: {criteria_path.name}  ·  Gates grants data: {meta.get('gates_file_updated', '')}"
ws["A2"].font = Font(name=FONT, size=10, italic=True, color="595959")

AO = "'All Organizations'"
r = 4
ws.cell(row=r, column=1, value="Funnel").font = SUB
r += 1
funnel = [
    ("Organizations in scope (all portfolios, after merging duplicates)", f"=COUNTA({AO}!A2:A{ALL_LAST})", "Every organization found in the portfolios in scope."),
    ("Eliminated at Level 1 (not a registered Indian non-profit)", f'=COUNTIF({AO}!R2:R{ALL_LAST},"Eliminated at L1*")', "Includes for-profits, government and academic bodies, foreign organizations, and organizations with no non-profit statement found."),
    ("Eliminated at Level 2 (registered before 2016, or an incubator)", f'=COUNTIF({AO}!R2:R{ALL_LAST},"Eliminated at L2*")', "Indian entity registered before 1 Jan 2016 or registration date not verifiable; or an incubator / accelerator. Schedule VII does not eliminate (flag only)."),
    ("Passed, but already in the^delta portfolio (excluded)", f'=COUNTIF({AO}!R2:R{ALL_LAST},"Excluded*")', "Alumni and current cohort organizations; see the 'Delta Portfolio (excluded)' sheet."),
    ("Qualified for outreach: passed Level 1 and Level 2, independently re-checked", f'=COUNTIF({AO}!R2:R{ALL_LAST},"Qualified*")', "These are on the Shortlist sheet, with Level 3 and founder research."),
    ("   of which Level 3 = Strong", f'=COUNTIF(Shortlist!L2:L{max(len(qual), 1) + 1},"Strong")', "Builds tech, tested at scale, responsible AI evidenced (or no AI used)."),
    ("   of which Level 3 = Good", f'=COUNTIF(Shortlist!L2:L{max(len(qual), 1) + 1},"Good")', "Builds tech and tested, but uses AI without responsible-AI evidence, or only partly tested."),
    ("   of which Level 3 = Weak", f'=COUNTIF(Shortlist!L2:L{max(len(qual), 1) + 1},"Weak")', "Uses tech tools without building tech, or tech not yet tested."),
    ("   of which Level 3 = Flagged (tech not evident; kept for review)", f'=COUNTIF(Shortlist!L2:L{max(len(qual), 1) + 1},"Flagged")', "Passed L1 and L2, but no evidence of building tech was found. Review manually."),
    ("Not screened (no result returned; re-run needed)", f'=COUNTIF({AO}!R2:R{ALL_LAST},"Not screened*")', "Should be 0."),
    ("Similar funders scoring ≥ 70%", f"=COUNTIF('Similar Funders'!{yes_letter}2:{yes_letter}{max(last, 2)},\"Yes\")", "See the Similar Funders sheet."),
]
for label, formula, note in funnel:
    ws.cell(row=r, column=1, value=label).font = BODY
    ws.cell(row=r, column=1).alignment = WRAP
    c = ws.cell(row=r, column=2, value=formula)
    c.font, c.alignment = BOLD, Alignment(horizontal="center")
    ws.cell(row=r, column=3, value=note).font = Font(name=FONT, size=9, color="595959")
    r += 1

r += 1
ws.cell(row=r, column=1, value="Levels applied (in order)").font = SUB
r += 1
levels = [
    ("Level 1: Registered Indian non-profit (eliminating)", "Trust, Society or Section 8 company registered in India, stated by the funder listing, the organization (12A/80G/FCRA/registration), or a registry. If not stated, eliminated. Government, academic, for-profit and foreign entities fail."),
    ("Level 2: Age · not an incubator (eliminating) · Schedule VII (flag)", "(a) HARD: the Indian non-profit entity was registered on or after 1 Jan 2016 (registration date; earlier informal operations, student projects or foreign parents do not count; a Gates grant before 2016 proves it is older). (b) Not an incubator or accelerator. (c) Schedule VII (Companies Act, 2013) items (i)-(iii) fit is recorded as a FLAG for later review and never eliminates."),
    ("Re-check", "Every organization passing L1 and L2 is re-checked by an independent reviewer who tries to refute the pass (an older registration, no real Indian non-profit entity, or actually an incubator)."),
    ("Exclusion", "Organizations already in the^delta portfolio (alumni and current Pragati cohort) are removed from the Shortlist and listed separately."),
    ("Level 3: Tech-first · Tested · Responsible AI (ranking)", "Ranks, never removes. Tech-first means the organization builds technology itself (not necessarily AI), judged by understanding its work, not keywords. Strong = building tech + tested + responsible AI (or no AI); Good = tech + tested, AI without responsible-AI evidence; Weak = tech tools only or untested; Flagged = tech building not evident, kept for review."),
    ("Part 2: Founders", "Every qualified organization's founders: role, LinkedIn, background, and full-time signal (Yes / Likely / Unclear / No) with evidence."),
]
for a, b in levels:
    ws.cell(row=r, column=1, value=a).font = BOLD
    c = ws.cell(row=r, column=3, value=b)
    c.font, c.alignment = BODY, WRAP
    ws.row_dimensions[r].height = 14 * (len(b) // 95 + 1) + 4
    r += 1

r += 1
ws.cell(row=r, column=1, value="Portfolio coverage").font = SUB
r += 1
for h in harvest_meta:
    ws.cell(row=r, column=1, value=h["funder"]).font = BOLD
    ws.cell(row=r, column=2, value=h["count"]).font = BODY
    txt = f"complete={h['complete']}. {h['note']} Sources: {h['sources']}"
    c = ws.cell(row=r, column=3, value=txt)
    c.font, c.alignment = BODY, WRAP
    ws.row_dimensions[r].height = min(14 * (len(txt) // 95 + 1) + 4, 400)
    r += 1
ws.cell(row=r, column=1, value="Gates Foundation (India grantees)").font = BOLD
ws.cell(row=r, column=2, value=meta.get("india_grantees", "")).font = BODY
c = ws.cell(row=r, column=3, value=f"From the official Gates committed-grants database ({meta.get('gates_file_updated', '')}): {meta.get('india_grants', '')} grants to grantees located in India. https://www.gatesfoundation.org/about/committed-grants")
c.font, c.alignment = BODY, WRAP
r += 2
ws.cell(row=r, column=1, value="Source standard").font = SUB
r += 1
for a, b in [("T1", "Official records: Gates grants database, MCA company data (via Zauba Corp / Tofler), NGO Darpan."),
             ("T2", "Funder portfolio pages, reputable media."), ("T3", "The organization's own website, reports, LinkedIn."),
             ("T4", "Directories and aggregators: context only, never decisive.")]:
    ws.cell(row=r, column=1, value=a).font = BOLD
    ws.cell(row=r, column=3, value=b).font = BODY
    r += 1
ws.cell(row=r + 1, column=1, value="Colour key: green = pass / strong · blue = good / likely · amber = unclear / partial / weak · red = fail · grey = not checked or N/A").font = Font(name=FONT, size=9, italic=True)

if NOTES:
    ws = wb.create_sheet("Review Notes", 1)
    ws["A1"] = "Review notes: what is flag-worthy and what is remaining"
    ws["A1"].font = TITLE
    ws["A2"] = NOTES.get("status", "")
    ws["A2"].font, ws["A2"].alignment = Font(name=FONT, size=10, italic=True, color="C00000"), WRAP
    ws.merge_cells("A2:E2")
    ws.row_dimensions[2].height = 44
    ws["A4"] = "1. Shortlisted organizations: flags and suggested action"
    ws["A4"].font = SUB
    nrows = []
    for o in qual:
        n = note_for(o)
        nrows.append([o["Organization"], o.get("L3", ""), n.get("action", ""), n.get("flags", ""), n.get("check", "")])
    last_n = table(ws, ["Organization", "L3 rating", "Suggested action", "Flags", "To check before outreach"], nrows, [34, 11, 24, 95, 50],
                   start_row=5, status_cols=(2,))
    for txt, fill in [("Priority", "green"), ("Outreach", "blue"), ("Review", "amber"), ("Likely poor", "grey")]:
        ws.conditional_formatting.add(f"C6:C{last_n}", FormulaRule(formula=[f'LEFT(C6,{len(txt)})="{txt}"'], fill=FILLS[fill]))
    ws.freeze_panes = None
    ws.auto_filter.ref = None
    rr = last_n + 2
    for title, items in [("2. Other flag-worthy points", NOTES.get("other_flags", [])), ("3. Remaining / not yet covered", NOTES.get("remaining", []))]:
        ws.cell(row=rr, column=1, value=title).font = SUB
        rr += 1
        for a, b in items:
            c1 = ws.cell(row=rr, column=1, value=a)
            c1.font, c1.alignment, c1.border = BOLD, WRAP, BORDER
            c2 = ws.cell(row=rr, column=2, value=b)
            c2.font, c2.alignment, c2.border = BODY, WRAP, BORDER
            ws.merge_cells(start_row=rr, start_column=2, end_row=rr, end_column=5)
            ws.row_dimensions[rr].height = max(30, 15 * (len(b) // 150 + 1))
            rr += 1
        rr += 1
    ws.cell(row=rr, column=1, value="Suggested action key: Priority outreach = young, founder-led, building tech · Outreach = strong but large/established · Review = check fit or a flag first · Likely poor fit = passes the hard gates but is an affiliate, CSR arm, intermediary or large institution").font = Font(name=FONT, size=9, italic=True)
    wb["Summary"]["A3"] = NOTES.get("status", "")
    wb["Summary"]["A3"].font = Font(name=FONT, size=10, bold=True, color="C00000")
    wb["Summary"]["A3"].alignment = WRAP
    wb["Summary"].merge_cells("A3:C3")
    wb["Summary"].row_dimensions[3].height = 44

for s in wb.worksheets:
    s.sheet_view.showGridLines = False if s.title == "Summary" else True
wb.save(out_path)
print(f"wrote {out_path}: {len(orgs)} orgs, {len(qual)} qualified, {len(founders_rows)} founders, {len(simu)} similar funders")
