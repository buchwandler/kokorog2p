# English API

The English frontend phonemizes prepared English text with an externally provisioned
Lexphon dictionary and optional backend/model controls. It does not expand numbers,
currencies, dates, units, or abbreviations.

```python
from kokorog2p.en import EnglishG2P

g2p = EnglishG2P(language="en-us", use_spacy=False)
print(g2p.phonemize("Hello world"))
```

US English defaults to `en-us:gold-expanded` from data version `2026.12.20`. Install the
selected assets before construction:

```bash
lexphon data install en-us:gold-expanded en-us:gold en-us:lexhint en-gb:gold en-gb:lexhint
lexphon data verify en-us:gold-expanded en-us:gold en-us:lexhint en-gb:gold en-gb:lexhint
```

Pass `lexicons="gold"` to explicitly retain the legacy US asset or `lexicons=()` for
fallback-only operation. Installation and lookup are explicit and offline; a missing
default asset raises an actionable install/verify error.

Use `get_g2p("en-us")` or `get_g2p("en-gb")` for factory construction. The frontend
preserves supplied text and token offsets; semantic preparation belongs to the caller.

## Lexicon controls

US English defaults to `gold-expanded`, keeps `gold` available for explicit legacy
selection, and exposes an explicitly selected `lexhint` source. Gold values use the
`kokoro-v1` encoding; LexHint values use IPA and pass through the same English
realization profile after decoding. Use `lexicons=()` for fallback-only operation. There
is no English silver tier or runtime API for loading packaged dictionaries. The expanded
provenance sidecar is not supported by the current G2Lex/Lexphon runtime APIs, so
selected-value provenance lookup is not available yet. `use_spacy` and explicit local
model settings control optional POS-aware tokenization.
