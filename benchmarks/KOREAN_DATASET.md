# Korean benchmark dataset

`benchmarks/data/ko_synthetic.json` is a checked-in 100-sentence Korean fixture
containing hand-crafted and CHILDES-derived examples. The benchmark compares meaningful
Korean configurations of the vendored g2pkc-compatible frontend.

## Run

```bash
python benchmarks/benchmark_ko_comparison.py
python benchmarks/benchmark_ko_comparison.py --config "Korean G2P"
python benchmarks/benchmark_ko_comparison.py --config "Korean G2P (morphology auto)"
python benchmarks/benchmark_ko_comparison.py --output results.json
```

The `Korean G2P` configuration runs with morphology off. The auto configuration uses a
supported Korean morphology backend when installed and otherwise falls back with an
actionable warning. Espeak is not a Korean comparison backend.

## Metrics

The script reports exact fixture agreement, sentences per second, total timing, and
unique output characters. The fixture is a regression and performance reference, not a
native-speaker-reviewed pronunciation gold corpus. Results are environment-dependent and
must not be presented as universal accuracy claims.

The default output uses the Kokoro 82M v1.0 model alphabet and the `jf_alpha` Japanese
voice metadata. Use `output="ipa"` or `output="jamo"` in direct API calls when
inspecting linguistic or intermediate representations.

## Alternative backends

Optional differential comparisons run separately from the runtime default:

```bash
python benchmarks/benchmark_ko_differential.py --json
```

The report executes the vendored g2pkc snapshot, upstream g2pK, KSS with MeCab and
Pecab, ko-speech-tools, and the local G2P with mecab-ko morphology when their
packages are available. It records Python and package versions, the source revision,
local and canonical source rule-table checksums, per-category agreement, case-level
differences, and any reviewed intentional divergences listed in
`benchmarks/data/ko_differential.json`. The canonical source checksum accounts for the
upstream CRLF line endings and missing final newline. Unclassified differences remain
visible and do not cause the benchmark to select a backend or claim parity. `mecab-ko`
is a morphology adapter for the local G2P, not an independent pronunciation engine.
