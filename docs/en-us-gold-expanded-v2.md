# US English expanded lexicon, layered v2

The future `en-us:gold-expanded` v2 asset retains the public ID but contains generated
entries only. Runtime requires the separately installed `en-us:gold` baseline, validates
its contracted logical identity, and resolves its exact entries and morphology before
consulting generated entries. The baseline's data-version label need not match the
candidate's.

Lookup precedence is explicit user overrides and source order, matching reviewed
exception, original gold exact/morphology resolution, generated-only entries, then
existing fallback. The `unlived` exception applies to one lexical token after consumer
tokenization, whether standalone or in sentence context. It never overrides an exact
baseline entry. Result metadata distinguishes exception, baseline exact, baseline
morphology, generated-layer and fallback resolution.

The manifest binds contract v2, the generated asset, baseline identity,
reviewed-exception payload, required pronunciation-provenance sidecar, `kokoro-v1`
encoding and minimum consumer version `0.9.21`. Missing or mismatched companions, stale
baseline identity, tampering, unsupported contracts and older consumers fail explicitly.
The previous combined v1 asset is not a compatibility layer for this runtime.

While the published asset remains v1, CI runs the layered-contract and legacy-rejection
tests and reports the full suite as NOT RUN. The broad suite uses the default public ID
and cannot run against a combined v1 asset without violating the fail-closed contract.
Once the paired v2 data release is installed, CI runs the full suite and quick reference
check. The public `data-2026.12.24` artifact remains immutable. The task-0026 v2
candidate is not published: its quality packet is unreviewed, the 253 selected audio
clips are rendered but listening has not run, and licensing and owner-publication gates
remain pending. A separate `CD52` model-validity rejection remains unresolved and is not
included in the stratified review packet. Do not install a candidate as released data.
The producer repository contains the matching layered-contract, migration and
release-gate documents under `docs/en-us-gold-expansion/`.
