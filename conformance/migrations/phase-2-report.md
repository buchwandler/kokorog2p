# Phase 2 conformance report

## Baseline and final state

- Baseline commit: `9c91cdce67d26e18b582dee2451207dd8e484776` (`chore: pre-commit`).
- Working branch: `conformance-phase-2`, based on the baseline commit.
- Final commit: not created; changes are in the working tree on the feature branch.
- Environment: Linux, Python 3.13.17, kokorog2p `0.9.23.dev3+g9c91cdce6`, lexphon
  `0.2.6`, g2lex `0.1.10`.
- Baseline targeted suite: 83 passed (`test_conformance.py`,
  `test_conformance_validation.py`, `test_conformance_adapter.py`,
  `test_release_artifacts.py`).
- Baseline validator: valid, 27 cases, all `es-es` stable core.
- Full baseline pytest was attempted with an isolated empty data home and did not
  complete within the 300 second command timeout; no baseline full-suite result is
  claimed. Resource-backed failures in the partial output were due to the deliberately
  empty data home.

## Maintainer fix verification

The reviewed baseline commit is HEAD. The paired English asset installed locally is
`en-us:gold-expanded`, release tag `data-task-0027-v2`, data version `task-0027-v2`,
contract version 2, `asset_sha256`
`6693522bc11beb0054e8ed417987397a2e46ccda53c39bea6e58b2d519967cff`, and `logical_sha256`
`625ac27624ec153ba98cf9a3d431e178c4d7738dc51e0b14b7030e04c321d5e1`.
`lexphon data verify en-us:gold-expanded en-us:gold` returned `OK` for both. The release
discrepancy from Phase 1 is resolved from actual release metadata: the verified release
is `data-task-0027-v2` / `task-0027-v2`, not `2026.12.20` or `data-2026.12.24`.

## Changed paths

- `.github/workflows/tests.yml`
- `README.md`
- `conformance/README.md`
- `conformance/manifest.toml`
- `conformance/tooling/adapter.py`
- `conformance/tooling/validate.py`
- `conformance/tooling/audit_python_outputs.py`
- `conformance/cases/es-es/rules.toml`
- `conformance/cases/it-it/rules.toml`
- `conformance/cases/cs-cz/rules.toml`
- `conformance/cases/en-us/lexical-baseline.toml`
- `conformance/cases/en-us/regressions.toml`
- `conformance/migrations/phase-2-inventory.md`
- `conformance/migrations/phase-2-batch-mappings.md`
- `conformance/migrations/phase-2-report.md`
- `scripts/check_release_artifacts.py`
- `tests/test_conformance_adapter.py`
- `tests/test_conformance_validation.py`
- `tests/test_release_artifacts.py`
- `tests/test_audit_python_outputs.py`

## Resource profiles

| Profile               | Resources                           | Release                                | Digest field / value                                                                                                                                    | Contract          | Verification                                                              |
| --------------------- | ----------------------------------- | -------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------- | ------------------------------------------------------------------------- |
| `core`                | none                                | n/a                                    | n/a                                                                                                                                                     | n/a               | offline core execution                                                    |
| `en-us-gold-expanded` | `en-us:gold-expanded`, `en-us:gold` | `data-task-0027-v2`, `data-2026.09.12` | `asset_sha256` / `6693522bc11beb0054e8ed417987397a2e46ccda53c39bea6e58b2d519967cff`, `8f6ee4af0874d03353eb1d0be64b91448b3f8185fadd7ef79b1b72deacf01836` | v2                | `lexphon data verify`, metadata and byte hash in adapter, real public API |
| `en-gb-gold`          | `en-gb:gold`                        | `data-2026.09.09`                      | `asset_sha256` / `596d8b07669e36b74dff1bb4238c9d09b4ecce8b8d956abffa90c22e50efe718`                                                                     | metadata verified | `lexphon data verify`; declaration only                                   |
| `de-de-gold`          | `de-de:gold`                        | `data-2026.09.09`                      | `asset_sha256` / `8b27b7e474eaea40ac6c73be7ca867af30ab4cfe441919da6eea6877ec15d84f`                                                                     | metadata verified | `lexphon data verify`; declaration only                                   |
| `fr-fr-gold`          | `fr-fr:gold`                        | `data-2026.09.12`                      | `asset_sha256` / `ea18f253ae8b280dfc36e71e2403791025fa2964c7e7bad17877f49cc85594a7`                                                                     | metadata verified | `lexphon data verify`; declaration only                                   |

The US profile uses public selector `gold-expanded`; the baseline `en-us:gold` is
declared as a dependency. Adapter verification checks exact release and digest metadata,
requires the asset file to exist, and hashes installed bytes against metadata
`asset_sha256`. It does not claim to perform full g2lex logical validation; that remains
a provisioning step (`lexphon data verify` and contract check in CI).

## Corpus counts

| Locale  | Maturity | Profile             | Cases | Exact | Predicate |
| ------- | -------- | ------------------- | ----- | ----- | --------- |
| `es-es` | stable   | core                | 49    | 47    | 2         |
| `it-it` | stable   | core                | 32    | 32    | 0         |
| `cs-cz` | stable   | core                | 16    | 3     | 13        |
| `en-us` | stable   | en-us-gold-expanded | 2     | 1     | 1         |
| Total   |          |                     | 99    | 83    | 16        |

All 27 original `es-es` pilot IDs and expectations are unchanged. `cs-ch-digraph` from
`test_cs_g2p.py` is classified duplicate of the stronger exact `cs-known-chata` row and
retained in Python; it is not a second corpus request. Planned locales remain planned
and have no executable cases.

## Validation and test results

- `python -m conformance.tooling.validate`: valid, 99 cases, no diagnostics or
  development gaps.
- `python -m conformance.tooling.validate --json`: valid, counts above.
- `python -m pytest tests/test_conformance.py -q`: 97 passed (default core profile).
- `python -m pytest tests/test_conformance.py -q --conformance-locale es-es`: 49 passed.
- `LEXPHON_DATA_HOME=/tmp/koko-empty-data python -m pytest tests/test_conformance.py -q --conformance-profile core`:
  97 passed with empty data home.
- `python -m pytest tests/test_conformance.py -q --conformance-profile en-us-gold-expanded --conformance-locale en-us`:
  2 passed with verified local asset.
- `python -m pytest tests/test_conformance_validation.py tests/test_conformance_adapter.py tests/test_release_artifacts.py tests/test_audit_python_outputs.py -q`:
  passed: 61 passed.
- `python -m pytest tests/test_es_g2p.py tests/test_conformance.py -q`: 117 passed.
- `python -m pytest tests/test_en_gold_expanded_layers.py tests/test_external_g2lex_runtime.py tests/test_en_gold_expanded_release.py -q`:
  10 passed, 2 skipped (external sidecar/fixture availability).
- `python -m build`: wheel and sdist built.
- `python scripts/check_release_artifacts.py --wheel dist/*.whl --sdist dist/*.tar.gz --release`:
  passed (exit 0).
- Full `python -m pytest -q`: not completed within the environment timeout; no green
  full-suite claim is made. Resource-backed and optional-dependency tests require the
  documented environment.

## CI and distribution

- `.github/workflows/tests.yml` adds a minimal offline core job on Python 3.10 and 3.13
  with `-e ".[dev]"`, empty `LEXPHON_DATA_HOME`, validation and core conformance.
- The existing platform matrix now requires contract v2 instead of deferring the full
  suite, verifies layered fixtures, runs the explicit `en-us-gold-expanded` lexical
  profile, and then runs full pytest.
- Distribution checking reuses `scripts/check_release_artifacts.py`, parses
  `Requires-Dist` with `email` and `packaging.Requirement`, allows dev-extra
  `jsonschema`, rejects unconditional/non-dev requirements, rejects development
  artifacts, and validates/executes an extracted sdist.
- Built wheel inspection: 147 members, no `conformance/` or `tests/` payload.
- Built sdist inspection includes the Phase 2 TOML cases, tooling, migration records and
  conformance tests; no pycache, `.g2lex` assets or local data home payloads.
- Remote CI status: not available because the feature branch has not been pushed. Status
  is pending/unverified, not claimed passing.

## Unresolved issues and next batch

- Full local pytest completion with all optional dependencies and assets remains
  unverified; use the documented CI matrix and external-data flag.
- Additional verified profiles `en-gb-gold`, `de-de-gold`, `fr-fr-gold` have no
  committed cases because no independent reviewed public exact expectations were
  established in this pass. Next batch should review their native/lexical source
  assertions and add mapped cases without weakening expectations.
- Remaining planned locales and optional eSpeak/Goruut backend profiles remain deferred
  per the Phase 2 inventory. Portuguese dialects and lexical layers must stay separate
  and verified before promotion.
- The AST output-literal audit is report-only; reviewed-scope allowlist decisions should
  precede making it blocking.
