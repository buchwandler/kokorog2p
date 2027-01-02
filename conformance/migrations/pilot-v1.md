# Pilot migration v1 — Spanish asset-free core

## Provenance and invocation

- Source commit inspected: `2eea9732903f9bbd06720b3524dd27ed016da70c` (same as target
  baseline).
- Source file for every row: `tests/test_es_g2p.py` (`TestSpanishG2P`). All original
  assertions remain in that test file in this additive PR; no assertion was removed or
  weakened.
- Source API was the public frontend `SpanishG2P(...).phonemize(...)`; the original
  constructor arguments and exact assertion are recorded per row.
- New observation for every row is the public prepared API call below with effective
  `config = {}` (profile supplies defaults) and `resource_profile = "core"` inherited
  from the case file defaults:

```python
phonemize_prepared(
    input,
    language="es-es",
    lexicons=(),
    backend="kokorog2p",
    use_espeak_fallback=False,
    use_goruut_fallback=False,
    use_spacy=False,
    use_cli=False,
    use_normalizer_rules=True,
    strict_stress=False,
    return_ids=False,
    return_phonemes=True,
).phonemes
```

- Effective policy: exact Unicode code-point equality, no
  trimming/NFC/whitespace/case/stress normalization, offline native Spanish rules, no
  external Lexphon/G2Lex asset. The core profile is defined in
  `conformance/manifest.toml`; config keys allowed in v1 are `use_normalizer_rules` and
  `strict_stress` only.
- Locale deviation: English with `lexicons=()` is asset-free but returns `❓` for
  ordinary words, so the meaningful offline pilot is `es-es` (see
  `phase-1-inventory.md`).

## Case mapping

| New case ID        | Input      | Original assertion / source test                                                                     | New expectation        | Rationale                                                           |
| ------------------ | ---------- | ---------------------------------------------------------------------------------------------------- | ---------------------- | ------------------------------------------------------------------- |
| `es-basic-hola`    | `'hola'`   | `SpanishG2P().phonemize("hola") == "ola"` (`TestSpanishG2P.test_basic_words`)                        | `outputs = ["ola"]`    | Native Spanish h is silent.                                         |
| `es-basic-casa`    | `'casa'`   | `SpanishG2P().phonemize("casa") == "kasa"` (`TestSpanishG2P.test_basic_words`)                       | `outputs = ["kasa"]`   | Hard c before a.                                                    |
| `es-basic-perro`   | `'perro'`  | `SpanishG2P().phonemize("perro") == "pero"` (`TestSpanishG2P.test_basic_words`)                      | `outputs = ["pero"]`   | rr trill merges with r spelling mapping.                            |
| `es-basic-gato`    | `'gato'`   | `SpanishG2P().phonemize("gato") == "ɡato"` (`TestSpanishG2P.test_basic_words`)                       | `outputs = ["ɡato"]`   | Hard g before a (U+0261 ɡ).                                         |
| `es-vowel-papa`    | `'papa'`   | `SpanishG2P().phonemize("papa") == "papa"` (`TestSpanishG2P.test_vowels`)                            | `outputs = ["papa"]`   | Plain vowel mapping.                                                |
| `es-vowel-piso`    | `'piso'`   | `SpanishG2P().phonemize("piso") == "piso"` (`TestSpanishG2P.test_vowels`)                            | `outputs = ["piso"]`   | Plain vowel mapping.                                                |
| `es-vowel-uva`     | `'uva'`    | `SpanishG2P().phonemize("uva") == "uba"` (`TestSpanishG2P.test_vowels`)                              | `outputs = ["uba"]`    | v/b merger.                                                         |
| `es-palatal-nino`  | `'niño'`   | `SpanishG2P().phonemize("niño") == "niɲo"` (`TestSpanishG2P.test_palatals`)                          | `outputs = ["niɲo"]`   | ñ -> ɲ.                                                             |
| `es-palatal-llama` | `'llama'`  | `SpanishG2P().phonemize("llama") == "ʎama"` (`TestSpanishG2P.test_palatals`)                         | `outputs = ["ʎama"]`   | Default European dialect ll -> ʎ.                                   |
| `es-palatal-chico` | `'chico'`  | `SpanishG2P().phonemize("chico") == "ʧiko"` (`TestSpanishG2P.test_palatals`)                         | `outputs = ["ʧiko"]`   | ch -> ʧ.                                                            |
| `es-palatal-leche` | `'leche'`  | `SpanishG2P().phonemize("leche") == "leʧe"` (`TestSpanishG2P.test_palatals`)                         | `outputs = ["leʧe"]`   | ch -> ʧ.                                                            |
| `es-jota-joven`    | `'joven'`  | `SpanishG2P(mark_stress=False).phonemize("joven") == "xoben"` (`TestSpanishG2P.test_jota`)           | `outputs = ["xoben"]`  | j -> x; public core output matches despite source disabling stress. |
| `es-jota-gente`    | `'gente'`  | `SpanishG2P(mark_stress=False).phonemize("gente") == "xente"` (`TestSpanishG2P.test_jota`)           | `outputs = ["xente"]`  | Soft g before e -> x; matches public core output.                   |
| `es-jota-giro`     | `'giro'`   | `SpanishG2P(mark_stress=False).phonemize("giro") == "xiɾo"` (`TestSpanishG2P.test_jota`)             | `outputs = ["xiɾo"]`   | Soft g before i -> x and tap ɾ; matches public core output.         |
| `es-theta-zapato`  | `'zapato'` | `SpanishG2P(dialect="es").phonemize("zapato") == "θapato"` (`TestSpanishG2P.test_theta_european`)    | `outputs = ["θapato"]` | European z -> θ.                                                    |
| `es-theta-azul`    | `'azul'`   | `SpanishG2P(dialect="es").phonemize("azul") == "aθul"` (`TestSpanishG2P.test_theta_european`)        | `outputs = ["aθul"]`   | European z -> θ.                                                    |
| `es-theta-cielo`   | `'cielo'`  | `SpanishG2P(dialect="es").phonemize("cielo") == "θielo"` (`TestSpanishG2P.test_theta_european`)      | `outputs = ["θielo"]`  | European soft c before i -> θ.                                      |
| `es-theta-cena`    | `'cena'`   | `SpanishG2P(dialect="es").phonemize("cena") == "θena"` (`TestSpanishG2P.test_theta_european`)        | `outputs = ["θena"]`   | European soft c before e -> θ.                                      |
| `es-r-caro`        | `'caro'`   | `SpanishG2P(mark_stress=False).phonemize("caro") == "kaɾo"` (`TestSpanishG2P.test_r_tap_and_trill`)  | `outputs = ["kaɾo"]`   | Intervocalic single r tap ɾ.                                        |
| `es-r-carro`       | `'carro'`  | `SpanishG2P(mark_stress=False).phonemize("carro") == "karo"` (`TestSpanishG2P.test_r_tap_and_trill`) | `outputs = ["karo"]`   | rr trill r.                                                         |
| `es-r-rosa`        | `'rosa'`   | `SpanishG2P(mark_stress=False).phonemize("rosa") == "rosa"` (`TestSpanishG2P.test_r_tap_and_trill`)  | `outputs = ["rosa"]`   | Word-initial r trill r.                                             |
| `es-qu-gu-queso`   | `'queso'`  | `SpanishG2P().phonemize("queso") == "keso"` (`TestSpanishG2P.test_qu_gu`)                            | `outputs = ["keso"]`   | qu + e -> k.                                                        |
| `es-qu-gu-quien`   | `'quien'`  | `SpanishG2P().phonemize("quien") == "kien"` (`TestSpanishG2P.test_qu_gu`)                            | `outputs = ["kien"]`   | qu + i -> k.                                                        |
| `es-qu-gu-guerra`  | `'guerra'` | `SpanishG2P().phonemize("guerra") == "ɡera"` (`TestSpanishG2P.test_qu_gu`)                           | `outputs = ["ɡera"]`   | gu + e -> ɡ.                                                        |
| `es-qu-gu-guiso`   | `'guiso'`  | `SpanishG2P().phonemize("guiso") == "ɡiso"` (`TestSpanishG2P.test_qu_gu`)                            | `outputs = ["ɡiso"]`   | gu + i -> ɡ.                                                        |

| `es-punct-question-comma` | `'¿Hola, cómo estás?'` | `"?" in result and "," in result`
(`TestSpanishG2P.test_punctuation`; via `SpanishG2P().phonemize(...)`) | predicates
`contains "?"`, `contains ","` | Preserves exact partial scope; no full-string
expectation existed in source. | | `es-sentence-buenos-dias` |
`'Buenos días, ¿cómo estás?'` | `"buenos" in result and "?" in result`
(`TestSpanishG2P.test_sentence`; via `SpanishG2P(dialect="es").phonemize(...)`) |
predicates `contains "buenos"`, `contains "?"` | Preserves exact partial scope; no
full-string expectation existed in source. |

## Rows deliberately not migrated in this batch

- `test_s_latin_american`: needs `dialect="la"`, not exposed by frozen public
  `phonemize_prepared` profile/config v1. Deferred until an approved profile/option
  contract exists.
- `test_stress_marks`, `test_no_stress_marks`, `test_jota` (`jamón`): source uses
  `mark_stress` constructor option; public API default differs for accented stress
  placement (`xamoˈn` vs `xamon`), and `mark_stress` is private frontend config not in
  v1. Retained in Python.
- `test_r_tap_and_trill` (`río`) and other stress-mark rows: public API emits stress
  where source disabled/expects unaccented; retained in Python.
- `test_silent_h` (`ahora`, `hacer`), `test_c_soft_hard`, `test_g_soft_hard`,
  `test_b_v_same`, `test_semivowels`, `test_y_consonant`: exact outputs exist but batch
  size target was kept at 27; they are ordinary offline candidate follow-ups, not
  failures.
- `test_phoneme_validity`: structural vocabulary contract (Python-only), not a single
  string observation.
- English `unlived in`: illustrative predicates were unverified and do not match the
  documented reviewed output `ʌnlˈɪvd` (stress mark between `l` and `ɪ`). No `en-us`
  lexical profile was verified, so this regression is deferred rather than fabricated or
  weakened.

## Verification rule

Every migrated row was checked against its source assertion first, then executed through
the public API in the same test session as the unchanged original tests. Expected
strings were not generated from implementation snapshots. The old tests remain in place
because several of their constructor-option/mock/structural contracts are not
represented by corpus cases.
