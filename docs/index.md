# kokorog2p documentation

**kokorog2p** is a multilingual grapheme-to-phoneme and Kokoro model adaptation layer.
The core accepts prepared, speakable text and an explicit language.

## Responsibility boundary

KokoroG2P owns tokenization, phonological normalization, language routing requested by the
caller, annotations, overrides, and phoneme/model output. Most frontends consume prepared
text. The Korean g2pkc compatibility path also retains limited number, idiom, and Latin
pronunciation behavior, but it is not a general semantic normalizer.

Applications can use an external tool such as Spokenform for context-sensitive semantic
preparation before calling `phonemize_prepared()`.

## Quick start

```python
from kokorog2p import phonemize_prepared

result = phonemize_prepared(
    "Hello world!", language="en-us", lexicons=()
)
print(result.phonemes)
```

See [Quick Start](quickstart.md), [prepared phonemization](prepared_phonemization.md),
and the [span guide](spans.md) for details.

```{toctree}
:maxdepth: 2
:caption: API Reference

api/core
api/english
api/german
api/french
api/czech
api/spanish
api/italian
api/portuguese
api/chinese
api/japanese
api/korean
api/vietnamese
api/russian
api/hebrew
api/thai
api/kazakh
api/hindi
api/arabic
api/backends
api/utils
```

```{toctree}
:maxdepth: 2
:caption: Guides

quickstart
prepared_phonemization
languages
lexicons
spans
advanced
installation
```
