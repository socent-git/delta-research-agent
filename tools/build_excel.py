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


def key_for(name: str, website: str = "") -> str:
    n, d, al = norm(name), dom(website), aliases(name)
    for k, o in orgs.items():
        if (al & o["_aliases"]) or (d and o["_dom"] == d):
            o["_aliases"] |= al
            return k
    return n or d or name


def upsert(name: str, website: str = "", **fields) -> dict:
    k = key_for(name, website)
    o = orgs.setdefault(k, {"Organization": name, "Website": website, "_norm": norm(name), "_dom": dom(website), "_aliases": aliases(name), "funders": []})
    if website and not o["Website"]:
        o["Website"], o["_dom"] = website, dom(website)
    for f in fields.pop("funders", []) or []:
        if f not in o["funders"]:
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
    for r in (load(f) or {}).get("results", []):
        upsert(r["name"], r.get("website", ""), OrgType=r.get("org_type"), L1=r.get("L1"), L1_form=r.get("L1_legal_form"),
               L1_evidence=r.get("L1_evidence"), L1_source=r.get("L1_source"), L1_tier=r.get("L1_tier"),
               L2=r.get("L2"), Founded=r.get("L2_founded"), L2_evidence=r.get("L2_evidence"), L2_source=r.get("L2_source"),
               L2_tier=r.get("L2_tier"), HQ=r.get("hq"), OneLiner=r.get("one_liner"),
               Outcome=r.get("outcome"), Reason=r.get("reason"), Method="Researched")

for f in files("reage"):
    for r in (load(f) or {}).get("results", []):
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
    for r in (load(f) or {}).get("results", []):
        o = upsert(r["name"])
        o.update(L2_incubator=r.get("not_incubator", ""), L2_schedule=r.get("schedule_vii", ""),
                 L2_items=f"{r.get('schedule_items', '')} {('· ' + r['schedule_note']) if r.get('schedule_note') else ''}".strip(),
                 L2_incubator_note=r.get("incubator_note", ""))
        if r.get("outcome") != "Advance":
            o.update(L2="Fail", Outcome="Eliminated at L2 (incubator / Schedule VII)", Reason=r.get("reason", ""), Method="Researched")
        else:
            o.update(L2="Pass", Outcome="Passed L2; awaiting independent re-check", Reason=r.get("reason", ""))

for f in files("verify"):
    for r in (load(f) or {}).get("reviews", []):
        o = upsert(r["name"])
        if r.get("upheld") and r.get("L1") == "Pass" and r.get("L2") == "Pass":
            o["Verified"] = "Upheld"
            o["Outcome"], o["Reason"] = "Passed L1 + L2 (re-checked); awaiting Level 3", r.get("reason", "")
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

founders_rows = []
for f in files("deep"):
    d = load(f)
    if not d:
        continue
    o = upsert(d["name"], d.get("website", ""))
    o.update(Deep=d, L3=d.get("L3_rating"), Outcome="Qualified (L1 + L2 pass)")
    if d.get("one_liner"):
        o["OneLiner"] = d["one_liner"]
    if d.get("hq"):
        o["HQ"] = d["hq"]
    for p in d.get("founders", []):
        founders_rows.append([o["Organization"], p.get("name"), p.get("role"), p.get("linkedin"), p.get("background"),
                              p.get("full_time"), p.get("full_time_evidence"), " | ".join(p.get("sources", [])[:3])])

for o in orgs.values():
    o.setdefault("Outcome", "Not screened (no result returned)")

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
        i, o["Organization"], "Yes" if o.get("Cohort") else "", o.get("Website", ""), ", ".join(o["funders"]), o.get("HQ", ""), o.get("OneLiner", ""),
        o.get("L1_form", ""), o.get("Founded", ""), o.get("L2_items", ""), d.get("L3_rating", ""), d.get("L3_reason", ""),
        f"{tf[0]}: {tf[1]}", f"{tested[0]}: {tested[1]}", d.get("reach_metrics", ""), f"{rai[0]}: {rai[1]}",
        "\n".join(f"{p.get('name')} ({p.get('role')})" for p in fnd),
        "\n".join(f"{p.get('name')}: {p.get('full_time')}" for p in fnd),
        d.get("contact", ""), d.get("funding_backers", ""), d.get("team_size", ""), d.get("recent_activity", ""),
        "\n".join(d.get("insights", [])), "\n".join(d.get("red_flags", [])), "\n".join(s for s in srcs if s)[:2000],
    ])
hdr = ["#", "Organization", "Already in cohort", "Website", "Portfolio(s)", "HQ", "What they do", "Legal form (L1)", "Founded (L2)", "Schedule VII area (L2)",
       "L3 rating", "L3 reasoning", "Tech-first", "Solution tested", "Reach / scale", "Responsible AI",
       "Founders", "Full-time?", "Contact", "Funding / backers", "Team size", "Recent activity", "Insights for outreach",
       "Red flags", "Key sources"]
table(ws, hdr, rows, [5, 24, 10, 26, 18, 16, 40, 18, 14, 30, 11, 40, 40, 40, 30, 36, 28, 20, 26, 28, 12, 28, 40, 28, 50],
      link_cols=(4,), status_cols=(11, 13, 14, 16))

# ---------------- Founders ----------------
ws = wb.create_sheet("Founders")
table(ws, ["Organization", "Founder", "Role", "LinkedIn", "Background", "Full-time?", "Full-time evidence", "Sources"],
      founders_rows, [26, 24, 22, 36, 60, 11, 45, 50], link_cols=(4,), status_cols=(6,))

# ---------------- All organizations ----------------
ws = wb.create_sheet("All Organizations")
order = {"Qualified": 0, "Eliminated at L2": 2, "Eliminated at L1": 3, "Not screened": 4}
allrows = []
for o in sorted(orgs.values(), key=lambda o: (min([v for k, v in order.items() if o["Outcome"].startswith(k)] or [1]), o["Organization"].lower())):
    allrows.append([o["Organization"], o.get("Website", ""), ", ".join(o["funders"]), o.get("OrgType", ""),
                    o.get("L1", ""), o.get("L1_form", ""), o.get("L1_evidence", ""), o.get("L1_source", ""),
                    o.get("L2", ""), o.get("Founded", ""), o.get("L2_evidence", ""), o.get("L2_source", ""),
                    o.get("L2_incubator", ""), o.get("L2_schedule", ""), o.get("L2_items", ""),
                    o.get("Verified", ""), o.get("L3", ""), o["Outcome"], o.get("Reason", ""), o.get("Method", ""),
                    o.get("ListingSource", ""), "Yes" if o.get("Cohort") else ""])
ALL_LAST = table(ws, ["Organization", "Website", "Portfolio(s)", "Org type", "L1 Indian non-profit", "Legal form", "L1 evidence", "L1 source",
                      "L2 overall", "Founded", "L2 age evidence", "L2 age source", "L2 Not an incubator", "L2 Schedule VII (i)-(iii)",
                      "Schedule VII item(s)", "Independent re-check", "L3 rating", "Outcome", "Reason", "How decided", "Portfolio listing", "Already in cohort"],
                 allrows, [28, 26, 18, 16, 11, 18, 40, 34, 11, 12, 40, 34, 12, 14, 36, 13, 10, 26, 50, 16, 34, 10],
                 link_cols=(2, 8, 12, 21), status_cols=(5, 9, 13, 14, 17))

# ---------------- Cohort benchmark ----------------
ws = wb.create_sheet("Cohort Benchmark")
crow = []
for c in COHORT["cohort"]:
    m = [o for o in orgs.values() if o.get("Cohort") == c]
    if m:
        o = m[0]
        crow.append([c, "Yes", ", ".join(o["funders"]), o.get("L1", ""), o.get("L2", ""), o.get("Founded", ""), o.get("L2_schedule", ""),
                     o["Outcome"], o.get("Reason", "")])
    else:
        crow.append([c, "No", "", "", "", "", "", "Not in the scanned portfolios", ""])
table(ws, ["Cohort organization", "Found in scanned portfolios", "Portfolio(s)", "L1", "L2", "Founded", "Schedule VII", "Outcome in this scan", "Reason"],
      crow, [28, 12, 26, 9, 9, 26, 22, 30, 70], status_cols=(4, 5, 7))
ws.cell(row=len(crow) + 3, column=1, value=f"Source: {COHORT.get('source', '')} (retrieved {COHORT.get('retrieved', '')}). Shows how current cohort organizations fare under this scan's levels, as a calibration check.").font = Font(name=FONT, size=9, italic=True)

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
attrs = []
for s in simu:
    for sc in s.get("scores", []):
        if sc["attribute"] not in attrs:
            attrs.append(sc["attribute"])
attrs = attrs[:10]
simu.sort(key=lambda s: -sum(float(x.get("score", 0)) for x in s.get("scores", [])))
sh = ["Funder", "Website", "HQ", "Type", "Portfolio page", *[f"A{i + 1}" for i in range(len(attrs))], "Score /10", "Match %", "≥70% match?", "Summary", "Evidence"]
srows = []
first_attr_col = 6
for i, s in enumerate(simu, 2):
    byattr = {x["attribute"]: x for x in s.get("scores", [])}
    vals = [float(byattr.get(a, {}).get("score", 0)) for a in attrs]
    a0, a1 = get_column_letter(first_attr_col), get_column_letter(first_attr_col + len(attrs) - 1)
    tot_col = get_column_letter(first_attr_col + len(attrs))
    pct_col = get_column_letter(first_attr_col + len(attrs) + 1)
    ev = "\n".join(f"A{j + 1}: {byattr.get(a, {}).get('evidence', '')} {byattr.get(a, {}).get('source', '')}" for j, a in enumerate(attrs))
    srows.append([s["name"], s.get("website", ""), s.get("hq", ""), s.get("type", ""), s.get("portfolio_url", ""), *vals,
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
ws["A1"] = "Delta Incubator: Landscape Scan of Indian Non-Profits"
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
    ("Eliminated at Level 2 (age, incubator, or outside Schedule VII (i)-(iii))", f'=COUNTIF({AO}!R2:R{ALL_LAST},"Eliminated at L2*")', "Operating before 2016 or undatable; incubators or accelerators; or work outside Schedule VII items (i)-(iii)."),
    ("Qualified: passed Level 1 and Level 2, independently re-checked", f'=COUNTIF({AO}!R2:R{ALL_LAST},"Qualified*")', "These are on the Shortlist sheet, with Level 3 and founder research."),
    ("   of which Level 3 = Strong", f'=COUNTIF(Shortlist!K2:K{max(len(qual), 1) + 1},"Strong")', "Builds tech, tested at scale, responsible AI evidenced (or no AI used)."),
    ("   of which Level 3 = Good", f'=COUNTIF(Shortlist!K2:K{max(len(qual), 1) + 1},"Good")', "Builds tech and tested, but uses AI without responsible-AI evidence, or only partly tested."),
    ("   of which Level 3 = Weak", f'=COUNTIF(Shortlist!K2:K{max(len(qual), 1) + 1},"Weak")', "Uses tech tools without building tech, or tech not yet tested."),
    ("   of which Level 3 = Flagged (tech not evident; kept for review)", f'=COUNTIF(Shortlist!K2:K{max(len(qual), 1) + 1},"Flagged")', "Passed L1 and L2, but no evidence of building tech was found. Review manually."),
    ("Not screened (no result returned; re-run needed)", f'=COUNTIF({AO}!R2:R{ALL_LAST},"Not screened*")', "Should be 0."),
    ("Similar funders scoring ≥ 70%", f"=COUNTIF('Similar Funders'!{yes_letter}2:{yes_letter}{max(last, 2)},\"Yes\")", "See the Similar Funders sheet."),
]
for label, formula, note in funnel:
    ws.cell(row=r, column=1, value=label).font = BODY
    c = ws.cell(row=r, column=2, value=formula)
    c.font, c.alignment = BOLD, Alignment(horizontal="center")
    ws.cell(row=r, column=3, value=note).font = Font(name=FONT, size=9, color="595959")
    r += 1

r += 1
ws.cell(row=r, column=1, value="Levels applied (in order)").font = SUB
r += 1
levels = [
    ("Level 1: Registered Indian non-profit (eliminating)", "Trust, Society or Section 8 company registered in India, stated by the funder listing, the organization (12A/80G/FCRA/registration), or a registry. If not stated, eliminated. Government, academic, for-profit and foreign entities fail."),
    ("Level 2: Age · not an incubator · Schedule VII (i)-(iii) (eliminating)", "All three must pass. (a) Working for under 10 years: founded or operating since 1 Jan 2016, using the earlier of registration and operations start; a Gates grant before 2016 proves it is older. (b) Not an incubator or accelerator. (c) A core program falls under Schedule VII (Companies Act, 2013) item (i) hunger, poverty, health, sanitation or water; (ii) education, skills or livelihoods; or (iii) gender equality or reducing inequalities. A secondary-area match passes with a flag."),
    ("Re-check", "Every organization passing L1 and L2 is re-checked by an independent reviewer who tries to refute every pass (an older start, no real non-profit entity, actually an incubator, or work outside Schedule VII (i)-(iii))."),
    ("Level 3: Tech-first · Tested · Responsible AI (ranking)", "Ranks, never removes. Tech-first means the organization builds technology itself (not necessarily AI), judged by understanding its work, not keywords. Strong = building tech + tested + responsible AI (or no AI); Good = tech + tested, AI without responsible-AI evidence; Weak = tech tools only or untested; Flagged = tech building not evident, kept for review."),
    ("Part 2: Founders", "Every qualified organization's founders: role, LinkedIn, background, and full-time signal (Yes / Likely / Unclear / No) with evidence."),
]
for a, b in levels:
    ws.cell(row=r, column=1, value=a).font = BOLD
    c = ws.cell(row=r, column=3, value=b)
    c.font, c.alignment = BODY, WRAP
    ws.row_dimensions[r].height = 42
    r += 1

r += 1
ws.cell(row=r, column=1, value="Portfolio coverage").font = SUB
r += 1
for h in harvest_meta:
    ws.cell(row=r, column=1, value=h["funder"]).font = BOLD
    ws.cell(row=r, column=2, value=h["count"]).font = BODY
    c = ws.cell(row=r, column=3, value=f"complete={h['complete']}. {h['note']} Sources: {h['sources']}")
    c.font, c.alignment = BODY, WRAP
    ws.row_dimensions[r].height = 42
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

for s in wb.worksheets:
    s.sheet_view.showGridLines = False if s.title == "Summary" else True
wb.save(out_path)
print(f"wrote {out_path}: {len(orgs)} orgs, {len(qual)} qualified, {len(founders_rows)} founders, {len(simu)} similar funders")
