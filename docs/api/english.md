# English API

The English frontend phonemizes prepared English text with an externally provisioned
Lexphon dictionary and optional backend/model controls. It does not expand numbers,
currencies, dates, units, or abbreviations.

```python
from kokorog2p.en import EnglishG2P

g2p = EnglishG2P(language="en-us", use_spacy=False)
print(g2p.phonemize("Hello world"))
```

US English defaults to `en-us:gold-expanded`. The latest public expanded release, `data-2026.12.24`, is an immutable combined v1 asset. This v2-aware consumer rejects it; the layered generated-only replacement is not yet published. Use a consumer compatible with the installed data until a future v2 release has passed its separate review gates. Once published, install the selected assets before construction:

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

US English defaults to `gold-expanded`, keeps `gold` available for explicit baseline-only selection, and exposes an explicitly selected `lexhint` source. Gold values use `kokoro-v1`; LexHint values use IPA and pass through the English realization profile after decoding. The future v2 expanded asset is generated-only and layers over the separately installed gold lexicon and its morphology resolver. Lookup metadata distinguishes reviewed exception, baseline exact, baseline morphology, generated-layer and fallback sources. The manifest-bound provenance sidecar carries full generation records; selected-value lookup into it is not exposed by Lexphon. `use_spacy` and explicit local model settings control optional POS-aware tokenization.
