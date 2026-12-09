# Assessment JSON schema

Every assessment is saved as `<slug>.json` with this shape. `tools/render.py`
turns it into Markdown and ranks many into a shortlist.

```json
{
  "org": "Organization name",
  "slug": "organization-name",
  "website": "https://...",
  "assessed_on": "2026-12-06",
  "mode": "deep | lite",
  "criteria_profile": "criteria/delta-incubator-2026.yaml or 'inline'",
  "funders": ["DRK Foundation", "Echoing Green"],
  "verdict": "Strong Fit | Fit | Maybe — needs a call | Not a Fit | Insufficient Evidence",
  "verdict_reason": "2–3 sentences tying the verdict to the decisive checks.",
  "confidence": "high | medium | low",
  "snapshot": {
    "one_liner": "", "founded": "2018 (incorporated); 2017 (operations)", "legal_form": "",
    "hq": "", "founders": ["Name (role)"], "stage": "", "team_size": "",
    "funding": "", "scale": ""
  },
  "levels": [
    {
      "level": 1, "name": "Eligibility gate", "gate": "hard",
      "checks": [
        {
          "id": "L1.age", "question": "...", "status": "pass | partial | fail | unknown",
          "confidence": "high | medium | low",
          "finding": "Evidence-based reasoning in 1–3 sentences.",
          "citations": [1, 3]
        }
      ]
    }
  ],
  "insights": [{"text": "Non-obvious, decision-relevant insight.", "citations": [2]}],
  "outreach": {
    "angle": "", "hook": "", "why_now": "",
    "contacts": [{"name": "", "role": "", "public_url": ""}]
  },
  "challenge_notes": ["What the skeptic round overturned or confirmed."],
  "red_flags": [], "conflicts": [], "open_questions": [], "assumptions": [],
  "sources": [
    {"n": 1, "url": "https://...", "title": "", "tier": "T1|T2|T3|T4", "date": "2025-03"}
  ]
}
```

Rules enforced by `render.py validate`: every `pass/partial/fail` check has
≥1 citation, every citation resolves to a source, and verdict and status values are from the allowed sets.
