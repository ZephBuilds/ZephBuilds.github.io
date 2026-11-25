# Publishing checklist

## Identity and URLs

- [x] Confirm the public GitHub username: `ZephBuilds` (renamed 2026-11-25).
- [x] Use the public display identity: `Josef González · ZephBuilds`.
- [x] Use the public GitHub profile as the contact path.
- [x] Create public `enterprise-rag-agent` repository after Josef's approval.
- [x] Create public `bao-agent-demo` repository after final privacy review.
- [x] Create public `ZephBuilds.github.io` repository after final privacy review.
- [x] Link the two published projects from `index.html`.

## Privacy review

- [x] Search for private names, usernames, emails, phone numbers, tokens, IDs,
  home paths, Discord/Telegram references, server names, and internal URLs.
- [x] Confirm that fixtures and outputs are fictional.
- [x] Confirm that `.env`, logs, caches, generated output, and local virtual
  environments are ignored.
- [x] Inspect the complete Git history before every first push.

## Project verification

### Enterprise RAG Agent

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 -m compileall -q src tests
PYTHONPATH=src python3 -m enterprise_rag.cli verify
```

### Bao Agent Demo

```bash
python3 scripts/preflight.py
PYTHONPATH=.deps:. python3 -m pytest -q
PYTHONPATH=.deps:. python3 cli.py
```

### Portfolio

```bash
python3 scripts/verify.py
python3 scripts/capture_visual_evidence.py
python3 -m http.server 8080 --directory .
```

`verify.py` checks metrics without writing, validates the site, then runs the
portfolio unit tests. It stops on the first failure and propagates its exit
code.

- [x] Check desktop and mobile widths locally (2026-11-20 captures).
- [x] Check keyboard navigation and visible focus (2026-11-24 capture: first
  `Tab` exposes the skip link with a visible 2px outline).
- [x] Validate that every public link resolves (HTTP 200 on 2026-11-25).
- [x] Capture one desktop and one mobile screenshot.

The capture command writes validated 1440×900 and 390×844 PNGs to
`public/evidence/`; visually review those sanitized artifacts before launch.

Capture the real first-`Tab` focus state through Firefox WebDriver:

```bash
python3 scripts/capture_keyboard_evidence.py
```

The command verifies the focused element and computed outline before writing
`public/evidence/portfolio-keyboard-focus.png`.

## Repository quality

- [x] Add confirmed description and topics to `enterprise-rag-agent`.
- [x] Add confirmed description and topics to `bao-agent-demo`.
- [x] Add confirmed description and topics to `ZephBuilds.github.io`.
- [x] Confirm license and security policy.
- [x] Use a clean initial commit with no unrelated workspace history.
- [x] Enable GitHub Actions and confirm a green run for `enterprise-rag-agent`.
- [x] Confirm first green run for `bao-agent-demo`.
- [x] Confirm first green run for `ZephBuilds.github.io`.
- [ ] Pin the two engineering projects on the public profile.

## Launch

- [x] Publish the portfolio at `https://zephbuilds.github.io/`.
- [ ] Add final URLs to CV and LinkedIn copy.
- [ ] Publish externally only after Josef reviews the final screenshots and
  explicitly approves the push.
