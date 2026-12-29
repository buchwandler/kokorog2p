# Installation

## Core installation

Install the prepared-text G2P pipeline:

```bash
python -m pip install kokorog2p
```

Most KokoroG2P frontends do not expand written semantics such as numbers, abbreviations,
units, currencies, dates, or URLs. The Korean g2pkc frontend retains limited number,
idiom, and Latin pronunciation compatibility. Use Spokenform for broader
context-sensitive preparation before phonemization.

The default English and French dictionary layers are external Lexphon data. Provision
them explicitly when dictionary lookup is needed:

```bash
lexphon data install en-us:gold-expanded en-gb:gold fr-fr:gold
lexphon data verify en-us:gold-expanded en-gb:gold fr-fr:gold
```

The latest public expanded release is `data-2026.12.24`, an immutable combined v1 artifact. This v2-aware consumer rejects the old payload rather than treating it as a generated-only layer. The layered replacement is not yet published. Until it is published, use a consumer version compatible with the installed data. After publication, install and verify both `en-us:gold` and `en-us:gold-expanded`; `lexicons="gold"` remains baseline-only. A missing default asset still produces explicit install and verification commands; KokoroG2P does not download data or fall back silently.
For fallback-only operation, pass `lexicons=()` and no dictionary data is required.

## Optional language and backend extras

Install only the integrations used by the application:

```bash
python -m pip install "kokorog2p[en]"
python -m pip install "kokorog2p[de]"
python -m pip install "kokorog2p[fr]"
python -m pip install "kokorog2p[ja]"
python -m pip install "kokorog2p[ko]"
python -m pip install "kokorog2p[espeak]"
python -m pip install "kokorog2p[hi]"
python -m pip install "kokorog2p[goruut]"
```

### Korean resources

Install `kokorog2p[ko]` for the Korean frontend. This installs NLTK but not its CMUdict
corpus. Pure Hangul works without CMUdict. Latin-containing Korean input that needs
dictionary pronunciation requires explicit provisioning with
`python -m nltk.downloader cmudict`. The runtime never downloads the corpus. Install
`kokorog2p[ko-mecab]` only when morphology is needed. Hanja conversion is not supported.
Install `kokorog2p[ko-benchmark]` only when running optional comparisons against
external Korean frontends.

### Direct eSpeak runtime

`backend="espeak"` uses the core `espeakng-runtime` adapter. Install
`kokorog2p[espeak-direct]` for the runtime's bundled native loader:

```bash
python -m pip install "kokorog2p[espeak-direct]"
```

The bundled native loader does not install an eSpeak executable. Explicit CLI mode
(`use_cli=True`) requires `espeak-ng` or `espeak` on `PATH`, or a configured executable.
The `espeak` extra above remains the separate Lexphon eSpeak fallback provider path.

Optional spaCy models and system tools such as `espeak-ng` are installed separately.
Hindi uses the existing eSpeak-NG integration with the `hi` voice and preserves raw IPA
for Kokoro v1.0. It does not require `lexphon data install ...` because no Hindi runtime
lexicon or automatic-routing evidence provider is included.

KokoroG2P never downloads models or dictionary assets during construction or lookup.

## Released Lexphon dictionaries

German named layers are external data:

```bash
lexphon data install de-de:gold de-de:crane de-de:espeak de-de:olaph de-de:lexhint
lexphon data verify de-de:gold de-de:crane de-de:espeak de-de:olaph de-de:lexhint
```

Released LexHint layers for other frontends are provisioned in the same way:

```bash
lexphon data install ru:lexhint th:lexhint-native vi:lexhint ja:lexhint ko:lexhint pt:lexhint pt-pt:lexhint
lexphon data verify ru:lexhint th:lexhint-native vi:lexhint ja:lexhint ko:lexhint pt:lexhint pt-pt:lexhint
```

The Portuguese layers remain separate: `pt:lexhint` is Brazilian Portuguese evidence,
and `pt-pt:lexhint` is European Portuguese evidence.

Set `LEXPHON_DATA_HOME` when data must live in an isolated image or CI workspace.
Integration tests additionally require `KOKOROG2P_EXTERNAL_LEXPHON_DATA=1`.

## Optional semantic preparation

Spokenform is a separate package for applications that need semantic expansion:

```bash
python -m pip install "spokenform>=0.3.5,<0.4"
```

```python
from spokenform import prepare_for_kokorog2p
from kokorog2p import phonemize_prepared

prepared = prepare_for_kokorog2p("Read 2 kg", language="en").spoken_text
result = phonemize_prepared(prepared, language="en-us")
```

Spokenform is not a core or core-test dependency.

## Development installation

```bash
python -m pip install -e ".[all,dev]"
python -m pytest
```

`python -m pytest` runs the complete suite, including integration, spaCy, slow, and
resource-heavy tests. To run a deliberately reduced local selection, choose the marker
expression explicitly:

```bash
python -m pytest -m "not integration and not spacy and not slow and not resource_heavy"
```

Full and integration tests require the released Lexphon assets listed above and the
external-data flag:

```bash
export KOKOROG2P_EXTERNAL_LEXPHON_DATA=1
```

Set `LEXPHON_DATA_HOME` when data must live in an isolated image or CI workspace.
