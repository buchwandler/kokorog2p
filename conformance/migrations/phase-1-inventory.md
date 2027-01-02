# Phase 1 source inventory — KokoroG2P conformance corpus

## Inspected revisions and scope

- Target checkout (`kokorog2p`): `2eea9732903f9bbd06720b3524dd27ed016da70c` on `main`
  before this branch's uncommitted work.
- Spokenform template: `a6d1f3fab448ce9cb14ea00048f8a7eab18199c4` (`../spokenform`).
- Numeralform reference: `e615cc8af36467e753cf5fa2216fc69c480505fd` (`../numeralform`).
- All three repositories use Apache License 2.0. No sibling package is imported and no
  sibling corpus data is copied; only generic patterns were adapted.

The inventory covers all 117 pre-existing `tests/test_*.py` files plus
`tests/conftest.py`, parameterizations, fixtures, fakes/helpers and benchmark data. New
conformance tests (`test_conformance*.py`) are implementation infrastructure, not
migration sources.

## Public surface and resource findings

- Observation for v1 is
  `kokorog2p.phonemize_prepared(input, language=canonical_locale, ...).phonemes`, a
  string in Kokoro symbol space (not an IPA promise).
- Canonical runtime locales from public `supported_languages()`: `ar`, `cs-cz`, `de-de`,
  `en-gb`, `en-us`, `es-es`, `fr-fr`, `he`, `hi-in`, `it-it`, `ja-jp`, `kk`, `ko-kr`,
  `pt-br`, `pt-pt`, `ru-ru`, `sv-se`, `th-th`, `vi-vn`, `zh`. Manifest keys and case
  directories use these canonical names.
- `phonemize_prepared` options used by the frozen core profile: `lexicons`, `backend`,
  `use_espeak_fallback`, `use_goruut_fallback`, `use_spacy`, `use_cli`,
  `use_normalizer_rules`, `strict_stress`, `return_ids`, `return_phonemes`. Routing,
  overrides, annotations, callbacks, injected G2P and model IDs are out of v1 data; only
  the allowlisted subset reaches the public call. Per-case `config` exposes only
  `use_normalizer_rules` and `strict_stress`; resource/backend switches are
  profile-owned.
- `tests/conftest.py` fixtures inspected: autouse `_reset_process_state` (deep cache
  clear), `has_espeak`, `has_espeak_cli`, `espeak_backend`, `espeak_backend_cli`,
  `espeak_backend_gb`, `english_g2p_no_espeak`, `english_g2p_with_espeak`,
  `english_g2p_with_spacy`, `us_lexicon`, `gb_lexicon`, `sample_words`,
  `sample_sentences`; helper `_require_spacy_model` skips absent models. Test-local
  fakes/helpers inspected include `FakeBackend`, `FakeLexphon`, `FakeStore`, `FakeG2P`,
  `FakeFallback`, `FakeGoruut`, `FakeSelected`, `FakeNLP`, `FakeJapaneseFrontend`,
  `FakeDiacritizer`, `FixedBackend`, `MarkerLexicon`, `TaggedLexicon`,
  `RecordingBackend`, `CapturingBackend`, `AnnotatedFakeG2P`, `Segment`, `DummyG2P`,
  `EchoG2P`, `_EchoG2P`, `_PreparedAwareG2P`, `_RoutingFakeG2P`, `_NoFallbackG2P`,
  `_StressG2P`, `BadLexicon`, `MissingDataMLE`, `_install_sources`, `_controlled_g2p`,
  `_write_g2lex`, `_route_evidence`, `make_g2p`, `_g2p` and benchmark/reference
  fixtures. Mocked expectations are explicitly **not** migrated as linguistic truth.
- External-resource gates observed: `KOKOROG2P_EXTERNAL_LEXPHON_DATA`,
  `LEXPHON_DATA_HOME`, integration/spacy/espeak/resource-heavy markers, Lexphon/G2Lex
  assets (`en-us:gold`, `en-us:gold-expanded`, `en-gb:gold`, `fr-fr:gold`, German
  layers, `sv-se:nst`, LexHint layers), optional
  spaCy/Goruut/eSpeak/OpenJTalk/Cutlet/Mecab/Phonikud dependencies. They remain in
  original tests and are not executed by core conformance cases.

## Assertion classification summary

1. **Portable exact / predicate — migrated pilot:** `tests/test_es_g2p.py` only: 25
   exact word outputs plus 2 partial predicate assertions. Full row mapping is in
   `pilot-v1.md`.
2. **Portable exact / predicate — candidates deferred for review:** other native-rule
   frontend tests (Italian, Czech, Portuguese, Vietnamese, Korean compatibility,
   Russian, Arabic, Hindi, Kazakh, Swedish, Thai and remaining Spanish rows). Several
   are partially mocked, depend on optional packages, require external assets, or expose
   private constructor options (`mark_stress`, `dialect`, `version`) not exposed by v1;
   they need separate reviewed batches/profiles.
3. **Resource-dependent / deferred:** English dictionary and Misaki/gold-expanded tests,
   German gold/Lexphon tests, French dictionary tests, LexHint integration tests,
   multilingual/espeak/Goruut/spaCy tests, examples requiring assets, reference
   benchmarks.
4. **Python-only contracts retained:** public API shape, cache/identity,
   tokenization/offsets, annotations/overrides/markers, routing provenance,
   normalizers/punctuation/quotes/stress helpers, lexicon registry/precedence/evidence,
   exception/fallback policy, CLI/import isolation, packaging/release gates, benchmark
   validation and helpers.
5. **Ambiguous expectations requiring review:** partial substring/spacing/quote
   assertions, dialect/constructor-default tests, and English `unlived` (below). They
   were not converted into invented exact strings.

## English-first decision and `unlived` deferral

With the offline core profile (`lexicons=()` and fallbacks disabled), English returns
`❓` tokens for ordinary words, so no useful substantive English linguistic expectation
is asset-free. The pilot therefore uses `es-es`, whose native rules produce exact
deterministic outputs without external files. This is documented as a deviation.

The brief's illustrative `unlived in` predicates were not adopted:

- README identifies `en-us:gold-expanded` release `2026.12.20` and says `unlived` is
  generated/unreviewed; `docs/installation.md` mentions `data-2026.12.24` as latest
  public combined artifact. README/docs conflict and the asset is not provisioned here.
- Existing resource-backed evidence (`tests/test_en_gold_expanded_layers.py`,
  `tests/test_en_gold_expanded_release.py`) expects reviewed exception output `ʌnlˈɪvd`,
  which contains a stress mark between `l` and `ɪ`. The illustrative predicate
  `contains = "lɪv"` does not match that string; it was explicitly unverified.
- No English resource-backed profile was added or verified, so the regression is
  documented as deferred rather than promoted or weakened to pass.

## All pre-existing test files (grouped by locale)

Columns: locale scope, source file, primary public API/entrypoint, assertion/resource
classification, migration suitability/resource requirement. Every baseline test file
appears once.

| Locale            | Source                                            | Public API / entrypoint | Classification                                                            | Resource / suitability                     |
| ----------------- | ------------------------------------------------- | ----------------------- | ------------------------------------------------------------------------- | ------------------------------------------ |
| ar                | `tests/test_ar_g2p.py`                            | phonemize               | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| cross-locale/meta | `tests/test_attr_parser.py`                       | internal/helper         | Python-only contract / helper / benchmark                                 | offline helper or mock                     |
| cross-locale/meta | `tests/test_base.py`                              | phonemize               | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_benchmark_validation.py`              | internal/helper         | Python-only contract / helper / benchmark                                 | offline helper or mock                     |
| cross-locale/meta | `tests/test_ci_bug_fix.py`                        | phonemize               | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_cmudict_lexicon.py`                   | internal/helper         | Python-only contract / helper / benchmark                                 | offline helper or mock                     |
| cross-locale/meta | `tests/test_contraction_detection.py`             | phonemize               | portable exact/predicate candidates (deferred; unreviewed)                | offline native or unclassified fixture     |
| cross-locale/meta | `tests/test_crane_test_data_benchmark.py`         | FakeG2P                 | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_dependency_contract.py`               | internal/helper         | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_espeak_architecture.py`               | internal/helper         | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| cross-locale/meta | `tests/test_espeak_backend.py`                    | phonemize               | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| cross-locale/meta | `tests/test_espeak_batching.py`                   | phonemize               | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| cross-locale/meta | `tests/test_espeak_phonemizer_base.py`            | phonemize               | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| cross-locale/meta | `tests/test_examples.py`                          | phonemize_prepared      | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_examples_contract.py`                 | internal/helper         | Python-only contract / helper / benchmark                                 | offline helper or mock                     |
| cross-locale/meta | `tests/test_external_g2lex_runtime.py`            | KokoroG2P               | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_factory_languages.py`                 | phonemize               | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_factory_performance_contract.py`      | phonemize_prepared      | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_g2p_cache_spacy_model.py`             | get_g2p                 | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_goruut_backend.py`                    | phonemize               | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| cross-locale/meta | `tests/test_goruut_live.py`                       | phonemize               | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| cross-locale/meta | `tests/test_language_routing.py`                  | FakeG2P                 | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_lexhint_adoption.py`                  | KoreanG2P               | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| cross-locale/meta | `tests/test_lexhint_released_integration.py`      | get_g2p                 | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| cross-locale/meta | `tests/test_lexicon_evidence.py`                  | GermanG2P               | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_lexicon_precedence.py`                | internal/helper         | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_lexicon_registry.py`                  | internal/helper         | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_lexicon_selection.py`                 | phonemize_prepared      | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_lexphon_backend.py`                   | LexphonBackend          | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_local_g2lex_sources.py`               | phonemize_prepared      | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| cross-locale/meta | `tests/test_markers.py`                           | phonemize_to_result     | Python-only contract / helper / benchmark                                 | offline helper or mock                     |
| cross-locale/meta | `tests/test_memory_regressions.py`                | get_g2p                 | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_minimal_install.py`                   | phonemize               | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_normalization.py`                     | phonemize               | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_offline_optional_dependencies.py`     | internal/helper         | Python-only contract / helper / benchmark                                 | offline helper or mock                     |
| cross-locale/meta | `tests/test_offset_tokenization.py`               | internal/helper         | Python-only contract / helper / benchmark                                 | offline helper or mock                     |
| cross-locale/meta | `tests/test_phoneme_spacing.py`                   | phonemize               | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_phonemes.py`                          | internal/helper         | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_pipeline_api.py`                      | phonemize_prepared      | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| cross-locale/meta | `tests/test_prepared_core.py`                     | phonemize_prepared      | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_public_api_consistency.py`            | phonemize_prepared      | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_punctuation.py`                       | internal/helper         | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_quote_handling.py`                    | EnglishG2P              | Python-only contract / helper / benchmark                                 | offline helper or mock                     |
| cross-locale/meta | `tests/test_quote_phonemes.py`                    | phonemize_to_result     | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_reference_benchmark.py`               | internal/helper         | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_reference_encoding.py`                | internal/helper         | Python-only contract / helper / benchmark                                 | offline helper or mock                     |
| cross-locale/meta | `tests/test_reference_misaki_hexgrad.py`          | phonemize               | Python-only reference integration (gated)                                 | external reference package                 |
| cross-locale/meta | `tests/test_reference_misaki_semidark.py`         | phonemize               | Python-only reference integration (gated)                                 | external reference package                 |
| cross-locale/meta | `tests/test_release_artifacts.py`                 | internal/helper         | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_semantic_ownership.py`                | internal/helper         | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_spacy_model_selection.py`             | internal/helper         | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_spacy_transformer_loading.py`         | internal/helper         | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_span_processing.py`                   | internal/helper         | Python-only contract / helper / benchmark                                 | offline helper or mock                     |
| cross-locale/meta | `tests/test_spokenform_composition.py`            | phonemize_prepared      | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_ssmd_phrasplit_integration.py`        | phonemize               | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| cross-locale/meta | `tests/test_station_benchmarks.py`                | internal/helper         | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_stress.py`                            | internal/helper         | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_temperature_normalization.py`         | phonemize               | Python-only contract / helper / benchmark                                 | offline helper or mock                     |
| cross-locale/meta | `tests/test_text_preparation_migration_oracle.py` | internal/helper         | Python-only contract / helper / benchmark                                 | offline helper or mock                     |
| cross-locale/meta | `tests/test_token.py`                             | internal/helper         | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_tokenizer.py`                         | internal/helper         | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| cross-locale/meta | `tests/test_vocab.py`                             | internal/helper         | Python-only contract / helper / benchmark                                 | offline helper or mock                     |
| cross-locale/meta | `tests/test_words_mismatch.py`                    | internal/helper         | Python-only contract / helper / benchmark                                 | offline helper or mock                     |
| cs-cz             | `tests/test_cs_g2p.py`                            | phonemize               | portable exact/predicate candidates (deferred; unreviewed)                | offline native or unclassified fixture     |
| cs-cz             | `tests/test_cs_normalizer.py`                     | internal/helper         | portable exact/predicate candidates (deferred; unreviewed)                | offline native or unclassified fixture     |
| de-de             | `tests/test_de_g2p.py`                            | phonemize_to_result     | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| de-de             | `tests/test_de_g2p_hardening.py`                  | GermanG2P               | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| de-de             | `tests/test_de_gold_performance.py`               | phonemize               | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| de-de             | `tests/test_de_lexphon_integration.py`            | GermanG2P               | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| de-de             | `tests/test_de_normalizer.py`                     | internal/helper         | portable exact/predicate candidates (deferred; unreviewed)                | offline native or unclassified fixture     |
| en-us/en-gb       | `tests/test_en_arpabet.py`                        | internal/helper         | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| en-us/en-gb       | `tests/test_en_compound_stress.py`                | internal/helper         | Python-only contract / helper / benchmark                                 | offline helper or mock                     |
| en-us/en-gb       | `tests/test_en_debug.py`                          | phonemize               | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| en-us/en-gb       | `tests/test_en_frontend_finalize.py`              | internal/helper         | Python-only contract / helper / benchmark                                 | offline helper or mock                     |
| en-us/en-gb       | `tests/test_en_g2p.py`                            | phonemize               | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| en-us/en-gb       | `tests/test_en_gold_contract.py`                  | internal/helper         | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| en-us/en-gb       | `tests/test_en_gold_expanded_layers.py`           | EnglishG2P              | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| en-us/en-gb       | `tests/test_en_gold_expanded_release.py`          | internal/helper         | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| en-us/en-gb       | `tests/test_en_heteronyms.py`                     | phonemize_prepared      | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| en-us/en-gb       | `tests/test_en_lexicon.py`                        | internal/helper         | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| en-us/en-gb       | `tests/test_en_misaki_contract.py`                | EnglishG2P              | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| en-us/en-gb       | `tests/test_en_normalizer.py`                     | internal/helper         | portable exact/predicate candidates (deferred; unreviewed)                | offline native or unclassified fixture     |
| en-us/en-gb       | `tests/test_en_subtokens.py`                      | EnglishG2P              | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| es-es             | `tests/test_es_g2p.py`                            | phonemize               | portable exact/predicate pilot + deferred exact                           | offline native (es-es)                     |
| fr-fr             | `tests/test_fr_g2p.py`                            | get_g2p                 | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| he                | `tests/test_he_g2p.py`                            | phonemize               | portable exact/predicate candidates (deferred; unreviewed)                | offline native or unclassified fixture     |
| hi-in             | `tests/test_hi_espeak_integration.py`             | phonemize_prepared      | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| hi-in             | `tests/test_hi_g2p.py`                            | phonemize               | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| hi-in             | `tests/test_hi_model_profile.py`                  | internal/helper         | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| it-it             | `tests/test_it_g2p.py`                            | phonemize               | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| ja-jp             | `tests/test_ja_benchmarks.py`                     | FakeJapaneseG2P         | Python-only contract / helper / benchmark                                 | mocks or optional/external resource        |
| ja-jp             | `tests/test_ja_g2p.py`                            | phonemize               | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| kk                | `tests/test_kk_g2p.py`                            | phonemize               | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| kk                | `tests/test_kk_model_profile.py`                  | internal/helper         | portable exact/predicate candidates (deferred; unreviewed)                | offline native or unclassified fixture     |
| ko-kr             | `tests/test_ko_contract.py`                       | phonemize               | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| ko-kr             | `tests/test_ko_differential.py`                   | internal/helper         | Python-only contract / helper / benchmark                                 | offline helper or mock                     |
| ko-kr             | `tests/test_ko_g2p.py`                            | phonemize_to_result     | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| ko-kr             | `tests/test_ko_spokenform.py`                     | phonemize               | portable exact/predicate candidates (deferred; unreviewed)                | offline native or unclassified fixture     |
| multi             | `tests/test_multilang.py`                         | phonemize               | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| pt-br/pt-pt       | `tests/test_pt_g2p.py`                            | phonemize               | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| ru-ru             | `tests/test_ru_factory.py`                        | get_g2p                 | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| ru-ru             | `tests/test_ru_g2p.py`                            | get_g2p                 | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| ru-ru             | `tests/test_ru_model_profile.py`                  | internal/helper         | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| ru-ru             | `tests/test_ru_offline.py`                        | internal/helper         | portable exact/predicate candidates (deferred; unreviewed)                | offline native or unclassified fixture     |
| ru-ru             | `tests/test_ru_vocab.py`                          | internal/helper         | portable exact/predicate candidates (deferred; unreviewed)                | offline native or unclassified fixture     |
| sv-se             | `tests/test_sv_benchmark_helpers.py`              | internal/helper         | Python-only contract / helper / benchmark                                 | offline helper or mock                     |
| sv-se             | `tests/test_sv_g2p.py`                            | phonemize               | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| sv-se             | `tests/test_sv_rules.py`                          | internal/helper         | Python-only contract / helper / benchmark                                 | offline helper or mock                     |
| th-th             | `tests/test_th_g2p.py`                            | get_g2p                 | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| th-th             | `tests/test_th_model_profile.py`                  | internal/helper         | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| th-th             | `tests/test_th_normalizer.py`                     | internal/helper         | portable exact/predicate candidates (deferred; unreviewed)                | offline native or unclassified fixture     |
| th-th             | `tests/test_th_prepared_input.py`                 | ThaiG2P                 | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| vi-vn             | `tests/test_vi_g2p.py`                            | phonemize               | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| vi-vn             | `tests/test_vi_phonology.py`                      | internal/helper         | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| vi-vn             | `tests/test_vi_syllable.py`                       | internal/helper         | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| vi-vn             | `tests/test_vi_unicode.py`                        | internal/helper         | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |
| zh/ja-jp          | `tests/test_cjk_prepared_input.py`                | ChineseG2P              | portable exact/predicate candidates (deferred review) + Python-only/mocks | mocked/isolated or external resource gated |

## Retained and deferred policy

All original Python tests remain present; the pilot is additive. No source assertion was
deleted. Only `test_es_g2p.py` supplies pilot cases; its remaining
dialect/stress/constructor-option and structural tests stay in Python. Tests marked
`integration`, `spacy`, `espeak`, `resource_heavy`, reference/external gates, and all
mocked tests remain responsible for their contracts. Mocked outputs are not eligible for
linguistic fixtures without independent evidence.

English `unlived`, dictionary-backed cases, lexical/backend profiles, file-level
maturity overrides, routing/annotations/overrides/model IDs, and AST output-literal
enforcement are deferred follow-ups.
