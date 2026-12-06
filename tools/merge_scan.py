#!/usr/bin/env python3
"""Merge a landscape scan's raw files into flat tables.

Usage: python3 tools/merge_scan.py outputs/landscapes/<scan-id>

Reads   harvest/*.json  (one per portfolio)   -> universe.csv
        screen/*.json   (one per batch)       -> screen.csv, screen.json
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path


def main(scan_dir: str) -> int:
    root = Path(scan_dir)
    uni_rows = []
    for p in sorted((root / "harvest").glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        for o in d.get("orgs", []):
            uni_rows.append({"funder": d.get("funder", p.stem), **{k: o.get(k, "") for k in
                             ["name", "website", "profile_url", "cohort_or_year", "sector", "location", "description", "people"]}})
    if uni_rows:
        with (root / "universe.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(uni_rows[0].keys()))
            w.writeheader()
            w.writerows(uni_rows)

    screen = []
    for p in sorted((root / "screen").glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        screen.extend(d.get("results", []))
    if screen:
        (root / "screen.json").write_text(json.dumps(screen, ensure_ascii=False, indent=2), encoding="utf-8")
        check_ids = sorted({c["id"] for r in screen for c in r.get("checks", [])})
        fields = ["name", "website", "screen", "priority", "founded", "hq", "one_liner", *check_ids, "reason"]
        with (root / "screen.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            w.writeheader()
            order = {"advance": 0, "unclear": 1, "reject": 2}
            for r in sorted(screen, key=lambda r: (order.get(r.get("screen"), 3), -int(r.get("priority") or 0))):
                row = {k: r.get(k, "") for k in fields}
                for c in r.get("checks", []):
                    row[c["id"]] = f"{c.get('status')}: {c.get('note', '')}"
                w.writerow(row)
    print(f"universe rows: {len(uni_rows)} | screened: {len(screen)} -> {root}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
