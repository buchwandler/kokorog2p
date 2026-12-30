# English Kokoro frontend provenance

## Reference

The English realization contract is based on `hexgrad/misaki`, specifically
`misaki/en.py` at commit `fba1236595f2d2bf21d414ba6e57d25256afada3`, package version
`0.9.4`, frontend `misaki.en.G2P`.

The pinned implementation is the compatibility oracle for model-facing English phoneme
behavior. The reference package is used only by isolated benchmark and review tooling.
KokoroG2P does not import Misaki at runtime.

## Ported semantic areas

- POS parent selectors and tagged heteronym selection.
- Context-sensitive function words and right-to-left future-vowel/future-to state.
- Capitalization-derived stress.
- Proper-noun and letter-name spelling.
- Productive `-s`, `-ed`, and `-ing` morphology.
- Unicode-aware lexical subtokenization and grouped resolution.
- Compound stress balancing.
- Legacy English frontend finalization.

The realization order is:

```text
selected source value
    -> source codec
    -> lexical and morphological realization
    -> subtoken/compound stress resolution
    -> profile finalization
    -> Kokoro inventory validation
```

The latest public `en-us:gold-expanded` release is `data-2026.12.24`, an immutable
combined v1 artifact. Its release sidecar describes the v1 LexHint inventory and
generated eSpeak values; that release's metadata and approvals do not transfer to a v2
build.

Task-0026 continues the v2 generated-only candidate under the same future public ID,
layered over a separately installed `en-us:gold` baseline. LexHint supplies spelling
inventory only; generated additions use pinned eSpeak-NG and the KokoroG2P converter.
The full audit and deterministic review packet are candidate-bound. The packet remains
unreviewed; 253 selected audio clips have been rendered, but listening, licensing and
publication approvals have not run. In v2, `unlived` is an owner-confirmed lexical-token
exception, not an approved generated pronunciation. Its short /ɪ/ pronunciation applies
in standalone and sentence contexts, without overriding an exact baseline entry.

The v2 sidecar is gzip JSONL and binds to the generated asset hash. KokoroG2P result
metadata identifies the lookup layer and source, while the full per-entry sidecar record
remains a dataset artifact rather than an application-facing lookup API. Ordinary lookup
fails explicitly for an old combined v1 asset when used with the v2-aware consumer.

The data build records KokoroG2P 0.9.17 wheel SHA-256
`8f0352a3df400b32a83c63ffcc0e204fdb406195c785667f162907a26bc75189` and eSpeak-NG
1.52.0.1, revision `724808c`, voice `en-us`, with library and data-tree hashes in the
release manifest. The producer's strict IPA preflight leaves known lossy inputs
unresolved instead of accepting the codec's length-mark, allophone, or modifier folding
as faithful conversion. Since the stored asset is already `kokoro-v1`, the consumer
validates and passes its selected value through without running IPA conversion a second
time.

`en-us:gold` remains available for explicit legacy selection. Its logical asset
represents the legacy gold and silver data after the G2Lex transform, including case
aliases and gold precedence. Those dataset semantics belong to the G2Lex data layer and
are not reconstructed in KokoroG2P.

`en-us:lexhint` stores IPA values and uses the same realization path after the English
IPA-to-Kokoro codec. The source encoding is data metadata, not a second English
frontend.

## Intentional differences

KokoroG2P intentionally differs from the reference architecture in these areas:

- No runtime Misaki dependency.
- External G2Lex resources with lazy shared leases.
- Lexphon-owned fallback providers.
- KokoroG2P's public `GToken` and debug/provenance model.
- Prepared-text APIs keep written-to-spoken semantic expansion outside the core.
- Consolidated gold/silver data is selected by the G2Lex transform.

These differences are allowed only when they do not change the model-facing English
realization contract. Any retained phoneme difference must be recorded in a regression
test and explained here.

## Compatibility profile

The initial internal profile is `hexgrad-misaki-v1`. It enables compound stress
resolution and uses the legacy finalization rewrites:

```text
ɾ -> T
ʔ -> t
```

The profile is deliberately separate from KokoroG2P's public target-model `version`
field. A target model version and a frontend compatibility version are independent
concepts.

## Contract corpus

`benchmarks/reference/data/en_us_misaki_contract_v1.json` is the maintained review
corpus. It covers tagged entries, function words, capitalization, morphology, compounds,
punctuation context boundaries, proper-noun spelling, compound stress, and generated
flap/glottal finalization. Cases are compared to the pinned reference with stage-aware
diagnostics when the reference environment is available.
