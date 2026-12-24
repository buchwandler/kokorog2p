---
schema_version: 2
object_type: release_entry
versioning:
  schema_version: 1
  revision: 1
entry_id: entry-0002
release_version: 0.9.18
kind: changed
summary:
  Changed US English to default to the expanded Gold lexicon while retaining the
  original Gold asset as an explicit option
status: accepted
audience: null
scopes: []
source_refs:
  - git:41b52cca5ddadff2f0cd2fe774f527d135e6cdca
paths:
  - README.md
  - benchmarks/KOREAN_DATASET.md
  - benchmarks/benchmark_ko_differential.py
  - docs/advanced.md
  - docs/api/english.md
  - docs/api/korean.md
  - docs/en/PROVENANCE.md
  - docs/index.md
  - docs/installation.md
  - docs/languages.md
  - docs/lexicons.md
  - kokorog2p/en/lexicon.py
  - kokorog2p/ko/README.md
  - kokorog2p/ko/g2pk.py
  - kokorog2p/lexicons/registry.py
  - tests/test_en_gold_expanded_release.py
  - tests/test_en_lexicon.py
  - tests/test_ko_contract.py
  - tests/test_ko_differential.py
  - tests/test_ko_spokenform.py
  - tests/test_lexicon_registry.py
issues: []
prs: []
sources:
  - git:41b52cca5ddadff2f0cd2fe774f527d135e6cdca
contributors:
  - "@holgern"
breaking: false
internal: false
order: 2
---
