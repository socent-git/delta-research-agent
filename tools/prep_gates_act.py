#!/usr/bin/env python3
"""Build the starting org list for the Delta scan from the Gates committed-grants CSV and the ACT harvest.

Usage: python3 -I tools/prep_gates_act.py <gates_csv> <act_harvest_json> <out_dir> [batch_size]
Writes <out_dir>/universe/batch-NNN.json (orgs needing research) and
<out_dir>/prejudged.json (orgs eliminated by documented deterministic rules).
"""
import collections, csv, json, re, sys
from pathlib import Path

gates_csv, act_json, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
bs = int(sys.argv[4]) if len(sys.argv) > 4 else 8
GATES_URL = "https://www.gatesfoundation.org/about/committed-grants"

rows = list(csv.reader(open(gates_csv, encoding="utf-8-sig")))
updated = rows[0][0]
hdr, rows = rows[1], [dict(zip(rows[1], r)) for r in rows[2:]]
ind = [r for r in rows if r["GRANTEE COUNTRY"].strip() == "India"]
by = collections.defaultdict(list)
for r in ind:
    by[r["GRANTEE"].strip()].append(r)

FORPROFIT = re.compile(r"\b(pvt|private limited|private ltd|llp)\b|pvt\.? ?ltd|\bltd\b\.?$|limited$", re.I)
GOV = re.compile(r"(government|ministry|department of|\bdept\b|authority|municipal|commission|directorate|national health mission|state health society|aiims|all india institute|indian institute of|university|\bcollege\b|icmr|indian council|birac|niti aayog|nhsrc|state rural livelihood|corporation of|board\b)", re.I)

todo, pre = [], []
for name, g in sorted(by.items()):
    g.sort(key=lambda x: x["DATE COMMITTED"])
    first, last = g[0]["DATE COMMITTED"], g[-1]["DATE COMMITTED"]
    rec = {"name": name, "website": g[0]["GRANTEE WEBSITE"].strip(), "funders": ["Gates Foundation"],
           "listing": f"Gates Foundation committed grants (India grantee, {g[0]['GRANTEE CITY']}): {len(g)} grant(s), first {first}, latest {last}. Latest purpose: {g[-1]['PURPOSE'][:220]}",
           "source_url": GATES_URL}
    if FORPROFIT.search(name):
        pre.append({**rec, "eliminated_at": "L1", "L1": "Fail", "reason": "Registered as a for-profit company (Pvt Ltd / Limited / LLP in the grantee's legal name in the Gates grants database)."})
    elif GOV.search(name):
        pre.append({**rec, "eliminated_at": "L1", "L1": "Fail", "reason": "Government body, university or public institute (from the grantee name in the Gates grants database), not a non-profit organization."})
    elif first < "2016":
        pre.append({**rec, "eliminated_at": "L2", "L1": "Not checked", "L2": "Fail", "reason": f"The Gates Foundation committed a grant to this organization in {first}, so it existed before 2016."})
    else:
        todo.append(rec)

act = json.load(open(act_json, encoding="utf-8"))
for o in act["orgs"]:
    blob = json.dumps(o)
    rec = {"name": o["name"], "website": o.get("website", ""), "funders": ["ACT Grants"],
           "listing": f"ACT Grants portfolio ({o.get('cohort_or_year','')}, {o.get('sector','')}): {o.get('description','')[:400]}",
           "source_url": "https://www.actgrants.in/portfolio", "people": o.get("people", "")}
    if "For-Profit" in blob:
        pre.append({**rec, "eliminated_at": "L1", "L1": "Fail", "reason": "Listed as For-Profit in the ACT Grants portfolio."})
    else:
        rec["listing"] = "ACT lists as Non-Profit. " + rec["listing"]
        todo.append(rec)

(out / "universe").mkdir(parents=True, exist_ok=True)
nb = 0
for i in range(0, len(todo), bs):
    nb += 1
    (out / "universe" / f"batch-{nb:03d}.json").write_text(json.dumps(todo[i:i + bs], ensure_ascii=False, indent=1), encoding="utf-8")
(out / "prejudged.json").write_text(json.dumps(pre, ensure_ascii=False, indent=1), encoding="utf-8")
(out / "gates-meta.json").write_text(json.dumps({"gates_file_updated": updated, "india_grants": len(ind), "india_grantees": len(by)}), encoding="utf-8")
print(json.dumps({"to_research": len(todo), "batches": nb, "prejudged": len(pre), "gates_updated": updated, "names": [t["name"] for t in todo]}))
