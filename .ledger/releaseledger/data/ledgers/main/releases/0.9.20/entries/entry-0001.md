---
schema_version: 2
object_type: release_entry
versioning:
  schema_version: 1
  revision: 1
entry_id: entry-0001
release_version: 0.9.20
kind: changed
summary:
  Changed US English expanded lookup to layer generated entries over Gold and report
  resolution provenance
status: accepted
audience: null
scopes: []
source_refs:
  - git:23b0381755e375f3e0c7dc5de88248f3707ab72e
paths:
  - kokorog2p/en/lexicon.py
  - kokorog2p/lexicons/runtime.py
  - docs/en-us-gold-expanded-v2.md
issues: []
prs:
  - github:pr-5
sources: []
contributors: []
breaking: true
internal: false
order: 1
---

The existing combined v1 expanded asset is incompatible with this runtime. The required
layered v2 asset is not yet published; use a compatible earlier consumer until it is
available, or select the Gold baseline explicitly.
