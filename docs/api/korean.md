# Korean API

`KoreanG2P` is a local g2pkc-compatible Korean frontend. It applies Korean pronunciation
rules, idiom exceptions, number conversion, optional morphology, and CMUdict-backed
Latin pronunciation. It does not import or require Spokenform.

The built-in number and idiom rules preserve g2pkc compatibility. For context-sensitive
written semantics such as currency, quantities, dates, times, and identifiers, use
Spokenform before phonemization. The frontend keeps the g2pkc number path for cases that
are not prepared externally.

```python
from kokorog2p.ko import KoreanG2P

g2p = KoreanG2P(morphology="off", lexicons=())
print(g2p.phonemize("안녕하세요"))
```

## Output contract

The default `output="model"` encodes against the Kokoro 82M v1.0 Korean tokenizer
contract and defaults to voice `jf_alpha`. Unsupported output symbols raise an error
instead of being dropped. Use `output="jamo"` for the intermediate Korean spelling or
`output="ipa"` for IPA. The model profile is `kokoro-1.0`.

## Pronunciation options

`descriptive=True` selects descriptive pronunciation rules. `group_vowels=True` merges
the configured similar vowel pairs. `to_syl=True` composes Jamo output into Hangul
syllables. These options affect Korean pronunciation output and do not change the Kokoro
vocabulary.

Hanja is not converted. Inputs containing Hanja may remain unsupported by the selected
model vocabulary.

## Morphology

`morphology` accepts `"auto"`, `"required"`, or `"off"`. Auto prefers `python-mecab-ko`,
then tries the `mecab-ko` adapter, and warns before falling back to morphology-free
rules when neither is installed. Required raises an import error if neither backend is
available. Off never initializes a morphology backend. The optional
`kokorog2p[ko-mecab]` extra installs `python-mecab-ko`.

`use_dict` and `use_mecab` are deprecated compatibility arguments. Use
`morphology="off"` or `morphology="required"` instead. `use_spacy` and `spacy_model` are
accepted for shared factory compatibility, but Korean does not load spaCy. Shared eSpeak
and Goruut fallback options do not select Korean pronunciation backends. Unsupported
Korean-specific keyword arguments, including `load_silver` and `load_gold`, raise
`TypeError`.

## Latin input and CMUdict

The `kokorog2p[ko]` extra installs `jamo` and NLTK. The NLTK CMUdict corpus is separate
and is loaded only when input contains Latin text that needs dictionary pronunciation.
Provision it explicitly when required:

```bash
python -m nltk.downloader cmudict
```

KokoroG2P does not download the corpus at runtime. Pure Hangul use does not require
CMUdict.

## LexHint and benchmarks

The default isolated-word fast path consults provisioned Lexphon `ko:lexhint` data
before falling back to sentence-level g2pk rules. Korean LexHint data is not bundled or
downloaded:

```bash
lexphon data install ko:lexhint
lexphon data verify ko:lexhint
```

See the
[Korean benchmark guide](https://github.com/buchwandler/kokorog2p/blob/main/benchmarks/KOREAN_DATASET.md)
for reproducible compatibility and performance measurements. eSpeak is not a Korean
comparison backend. See
[Korean provenance](https://github.com/buchwandler/kokorog2p/blob/main/kokorog2p/ko/README.md)
for source lineage and local adaptations.

Optional comparison adapters are isolated from the runtime default. Install
`kokorog2p[ko-benchmark]` to provision candidate KSS, Pecab, ko-speech-tools, and
mecab-ko integrations used by differential benchmarks.
