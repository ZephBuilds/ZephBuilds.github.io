# Portfolio delivery roadmap

## Vision

Turn the existing engineering work into evidence a technical reviewer can understand and reproduce quickly. The portfolio should prove business relevance, implementation quality and measurable behavior instead of accumulating internal checks.

## Definition of a portfolio-ready case

Each case study must include all of the following:

1. A concrete business problem and a bounded user scenario.
2. A runnable happy path using fictional data.
3. At least one meaningful failure or adversarial path.
4. A short architecture explanation with explicit trust boundaries.
5. Reproducible verification and measured results.
6. Sanitized visual or terminal evidence.
7. A concise case-study narrative: problem, decision, implementation, result and limitation.

Adding another documentary assertion or isolated validator test does not count as a milestone unless it unblocks one of these seven requirements.

## Delivery order

Current status (2026-11-24): Milestones 1, 2 and 3 are complete. The readiness
inventory is in
`docs/PORTFOLIO_READINESS_SCORECARD.md`. Enterprise RAG Agent is the lead case;
its success/failure pair and concise problem-to-limitation narrative are visible
in `index.html` and captured in `public/evidence/portfolio-projects.png`.
The integrated site has visually reviewed 1440×900 and 390×844 captures in
`public/evidence/`, and its public HTML/CSS surface passes the local privacy gate.
Milestone 4 is next but blocked at its external boundary: identity, contact,
repository URLs and any publication require Josef's explicit approval.
The publication copy now matches the reproducible Enterprise RAG metric of 35
offline tests. Milestone 4 now also has reproducible browser evidence that a
real first `Tab` exposes the skip link with a visible 2px focus outline in
`public/evidence/portfolio-keyboard-focus.png`. No external URL or identity
claim has been added; the remaining Milestone 4 work is still blocked at the
external approval boundary.

### Milestone 1 — Evidence inventory

- Audit Enterprise RAG Agent, Bao Agent Demo and MCP ROOC Demo against the seven requirements.
- Produce a scorecard with evidence paths, real gaps and the strongest lead case.
- Verify every claimed command locally.

### Milestone 2 — Lead case study

- Complete the highest-value missing runnable scenario or result.
- Capture sanitized output that demonstrates both success and safe failure.
- Write the reviewer-facing case study without private infrastructure details.

### Milestone 3 — Portfolio integration

- Link the case study, evidence and verification command from the static site.
- Check desktop/mobile presentation and complete the privacy gate.

### Milestone 4 — Publication candidate

- Prepare clean repository history, license/security files and confirmed URLs.
- Stop before push, hosting, public posting or applications until Josef explicitly approves them.

## Cadence and stop conditions

- Run one focused cycle per day, not every two hours.
- A cycle must advance one milestone with a reviewer-visible artifact or close a verified blocker.
- Do not manufacture work when Bao reports no market delta.
- Pause and report when the next step requires identity, contact, repository or publication approval.

## Verification

The canonical local gate remains:

```bash
python3 scripts/verify.py
```

Each milestone also records the exact command and artifact path proving its result.

## Rollback

The roadmap is additive. The previous two-hour loop configuration is preserved in `backups/portfolio-loop-20261117-0125.md`; restoring that schedule reverts the operational change without altering portfolio files.
