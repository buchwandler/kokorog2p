# Phase 1 implementation report — portable conformance corpus v1

## Delivery status

Implemented on dedicated branch `feature/portable-conformance-v1`. Runtime pronunciation
code under `kokorog2p/` was not changed. The target baseline inspected before branch
work was `2eea9732903f9bbd06720b3524dd27ed016da70c`; reference checkouts were Spokenform
`a6d1f3fab448ce9cb14ea00048f8a7eab18199c4` and Numeralform
`e615cc8af36467e753cf5fa2216fc69c480505fd` (all Apache-2.0; no sibling imports or corpus
data).

Corpus counts:

| Axis             | Counts                                                              |
| ---------------- | ------------------------------------------------------------------- |
| `case_count`     | 27                                                                  |
| `by_locale`      | `{"es-es": 27}`                                                     |
| `by_maturity`    | `{"stable": 27}`                                                    |
| `by_profile`     | `{"core": 27}`                                                      |
| Assertion forms  | 25 exact outputs (`outputs`), 2 predicate-only cases (`predicates`) |
| Development gaps | none committed (`[]`)                                               |

All 27 stable `es-es` cases run offline under `core`; there are no stable cases in other
locales, no development cases, and planned locales have empty file/ID obligations.

## Changed files

- Added `conformance/README.md`, `conformance/manifest.toml`,
  `conformance/cases/es-es/pilot.toml`.
- Added authoritative schemas
  `conformance/schemas/{manifest,cases.raw,cases.effective}.schema.json` and Draft 4
  editor projection `conformance/schemas/cases.taplo.schema.json`.
- Added runtime-independent `conformance/tooling/{__init__,validate,loader,adapter}.py`.
- Added migration records
  `conformance/migrations/{phase-1-inventory,pilot-v1,phase-1-report}.md`.
- Added pytest runner `tests/test_conformance.py` and dedicated negative/adapter tests
  `tests/test_conformance_validation.py`, `tests/test_conformance_adapter.py`; extended
  `tests/conftest.py` with `--conformance-locale`, `--conformance-development`,
  `--conformance-profile` and case-ID parameterization.
- Added `jsonschema>=4.0` to the `dev` extra only in `pyproject.toml`; added
  `MANIFEST.in` for corpus/validation packaging.
- Updated `.github/workflows/tests.yml` with standalone validation, stable core
  execution, and a distribution job; extended `scripts/check_release_artifacts.py` and
  `tests/test_release_artifacts.py` with wheel/sdist conformance gates.
- Updated `README.md` development documentation.

No files were removed or renamed; all original tests remain present.

## Contract and design decisions

- v1 has one operation (`phonemize_prepared`), one observation (`result.phonemes` as
  exact string), UTF-8 TOML `[[test]]` records, shallow `[defaults]` merging, closed
  configuration, and exact/predicate assertions. `predicates` naming follows
  Spokenform/the brief; predicate semantics and inconsistent-output checks follow the
  brief/Numeralform.
- `config` is a closed object with only `use_normalizer_rules` and `strict_stress`.
  Resource/provider controls are profile-owned and explicitly frozen in the `core`
  profile (`lexicons=[]`, `backend="kokorog2p"`, all fallbacks/spaCy/CLI disabled,
  phonemes-only result). Unknown or incompatible options are rejected; no arbitrary
  kwargs/routing/annotations/overrides/model IDs are exposed.
- Locale-level maturity is used without per-file overrides. Stable locales require
  nonempty required files/IDs; development missing obligations are reported as
  `development_gaps` and execution is explicit; planned never executes. Unknown locale
  directory, unlisted files, symlink/traversal, duplicate IDs/effective requests,
  path/locale mismatch, invalid aliases and unknown profiles are rejected. Aliases must
  resolve directly to canonical locale keys.
- Semantic request duplicate keys include operation, canonical locale, exact input,
  resolved profile and profile-merged effective config; mapping order is canonicalized
  while list/string content is preserved. Omitting config and explicitly restating
  equivalent profile defaults collide as duplicates by design.
- The default `core` profile is deterministic and offline, uses no
  assets/network/downloads, and declares no unverified lexical/backend profile. Resource
  entries support `id`, `release` and 64-hex `digest`; the adapter resolves selected
  resources from installed Lexphon metadata (`release_tag`/`data_version`,
  `logical_sha256`/`asset_sha256`) and raises `ResourceUnavailableError` on
  absence/mismatch before calling the API. Unselected profiles are
  structurally/semantically validated only. Runtime package/backend version
  reproducibility beyond installed environment metadata is a documented limitation; no
  unverifiable asset version is claimed.
- Validator is runtime-independent (proven by a subprocess import blocker for
  `kokorog2p`/`lexphon`/`g2lex`/`spacy`), validates all four schemas themselves, rejects
  remote schema refs, validates all present files regardless of selection/`--locale`,
  and emits deterministic JSON with relative-path diagnostics and no timestamps/absolute
  roots.
- English-first deviation: native English with core's `lexicons=()` yields `❓` for
  ordinary words, so substantive asset-free English coverage does not exist. The
  verified pilot uses native `es-es`. The illustrative `unlived in` predicates were not
  adopted because they were unverified, README/docs release claims conflict
  (`2026.12.20` vs `data-2026.12.24`), the reviewed source evidence output is `ʌnlˈɪvd`
  (which does not even contain `"lɪv"` due to stress placement), and no resource-backed
  English profile was verified/provisioned here. It is deferred rather than fabricated
  or weakened.
- Migration is additive: 27 cases from `tests/test_es_g2p.py` preserve original
  assertions; no original test was deleted. Remaining Spanish stress/dialect cases
  require frontend-private options not exposed by v1; all
  mocked/Python-only/resource-dependent assertions stay in Python. AST output-literal
  auditing is deferred as allowed after the pilot.

## Resource versions and environment

- Python executed: 3.14.10; supported Python range is >=3.10 with conditional `tomli`
  retained in loader/validator/validator tests; CI matrix covers 3.10–3.14. Python 3.10
  runtime was not available locally, so that path is verified by conditional imports and
  CI configuration rather than local execution.
- `jsonschema` installed for development verification: 4.26.0. Runtime distribution
  dependencies unchanged (`g2lex`, `lexphon`, `espeakng-runtime`); `jsonschema` only
  appears in the `dev` extra metadata.
- External dictionaries/spaCy/Goruut/eSpeak data were not provisioned or downloaded by
  conformance validation/collection/execution. No external resource version is used by
  the committed core corpus. `unlived` README release reference is `2026.12.20`, with
  the docs discrepancy noted above; unpacked/selected resource profile versions are not
  claimed.

## Commands and observed results

Run from repository root unless noted:

```sh
python -m conformance.tooling.validate
# Conformance corpus valid: 27 cases; maturity={'stable': 27}; locales={'es-es': 27}; profiles={'core': 27}

python -m conformance.tooling.validate --json
# exit 0; status=valid case_count=27 by_locale={"es-es":27}
# by_maturity={"stable":27} by_profile={"core":27} diagnostics=[] development_gaps=[]

python -m pytest tests/test_conformance.py -q
# 27 passed

python -m pytest tests/test_conformance.py --conformance-locale es-es -q
# 27 passed

python -m pytest tests/test_conformance.py --conformance-locale spanish --conformance-profile core -q
# 27 passed (alias and explicit profile selectors)

python -m pytest tests/test_conformance.py --conformance-development -q
# 27 passed (stable remains selected; no development cases committed)

python -m pytest tests/test_conformance.py --conformance-profile core -q
# 27 passed

python -m pytest tests/test_es_g2p.py tests/test_conformance.py -q
# 47 passed (old original Spanish tests and new corpus execute together)

python -m pytest tests/test_conformance.py tests/test_conformance_validation.py tests/test_conformance_adapter.py tests/test_release_artifacts.py -q
# 83 passed

python -m ruff format --check ... / python -m ruff check ...
# passed for conformance tooling/tests/updated scripts and conftest

python -m pytest -q
# 99 failed, 1604 passed, 56 skipped, 4 deselected, 41 errors in 126.94s
# All 3 new conformance test files and test_release_artifacts passed within this run:
# test_conformance.py 27 passed, test_conformance_adapter.py 23 passed,
# test_conformance_validation.py 29 passed, test_release_artifacts.py 4 passed.
# Failures/errors were environment-dependent existing tests: missing Lexphon assets
# (en-us:gold-expanded, de-de:gold/crane/olaph/espeak and others), missing spaCy,
# missing optional pygoruut/jamo/espeak-ng CLI, and benchmark/reference fixtures.
# No failure names a conformance test or release-artifact gate.

python -m build --outdir /tmp/opencode/dist
# built wheel and sdist successfully; artifacts inspected:
# wheel: no top-level conformance/ or tests/ members; no runtime jsonschema requirement (dev extra only)
# sdist: contains manifest, cases, all schemas, tooling, migrations and tests/test_conformance.py; extracted sdist validates with exit 0
# python scripts/check_release_artifacts.py --wheel ... --sdist ... --release
# exited 0: wheel 147 members (no conformance/tests), sdist 1073 members with no pycache,
# all required corpus members present, jsonschema only as extra == "dev".
# Extracted sdist: python -m conformance.tooling.validate -> valid 27 cases (exit 0);
# extracted sdist pytest tests/test_conformance.py -q -> 27 passed (exit 0).
```

Selector failure tests cover `--conformance-locale zz`, `--conformance-locale en-us`
(planned-only selection), `--conformance-profile missing`, and empty locale selector;
each fails collection/usage with a clear error and never passes as an empty suite. CLI
validation was also exercised from a temporary working directory other than the
repository root via subprocess with explicit `--root`/`PYTHONPATH`.

## Retained, deferred and known limitations

- All existing test files and assertions remain; pilot removes no original assertion and
  does not migrate mocks as linguistic truth.
- Remaining Spanish exact candidates (including `dialect="la"` seseo and `mark_stress`
  rows) are deferred because v1 does not expose frontend-private options; they remain
  tested in `tests/test_es_g2p.py`.
- English `unlived` regression and all
  dictionary/LexHint/spaCy/eSpeak/Goruut/OpenJTalk/Cutlet/Mecab/Phonikud/resource-heavy
  cases are deferred to reviewed profiles with pinned provisioning/verification. No
  hidden skips were added.
- Lexical/backend resource profiles, file-scoped maturity overrides, model
  vocabulary/target IDs, routing/annotations/overrides, AST output audit and removal of
  proven-redundant original assertions are explicit follow-ups.
- Full-suite limitations are reported from the actual local run below; unavailable
  optional resources/Python 3.10 were not simulated or claimed as run.

## Follow-up tasks

1. Add a reviewed lexical profile for English `en-us:gold-expanded` with exact
   release/digest verification and CI provisioning, then migrate `unlived` only after
   expectation review.
2. Batch-review native-rule locales (Spanish remaining, Italian, Czech, Portuguese,
   etc.) and any needed public profile options.
3. Consider frontend-private dialect/stress option exposure separately from corpus
   schema; do not route via arbitrary `kwargs` data.
4. After a larger reviewed migration, design a conservative AST output-literal audit
   with exact allowlist reasons, if still desired.
5. Verify CI artifact job and Python 3.10/3.11–3.14 matrix on remote CI once pushed;
   local run used Python 3.14.10 only.
