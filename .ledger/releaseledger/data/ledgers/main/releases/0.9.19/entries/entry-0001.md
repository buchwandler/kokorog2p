---
schema_version: 2
object_type: release_entry
versioning:
  schema_version: 1
  revision: 2
entry_id: entry-0001
release_version: 0.9.19
kind: fixed
summary:
  Fixed pronunciation and subtoken metadata for English possessives on resolved compound
  words
status: accepted
audience: null
scopes: []
source_refs:
  - git:fa41ab17102b527a2923007ec66a22b8244f60fc
  - git:4b0a579ee981adfcbfb337468727ef8556f75daa
paths:
  - kokorog2p/en/g2p.py
  - kokorog2p/en/lexicon.py
  - tests/test_en_lexicon.py
  - tests/test_en_subtokens.py
  - tests/test_pipeline_api.py
issues: []
prs: []
sources:
  - git:fa41ab17102b527a2923007ec66a22b8244f60fc
contributors:
  - "@holgern"
breaking: false
internal: false
order: 1
---
