# Project brief

## Vision

A compact public portfolio for technical reviewers evaluating practical AI
agent engineering. The portfolio emphasizes evidence over broad claims.

## Audience

- Engineering managers hiring Python or AI-agent developers.
- Teams building RAG, evaluation, automation, or agent infrastructure.
- Technical recruiters who need a fast, legible overview before opening code.

## Role fit

- AI agent engineering with narrow tool authority and inspectable execution.
- RAG and evaluation with grounded retrieval, adversarial fixtures, and reproducible evidence.
- Python automation with typed interfaces, tests, and CI-backed delivery.

## Narrative

**Agents that can prove what they did.**

The three projects demonstrate complementary controls:

- **Enterprise RAG Agent**
  - **Business problem:** Teams cannot safely use changing, access-controlled
    knowledge when answers may be unsupported or stale.
  - **Verifiable control:** Offline adversarial evaluation checks citations,
    abstention, authority, currency, and fail-closed validation.
- **Secure Task Extraction Agent**
  - **Business problem:** Teams need to turn untrusted messages into actionable
    work without unsafe writes or sensitive telemetry.
  - **Verifiable control:** Tests exercise typed extraction, read-only behavior,
    sanitized observability, bounded retries, and injection resistance.
- **MCP Release Monitor**
  - **Business problem:** Teams need to expose operational records to AI clients
    without leaking fields or allowing state changes.
  - **Verifiable control:** A deterministic fixture verifies one read-only tool,
    an allow-listed public payload, and fail-closed errors.

## Stack

Static semantic HTML and CSS with no build step, framework, analytics, cookies,
or third-party assets.

## Reviewer path

The site gives a technical reviewer a three-step route: inspect a structured
case study, reproduce an offline verifier, and challenge the documented failure
paths. The portfolio-level contract is `python3 scripts/verify.py`; it checks
metrics provenance, semantic structure, privacy markers, accessibility
contracts, local assets, and evidence images.

## Security and privacy

The site uses the public identity `Josef González · ZephBuilds` and fictional
project data. It links only to the approved public GitHub profile and published
repositories.

## Verification

- HTML and local links checked automatically.
- Browser smoke test at desktop and mobile widths.
- Each underlying project must pass its own offline verification.

## Rollback

The site is isolated in this repository and does not modify the three underlying
engineering projects. Its documentation changes are additive and can be
reverted file by file.
