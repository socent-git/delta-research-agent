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
    o.update(Deep=d, DeepFile=f.stem, L3=d.get("L3_rating"), Outcome="Qualified (L1 + L2 pass)")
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
# Schedule VII review (flag only) of the qualified orgs: reviewer verdict, overridden by the independent challenge where it disagrees
S7 = {}
for f in sorted((root / "schedule-vii").glob("part-*.json")) if (root / "schedule-vii").exists() else []:
    for rv in load(f) or []:
        rv["final"] = rv["verdict"]
        S7[rv["deep_file"].removesuffix(".json")] = rv
for ch in (load(root / "schedule-vii" / "challenge.json") or []) if (root / "schedule-vii").exists() else []:
    rv = S7.get((ch.get("deep_file") or "").removesuffix(".json"))
    if rv:
        rv["challenge"] = ch
        if ch.get("final_verdict"):
            rv["final"] = ch["final_verdict"]
for o in orgs.values():
    if o.get("L2_schedule") in SCH:
        o["L2_schedule"] = SCH[o["L2_schedule"]]
    o.setdefault("Outcome", "Not screened (no result returned)")
    rv = S7.get(o.get("DeepFile"))
    if rv:
        o["S7"], o["L2_schedule"] = rv, rv["final"]
        o["L2_items"] = ", ".join(rv.get("items") or []) + (f"; other: {', '.join(rv.get('other_items') or [])}" if rv.get("other_items") else "")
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
from openpyxl.worksheet.properties import Outline  # noqa: E402

wb = Workbook()
SEC_FILL = PatternFill("solid", fgColor="D6DCE4")
BAND_FILL = PatternFill("solid", fgColor="8EA9DB")
SEC_FONT = Font(name=FONT, size=10, bold=True, color="1F3864")
BAND_FONT = Font(name=FONT, size=9, bold=True, color="FFFFFF")
NOTE_FONT = Font(name=FONT, size=9, italic=True, color="595959")
GREY_TXT = Font(name=FONT, size=10, color="808080")
STATUS_FILLS = [("Pass (flagged", "amber"), ("Pass", "green"), ("Strong", "green"), ("Good", "blue"), ("Fail", "red"), ("Unclear", "amber"), ("Weak", "amber"),
                ("Partial", "amber"), ("Flagged", "red"), ("Flag", "amber"), ("Tech-first", "green"), ("Tech-building", "green"),
                ("Tech-enabled", "amber"), ("Not evident", "red"), ("Yes", "green"), ("Likely", "blue"), ("No evidence", "amber"),
                ("No", "grey"), ("Not checked", "grey"), ("N/A", "grey"), ("Not assessed", "grey"),
                ("Priority", "green"), ("Outreach", "blue"), ("Review", "amber"), ("Likely poor", "grey")]
UNSURE = ["not verified", "not confirmed", "unverified", "unclear", "likely", "self-reported", "implied", "narrowly", "not found",
          "unknown", "borderline", "caveat", "secondary area", "not registry", "probably"]


def crisp(t, n=160) -> str:
    """Shorten to whole sentences (or words) within n characters."""
    t = " ".join(str(t or "").split())
    if len(t) <= n:
        return t
    cut = t[:n]
    end = max(cut.rfind(". "), cut.rfind("; "))
    return (cut[:end + 1] if end > n * 0.5 else cut[:cut.rfind(" ")].rstrip(",;:") + " …").strip()


def label_for(url: str) -> str:
    d = dom(url)
    return (d or "link") + " ↗"


def put(ws, r, c, v, kind="text"):
    """Write one cell. kind: text | link | status | unsure | num | bold."""
    if isinstance(v, list):
        v = "; ".join(map(str, v))
    cell = ws.cell(row=r, column=c)
    cell.border, cell.alignment, cell.font = BORDER, WRAP, BODY
    if kind == "link" and isinstance(v, str) and v.startswith("http"):
        cell.value, cell.hyperlink, cell.font = label_for(v), v, LINK
    elif kind == "link":
        cell.value, cell.font = (v or "—"), GREY_TXT
    else:
        cell.value = v
        if kind == "bold":
            cell.font = BOLD
    return cell


def org_cell(ws, r, c, name, url):
    cell = put(ws, r, c, name, "bold")
    if url and str(url).startswith("http"):
        cell.hyperlink, cell.font = url, Font(name=FONT, size=10, bold=True, color="1155CC", underline="single")
    return cell


def grouped_table(ws, cols, groups, start_row=1, bands=None, collapse_from=None, note=None, filter_on=True, sec_cols=None):
    """cols: [(header, width, kind)]. groups: [(title, [rows])]; a None title writes rows without a section row.
    bands: [(label, n_cols)] coloured band above the header. collapse_from: 1-based column from which columns are grouped and hidden."""
    r = start_row
    if note:
        ws.cell(row=r, column=1, value=note).font = NOTE_FONT
        r += 1
    if bands:
        c0 = 1
        for lab, n in bands:
            cell = ws.cell(row=r, column=c0, value=lab)
            cell.font, cell.fill, cell.alignment = BAND_FONT, BAND_FILL, Alignment(horizontal="center", vertical="center")
            if n > 1:
                ws.merge_cells(start_row=r, start_column=c0, end_row=r, end_column=c0 + n - 1)
            c0 += n
        r += 1
    hdr_row = r
    for j, (h, w, _) in enumerate(cols, 1):
        cell = ws.cell(row=r, column=j, value=h)
        cell.font, cell.fill, cell.alignment, cell.border = HDR_FONT, HDR_FILL, Alignment(wrap_text=True, vertical="center"), BORDER
        ws.column_dimensions[get_column_letter(j)].width = w
    ws.row_dimensions[r].height = 30
    r += 1
    first = r
    for title, rows in groups:
        if title:
            cell = ws.cell(row=r, column=1, value=f"▸ {title}  ({len(rows)})")
            cell.font = SEC_FONT
            for j in range(1, (sec_cols or len(cols)) + 1):
                ws.cell(row=r, column=j).fill = SEC_FILL
            r += 1
        for row in rows:
            for j, v in enumerate(row, 1):
                kind = cols[j - 1][2]
                if kind == "org":
                    org_cell(ws, r, j, v[0], v[1])
                else:
                    put(ws, r, j, v, kind)
            if title:
                ws.row_dimensions[r].outline_level = 1
            r += 1
    last = max(r - 1, first)
    vis = (collapse_from - 1) if collapse_from else len(cols)
    for rr in range(first, last + 1):
        if str(ws.cell(row=rr, column=1).value or "").startswith("▸ "):
            continue
        lines = 1
        for j in range(1, vis + 1):
            v = ws.cell(row=rr, column=j).value
            if v is None:
                continue
            w = max(4, cols[j - 1][1] * 1.15)
            n = sum(max(1, -(-len(part) // int(w))) for part in str(v).split("\n"))
            lines = max(lines, n)
        ws.row_dimensions[rr].height = min(150, 13.5 * lines + 3)
    ws.sheet_properties.outlinePr = Outline(summaryBelow=False, summaryRight=False)
    if filter_on:
        ws.auto_filter.ref = f"A{hdr_row}:{get_column_letter(len(cols))}{last}"
    ws.freeze_panes = ws.cell(row=hdr_row + 1, column=3)
    for j, (_, _, kind) in enumerate(cols, 1):
        col = get_column_letter(j)
        rng = f"{col}{first}:{col}{last}"
        if kind == "status":
            for txt, fill in STATUS_FILLS:
                ws.conditional_formatting.add(rng, FormulaRule(formula=[f'LEFT({col}{first},{len(txt)})="{txt}"'], fill=FILLS[fill], stopIfTrue=True))
        if kind in ("unsure", "status"):
            cond = ",".join(f'ISNUMBER(SEARCH("{w}",{col}{first}))' for w in UNSURE)
            ws.conditional_formatting.add(rng, FormulaRule(formula=[f"OR({cond})"], fill=FILLS["amber"]))
    if collapse_from and collapse_from <= len(cols):
        ws.column_dimensions.group(get_column_letter(collapse_from), get_column_letter(len(cols)), hidden=True, outline_level=1)
    return hdr_row, first, last


def ck(d, k):
    v = (d or {}).get(k) or {}
    return v.get("status", ""), v.get("finding", ""), v.get("sources", [])


RANK = {"Strong": 0, "Good": 1, "Weak": 2, "Flagged": 3, "Fail": 3, None: 4}
ACTION_ORDER = ["Priority outreach", "Outreach", "Review", "Likely poor fit"]


def action_group(a: str) -> str:
    return next((g for g in ACTION_ORDER if (a or "").startswith(g)), "Not yet reviewed")


# ---------------- elimination categories ----------------
def category(o) -> str:
    out = o.get("Outcome", "")
    rs = " ".join(str(o.get(k) or "") for k in ("Reason", "L1_evidence")).lower()
    if out.startswith("Qualified"):
        return "Qualified"
    if out.startswith("Excluded"):
        return "In the^delta portfolio"
    if out.startswith("Eliminated at L2"):
        if str(o.get("L2_incubator", "")).startswith("Fail") or ("incubat" in rs and "incubator" in out):
            return "L2: Incubator / accelerator"
        if o.get("L2") == "Unclear" or "not verifiable" in rs:
            return "L2: Registration date not verifiable"
        if str(o.get("Method", "")).startswith("Rule"):
            return "L2: Gates grant before 2016 (official record)"
        return "L2: Registered before 2016"
    if out.startswith("Eliminated at L1"):
        t = str(o.get("OrgType") or "")
        if t == "international org" or str(o.get("Method", "")) == "Rule (funder listing)" or re.search(r"no indian (entity|presence|operations)|outside india|foreign|not india", rs):
            return "L1: Foreign / no Indian entity"
        if t == "for-profit" or re.search(r"for-profit|for profit|private limited|pvt\.? ?ltd|\bltd\b|commercial|startup company", rs):
            return "L1: For-profit company"
        if t == "government" or re.search(r"government|ministry|state health society|public sector|psu\b", rs):
            return "L1: Government / public body"
        if t == "academic" or re.search(r"universit|institute of technology|\biit\b|college|research institute|icmr|csir|medical sciences", rs):
            return "L1: University / academic / research body"
        return "L1: Non-profit registration not stated or found"
    return "Not screened"


for o in orgs.values():
    o["Category"] = category(o)


def short_status(v: str) -> str:
    """'Tech-building: it builds ...' -> 'Tech-building'."""
    v = str(v or "").strip()
    head = re.split(r"[:.;(]| - | – ", v, maxsplit=1)[0].strip()
    return head if len(head) <= 32 else crisp(v, 30)


CITIES = ["Delhi NCR", "New Delhi", "Delhi", "Gurugram", "Noida", "Mumbai", "Pune", "Bengaluru", "Bangalore", "Hyderabad", "Chennai", "Kochi", "Kolkata",
          "Ahmedabad", "Jaipur", "Udaipur", "Lucknow", "Jamshedpur", "Ranchi", "Patna", "Bhopal", "Raipur", "Dehradun", "Bhubaneswar", "Guwahati"]


def city(hq: str) -> str:
    """First one or two Indian cities named in a free-text HQ note, in order of appearance."""
    t = str(hq or "")
    found = sorted({c: t.find(c) for c in CITIES if t.find(c) >= 0}.items(), key=lambda x: x[1])
    out = []
    for c, _ in found:
        if not any(c in x or x in c for x in out):
            out.append(c)
    return ", ".join(out[:2]) if out else crisp(t, 30)


def year_of(o) -> str:
    m = re.findall(r"\b(1[89]\d\d|20[0-2]\d)\b", f"{o.get('Founded') or ''} {o.get('Reason') or ''}")
    return min(m) if m else ""


# ---------------- Shortlist ----------------
ws = wb.active
ws.title = "Shortlist"
qual = sorted([o for o in orgs.values() if o.get("Outcome", "").startswith("Qualified")],
              key=lambda o: (ACTION_ORDER.index(action_group(note_for(o).get("action"))) if action_group(note_for(o).get("action")) in ACTION_ORDER else 9,
                             RANK.get(o.get("L3")), o["Organization"].lower()))
SL_COLS = [("#", 4, "text"), ("Organization (→ website)", 32, "org"), ("Suggested action", 18, "status"), ("Portfolio(s)", 16, "text"),
           ("HQ", 13, "text"), ("What they do", 44, "text"),
           ("Legal form (L1)", 20, "unsure"), ("Registered (L2 age)", 18, "unsure"), ("Schedule VII (flag)", 14, "status"),
           ("L3 rating", 9, "status"), ("Why this rating", 44, "text"), ("Tech-first", 14, "status"), ("Tested", 12, "status"), ("Responsible AI", 14, "status"),
           ("Founders", 36, "text"), ("Full-time?", 26, "unsure"),
           ("Contact", 24, "text"), ("Top insight for outreach", 36, "text"), ("Top red flag", 36, "unsure"),
           ("Source 1", 16, "link"), ("Source 2", 16, "link"), ("Source 3", 16, "link"),
           ("Full L3 reasoning", 50, "text"), ("Tech-first detail", 50, "text"), ("Tested detail", 50, "text"), ("Reach / scale", 40, "text"),
           ("Responsible AI detail", 50, "text"), ("Schedule VII items", 40, "text"), ("Funding / backers", 36, "text"), ("Team size", 14, "text"),
           ("Recent activity", 36, "text"), ("All insights", 50, "text"), ("All red flags", 60, "text"), ("Review-note flags", 60, "text")]
SL_BANDS = [("ORGANISATION", 6), ("HARD GATES (all passed)", 3), ("LEVEL 3 (ranking)", 5), ("FOUNDERS", 2), ("OUTREACH", 3), ("SOURCES", 3),
            ("DETAILS (full text; expand with + above)", 12)]
sl_groups: dict[str, list] = {}
for o in qual:
    d = o.get("Deep", {})
    tf, tested, rai = ck(d, "tech_first"), ck(d, "tested"), ck(d, "responsible_ai")
    fnd = d.get("founders", [])
    srcs = [x for x in dict.fromkeys([o.get("Website", ""), *tf[2], *tested[2], o.get("L1_source", ""), o.get("L2_source", "")]) if x and str(x).startswith("http")]
    srcs = [x for x in srcs if dom(x) != dom(o.get("Website", ""))][:3] or srcs[:3]
    n = note_for(o)
    g = action_group(n.get("action"))
    sl_groups.setdefault(g, []).append([
        0, (o["Organization"], o.get("Website", "")), n.get("action", ""), ", ".join(re.sub(r"\s*\(.*\)$", "", f) for f in o["funders"]), city(o.get("HQ", "")),
        crisp(o.get("OneLiner", ""), 115),
        crisp(o.get("L1_form", ""), 70), crisp(o.get("Founded", ""), 70), o.get("L2_schedule", "") or "Not assessed",
        d.get("L3_rating", ""), crisp(d.get("L3_reason", ""), 120), short_status(tf[0]), short_status(tested[0]), short_status(rai[0]),
        "\n".join(f"{crisp(p.get('name'), 26)} ({crisp(p.get('role'), 22)})" for p in fnd[:4]) + (f"\n+{len(fnd) - 4} more (Founders sheet)" if len(fnd) > 4 else ""),
        "\n".join(f"{crisp(p.get('name'), 20)}: {p.get('full_time')}" for p in fnd[:4]),
        crisp(d.get("contact", ""), 90), crisp((d.get("insights") or [""])[0], 120), crisp((d.get("red_flags") or [""])[0], 120),
        *(srcs + ["", "", ""])[:3],
        d.get("L3_reason", ""), tf[1], tested[1], d.get("reach_metrics", ""), rai[1], o.get("L2_items", ""), d.get("funding_backers", ""),
        d.get("team_size", ""), d.get("recent_activity", ""), "\n".join(d.get("insights", [])), "\n".join(d.get("red_flags", [])), n.get("flags", ""),
    ])
k = 0
SL_GROUPS = []
for g in [*ACTION_ORDER, "Not yet reviewed"]:
    if g in sl_groups:
        for row in sl_groups[g]:
            k += 1
            row[0] = k
        SL_GROUPS.append((g, sl_groups[g]))
_, SL_FIRST, SL_LAST = grouped_table(ws, SL_COLS, SL_GROUPS, start_row=1, bands=SL_BANDS, collapse_from=23,
                                     note="Grouped by suggested action. Organization names link to their website. Amber = uncertain evidence (e.g. 'not verified', 'likely', 'self-reported'). Detail columns are collapsed: click + above column W to expand.",
                                     sec_cols=22)
SL_L3 = get_column_letter(10)

# ---------------- Founders ----------------
ws = wb.create_sheet("Founders")
FD_COLS = [("Founder / leader", 26, "bold"), ("Role", 32, "text"), ("LinkedIn", 16, "link"), ("Full-time?", 11, "status"),
           ("Full-time evidence", 44, "text"), ("Background", 50, "text"), ("Source", 16, "link"),
           ("Full background", 60, "text"), ("Full evidence", 60, "text"), ("All sources", 60, "text")]
fd_groups = []
for o in qual:
    rows = []
    for f in [f for f in founders_rows if f[0] == o["Organization"]]:
        _, name, role, li, bg, ft, ev, src = f
        s1 = (src or "").split(" | ")[0]
        rows.append([name, crisp(role, 90), li if str(li).startswith("http") else "Not found publicly", ft, crisp(ev, 150), crisp(bg, 170), s1, bg, ev, src])
    if rows:
        fd_groups.append((f"{o['Organization']}  ·  {note_for(o).get('action', '')}  ·  L3 {o.get('L3', '')}", rows))
grouped_table(ws, FD_COLS, fd_groups, start_row=1, collapse_from=8,
              note="Grouped by organization (same order as the Shortlist). Full-time: Yes / Likely / Unclear / No, with evidence. Full text is in the collapsed columns (click + above column H).",
              sec_cols=7)

# ---------------- Schedule VII review (qualified orgs; flag only) ----------------
S7_ORDER = ["Pass", "Pass (flagged: secondary area)", "Flag: unclear", "Flag: outside (i)-(iii)"]
S7_TITLES = {"Pass": "Pass: core program is (i)-(iii)", "Pass (flagged: secondary area)": "Pass, flagged: (i)-(iii) is a secondary area",
             "Flag: unclear": "Flag: evidence too thin to decide", "Flag: outside (i)-(iii)": "Flag: outside (i)-(iii) (does not eliminate)"}
if S7:
    ws = wb.create_sheet("Schedule VII Review")
    S7_COLS = [("Organization (→ website)", 32, "org"), ("Verdict (final)", 22, "status"), ("Changed?", 12, "status"), ("Items", 10, "text"),
               ("Primary program", 36, "text"), ("Who benefits", 30, "text"), ("Share in (i)-(iii)", 16, "unsure"), ("Why", 50, "unsure"),
               ("Confidence", 11, "status"), ("Independent check", 40, "unsure"), ("Source 1", 16, "link"), ("Source 2", 16, "link"), ("Source 3", 16, "link"),
               ("Other Schedule VII items", 30, "text"), ("Screening value", 22, "text"), ("Reviewer verdict", 22, "text"), ("All sources", 60, "text")]
    s7g = {}
    for o in sorted(qual, key=lambda o: o["Organization"].lower()):
        rv = o.get("S7")
        if not rv:
            continue
        ch = rv.get("challenge") or {}
        prev = SCH.get(rv.get("previous"), rv.get("previous") or "")
        changed = "Same" if rv["final"] == prev else f"Was: {prev.replace('Pass (flagged: secondary area)', 'Pass (flag)')}"
        chk = ("Agrees" if ch.get("agree") else "Disagrees") + (f": {crisp(ch.get('note', ''), 120)}" if ch.get("note") else "") if ch else "Not challenged"
        srcs = [x.get("url", "") for x in rv.get("sources", []) if str(x.get("url", "")).startswith("http")]
        s7g.setdefault(rv["final"], []).append([
            (o["Organization"], o.get("Website", "")), rv["final"], changed, ", ".join(rv.get("items") or []) or "—",
            crisp(rv.get("primary_program", ""), 110), crisp(rv.get("beneficiaries", ""), 90), crisp(rv.get("share_in_i_iii", ""), 40),
            crisp(rv.get("reasoning", ""), 220), (rv.get("confidence") or "").capitalize(), chk, *(srcs + ["", "", ""])[:3],
            ", ".join(rv.get("other_items") or []), prev, rv.get("verdict", ""),
            "\n".join(f"[{x.get('n')}] {x.get('tier', '')} {x.get('date', '')}: {x.get('url', '')} | {x.get('evidence', '')}" for x in rv.get("sources", []))])
    grouped_table(ws, S7_COLS, [(S7_TITLES.get(g, g), s7g[g]) for g in [*S7_ORDER, *[g for g in s7g if g not in S7_ORDER]] if g in s7g],
                  start_row=1, collapse_from=14, sec_cols=13,
                  note="Schedule VII (Companies Act 2013) items (i)-(iii), judged by who benefits and how (program-team calibration). FLAG ONLY: never removes an org. Each verdict was re-checked by an independent skeptic.")

# ---------------- Eliminated at Level 2 (all of them, grouped by reason) ----------------
ws = wb.create_sheet("Eliminated at L2")
L2_ORDER = ["L2: Registered before 2016", "L2: Gates grant before 2016 (official record)", "L2: Registration date not verifiable", "L2: Incubator / accelerator"]
L2_TITLES = {"L2: Registered before 2016": "Indian entity registered before 1 Jan 2016",
             "L2: Gates grant before 2016 (official record)": "Gates grant before 2016 proves the entity is older (official Gates record)",
             "L2: Registration date not verifiable": "Registration date not verifiable (flag: worth a manual registry check)",
             "L2: Incubator / accelerator": "Incubator / accelerator (passes age, fails the not-incubator check)"}
L2_COLS = [("Organization (→ website)", 40, "org"), ("Portfolio(s)", 20, "text"), ("Earliest year found", 10, "text"), ("Registered / founded", 34, "unsure"),
           ("Why eliminated", 60, "unsure"), ("Source", 18, "link"), ("How decided", 18, "text"), ("Full reason", 70, "text")]
l2 = {}
for o in orgs.values():
    if o["Category"] in L2_ORDER:
        l2.setdefault(o["Category"], []).append(o)
L2_GROUPS = []
for c in L2_ORDER:
    rows = []
    for o in sorted(l2.get(c, []), key=lambda o: (-(int(year_of(o)) if year_of(o) else 0), o["Organization"].lower())):
        rows.append([(o["Organization"], o.get("Website", "")), ", ".join(re.sub(r"\s*\(.*\)$", "", f) for f in o["funders"]), year_of(o),
                     crisp(o.get("Founded", ""), 80), crisp(o.get("Reason", ""), 170), o.get("L2_source") or o.get("ListingSource", ""),
                     o.get("Method", ""), o.get("Reason", "")])
    if rows:
        L2_GROUPS.append((L2_TITLES[c], rows))
grouped_table(ws, L2_COLS, L2_GROUPS, start_row=1, collapse_from=8,
              note="Level 2 hard gates: the Indian non-profit entity must be registered on or after 1 Jan 2016, and must not be an incubator or accelerator. Schedule VII never eliminates (flag only). Sorted newest first within each group.",
              sec_cols=7)

# ---------------- All organizations ----------------
ws = wb.create_sheet("All Organizations")
AO_COLS = [("Organization (→ website)", 30, "org"), ("Portfolio(s)", 18, "text"), ("Result", 26, "status"), ("Reason category", 30, "text"),
           ("Reason (short)", 55, "unsure"), ("L1 non-profit", 10, "status"), ("Legal form", 20, "unsure"), ("L2 age", 9, "status"),
           ("Registered / founded", 22, "unsure"), ("Not incubator", 10, "status"), ("Schedule VII (flag)", 14, "status"),
           ("Re-check", 12, "status"), ("L3", 9, "status"), ("In the^delta portfolio", 18, "text"), ("L1 source", 16, "link"), ("L2 source", 16, "link"),
           ("Listing", 16, "link"), ("Org type", 16, "text"), ("How decided", 18, "text"), ("L1 evidence (full)", 60, "text"),
           ("L2 evidence (full)", 60, "text"), ("Schedule VII items", 40, "text"), ("Reason (full)", 70, "text")]
AO_ORDER = [("Qualified", "Qualified for outreach (on the Shortlist)"), ("Excluded", "Passed, but already in the^delta portfolio"),
            ("Eliminated at L2", "Eliminated at Level 2"), ("Eliminated at L1", "Eliminated at Level 1"), ("Not screened", "Not screened")]


def result_label(o):
    out = o["Outcome"]
    return ("Pass: qualified" if out.startswith("Qualified") else "Pass: the^delta portfolio" if out.startswith("Excluded")
            else "Fail: Level 2" if out.startswith("Eliminated at L2") else "Fail: Level 1" if out.startswith("Eliminated at L1") else out)


AO_GROUPS = []
for pref, title in AO_ORDER:
    rows = []
    for o in sorted([o for o in orgs.values() if o["Outcome"].startswith(pref)], key=lambda o: (o["Category"], o["Organization"].lower())):
        rows.append([(o["Organization"], o.get("Website", "")), ", ".join(re.sub(r"\s*\(.*\)$", "", f) for f in o["funders"]), result_label(o),
                     o["Category"].replace("L1: ", "").replace("L2: ", ""), crisp(o.get("Reason", ""), 150), o.get("L1", ""), crisp(o.get("L1_form", ""), 50),
                     o.get("L2", ""), crisp(o.get("Founded", ""), 50), o.get("L2_incubator", ""), o.get("L2_schedule", ""), o.get("Verified", ""),
                     o.get("L3", ""), o.get("Delta", ""), o.get("L1_source", ""), o.get("L2_source", ""), o.get("ListingSource", ""), o.get("OrgType", ""),
                     o.get("Method", ""), o.get("L1_evidence", ""), o.get("L2_evidence", ""), o.get("L2_items", ""), o.get("Reason", "")])
    if rows:
        AO_GROUPS.append((title, rows))
_, AO_FIRST, AO_LAST = grouped_table(ws, AO_COLS, AO_GROUPS, start_row=1, collapse_from=18,
                                     note="Every organization in scope, grouped by result. Use the filters (e.g. 'Reason category'). Full evidence is in the collapsed columns (click + above column R).",
                                     sec_cols=17)
AO_RES, AO_CAT = "C", "D"

# ---------------- the^delta portfolio found in the scan ----------------
ws = wb.create_sheet("Delta Portfolio (excluded)")
DP_COLS = [("Organization (→ website)", 32, "org"), ("Found in portfolio(s)", 22, "text"), ("L1", 8, "status"), ("L2 age", 8, "status"),
           ("Registered / founded", 26, "unsure"), ("Schedule VII (flag)", 14, "status"), ("L3", 9, "status"), ("Result under this scan's levels", 30, "status"),
           ("Reason", 60, "unsure")]
dl = [o for o in orgs.values() if o.get("Delta")]
cohort_rows, alumni_rows = [], []
for o in sorted(dl, key=lambda o: o["Organization"].lower()):
    res = o.get("ResultBeforeExclusion", o["Outcome"])
    res = "Pass (would qualify)" if res.startswith(("Qualified", "Passed")) else "Fail: " + res.replace("Eliminated at ", "") if res.startswith("Eliminated") else res
    row = [(o["Organization"], o.get("Website", "")), ", ".join(re.sub(r"\s*\(.*\)$", "", f) for f in o["funders"]), o.get("L1", ""), o.get("L2", ""),
           crisp(o.get("Founded", ""), 60), o.get("L2_schedule", ""), o.get("L3", ""), res, crisp(o.get("Reason", ""), 160)]
    (cohort_rows if o["Delta"] == "Current Pragati cohort" else alumni_rows).append(row)
found_cohort = {o.get("Cohort") for o in dl if o.get("Cohort")}
for c in COHORT["cohort"]:
    if c not in found_cohort:
        cohort_rows.append([(c, ""), "Not in the scanned portfolios", "", "", "", "", "", "Not assessed", ""])
grouped_table(ws, DP_COLS, [("Current Pragati cohort", cohort_rows), ("the^delta alumni / portfolio (thedelta.org.in/portfolio)", alumni_rows)], start_row=1,
              note=f"Already in the^delta portfolio ({len(PORTFOLIO)} organizations on thedelta.org.in/portfolio, plus the current Pragati cohort), so excluded from the Shortlist. Their results double as a calibration check on the levels.")

# ---------------- Similar funders ----------------
ws = wb.create_sheet("Similar Funders")
sim = []
for f in files("similar-funders"):
    sim.extend((load(f) or {}).get("funders", []))
seen, simu = set(), []
for s_ in sim:
    keys = {x for x in (dom(s_.get("website", "")), norm(s_["name"])) if x}
    if not keys & seen:
        seen |= keys
        simu.append(s_)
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


def total(sf):
    return sum(float(x.get("score", 0)) for x in by_index(sf).values())


simu.sort(key=lambda s_: -total(s_))
SF_COLS = [("Funder (→ website)", 30, "org"), ("HQ", 14, "text"), ("Type", 18, "text"), ("Portfolio page", 16, "link"),
           *[(f"A{i + 1}", 5, "num") for i in range(len(attrs))], ("Score /10", 8, "num"), ("Match %", 8, "num"), ("≥70%?", 7, "status"),
           ("Summary", 50, "text"), ("Evidence per attribute", 80, "text")]
FIRST_A = 5
sf_groups = {"Scores ≥ 70% (candidates for the next scan wave)": [], "Below 70%": []}
for s_ in simu:
    bi = by_index(s_)
    vals = [float(bi.get(j, {}).get("score", 0)) for j in range(len(attrs))]
    ev = "\n".join(f"A{j + 1}: {crisp(bi.get(j, {}).get('evidence', ''), 140)}" for j in range(len(attrs)))
    own = " (the^delta's own Pragati funder; reference only)" if "pragati" in s_["name"].lower() else ""
    sf_groups["Scores ≥ 70% (candidates for the next scan wave)" if sum(vals) >= 7 else "Below 70%"].append(
        [(s_["name"] + own, s_.get("website", "")), crisp(s_.get("hq", ""), 30), crisp(s_.get("type", ""), 40), s_.get("portfolio_url", ""), *vals,
         None, None, None, crisp(s_.get("summary", ""), 220), ev])
_, SF_FIRST, SF_LAST = grouped_table(ws, SF_COLS, [(k, v) for k, v in sf_groups.items() if v], start_row=1, collapse_from=len(SF_COLS),
                                     note="10-attribute similarity rubric (key below): 1 = clearly true with evidence, 0.5 = partly, 0 = not true. ≥ 7/10 = at least a 70% match.",
                                     sec_cols=len(SF_COLS) - 2)
a0, a1 = get_column_letter(FIRST_A), get_column_letter(FIRST_A + len(attrs) - 1)
TOT, PCT, YES = (get_column_letter(FIRST_A + len(attrs) + i) for i in range(3))
for r in range(SF_FIRST, SF_LAST + 1):
    if ws[f"{a0}{r}"].value is None:
        continue  # section row
    ws[f"{TOT}{r}"] = f"=SUM({a0}{r}:{a1}{r})"
    ws[f"{PCT}{r}"] = f"={TOT}{r}/10"
    ws[f"{PCT}{r}"].number_format = "0%"
    ws[f"{YES}{r}"] = f'=IF({PCT}{r}>=0.7,"Yes","No")'
    for col in (TOT, PCT, YES):
        ws[f"{col}{r}"].font, ws[f"{col}{r}"].border, ws[f"{col}{r}"].alignment = BOLD, BORDER, Alignment(horizontal="center", vertical="top")
    for j in range(len(attrs)):
        ws.cell(row=r, column=FIRST_A + j).alignment = Alignment(horizontal="center", vertical="top")
ws.conditional_formatting.add(f"{a0}{SF_FIRST}:{a1}{SF_LAST}", CellIsRule(operator="equal", formula=["1"], fill=FILLS["green"]))
ws.conditional_formatting.add(f"{a0}{SF_FIRST}:{a1}{SF_LAST}", CellIsRule(operator="equal", formula=["0.5"], fill=FILLS["amber"]))
key_row = SF_LAST + 2
ws.cell(row=key_row, column=1, value="Attribute key").font = SUB
for j, a in enumerate(attrs, 1):
    ws.cell(row=key_row + j, column=1, value=f"A{j}: {a}").font = BODY

# ---------------- Summary (first sheet) ----------------
ws = wb.create_sheet("Summary", 0)
for col, w in zip("ABCD", (52, 12, 78, 16)):
    ws.column_dimensions[col].width = w
ws["A1"] = "the^delta Incubator: Landscape Scan of Indian Non-Profits"
ws["A1"].font = TITLE
meta = load(root / "gates-meta.json") or {}
ws["A2"] = f"Scan {root.name}  ·  criteria {criteria_path.name}  ·  Gates grants data {meta.get('gates_file_updated', '')}"
ws["A2"].font = NOTE_FONT
AO = "'All Organizations'"
SL = "Shortlist"
r = 4


def section(title):
    global r
    for j in range(1, 5):
        ws.cell(row=r, column=j).fill = SEC_FILL
    ws.cell(row=r, column=1, value=title).font = SEC_FONT
    r += 1


def line(label, formula, note="", sheet=None, indent=False, bold=False):
    global r
    a = ws.cell(row=r, column=1, value=("      " if indent else "") + label)
    a.font, a.alignment = (BOLD if bold else BODY), WRAP
    b = ws.cell(row=r, column=2, value=formula)
    b.font, b.alignment = BOLD, Alignment(horizontal="center", vertical="top")
    c = ws.cell(row=r, column=3, value=note)
    c.font, c.alignment = Font(name=FONT, size=9, color="595959"), WRAP
    if sheet:
        d = ws.cell(row=r, column=4, value="→ open sheet")
        d.hyperlink, d.font = f"#'{sheet}'!A1", LINK
        d.alignment = Alignment(vertical="top")
    ws.row_dimensions[r].height = max(15, 13 * (max(len(note) // 85, len(label) // 50) + 1))
    r += 1


section("FUNNEL")
line("Organizations in scope (all portfolios, duplicates merged)", f'=COUNTIF({AO}!{AO_RES}:{AO_RES},"Pass*")+COUNTIF({AO}!{AO_RES}:{AO_RES},"Fail*")',
     "Every organization found in the portfolios in scope.", "All Organizations", bold=True)
line("Eliminated at Level 1: not a registered Indian non-profit", f'=COUNTIF({AO}!{AO_RES}:{AO_RES},"Fail: Level 1")', "", "All Organizations", bold=True)
for c in ["L1: Foreign / no Indian entity", "L1: For-profit company", "L1: Government / public body", "L1: University / academic / research body",
          "L1: Non-profit registration not stated or found"]:
    line(c[4:], f'=COUNTIF({AO}!{AO_CAT}:{AO_CAT},"{c[4:]}")', indent=True)
line("Eliminated at Level 2: registered before 2016, or an incubator", f'=COUNTIF({AO}!{AO_RES}:{AO_RES},"Fail: Level 2")',
     "Indian entity registered before 1 Jan 2016 or registration date not verifiable; or an incubator / accelerator. Schedule VII does not eliminate (flag only).",
     "Eliminated at L2", bold=True)
for c in L2_ORDER:
    line(L2_TITLES[c].split(" (")[0] if "verifiable" not in c else "Registration date not verifiable (flag)", f'=COUNTIF({AO}!{AO_CAT}:{AO_CAT},"{c[4:]}")', indent=True)
line("Passed, but already in the^delta portfolio (excluded)", f'=COUNTIF({AO}!{AO_RES}:{AO_RES},"Pass: the^delta portfolio")',
     "Alumni and current Pragati cohort.", "Delta Portfolio (excluded)", bold=True)
line("Qualified for outreach (passed L1 + L2, independently re-checked)", f'=COUNTIF({AO}!{AO_RES}:{AO_RES},"Pass: qualified")',
     "With Level 3 rating and founder research.", "Shortlist", bold=True)
for lab, note in [("Strong", "Builds tech, tested at scale, responsible AI evidenced (or no AI)."), ("Good", "Builds tech and tested; AI without responsible-AI evidence, or partly tested."),
                  ("Weak", "Uses tech tools without building tech, or untested."), ("Flagged", "No evidence of building tech found; kept for review.")]:
    line(f"Level 3 = {lab}", f'=COUNTIF({SL}!{SL_L3}:{SL_L3},"{lab}")', note, indent=True)
if S7:
    line("Schedule VII review of the qualified orgs (flag only)", "", "Re-checked by an independent skeptic. Never eliminates.", "Schedule VII Review", bold=True)
    for g in S7_ORDER:
        line(S7_TITLES[g], f"=COUNTIF('Schedule VII Review'!B:B,\"{g}\")", indent=True)
line("Not screened (should be 0)", f'=COUNTIF({AO}!{AO_RES}:{AO_RES},"Not screened*")')
line("Similar funders scoring ≥ 70%", f"=COUNTIF('Similar Funders'!{YES}:{YES},\"Yes\")", "Next-wave candidates.", "Similar Funders")

r += 1
section("LEVELS APPLIED (in order)")
for a, b in [("Level 1 · Registered Indian non-profit", "HARD. Trust, Society or Section 8 company, stated by the funder, the org (12A/80G/FCRA) or a registry. Not stated → out."),
             ("Level 2 · Age", "HARD. Indian entity registered on or after 1 Jan 2016. Earlier informal work or foreign parents don't count; a Gates grant before 2016 proves it's older."),
             ("Level 2 · Not an incubator / accelerator", "HARD."),
             ("Level 2 · Schedule VII (i)-(iii)", "FLAG ONLY. Reviewed in depth for the qualified orgs (see Schedule VII Review sheet). Never eliminates."),
             ("Independent re-check", "A second reviewer tries to refute every pass (older registration, no real Indian entity, actually an incubator)."),
             ("Exclusion", "the^delta's own portfolio (alumni + current cohort) is listed separately, not on the Shortlist."),
             ("Level 3 · Tech-first · Tested · Responsible AI", "RANKS, never removes. Tech-first = builds technology itself (not necessarily AI), judged from what it actually does."),
             ("Founders", "Name, role, LinkedIn, background, full-time signal (Yes / Likely / Unclear / No) with evidence.")]:
    line(a, None, b, bold=True)

r += 1
section("PORTFOLIO COVERAGE")
for h in harvest_meta:
    first_src = (h["sources"] or "").split(", ")[0]
    full = "Complete" if h["complete"] else "Partial"
    line(f"{h['funder']}  ·  {full}", h["count"], crisp(h["note"], 200))
    if first_src.startswith("http"):
        cell = ws.cell(row=r - 1, column=4, value=label_for(first_src))
        cell.hyperlink, cell.font = first_src, LINK
line("Gates Foundation (India grantees)  ·  Complete", meta.get("india_grantees", ""),
     f"Official committed-grants database ({meta.get('gates_file_updated', '')}): {meta.get('india_grants', '')} grants to India-located grantees.")
cell = ws.cell(row=r - 1, column=4, value="gatesfoundation.org ↗")
cell.hyperlink, cell.font = "https://www.gatesfoundation.org/about/committed-grants", LINK
for rr in range(1, r):
    if ws.cell(row=rr, column=1).value and "Partial" in str(ws.cell(row=rr, column=1).value):
        ws.cell(row=rr, column=1).fill = FILLS["amber"]

r += 1
section("SOURCE STANDARD & COLOUR KEY")
for a, b in [("T1 · Official records", "Gates grants database, MCA company data (Zauba Corp / Tofler), NGO Darpan."),
             ("T2 · Funder pages, reputable media", ""), ("T3 · The organization's own site, reports, LinkedIn", ""),
             ("T4 · Directories / aggregators", "Context only, never decisive.")]:
    line(a, None, b)
for lab, fill, txt in [("Green", "green", "Pass · Strong · Yes · Priority outreach"), ("Blue", "blue", "Good · Likely · Outreach"),
                       ("Amber", "amber", "Unsure or partial: unclear, not verified, self-reported, Schedule VII flag, Weak, Review"),
                       ("Red", "red", "Fail · Flagged (tech not evident)"), ("Grey", "grey", "No · Not checked · Likely poor fit")]:
    ws.cell(row=r, column=1, value=lab).fill = FILLS[fill]
    line(lab, None, txt)
    ws.cell(row=r - 1, column=1).fill = FILLS[fill]
ws.freeze_panes = "A4"

# ---------------- Review notes ----------------
if NOTES:
    ws = wb.create_sheet("Review Notes", 1)
    for col, w in zip("ABCDE", (34, 9, 22, 80, 44)):
        ws.column_dimensions[col].width = w
    ws["A1"] = "Review notes: what is flag-worthy and what is remaining"
    ws["A1"].font = TITLE
    ws["A2"] = NOTES.get("status", "")
    ws["A2"].font, ws["A2"].alignment = Font(name=FONT, size=10, italic=True, color="C00000"), WRAP
    ws.merge_cells("A2:E2")
    ws.row_dimensions[2].height = 30
    groups = {}
    for o in qual:
        n = note_for(o)
        groups.setdefault(action_group(n.get("action")), []).append(
            [(o["Organization"], o.get("Website", "")), o.get("L3", ""), n.get("action", ""), n.get("flags", ""), n.get("check", "")])
    hdr_row, first, last = grouped_table(ws, [("Organization", 34, "org"), ("L3", 9, "status"), ("Suggested action", 22, "status"),
                                             ("Flags", 80, "unsure"), ("To check before outreach", 44, "text")],
                                         [(g, groups[g]) for g in [*ACTION_ORDER, "Not yet reviewed"] if g in groups], start_row=4, filter_on=False)
    for rr in range(first, last + 1):
        v = ws.cell(row=rr, column=4).value or ""
        ws.row_dimensions[rr].height = max(15, 13 * (len(str(v)) // 80 + 1))
    ws.freeze_panes = None
    rr = last + 2
    for title, items in [("Other flag-worthy points", NOTES.get("other_flags", [])), ("Remaining / not yet covered", NOTES.get("remaining", []))]:
        for j in range(1, 6):
            ws.cell(row=rr, column=j).fill = SEC_FILL
        ws.cell(row=rr, column=1, value=title).font = SEC_FONT
        rr += 1
        for a, b in items:
            put(ws, rr, 1, a, "bold")
            put(ws, rr, 2, b)
            ws.merge_cells(start_row=rr, start_column=2, end_row=rr, end_column=5)
            ws.row_dimensions[rr].height = max(15, 13 * (len(b) // 140 + 1))
            rr += 1
        rr += 1
    ws.cell(row=rr, column=1, value="Suggested action: Priority outreach = young, founder-led, building tech · Outreach = strong but large · Review = check fit or a flag first · Likely poor fit = passes the hard gates but is an affiliate, CSR arm, intermediary or large institution").font = NOTE_FONT
    wb["Summary"]["A3"] = NOTES.get("status", "")
    wb["Summary"]["A3"].font, wb["Summary"]["A3"].alignment = Font(name=FONT, size=10, bold=True, color="C00000"), WRAP
    wb["Summary"].merge_cells("A3:D3")
    wb["Summary"].row_dimensions[3].height = 30

for s_ in wb.worksheets:
    s_.sheet_view.showGridLines = False
    s_.sheet_view.zoomScale = 90
wb.move_sheet("Eliminated at L2", offset=-(wb.sheetnames.index("Eliminated at L2") - wb.sheetnames.index("All Organizations")))
wb.save(out_path)
print(f"wrote {out_path}: {len(orgs)} orgs, {len(qual)} qualified, {len(founders_rows)} founders, {len(simu)} similar funders")
