#!/usr/bin/env python3
"""Render assessment JSON into Markdown reports and ranked shortlists.

Usage:
  python3 tools/render.py report  <assessment.json> [...]   # writes <same-name>.md next to each
  python3 tools/render.py shortlist <dir> [--out <prefix>]  # ranks every *.json in dir -> CSV + MD
  python3 tools/render.py validate <assessment.json> [...]  # schema sanity check, exits 1 on problems

The assessment JSON shape is documented in docs/assessment-schema.md.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

VERDICT_ORDER = {
    "Strong Fit": 0,
    "Fit": 1,
    "Maybe — needs a call": 2,
    "Insufficient Evidence": 3,
    "Not a Fit": 4,
}
STATUS_ICON = {"pass": "✅", "partial": "🟡", "fail": "❌", "unknown": "❔"}
CONF_ORDER = {"high": 0, "medium": 1, "low": 2}
REQUIRED = ["org", "verdict", "verdict_reason", "levels", "sources"]


def load(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def validate(d: dict) -> list[str]:
    problems = [f"missing field: {k}" for k in REQUIRED if k not in d]
    if d.get("verdict") and d["verdict"] not in VERDICT_ORDER:
        problems.append(f"unknown verdict: {d['verdict']!r}")
    source_ids = {s.get("n") for s in d.get("sources", [])}
    for lvl in d.get("levels", []):
        for c in lvl.get("checks", []):
            if c.get("status") not in STATUS_ICON:
                problems.append(f"{c.get('id')}: bad status {c.get('status')!r}")
            for n in c.get("citations", []):
                if n not in source_ids:
                    problems.append(f"{c.get('id')}: citation [{n}] not in sources")
            if c.get("status") in ("pass", "fail", "partial") and not c.get("citations"):
                problems.append(f"{c.get('id')}: status {c.get('status')} has no citations")
    return problems


def cites(ns) -> str:
    return "".join(f"[{n}]" for n in ns or [])


def report_md(d: dict) -> str:
    out = []
    out.append(f"# {d['org']}: {d['verdict']}")
    meta = []
    if d.get("website"):
        meta.append(f"**Website:** {d['website']}")
    if d.get("assessed_on"):
        meta.append(f"**Assessed:** {d['assessed_on']}")
    if d.get("criteria_profile"):
        meta.append(f"**Criteria:** `{d['criteria_profile']}`")
    if d.get("mode"):
        meta.append(f"**Depth:** {d['mode']}")
    if d.get("confidence"):
        meta.append(f"**Overall confidence:** {d['confidence']}")
    out.append(" · ".join(meta))
    out.append("")
    out.append(f"> {d['verdict_reason']}")
    out.append("")

    snap = d.get("snapshot") or {}
    if snap:
        out.append("## Snapshot")
        for k, label in [
            ("one_liner", "What they do"),
            ("founded", "Founded"),
            ("legal_form", "Legal form"),
            ("hq", "HQ / geography"),
            ("founders", "Founders"),
            ("stage", "Stage"),
            ("team_size", "Team size"),
            ("funding", "Funding / backers"),
            ("scale", "Scale / traction"),
        ]:
            v = snap.get(k)
            if v:
                if isinstance(v, list):
                    v = ", ".join(map(str, v))
                out.append(f"- **{label}:** {v}")
        if d.get("funders"):
            out.append(f"- **Found in portfolios:** {', '.join(d['funders'])}")
        out.append("")

    out.append("## Level scorecard")
    out.append("| Level | Check | Status | Confidence | Finding |")
    out.append("|---|---|---|---|---|")
    for lvl in d.get("levels", []):
        lname = f"L{lvl.get('level')} {lvl.get('name', '')}".strip()
        gate = " (hard gate)" if lvl.get("gate") == "hard" else ""
        for c in lvl.get("checks", []):
            finding = (c.get("finding") or "").replace("|", "\\|").replace("\n", " ")
            out.append(
                f"| {lname}{gate} | {c.get('question', c.get('id'))} | "
                f"{STATUS_ICON.get(c.get('status'), '?')} {c.get('status')} | "
                f"{c.get('confidence', '')} | {finding} {cites(c.get('citations'))} |"
            )
    out.append("")

    if d.get("insights"):
        out.append("## Key insights")
        for i in d["insights"]:
            if isinstance(i, dict):
                out.append(f"- {i.get('text')} {cites(i.get('citations'))}")
            else:
                out.append(f"- {i}")
        out.append("")

    o = d.get("outreach") or {}
    if o:
        out.append("## Outreach")
        if o.get("angle"):
            out.append(f"- **Angle:** {o['angle']}")
        if o.get("hook"):
            out.append(f"- **Personalised hook:** {o['hook']}")
        if o.get("why_now"):
            out.append(f"- **Why now:** {o['why_now']}")
        for c in o.get("contacts", []):
            line = f"- **Contact:** {c.get('name')}"
            if c.get("role"):
                line += f" ({c['role']})"
            if c.get("public_url"):
                line += f" · {c['public_url']}"
            out.append(line)
        out.append("")

    if d.get("challenge_notes"):
        out.append("## Challenge round (what the skeptics changed)")
        for n in d["challenge_notes"]:
            out.append(f"- {n}")
        out.append("")

    for key, title in [("red_flags", "Red flags"), ("conflicts", "Conflicting evidence"),
                       ("open_questions", "Open questions for a discovery call"),
                       ("assumptions", "Assumptions made")]:
        if d.get(key):
            out.append(f"## {title}")
            for x in d[key]:
                out.append(f"- {x}")
            out.append("")

    out.append("## Sources")
    for s in d.get("sources", []):
        bits = [f"[{s.get('n')}]", s.get("title") or s.get("url")]
        tail = []
        if s.get("tier"):
            tail.append(s["tier"])
        if s.get("date"):
            tail.append(s["date"])
        line = " ".join(bits) + f" <{s.get('url')}>"
        if tail:
            line += f" ({', '.join(tail)})"
        out.append(f"- {line}")
    out.append("")
    return "\n".join(out)


def level_summary(d: dict) -> str:
    parts = []
    for lvl in d.get("levels", []):
        icons = "".join(STATUS_ICON.get(c.get("status"), "?") for c in lvl.get("checks", []))
        parts.append(f"L{lvl.get('level')}:{icons}")
    return " ".join(parts)


def score(d: dict) -> tuple:
    n_pass = sum(1 for l in d.get("levels", []) for c in l.get("checks", []) if c.get("status") == "pass")
    return (VERDICT_ORDER.get(d.get("verdict"), 9), CONF_ORDER.get(d.get("confidence"), 3), -n_pass, d.get("org", ""))


def shortlist(directory: Path, prefix: Path | None) -> None:
    rows = []
    for p in sorted(directory.glob("*.json")):
        try:
            d = load(p)
        except Exception as e:  # noqa: BLE001
            print(f"skip {p}: {e}", file=sys.stderr)
            continue
        if "verdict" not in d:
            continue
        rows.append((p, d))
    rows.sort(key=lambda r: score(r[1]))
    prefix = prefix or directory / "shortlist"
    fields = ["rank", "org", "verdict", "confidence", "levels", "website", "founded", "hq",
              "funders", "contact", "contact_url", "angle", "verdict_reason", "report"]
    with open(f"{prefix}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for i, (p, d) in enumerate(rows, 1):
            snap = d.get("snapshot") or {}
            contacts = (d.get("outreach") or {}).get("contacts") or [{}]
            w.writerow({
                "rank": i, "org": d.get("org"), "verdict": d.get("verdict"),
                "confidence": d.get("confidence"), "levels": level_summary(d),
                "website": d.get("website"), "founded": snap.get("founded"), "hq": snap.get("hq"),
                "funders": "; ".join(d.get("funders", [])),
                "contact": f"{contacts[0].get('name', '')} {('(' + contacts[0]['role'] + ')') if contacts[0].get('role') else ''}".strip(),
                "contact_url": contacts[0].get("public_url", ""),
                "angle": (d.get("outreach") or {}).get("angle", ""),
                "verdict_reason": d.get("verdict_reason"), "report": str(p.with_suffix(".md")),
            })
    with open(f"{prefix}.md", "w", encoding="utf-8") as f:
        f.write("| # | Organization | Verdict | Conf. | Levels | Founded | HQ | Why |\n|---|---|---|---|---|---|---|---|\n")
        for i, (p, d) in enumerate(rows, 1):
            snap = d.get("snapshot") or {}
            why = (d.get("verdict_reason") or "").replace("|", "\\|").replace("\n", " ")
            f.write(f"| {i} | [{d.get('org')}]({p.with_suffix('.md').name}) | {d.get('verdict')} | "
                    f"{d.get('confidence', '')} | {level_summary(d)} | {snap.get('founded', '')} | "
                    f"{snap.get('hq', '')} | {why} |\n")
    print(f"wrote {prefix}.csv and {prefix}.md ({len(rows)} organizations)")


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 2
    cmd, args = argv[1], argv[2:]
    if cmd == "report":
        rc = 0
        for a in args:
            p = Path(a)
            d = load(p)
            probs = validate(d)
            for pr in probs:
                print(f"warning {p.name}: {pr}", file=sys.stderr)
            p.with_suffix(".md").write_text(report_md(d), encoding="utf-8")
            print(f"wrote {p.with_suffix('.md')}")
        return rc
    if cmd == "shortlist":
        out = None
        if "--out" in args:
            out = Path(args[args.index("--out") + 1])
        shortlist(Path(args[0]), out)
        return 0
    if cmd == "validate":
        bad = 0
        for a in args:
            probs = validate(load(Path(a)))
            for pr in probs:
                print(f"{a}: {pr}")
            bad += bool(probs)
        return 1 if bad else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
