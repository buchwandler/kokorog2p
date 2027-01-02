# Phase 2 conformance inventory

Baseline commit: `9c91cdce67d26e18b582dee2451207dd8e484776`.

This inventory expands the Phase 1 file-level inventory at assertion-row level for the
reviewed batches completed in Phase 2. Original Python tests remain in place except
where a row is explicitly marked duplicate below.

## Profiles

| Profile               | Kind    | Resources (release / digest field)                                                                            | Public selector | Contract                | Maturity use            |
| --------------------- | ------- | ------------------------------------------------------------------------------------------------------------- | --------------- | ----------------------- | ----------------------- |
| `core`                | core    | none                                                                                                          | `lexicons = []` | n/a                     | stable core obligations |
| `en-us-gold-expanded` | lexical | `en-us:gold-expanded` (`data-task-0027-v2`, `asset_sha256`), `en-us:gold` (`data-2026.09.12`, `asset_sha256`) | `gold-expanded` | v2                      | `en-us` stable          |
| `en-gb-gold`          | lexical | `en-gb:gold` (`data-2026.09.09`, `asset_sha256`)                                                              | `gold`          | asset metadata verified | declaration only        |
| `de-de-gold`          | lexical | `de-de:gold` (`data-2026.09.09`, `asset_sha256`)                                                              | `gold`          | asset metadata verified | declaration only        |
| `fr-fr-gold`          | lexical | `fr-fr:gold` (`data-2026.09.12`, `asset_sha256`)                                                              | `gold`          | asset metadata verified | declaration only        |

## Spanish native-rule batch

Source: `tests/test_es_g2p.py` at `9c91cdce67d26e18b582dee2451207dd8e484776`, public
`phonemize_prepared` with `es-es` core options.

| Source function        | Source assertion       | New ID                     | Classification | Verification             |
| ---------------------- | ---------------------- | -------------------------- | -------------- | ------------------------ |
| `test_vowels`          | `bebe == "bebe"`       | `es-rule-vowel-bebe`       | migrated exact | public core matches      |
| `test_vowels`          | `coco == "koko"`       | `es-rule-vowel-coco`       | migrated exact | public core matches      |
| `test_palatals`        | `año == "aɲo"`         | `es-rule-palatal-ano`      | migrated exact | public core matches      |
| `test_palatals`        | `calle == "kaʎe"`      | `es-rule-palatal-calle`    | migrated exact | public core matches      |
| `test_r_tap_and_trill` | `pero == "peɾo"`       | `es-rule-r-pero`           | migrated exact | public core matches      |
| `test_c_soft_hard`     | `cero == "θeɾo"`       | `es-rule-c-soft-cero`      | migrated exact | public core matches      |
| `test_c_soft_hard`     | `cine == "θine"`       | `es-rule-c-soft-cine`      | migrated exact | public core matches      |
| `test_c_soft_hard`     | `como == "komo"`       | `es-rule-c-hard-como`      | migrated exact | public core matches      |
| `test_c_soft_hard`     | `cubo == "kubo"`       | `es-rule-c-hard-cubo`      | migrated exact | public core matches      |
| `test_g_soft_hard`     | `general == "xeneɾal"` | `es-rule-g-soft-general`   | migrated exact | public core matches      |
| `test_g_soft_hard`     | `gitano == "xitano"`   | `es-rule-g-soft-gitano`    | migrated exact | public core matches      |
| `test_g_soft_hard`     | `gota == "ɡota"`       | `es-rule-g-hard-gota`      | migrated exact | public core matches      |
| `test_g_soft_hard`     | `gusto == "ɡusto"`     | `es-rule-g-hard-gusto`     | migrated exact | public core matches      |
| `test_silent_h`        | `ahora == "aoɾa"`      | `es-rule-silent-h-ahora`   | migrated exact | equivalent to es-es core |
| `test_silent_h`        | `hacer == "aseɾ"`      | `es-rule-silent-h-hacer`   | migrated exact | equivalent to es-es core |
| `test_b_v_same`        | `vaca == "baka"`       | `es-rule-b-v-vaca`         | migrated exact | public core matches      |
| `test_b_v_same`        | `boca == "boka"`       | `es-rule-b-v-boca`         | migrated exact | public core matches      |
| `test_b_v_same`        | `vino == "bino"`       | `es-rule-b-v-vino`         | migrated exact | public core matches      |
| `test_semivowels`      | `agua == "aɡua"`       | `es-rule-semivowel-agua`   | migrated exact | equivalent to es-es core |
| `test_semivowels`      | `cuatro == "kuatɾo"`   | `es-rule-semivowel-cuatro` | migrated exact | equivalent to es-es core |
| `test_y_consonant`     | `yo == "jo"`           | `es-rule-y-consonant-yo`   | migrated exact | public core matches      |
| `test_y_consonant`     | `ayer == "ajeɾ"`       | `es-rule-y-consonant-ayer` | migrated exact | public core matches      |

Deferred/retained: `test_s_latin_american` (`dialect="la"`), `test_stress_marks`
(`mark_stress=True`), `test_no_stress_marks` private option, `jamón` and `río` stress
mismatches, structural/spaCy/vocabulary tests. The original 27 pilot IDs are unchanged.

## Italian native-rule batch

Source: `tests/test_it_g2p.py` at the baseline commit, public `phonemize_prepared` with
`it-it` core options. All 32 rows below are migrated exact; original structural,
vocabulary, empty-input, lookup and repr tests remain Python-only.

| Source function         | Inputs migrated exact                | New IDs          |
| ----------------------- | ------------------------------------ | ---------------- |
| `test_basic_words`      | ciao, grazie, pizza, pasta, gelato   | `it-basic-*`     |
| `test_palatals`         | gnocchi, famiglia, bagno, figlio     | `it-palatal-*`   |
| `test_affricates`       | cena, giorno, zio                    | `it-affricate-*` |
| `test_velar_consonants` | casa, che, chi, gatto, ghetto, ghiro | `it-velar-*`     |
| `test_sc_combinations`  | pesce, scienza, scuola, scarpa       | `it-sc-*`        |
| `test_gemination`       | cappuccino, spaghetti, mamma         | `it-geminate-*`  |
| `test_stress_marks`     | città, perché                        | `it-stress-*`    |
| `test_silent_h`         | hanno, hotel                         | `it-silent-h-*`  |
| `test_qu_combination`   | quando, questo, acqua                | `it-qu-*`        |

Duplicate source row `pizza` appears in `test_basic_words` and `test_gemination`; one
corpus request `it-basic-pizza` preserves the exact expectation.

## Czech native-rule batch

Source: `tests/test_cs_g2p.py` and `tests/test_cs_normalizer.py` at the baseline commit,
public `phonemize_prepared` with `cs-cz` core options.

| Source function              | Source assertion           | New ID                        | Classification     | Verification                 |
| ---------------------------- | -------------------------- | ----------------------------- | ------------------ | ---------------------------- |
| `test_known_words`           | `Praha == "praɦa"`         | `cs-known-praha`              | migrated exact     | public core matches          |
| `test_known_words`           | `chata == "xata"`          | `cs-known-chata`              | migrated exact     | public core matches          |
| `test_known_words`           | `děkuji == "ɟɛkujɪ"`       | `cs-known-dekuji`             | migrated exact     | public core matches          |
| `test_ch_digraph`            | `chata` contains `x`       | duplicate of `cs-known-chata` | duplicate          | exact row subsumes predicate |
| `test_palatalization_di`     | `díky` contains `ɟ`        | `cs-palatal-di`               | migrated predicate | public core matches          |
| `test_palatalization_ti`     | `ticho` contains `c`       | `cs-palatal-ti`               | migrated predicate | public core matches          |
| `test_palatalization_ni`     | `nic` contains `ɲ`         | `cs-palatal-ni`               | migrated predicate | public core matches          |
| `test_me_combination`        | `město` contains `mɲɛ`     | `cs-me-mesto`                 | migrated predicate | public core matches          |
| `test_be_combination`        | `běh` contains `bjɛ`       | `cs-be-beh`                   | migrated predicate | public core matches          |
| `test_long_vowels`           | `máma` contains `aː`       | `cs-long-vowel-mama`          | migrated predicate | public core matches          |
| `test_r_hacek`               | `řeka` contains `r̝`        | `cs-r-hacek-reka`             | migrated predicate | public core matches          |
| `test_voicing_assimilation`  | `odzbrojit` contains `d͡z`  | `cs-voicing-odzbrojit`        | migrated predicate | public core matches          |
| `test_final_devoicing`       | `led` ends with `t`        | `cs-final-devoicing-led`      | migrated predicate | public core matches          |
| `test_ts_combination`        | `tsar` contains `t͡s`       | `cs-ts-tsar`                  | migrated predicate | public core matches          |
| `test_ie_ia_io_combinations` | `filosofie` contains `ɪjɛ` | `cs-vowel-ie`                 | migrated predicate | public core matches          |
| `test_ie_ia_io_combinations` | `nokia` contains `ɪja`     | `cs-vowel-ia`                 | migrated predicate | public core matches          |
| `test_ie_ia_io_combinations` | `rio` contains `ɪjo`       | `cs-vowel-io`                 | migrated predicate | public core matches          |

`tests/test_cs_normalizer.py` assertions are retained Python structural/typography
contracts; no public phonemization expectation exists there.

## English US lexical batch

Source: `tests/test_en_gold_expanded_release.py`,
`tests/test_en_gold_expanded_layers.py`, `tests/test_external_g2lex_runtime.py`. Only
released lexical evidence is migrated; synthetic layer fixtures stay Python-only.

| Source assertion                           | New ID                  | Profile               | Classification     | Verification                    |
| ------------------------------------------ | ----------------------- | --------------------- | ------------------ | ------------------------------- |
| standalone `unlived == "ʌnlˈɪvd"`          | `en-us-unlived-word`    | `en-us-gold-expanded` | migrated exact     | real public API, contract v2    |
| contextual reviewed `lˈɪv` stress sequence | `en-us-unlived-context` | `en-us-gold-expanded` | migrated predicate | contains `lˈɪv`, rejects `laɪv` |

No other English source assertion has an independent reviewed public expectation;
`test_en_subtokens.py` and related heteronym/lexicon tests are retained as synthetic or
Python-only contracts. `test_en_g2p.py` core no-lexicon and fallback assertions stay
Python-only.

## Remaining locales and deferred batches

| Locale                                                                        | Core feasibility                                                        | Frontend dependency                   | Candidate rows                                  | Resource ID / release / digest                                                         | Maturity |
| ----------------------------------------------------------------------------- | ----------------------------------------------------------------------- | ------------------------------------- | ----------------------------------------------- | -------------------------------------------------------------------------------------- | -------- |
| ar, he, hi-in, ja-jp, kk, ko-kr, pt-br, pt-pt, ru-ru, sv-se, th-th, vi-vn, zh | not reviewed to public exact rows in this pass                          | native or lexhint; optional providers | not counted                                     | candidate IDs only, not selected                                                       | planned  |
| en-gb                                                                         | native core possible, lexical needs gold                                | `en-gb:gold`                          | no independent reviewed public exact rows found | `data-2026.09.09` / `596d8b07669e36b74dff1bb4238c9d09b4ecce8b8d956abffa90c22e50efe718` | planned  |
| de-de                                                                         | native core possible; gold lexical needs gold/crane/olaph/espeak layers | `de-de:gold`                          | no independent reviewed public exact rows found | `data-2026.09.09` / `8b27b7e474eaea40ac6c73be7ca867af30ab4cfe441919da6eea6877ec15d84f` | planned  |
| fr-fr                                                                         | native core possible; gold lexical needs gold                           | `fr-fr:gold`                          | no independent reviewed public exact rows found | `data-2026.09.12` / `ea18f253ae8b280dfc36e71e2403791025fa2964c7e7bad17877f49cc85594a7` | planned  |

Optional eSpeak/Goruut backend profiles remain deferred until implementation/version and
offline reproducibility are pinned. No sibling corpus data was copied.

## Retained Python coverage

Retained contracts include API defaults and signatures, constructor/factory caching,
exceptions, token offsets, punctuation and quote handling, routing markers, evidence and
precedence, metadata and resource isolation, mocks, benchmark checks, vocabulary
validity, private options (`mark_stress`, `dialect="la"`, `strip_stress`, `use_spacy`),
synthetic layered fixtures and legacy v1 rejection. No original test file was removed or
emptied.
