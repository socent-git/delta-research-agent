---
name: assess
description: Deep, source-cited assessment of one organization or website against a 2- or 3-level criteria profile or plain-language conditions. Use when the user names an org/website and asks whether it fits, qualifies, or is worth reaching out to.
---

1. Collect: organization name, website (optional), criteria (a profile in `criteria/` or the user's own conditions, verbatim), and any context (founders, LinkedIn URLs, where it was found). If no criteria are given, use `criteria/delta-incubator-2026.yaml` and say so.
2. Run `Workflow({ scriptPath: '<repo>/.claude/workflows/assess-org.js', args: { org, url, criteria, context, mode: 'deep', today: '<YYYY-MM-DD>' } })` (absolute path to the repo; the name `assess-org` may not be registered).
3. When it finishes, read the generated `.md` report and reply with: the verdict and confidence, the level scorecard in one line, 3–5 key insights, the outreach angle and contact, what the challenge round changed, and the open questions. Link the report file.
4. If the user gave new reusable conditions, offer to save them as a criteria profile.
