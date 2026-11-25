# Verification

The portfolio is designed to be verifiable without a build toolchain or
network access.

Run the complete offline verification gate:

```bash
python3 scripts/verify.py
```

This command includes the local HTTP smoke tests in
`tests/test_http_smoke.py`: it serves the checkout on `127.0.0.1`, verifies
the page, stylesheet, and internal navigation, and runs a negative regression
that proves a missing local asset (`styles.css`) is reported as an HTTP 404.

## Gate matrix

| Category | Gate | Local proof | Expected failure |
| --- | --- | --- | --- |
| **Structure** | Site validation checks required files, semantic sections, links, and local assets. | [`scripts/validate_site.py#PortfolioParser`](../scripts/validate_site.py#PortfolioParser) | A missing section, broken anchor, or absent asset stops verification. |
| **Privacy** | Site validation rejects private infrastructure markers and unreleased repository links. | [`scripts/validate_site.py#main`](../scripts/validate_site.py#main) | A private marker or prematurely enabled link stops verification. |
| **Metrics** | Versioned project metrics must match their schema, provenance, and discovered tests when source is available. | [`tests/test_sync_project_metrics.py#SyncProjectMetricsTest.test_check_detects_inventory_drift_when_total_is_unchanged`](../tests/test_sync_project_metrics.py#SyncProjectMetricsTest.test_check_detects_inventory_drift_when_total_is_unchanged) | Malformed, swapped, or stale metrics stop verification. |
| **HTTP** | Local smoke tests request the page, stylesheet, and internal navigation from the checkout. | [`tests/test_http_smoke.py#PortfolioHttpSmokeTest.test_checkout_assets_and_internal_navigation_over_http`](../tests/test_http_smoke.py#PortfolioHttpSmokeTest.test_checkout_assets_and_internal_navigation_over_http) | A non-success response or missing local asset fails the smoke test. |
| **Visual validation** | The offline/CI gate validates the three versioned desktop, mobile, and focused projects PNGs without launching a browser. | [`scripts/validate_site.py#png_dimensions`](../scripts/validate_site.py#png_dimensions) | A missing or malformed PNG, or one with wrong dimensions, stops offline verification and CI. |
| **Visual regeneration** | Optional local regeneration captures the three PNGs with Firefox through loopback at exact viewports; it is separate from the offline/CI gate. | [`scripts/capture_visual_evidence.py#capture_evidence`](../scripts/capture_visual_evidence.py#capture_evidence) | A missing browser, failed capture, malformed PNG, or wrong dimensions fails without replacing the staged set. |
| **CI** | The workflow runs the canonical offline gate with read-only permissions, bounded execution, and checkout credential persistence disabled. | [`tests/test_ci_workflow.py#CIWorkflowTest.test_checkout_does_not_persist_credentials`](../tests/test_ci_workflow.py#CIWorkflowTest.test_checkout_does_not_persist_credentials) | Command drift, elevated permissions, persisted checkout credentials, or a missing timeout fails the workflow contract. |

For a faster structural-only check, run `python3 scripts/validate_site.py`.

Before publication, generate the versionable desktop, mobile, and focused
projects proof with `python3 scripts/capture_visual_evidence.py`, inspect all
three PNGs, and complete
the remaining manual checks in `PUBLISHING_CHECKLIST.md`. This browser command
is intentionally separate from the CI gate because Firefox is a local review
dependency; it uses no external network.

Repository links intentionally remain disabled until the public repositories
exist. Replace those gates only after the final privacy review.
