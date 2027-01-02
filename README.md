[![PyPI - Version](https://img.shields.io/pypi/v/kokorog2p)](https://pypi.org/project/kokorog2p/)
![PyPI - Python Version](https://img.shields.io/pypi/pyversions/kokorog2p)
![PyPI - Downloads](https://img.shields.io/pypi/dm/kokorog2p)
[![codecov](https://codecov.io/gh/buchwandler/kokorog2p/graph/badge.svg?token=Gwtvt2evrG)](https://codecov.io/gh/buchwandler/kokorog2p)

# kokorog2p

Multilingual grapheme-to-phoneme and Kokoro model adaptation for prepared text.

## v0.9 responsibility boundary

KokoroG2P consumes **prepared, speakable text**. The core owns tokenization, intrinsic
phonological normalization, explicit language routing, annotations, overrides, and
Kokoro phoneme/model output.

The common prepared-text APIs do not generally verbalize written semantics. The Korean
g2pkc compatibility frontend retains limited built-in number, idiom, and CMUdict-backed
Latin handling. Those rules are not a replacement for full contextual semantic
preparation.

KokoroG2P has no runtime dependency on Spokenform and does not import it. Applications
can prepare context-sensitive Korean text with Spokenform before calling
`phonemize_prepared()`.

## Installation

```bash
python -m pip install kokorog2p
```

Language and backend integrations are optional:

```bash
python -m pip install "kokorog2p[en]"
python -m pip install "kokorog2p[de]"
python -m pip install "kokorog2p[fr]"
python -m pip install "kokorog2p[ko]"
python -m pip install "kokorog2p[ja]"
python -m pip install "kokorog2p[espeak]"
python -m pip install "kokorog2p[hi]"
```

Direct eSpeak support is provided by `espeakng-runtime`. The core package includes its
runtime adapter, while `kokorog2p[espeak-direct]` also installs the runtime's bundled
native loader. A bundled native library does not provide an `espeak-ng` executable, so
`use_cli=True` still requires system eSpeak on `PATH` or an explicit executable.

The direct backend and Lexphon's eSpeak fallback are separate paths:
`get_g2p("en-us", backend="espeak")` uses the direct runtime adapter, while
`use_espeak_fallback=True` uses Lexphon's provider and is configured with
`kokorog2p[espeak]`.

German dictionaries are no longer bundled. Install the Lexphon runtime data explicitly
before German dictionary lookup:

```bash
lexphon data install de-de:gold
lexphon data verify de-de:gold
```

English and French dictionary lookup also requires explicit Lexphon data:

```bash
lexphon data install en-us:gold-expanded en-gb:gold fr-fr:gold
lexphon data verify en-us:gold-expanded en-gb:gold fr-fr:gold
```

US English defaults to the `en-us:gold-expanded` asset from the verified data release
`data-task-0027-v2` (data version `task-0027-v2`, contract v2). Install it explicitly
before dictionary-backed lookup. The release catalog reports `quality_review_passed`,
but generated values retain their own provenance status; for example, `unlived` is
generated and marked unreviewed. The Wiktionary-derived compilation is identified as CC
BY-SA 4.0, with retained KokoroG2P Apache-2.0 source attributed separately. See the data
release's `ATTRIBUTION.md` and `NOTICE-en-us-gold-expanded-v2.md` for terms and notices.

The released provenance sidecar is not yet exposed through the installed G2Lex 0.1.10
and Lexphon 0.2.5 runtime APIs. KokoroG2P therefore does not yet provide selected-value
provenance lookup for this asset.

Optional named dictionaries use the same explicit provisioning flow. Runtime German
lookup is offline and never downloads data implicitly.

See [Installation](docs/installation.md) for development and optional integration setup.

## Quick start

```python
from kokorog2p import phonemize_prepared

result = phonemize_prepared(
    "Hello world!", language="en-us", lexicons=()
)
print(result.phonemes)
```

`phonemize()` remains an equivalent prepared-text entry point. The input text is
retained as the coordinate space for tokens and offsets.

## eSpeak diagnostics

Inspect runtime selection and fallback status without triggering initialization:

```python
from kokorog2p.backends.espeak import EspeakBackend

backend = EspeakBackend("en-us")
print(backend.info)
# EspeakBackendInfo(implementation='uninitialized', ...)

# After first use, full runtime diagnostics are available:
backend.phonemize("hello")
print(backend.info.implementation)   # 'native' or 'cli'
print(backend.info.requested_mode)   # 'auto'
print(backend.info.version)           # e.g. '1.52.0'
print(backend.info.fallback_code)     # None if no fallback occurred
print(backend.info.fallback_reason)   # None if no fallback occurred
backend.close()
```

The `kokorog2p[espeak]` extra provides Lexphon's eSpeak fallback for generic/OOV lookup.
The `kokorog2p[espeak-direct]` extra provides `espeakng-runtime` with a bundled native
library for the direct `backend="espeak"` path.

## Semantic preparation composition

Use an external preparation package only when written semantics need expansion:

```python
from spokenform import prepare_for_kokorog2p
from kokorog2p import phonemize_prepared

prepared = prepare_for_kokorog2p("Meet Dr. Smith at 2 kg.", language="en").spoken_text
result = phonemize_prepared(prepared, language="en-us")
```

Install Spokenform separately. It is not required for core installation or core tests.

## Explicit language routing

```python
from kokorog2p import OverrideSpan, phonemize_prepared

text = "Hello Welt"
start = text.index("Welt")
result = phonemize_prepared(
    text,
    language="en-us",
    overrides=[OverrideSpan(start, start + 4, {"lang": "de"})],
)
```

## Exact sub-token spans and automatic routing

Use `overlap="split"` when a language span covers part of one orthographic token:

```python
from kokorog2p import OverrideSpan, phonemize_prepared

result = phonemize_prepared(
    "Manpowerdiskussion",
    language="de",
    overlap="split",
    overrides=[OverrideSpan(0, 8, {"lang": "en"})],
    return_ids=False,
)
```

Automatic routing is opt-in and restricted to the configured candidates:

```python
result = phonemize_prepared(
    text,
    language="de",
    language_routing={"mode": "auto", "languages": ["de", "en"]},
    target_model="1.0",
 )
```

The candidate list is a hard allowlist. KokoroG2P still requires the explicit
document/default language; this option only routes individual pronunciation fragments.
The canonical candidate inventory is `en-us`, `en-gb`, `de-de`, `fr-fr`, `es-es`,
`it-it`, `pt-br`, `pt-pt`, `cs-cz`, `zh`, `ja-jp`, `ko-kr`, `vi-vn`, `sv-se`, `he`,
`ar`, `ru-ru`, `kk`, and `th-th`. Aliases are normalized before the allowlist is
applied.

Evidence comes only from the effective selected lexical resources through
`LexiconEvidence`:

- Externally provisioned G2Lex evidence: English US, English GB, and French.
- Provisioned Lexphon evidence: German, Portuguese BR/PT, Russian, Thai, Vietnamese,
  Japanese, Korean, and Swedish when NST is explicitly selected.
- Native frontends without a selected evidence resource: Spanish, Italian, Czech,
  Hebrew, Arabic, Chinese, Kazakh, and Hindi. These frontends phonemize normally but
  cannot positively claim foreign ownership through automatic routing.

A spelling present in multiple selected stacks remains in the default language, and
unresolved or ambiguous text also remains there. Generic lookup, rules, eSpeak, Goruut,
pypinyin, Phonikud, g2pK, pyopenjtalk, and fallback pronunciation are not evidence.
Explicit `ph`, `phonemes`, `lang`, and `language` spans outrank automatic routing.

A `g2p_resolver(language)` can supply and cache the caller's configured frontends.
Without one, foreign frontends use their own defaults and do not inherit the default
language's lexicons or language-specific options. `target_model` fixes the output
vocabulary and rejects incompatible automatic candidates without changing the model.
Routing changes only G2P frontend selection. KokoroG2P does not select an acoustic
model. `PhonemizeResult.language_routes` contains structured route fragments and
provenance.

For German-default DE/EN routing, default-language ownership remains conservative. If
the selected German Lexphon resource marks foreign pronunciation material with
structured `pronunciation_language_markers`, a pair-specific analyzer may authorize a
stronger mixed-language route for a unique compatible English candidate. KokoroG2P
consumes this marker API and clean IPA; it does not parse Lexphon's raw source
pronunciation notation.

## Annotations

Precomputed linguistic annotations can be supplied without installing a parser:

```python
from kokorog2p import TokenAnnotation, phonemize_prepared

result = phonemize_prepared(
    "record this record",
    language="en-us",
    annotations=[TokenAnnotation(0, 6, "record", pos="NOUN", tag="NN")],
)
```

Annotation offsets are ordered, non-overlapping, half-open offsets into the prepared
text.

## Generic pronunciation providers

When `use_espeak_fallback` or `use_goruut_fallback` is enabled, supported native
frontends use Lexphon 0.2 for generic provider execution. `use_cli` is retained for
direct backend compatibility and does not select the Lexphon provider path.

Provider output is clean IPA and is converted to the target Kokoro vocabulary by each
language frontend. Provider results are realization data, not lexical routing evidence.
Install provider extras explicitly when needed:

```bash
# Preferred generic fallback/provider path (via Lexphon)
python -m pip install "kokorog2p[espeak]"
python -m pip install "kokorog2p[goruut]"

# Direct backend compatibility path (no Lexphon provider layer)
python -m pip install "kokorog2p[espeak-direct]"
python -m pip install "kokorog2p[goruut-direct]"
```

Direct `backend="espeak"` and `backend="goruut"` remain available as compatibility
paths. Lexphon data installation is also explicit; KokoroG2P does not provision
dictionaries automatically.

## Examples

Runnable examples are indexed in [`examples/`](examples/README.md). Start with:

- `new_api_demo.py` — prepared phonemization and overrides
- `lexicon_selection.py` — discover and explicitly select external lexicons
- `espeak_fallback.py` — force and inspect dynamic eSpeak fallback
- `result_inspection.py` — inspect spans, phonemes, warnings, and Kokoro IDs
- `mixed_language_auto.py` — conservative automatic language routing

## Supported languages

English (`en-us`, `en-gb`), German (`de`), French (`fr`), Spanish (`es`), Italian
(`it`), Portuguese (`pt-br`, `pt-pt`), Czech (`cs`), Chinese (`zh`), Japanese (`ja`),
Korean (`ko`), Vietnamese (`vi`), Swedish (`sv-se`), Hebrew (`he`), Arabic (`ar`),
Russian (`ru`), Kazakh (`kk`), Hindi (`hi`, canonical `hi-in`), and optional Thai (`th`)
are supported by language-specific frontends. See [Language support](docs/languages.md).

Russian, Thai, Vietnamese, Japanese, Korean, and Portuguese pronunciation uses released
LexHint dictionaries provisioned separately through Lexphon. KokoroG2P does not bundle
or download these assets. See [installation](docs/installation.md).

## API and migration guides

- [Quick Start](docs/quickstart.md)
- [Prepared phonemization](docs/prepared_phonemization.md)
- [Core API](docs/api/core.md)
- [Language support](docs/languages.md)
- [Span guide](docs/spans.md)
- [Advanced usage](docs/advanced.md)

## Migration from 0.8.x

In 0.8.x, callers could pass written text directly to the main API:

```python
result = phonemize("Meet Dr. Smith at 2 kg.")
```

In 0.9.0, prepare written semantics in the owning application and pass the result with
an explicit language:

```python
from spokenform import prepare_for_kokorog2p
from kokorog2p import phonemize_prepared

prepared = prepare_for_kokorog2p(
    "Meet Dr. Smith at 2 kg.", language="en"
).spoken_text
result = phonemize_prepared(prepared, language="en-us")
```

Remove `input_mode`, `migrated_semantics`, semantic expansion flags, and
abbreviation-registry calls.

## Development

```bash
python -m pip install -e ".[all,dev]"
python -m pytest
```

`python -m pytest` is the repository's complete test command. It does not implicitly
exclude integration, spaCy, slow, or resource-heavy tests. For a deliberately reduced
local run, select markers explicitly:

```bash
python -m pytest -m "not integration and not spacy and not slow and not resource_heavy"
```

### Portable conformance corpus

The versioned prepared-text conformance corpus lives in
[`conformance/`](conformance/README.md). Validation is offline and independent of the
runtime; the default stable core suite is asset-free:

```bash
python -m conformance.tooling.validate
python -m conformance.tooling.validate --json
python -m pytest tests/test_conformance.py -q
python -m pytest tests/test_conformance.py --conformance-locale es-es -q
python -m pytest tests/test_conformance.py --conformance-development -q
python -m pytest tests/test_conformance.py --conformance-profile core -q
python -m pytest tests/test_conformance.py -q --conformance-profile en-us-gold-expanded --conformance-locale en-us
```

`--conformance-locale` and `--conformance-profile` are repeatable; default profile
selection is `core`. Planned cases never execute and development cases require
`--conformance-development`. The complete corpus validates before selection, and
unknown/empty selections fail collection. `jsonschema` is a development-only dependency
from `.[dev]`; runtime dependencies are unchanged. See the conformance README for the
data contract, resource-profile rules, failure diagnostics and migration policy.
Verified lexical profiles are `en-us-gold-expanded` (selector `gold-expanded`, resources
`en-us:gold-expanded` and baseline `en-us:gold`), `en-gb-gold`, `de-de-gold`, and
`fr-fr-gold`; only `en-us-gold-expanded` currently has committed cases.

Full integration coverage requires released Lexphon assets and the external-data flag:

```bash
export KOKOROG2P_EXTERNAL_LEXPHON_DATA=1
lexphon data install en-us:gold en-us:gold-expanded en-gb:gold fr-fr:gold de-de:gold de-de:crane de-de:espeak de-de:olaph de-de:lexhint sv-se:nst ru:lexhint th:lexhint-native vi:lexhint ja:lexhint ko:lexhint pt:lexhint pt-pt:lexhint
lexphon data verify en-us:gold en-us:gold-expanded en-gb:gold fr-fr:gold de-de:gold de-de:crane de-de:espeak de-de:olaph de-de:lexhint sv-se:nst ru:lexhint th:lexhint-native vi:lexhint ja:lexhint ko:lexhint pt:lexhint pt-pt:lexhint
```

The Portuguese assets are dialect-specific:

- `pt:lexhint` is the current Brazilian Portuguese evidence.
- `pt-pt:lexhint` is the European Portuguese evidence.
