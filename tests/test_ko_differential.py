from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

from benchmarks import benchmark_ko_differential as benchmark


def test_local_frontend_and_vendored_snapshot_match_fixture():
    data = benchmark.load_cases()
    report = benchmark.build_report(data)

    assert report["local"]["matches"] == len(data["cases"])
    assert report["g2pkc_snapshot"]["matches"] == len(data["cases"])
    assert report["metadata"]["table_matches_snapshot"] is True
    assert report["metadata"]["baseline_revision"] == benchmark.SNAPSHOT_REVISION


def test_kss_adapters_execute_requested_morphology_backend(monkeypatch):
    calls = []

    class Kss:
        def __init__(self, module_name):
            assert module_name == "g2p"

        def __call__(self, text, **kwargs):
            calls.append((text, kwargs))
            return text

    monkeypatch.setitem(sys.modules, "kss", SimpleNamespace(Kss=Kss))
    monkeypatch.setitem(sys.modules, "pecab", SimpleNamespace())

    assert benchmark._kss_adapter("mecab")("학교") == "학교"
    assert benchmark._kss_adapter("pecab")("국밥") == "국밥"
    assert [call[1]["backend"] for call in calls] == ["mecab", "pecab"]
    assert all(call[1]["num_workers"] == 1 for call in calls)
    assert all(call[1]["to_syllable"] is True for call in calls)


def test_upstream_and_ko_speech_adapters_are_callable(monkeypatch):
    seen = []

    class UpstreamG2p:
        def __call__(self, text, **kwargs):
            seen.append(kwargs)
            return text

    class SpeechG2p:
        def __call__(self, text):
            return text

    monkeypatch.setitem(sys.modules, "g2pk", SimpleNamespace(G2p=UpstreamG2p))
    monkeypatch.setitem(
        sys.modules,
        "ko_speech_tools",
        SimpleNamespace(G2p=SpeechG2p),
    )

    assert benchmark._upstream_g2pk_adapter()("학교") == "학교"
    assert benchmark._ko_speech_tools_adapter()("국밥") == "국밥"
    assert seen == [{"to_syl": True}]


def test_mecab_ko_adapter_uses_local_phonology_pipeline(monkeypatch):
    class Tagger:
        def parse(self, text):
            return f"{text}{chr(9)}NNG,*,F,{text},*,*,*,*{chr(10)}EOS"

    monkeypatch.setitem(sys.modules, "mecab_ko", SimpleNamespace(Tagger=Tagger))

    assert benchmark._mecab_ko_adapter()("학교") == "학꾜"


def test_backend_divergence_is_recorded_as_intentional():
    cases = [
        {
            "id": "fixture",
            "category": "number",
            "source": "12개",
            "expected_jamo": "열두개",
        }
    ]
    result = benchmark._evaluate(
        "sample-backend",
        lambda: lambda text: "십이개",
        (),
        cases,
        {"fixture": "열두개"},
        {
            ("sample-backend", "fixture"): (
                "This backend uses Sino-Korean number reading."
            )
        },
    )

    assert result["matches"] == 0
    assert result["divergences"] == [
        {
            "case_id": "fixture",
            "category": "number",
            "expected": "열두개",
            "actual": "십이개",
            "intentional": True,
            "reason": "This backend uses Sino-Korean number reading.",
        }
    ]
    assert result["case_results"][0]["intentional_divergence"]


def test_cli_reports_schema_and_version_metadata(tmp_path):
    script = Path(benchmark.__file__).resolve()
    completed = subprocess.run(
        [sys.executable, str(script), "--json"],
        cwd=tmp_path,
        check=True,
        env={**os.environ, "PYTHONIOENCODING": "ascii"},
        capture_output=True,
        text=True,
    )
    report = json.loads(completed.stdout)

    assert report["schema_version"] == "2.0"
    assert report["metadata"]["python_version"]
    assert report["metadata"]["baseline_revision"] == benchmark.SNAPSHOT_REVISION
    assert (
        report["metadata"]["canonical_source_table_sha256"]
        == benchmark.SNAPSHOT_TABLE_SHA256
    )
    for backend in report["optional_backends"].values():
        assert isinstance(backend["versions"], dict)
        assert backend["status"] in {"available", "unavailable", "partial", "error"}
