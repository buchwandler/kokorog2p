---
schema_version: 2
object_type: release_entry
versioning:
  schema_version: 1
  revision: 1
entry_id: entry-0001
release_version: 0.9.21
kind: fixed
summary:
  Fixed the reviewed US English pronunciation of unlived in sentence contexts while
  preserving exact baseline entries
status: accepted
audience: null
scopes: []
source_refs:
  - git:500d4db486c2c84bdf9396d23abc8b686c72400b
paths:
  - docs/en-us-gold-expanded-v2.md
  - docs/en/PROVENANCE.md
  - docs/lexicons.md
  - kokorog2p/en/lexicon.py
  - kokorog2p/lexicons/runtime.py
  - tests/test_en_gold_expanded_layers.py
  - tests/test_en_gold_expanded_release.py
  - tests/test_external_g2lex_runtime.py
issues: []
prs:
  - github:pr-6
sources:
  - git:500d4db486c2c84bdf9396d23abc8b686c72400b
contributors:
  - "@holgern"
  - "@buchwandler"
breaking: false
internal: false
order: 1
---
