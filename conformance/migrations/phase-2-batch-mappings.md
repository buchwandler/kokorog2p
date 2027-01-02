# Phase 2 batch mappings

All source rows are from commit `9c91cdce67d26e18b582dee2451207dd8e484776`.

| Batch file | Source test file(s) | Source functions | New file | Case count | Exact | Predicate | Duplicate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Spanish native rules | `tests/test_es_g2p.py` | `test_vowels`, `test_palatals`, `test_r_tap_and_trill`, `test_c_soft_hard`, `test_g_soft_hard`, `test_silent_h`, `test_b_v_same`, `test_semivowels`, `test_y_consonant` | `conformance/cases/es-es/rules.toml` | 22 | 22 | 0 | 0 |
| Italian native rules | `tests/test_it_g2p.py` | `test_basic_words`, `test_palatals`, `test_affricates`, `test_velar_consonants`, `test_sc_combinations`, `test_gemination`, `test_stress_marks`, `test_silent_h`, `test_qu_combination` | `conformance/cases/it-it/rules.toml` | 32 | 32 | 0 | 0 |
| Czech native rules | `tests/test_cs_g2p.py` | `test_known_words`, `test_palatalization_di`, `test_palatalization_ti`, `test_palatalization_ni`, `test_me_combination`, `test_be_combination`, `test_long_vowels`, `test_r_hacek`, `test_voicing_assimilation`, `test_final_devoicing`, `test_ts_combination`, `test_ie_ia_io_combinations` | `conformance/cases/cs-cz/rules.toml` | 16 | 3 | 13 | 1 (`test_ch_digraph`) |
| English US lexical | `tests/test_en_gold_expanded_release.py` | `test_released_en_us_gold_expanded_uses_layered_v2_or_rejects_v1` | `conformance/cases/en-us/lexical-baseline.toml`, `conformance/cases/en-us/regressions.toml` | 2 | 1 | 1 | 0 |

Expanded parameter rows were counted individually. Source tests remain in place;
`test_ch_digraph` is retained in Python and its predicate was omitted from the corpus
because the exact `cs-known-chata` row is a stronger independent expectation for the
same effective request. No expectation was generated from runtime output.
