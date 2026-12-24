---
schema_version: 2
object_type: release_entry
versioning:
  schema_version: 1
  revision: 1
entry_id: entry-0001
release_version: 0.9.18
kind: added
summary:
  Added Korean pronunciation handling for idioms, numerals and Latin text using
  explicitly provisioned CMUdict
status: accepted
audience: null
scopes: []
source_refs:
  - git:eacd93d9cf97e66f2b61a4d53ddacb9ab1c7552f
paths:
  - README.md
  - benchmarks/KOREAN_DATASET.md
  - benchmarks/benchmark_ko_differential.py
  - benchmarks/data/ko_differential.json
  - docs/api/korean.md
  - docs/index.md
  - docs/installation.md
  - docs/languages.md
  - kokorog2p/ko/README.md
  - kokorog2p/ko/data/idioms.py
  - kokorog2p/ko/english.py
  - kokorog2p/ko/g2p.py
  - kokorog2p/ko/g2pk.py
  - kokorog2p/ko/numerals.py
  - tests/test_ko_contract.py
  - tests/test_ko_differential.py
  - tests/test_ko_g2p.py
  - tests/test_ko_spokenform.py
issues: []
prs: []
sources:
  - git:eacd93d9cf97e66f2b61a4d53ddacb9ab1c7552f
contributors:
  - "@holgern"
breaking: false
internal: false
order: 1
---
