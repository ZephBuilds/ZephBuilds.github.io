# Portfolio readiness scorecard

Audit date: 2026-11-17. This inventory evaluates only public, fictional
artifacts already present in the three project checkouts. A `partial` result is
not a new product requirement: it identifies the shortest missing reviewer
artifact under the seven criteria in the delivery roadmap.

## Summary

| Project | Ready criteria | Strongest evidence | Shortest real gap |
| --- | ---: | --- | --- |
| Enterprise RAG Agent | 7/7 | Versioned success and fail-closed outputs plus measured offline evaluation | None for the local case study; portfolio integration and publication gates remain separate. |
| Bao Agent Demo | 7/7 | Runnable fixture path, 34 passing tests, versioned report and sanitized trace | None for the local case study; a hosted demo is intentionally outside the current approval boundary. |
| MCP ROOC Demo | 5/7 + 2 partial | Real stdio protocol tests, strict read-only contract and a 17-test suite | Save real sanitized success and safe-failure terminal output, then turn the README overview into a result-led case study. |

**Lead case: Enterprise RAG Agent.** It is the strongest reviewer-facing case
because the business risk, trust boundaries, adversarial behavior, measured
results, saved outputs and limitations are already connected to one offline
verification command. Milestone 2 should make that existing success/failure
pair directly visible from the portfolio before expanding another project.

## Evidence against the seven criteria

| Criterion | Enterprise RAG Agent | Bao Agent Demo | MCP ROOC Demo |
| --- | --- | --- | --- |
| 1. Business problem and bounded scenario | Ready — `docs/case-study.md` frames governed policy Q&A and safe abstention. | Ready — `docs/case-study.md` frames extraction of commitments from untrusted messages. | Ready — `README.md` bounds the scenario to retrieving one fictional patch through one tool. |
| 2. Runnable happy path with fictional data | Ready — `python3 -m enterprise_rag.cli demo ...` uses the fictional corpus. | Ready — `python3 cli.py` uses the default fictional fixture. | Ready — `mcp-rooc-demo-client` invokes the installed server over stdio and reads a packaged fixture. |
| 3. Meaningful failure or adversarial path | Ready — abstention, instruction injection, stale-source conflict and an invalid evaluation all execute offline. | Ready — prompt injection, invalid provider responses, permanent 4xx, 429 and exhausted 5xx paths are exercised offline. | Ready — malformed fixtures and unexpected tool arguments fail closed without reflecting private input. |
| 4. Architecture and trust boundaries | Ready — `docs/architecture.md` includes the flow, governance boundary and explicit non-production limits. | Ready — `docs/architecture.md` separates sources, service, extractors and sanitized telemetry. | Ready — the README diagram and public overview define the stdio, schema, fixture and output boundaries. |
| 5. Reproducible verification and measured results | Ready — 35 tests, 4/4 canonical gates, recall/grounding/adversarial rates and zero external cost are versioned. | Ready — 34 tests and a measured fixture result of 3 tasks from 5 messages are reproducible. | Ready — the 17-test suite exercises the real stdio success/failure protocol; three installed-entrypoint/client checks skip explicitly in the fallback environment because it has no project virtualenv. |
| 6. Sanitized visual or terminal evidence | Ready — `docs/demo-output.json`, `docs/verify-output.v1.json` and `docs/invalid-evaluation-output.v1.json`. | Ready — `examples/report.json` and `examples/trace.jsonl`; the portfolio also has sanitized desktop/mobile PNGs. | Partial — the README shows expected JSON, but no versioned capture proves the real success and safe-failure terminal runs. |
| 7. Concise problem-to-result narrative | Ready — `docs/case-study.md` covers problem, decisions, implementation, results and limitations. | Ready — `docs/case-study.md` covers the full narrative and operational limits. | Partial — the README explains the problem, design and limits, but does not yet connect a captured result to a concise case-study conclusion. |

## Reproducible audit commands

Run from each project root:

```bash
# Enterprise RAG Agent
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m unittest discover -s tests -q
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m enterprise_rag.cli verify

# Bao Agent Demo
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.deps:. python3 -m pytest -q

# MCP ROOC Demo fallback environment used by this audit
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.deps:src PATH="$PWD/.deps/bin:$PATH" \
  python3 -m unittest discover -s tests -q
```

Observed locally on 2026-11-25: Enterprise RAG passed 35 tests and all four
canonical checks; Bao Agent Demo passed 34 tests; the 17-test MCP ROOC suite
completed successfully with three installed-entrypoint/client checks explicitly
skipped in the fallback environment. The
portfolio-wide canonical command remains `python3 scripts/verify.py`.

## Latest evidence unit

Milestone 2 now captures the Enterprise RAG grounded success output and
fail-closed invalid-evaluation output in
`public/evidence/portfolio-projects.png` as one sanitized reviewer-readable
browser artifact. The same artifact now includes the concise reviewer narrative:
problem, decision, implementation, measured result and limitation. The exact
reproduction commands remain visible beside both results. Milestone 3 is next:
verify desktop/mobile presentation and complete the local privacy gate.
