# KokoroG2P portable conformance corpus

## Purpose and boundary

This directory is a language-neutral, versioned specification of observable
prepared-text-to-Kokoro-phoneme behavior. A future non-Python implementation can consume
the TOML data without importing Python, pytest, or KokoroG2P. The thin Python adapter
executes selected cases through the public API:

```python
kokorog2p.phonemize_prepared(input, language=locale, ...).phonemes
```

The observation is a string in Kokoro symbol space, not a claim that every frontend
emits IPA. The corpus does not change runtime pronunciation behavior, add runtime
dependencies, encode Python objects/callbacks/mocks, or cover end-to-end TTS or semantic
number/abbreviation expansion. `phonemize_prepared` consumes already-prepared speakable
text.

## Versions, layout and maturity

`manifest.toml` has separate integer `schema_version = 1` and `case_version = 1`,
versioning the manifest and case data contract—not the package release. Unsupported
versions fail validation.

```text
conformance/
  README.md
  manifest.toml
  cases/<canonical-locale>/<topic>.toml
  schemas/manifest.schema.json
  schemas/cases.raw.schema.json
  schemas/cases.effective.schema.json
  schemas/cases.taplo.schema.json
  tooling/loader.py
  tooling/validate.py
  tooling/adapter.py
  tooling/audit_python_outputs.py
  migrations/phase-1-inventory.md
  migrations/pilot-v1.md
  migrations/phase-1-report.md
  migrations/phase-2-inventory.md
  migrations/phase-2-report.md
  migrations/phase-2-batch-mappings.md
```

Canonical locale keys are the runtime's canonical names (`en-us`, `en-gb`, `de-de`,
`fr-fr`, `es-es`, `it-it`, `pt-br`, `pt-pt`, `cs-cz`, `zh`, `ja-jp`, `ko-kr`, `vi-vn`,
`sv-se`, `he`, `ar`, `ru-ru`, `kk`, `th-th`, `hi-in`). Manifest aliases resolve directly
to canonical keys; duplicate normalized aliases, alias/canonical collisions, cycles,
alias-to-alias targets and unknown targets are rejected. Case records always store
canonical locale values and directories must match; locale is never inferred from a
path.

Locale-level maturity applies to every file in the locale (no per-file overrides in v1):

- `stable` — required files and required IDs must exist and validate; cases execute by
  default within the selected profile.
- `development` — all present cases validate; missing required obligations are reported
  as `development_gaps` rather than errors (Numeralform-style gap policy); execution is
  opt-in with `--conformance-development`.
- `planned` — roadmap visibility only; present files are still validated, but planned
  cases never execute.

Maturity describes corpus coverage, not runtime support or linguistic completeness.
Stable locales must declare nonempty `required_files` and `required_ids`.

## Data contract v1

Case files are UTF-8 TOML with an optional `[defaults]` table and a nonempty `[[test]]`
array. The key is `test`, not `tests`.

- Effective record fields: globally unique lowercase ASCII slug `id`, exact string
  `input` (empty allowed), canonical `locale`, `operation = "phonemize_prepared"`, at
  least one of `outputs` or `predicates`, optional `resource_profile`, optional
  `config`, optional `note` (documentation only, never forwarded).
- `[defaults]` may contain request properties only: `locale`, `operation`, `config`,
  `resource_profile`—never IDs, notes, inputs or assertions. Defaults are shallow-merged
  into each test; a case-level `config` replaces the entire default `config` object, not
  individual keys.
- `config` is a closed object allowing only portable options needed by v1:
  `use_normalizer_rules` (boolean) and `strict_stress` (boolean). Resource/backend
  switches live in profiles, not per-case config. Unknown keys and wrong types fail at
  raw and effective schema levels; no coercion.
- `resource_profile` names a manifest `resource_profiles` entry and defaults to `core`.
  Omitted config fields inherit the selected profile/API defaults. Effective semantic
  comparison merges profile options with the case config, so omitted versus explicit
  default-equivalent config is treated consistently and duplicate effective requests
  fail.
- `outputs` is a nonempty array of distinct exact strings (empty string valid where
  appropriate). Any listed string is explicitly approved; alternatives must not express
  uncertainty or backend drift. Unicode strings compare by exact code point with no
  trimming, NFC conversion, whitespace/case folding, stress removal or punctuation
  changes.
- `predicates` is a nonempty array of conjunctive closed records: `prefix`, `suffix`,
  `contains`, `not_contains` (nonempty string operands), `not_equals` (string operand,
  empty allowed), and `nfc` (no value; checks NFC without normalizing output). When
  `outputs` and `predicates` coexist, the actual output must satisfy both and every
  listed expected output must itself satisfy every predicate; inconsistent fixtures fail
  validation.

Paths in the manifest are corpus-relative normalized POSIX paths
`cases/<canonical-locale>/<file>.toml`. Absolute paths, drive letters, backslashes,
traversal, symlinks, symlink escapes, unlisted files, unknown locale directories,
duplicate registrations, overlapping required/optional declarations, duplicate global
IDs/locale-mismatched IDs and duplicate effective requests are rejected. Semantic
request keys include operation, canonical locale, exact input, effective portable config
(mapping order canonicalized; list order preserved) and resolved profile. There is no
duplicate-expectation exception.

## Resource profiles and reproducibility

Maturity and resource needs are independent. Every manifest declares profiles with
`kind` (`core`/`lexical`/`backend`), `description`, `backend`, `resources`, and explicit
closed `options`.

The committed `core` profile is deterministic, offline and asset-free. It passes
`lexicons=()`, `backend="kokorog2p"`, `use_espeak_fallback=false`,
`use_goruut_fallback=false`, `use_spacy=false`, `use_cli=false`, `return_ids=false`,
`return_phonemes=true`, plus explicit `use_normalizer_rules=true` and
`strict_stress=false` unless a case's allowlisted config overrides those two. Validation
enforces those core restrictions. No model initialization or TTS inference occurs, and
no network access or downloads happen in validation, collection or execution. Model
vocabulary selection is left at the public default because `target_model` is
deliberately not exposed in v1 data; dialect comes from the canonical locale (`es-es`
uses the native European Spanish path), and frontend-private options such as
`mark_stress` are not exposed. Package/runtime version reproducibility is bounded by the
installed KokoroG2P environment; no profile claims a verified asset version unless it
declares one.

Profiles may declare logical resources using
`{ id = "...", release = "..."?, digest = "<64 hex>"? }`. `verify_profile_resources()`
in the adapter resolves selected profile resources from installed Lexphon metadata
without calling `Lexphon data install` or downloading: it requires the installed
identifier, checks `release` exactly against metadata `release_tag`/`data_version`,
checks `digest` exactly (lowercase 64 hex only) against `logical_sha256`/`asset_sha256`,
requires the installed asset file to exist, and verifies its bytes against metadata
`asset_sha256` when present. Missing/mismatched/corrupt selected resources raise
`ResourceUnavailableError` with case ID, locale, profile and identity before the public
API call. Unselected profiles are validated structurally/semantically but are not
executed or resolved. Core profiles never access Lexphon metadata. Verified lexical
profiles are `en-us-gold-expanded` (release `data-task-0027-v2`, asset digest
`6693522bc11beb0054e8ed417987397a2e46ccda53c39bea6e58b2d519967cff`, selector
`gold-expanded`, plus declared baseline `en-us:gold`), `en-gb-gold`, `de-de-gold`, and
`fr-fr-gold`. Only `en-us-gold-expanded` currently has committed cases; the other
profiles are verified declarations without reviewed cases. No lexical or backend profile
is promoted with fabricated cases. `jsonschema` is development-only; runtime
dependencies are unchanged.

## Validation

```sh
python -m pip install -e '.[dev]'
python -m conformance.tooling.validate
python -m conformance.tooling.validate --json
python -m conformance.tooling.validate --locale es-es
python -m conformance.tooling.validate --json --locale spanish
```

The validator is independent of KokoroG2P and optional runtime dependencies. It
validates all four local schemas (Draft 2020-12 authoritative manifest/raw/effective and
Draft 4 Taplo projection), rejects remote schema references, parses manifest and every
present case file, applies defaults, validates raw and effective records separately,
checks aliases, profiles, paths/obligations, predicate consistency, duplicate IDs and
duplicate effective requests, and returns immutable normalized records in deterministic
order. `--locale` filters reporting only; complete validation always runs, including
unselected/planned files. JSON output is deterministic and contains `status`,
`case_count`, `by_locale`, `by_maturity`, `by_profile`, `diagnostics`, and
`development_gaps`; diagnostics include relative paths, case IDs/indexes, property
paths, constraints and actual values. Exit status is zero only when there are no errors
(development gaps do not fail validation).

Case files carry `#:schema ../../schemas/cases.taplo.schema.json` for editor assistance.
The Taplo Draft 4 projection is not authoritative for merged defaults, cross-file
obligations or predicate semantics.

## Running conformance cases

```sh
python -m pytest tests/test_conformance.py -q
python -m pytest tests/test_conformance.py -q --conformance-locale es-es
python -m pytest tests/test_conformance.py -q --conformance-locale spanish
python -m pytest tests/test_conformance.py -q --conformance-development
python -m pytest tests/test_conformance.py -q --conformance-profile core
python -m pytest tests/test_conformance.py -q --conformance-profile en-us-gold-expanded --conformance-locale en-us
```

`--conformance-locale` is repeatable and accepts canonical locales or declared aliases;
`--conformance-profile` is repeatable and defaults to `core`. Stable selected cases
execute; `--conformance-development` adds selected development cases; planned cases
never execute. The complete corpus validates before selection. Unknown locales/profiles,
invalid selectors and selections with zero executable cases fail collection with a usage
error. Pytest parameter IDs are stable case IDs. Existing markers and unrelated test
collection are unchanged; full `python -m pytest` retains its existing semantics.

## Failure examples

- Invalid manifest version:
  `conformance/manifest.toml case_version: unsupported version 2; expected integer 1`
  (exit 1; JSON status `invalid`).
- Exact mismatch: shows case ID, source/index, locale/profile/config/input, `repr`
  output, accepted outputs, visible whitespace (`·`, `⇥`, `↵`, `␍`, `⍽`), first
  differing code-point index and code points, and predicate failures.
- Missing selected resource:
  `ResourceUnavailableError: conformance profile 'lexical' requires resource 'en-us:gold', but it is not available...`;
  never silently falls back to another dictionary/backend.
- Runtime exception: wrapped as `RuntimeError` with case ID/source and original
  exception type/message as `__cause__`; never swallowed.
- Invalid corpus or empty/unknown pytest selection: collection/usage error, never an
  empty passing suite.
- `unlived` exact word is covered by the verified `en-us-gold-expanded` profile; its
  contextual case uses only the reviewed `contains = "lˈɪv"` predicate and rejects
  `laɪv`, without inferring a full sentence output.

## Contribution and migration policy

1. Add or change cases only from an inspected source assertion or explicitly approved
   behavior expectation; never generate expected strings from implementation snapshots.
2. Keep IDs stable across file moves/edits. Register every file in the manifest; stable
   locales need nonempty required files and IDs.
3. Record source commit/path, test function/row, exact API invocation, effective
   config/profile, original assertion, new ID and rationale in `migrations/`. Preserve
   partial assertion scope via predicates and prefer exact strings only when evidence
   supports them.
4. Run validator and old/new tests together first. Remove only proven duplicate
   linguistic assertions in a separate commit; keep structural, token/offset,
   warning/ID, exception, routing, override/annotation, mock, resource-isolation and
   API-compatibility tests in Python.
5. Do not promote failing/unverified cases or weaken expectations to pass. If a stable
   case exposes a runtime bug, keep it visible and fix/defer separately.
6. Resource-dependent cases require a verified profile with explicit resource metadata
   and CI provisioning; no hidden skips or collection-time downloads. Conservative AST
   output-literal auditing is available as
   `python -m conformance.tooling.audit_python_outputs`; it remains report-only until
   reviewed scope decisions make it blocking.

## Packaging

The source distribution includes `conformance/` (manifest, cases, schemas, tooling,
migrations) and the conformance tests so it can validate and execute after extraction.
The runtime wheel includes only `kokorog2p*`, excludes top-level `conformance/`/tests
and does not add `jsonschema` to runtime requirements.
`scripts/check_release_artifacts.py` enforces these payload gates; CI builds and
inspects both artifacts and validates an extracted sdist.
