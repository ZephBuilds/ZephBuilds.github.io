# ZephBuilds Portfolio

Dependency-free static portfolio for three sanitized AI-agent engineering case
studies.

Live site: https://zephbuilds.github.io/

## Local preview

```bash
python3 -m http.server 8080 --directory .
```

Open `http://127.0.0.1:8080`.

## Verification

Run the complete offline verification from the portfolio root with one command:

```bash
python3 scripts/verify.py
```

It checks project metrics without writing when the corresponding sibling source
checkout is available, validates the static site, and runs the portfolio unit
tests, in that order. Each metric records its collection strategy, a canonical
command without local paths, and a deterministic SHA-256 fingerprint of the
sorted test inventory. In an isolated checkout the verifier explicitly reports
each source check it skips and validates the versioned provenance contract;
with a source checkout it also recalculates the inventory fingerprint.
It stops at the first failure and returns that command's non-zero exit code. The site validation covers page
structure, internal anchors, local assets, publication gates, a small denylist
of private infrastructure markers, and the Enterprise RAG and MCP ROOC test
proofs against their versioned files in `data/`. The visible passing-test total
is derived by summing the three canonical project metrics (Enterprise RAG, Bao
Agent Demo, and MCP ROOC), and validation rejects drift or duplicate totals.
The visible case-study count is likewise derived from those canonical project
titles and must appear exactly once.

Trace each gate promise to its local proof in the
[gate matrix](docs/VERIFICATION.md#gate-matrix).
The [delivery roadmap](docs/DELIVERY_ROADMAP.md) defines when a case study is
actually portfolio-ready and keeps future cycles focused on reviewer-visible
evidence rather than additional internal checks.
The [readiness scorecard](docs/PORTFOLIO_READINESS_SCORECARD.md) maps all three
projects to those seven criteria, identifies the strongest lead case, and names
the shortest evidence gap without adding product scope.

The same `python3 scripts/verify.py` command also validates entirely offline,
without launching a browser, that all three versioned PNGs exist with their
exact dimensions: `public/evidence/portfolio-desktop.png` (1440x900),
`public/evidence/portfolio-mobile.png` (390x844), and
`public/evidence/portfolio-projects.png` (1440x2500).

Capture three sanitized browser views locally with Firefox (no external
network or third-party dependencies):

```bash
python3 scripts/capture_visual_evidence.py
```

The command serves only `127.0.0.1` on an OS-assigned ephemeral port, uses an
isolated temporary Firefox profile, and validates PNG structure and exact
viewport dimensions before atomically replacing the desktop, mobile, and
focused projects evidence in `public/evidence/`.

Capture reviewer-visible keyboard navigation evidence with a real first `Tab`
in headless Firefox:

```bash
python3 scripts/capture_keyboard_evidence.py
```

The command fails unless the skip link receives focus, becomes visible and has
the expected computed outline, then saves the sanitized browser screenshot as
`public/evidence/portfolio-keyboard-focus.png`.

### CI gate

The CI gate runs on every `push` and `pull_request`, grants only
`contents: read` permissions, and uses a bounded timeout. Its single canonical
command is `python3 scripts/verify.py`, so local and CI verification stay
aligned.

Check that the recorded Enterprise RAG test count matches real `unittest`
discovery (the default mode never writes):

```bash
python3 scripts/sync_project_metrics.py
```

The canonical verifier also checks MCP ROOC discovery against
`data/mcp-rooc-metrics.v1.json` with an explicit source and project identifier:

```bash
python3 scripts/sync_project_metrics.py --source ../mcp-rooc-demo \
  --metrics data/mcp-rooc-metrics.v1.json --project mcp-rooc-demo
```

Bao Agent Demo uses pytest, so its explicit collection strategy is checked
against its own versioned metric:

```bash
python3 scripts/sync_project_metrics.py --source ../bao-agent-demo \
  --metrics data/bao-agent-metrics.v1.json --project bao-agent-demo \
  --framework pytest
```

After intentionally adding or removing source-project tests, update the metric
deterministically with `python3 scripts/sync_project_metrics.py --write`. Use
`--source PATH` (and optionally `--metrics PATH`) for another local checkout or
a fixture. Pass `--project ID` when the metric belongs to another project.

## Publication gate

Before publishing, replace remaining disabled repository buttons with confirmed
public GitHub URLs and add only approved public contact details.
Do not add private Discord, Telegram, server, workspace, or infrastructure
identifiers.

See `docs/PUBLISHING_CHECKLIST.md` and `docs/CV_LINKEDIN_COPY.md`.
