#!/usr/bin/env python3
"""Compare isolated Korean G2P backends against the vendored g2pkc snapshot.

Optional packages are imported only by their adapter. Missing or broken optional
backends are reported without changing the project's runtime default.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import platform
import sys
from collections.abc import Callable
from importlib import metadata
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATA = Path(__file__).parent / "data" / "ko_differential.json"
TABLE = ROOT / "kokorog2p" / "ko" / "data" / "table.csv"
SNAPSHOT_REVISION = "a895e5bff1d7a22dff2f2d32dafb7c4c4e0ee4b7"
SNAPSHOT_TABLE_SHA256 = (
    "61aca8535fd75f16ca71df59bc5eeab625073edfd50732fda3f12b30ccade31f"
)
OUTPUT_SCHEMA_VERSION = "2.0"
Adapter = Callable[[str], str]


def load_cases() -> dict[str, Any]:
    return json.loads(DATA.read_text(encoding="utf-8"))


def _validate_data(data: dict[str, Any]) -> None:
    if data.get("schema_version") != "1.0":
        raise ValueError("unsupported Korean differential fixture schema")
    if not isinstance(data.get("cases"), list) or not data["cases"]:
        raise ValueError("Korean differential fixture must contain cases")
    if any(not isinstance(case, dict) for case in data["cases"]):
        raise ValueError("every differential case must be an object")
    case_ids = [case.get("id") for case in data["cases"]]
    if any(not isinstance(case_id, str) or not case_id for case_id in case_ids):
        raise ValueError("every differential case needs a non-empty id")
    if len(case_ids) != len(set(case_ids)):
        raise ValueError("Korean differential case ids must be unique")
    if any(
        not all(
            isinstance(case.get(key), str)
            for key in ("category", "source", "expected_jamo")
        )
        for case in data["cases"]
    ):
        raise ValueError(
            "every differential case needs category, source, and expected_jamo"
        )
    divergences = data.get("intentional_divergences", [])
    if not isinstance(divergences, list):
        raise ValueError("intentional_divergences must be a list")
    known_backends = {"local-g2pkc", "g2pkc-snapshot", *_adapter_specs()}
    for divergence in divergences:
        if not isinstance(divergence, dict):
            raise ValueError("intentional divergence entries must be objects")
        if not all(
            isinstance(divergence.get(key), str) and divergence[key]
            for key in ("backend", "case_id", "reason")
        ):
            raise ValueError(
                "intentional divergences need backend, case_id, and reason"
            )
        if divergence["backend"] not in known_backends:
            raise ValueError(
                f"unknown intentional-divergence backend: {divergence['backend']}"
            )
        if divergence["case_id"] not in case_ids:
            raise ValueError(
                f"unknown intentional-divergence case: {divergence['case_id']}"
            )


def local_g2pkc(text: str) -> str:
    from kokorog2p.ko import KoreanG2P

    converter = KoreanG2P(
        morphology="off", output="jamo", to_syl=True, lexicons=()
    )
    return converter.phonemize(text)


def _g2pkc_snapshot_adapter() -> Adapter:
    from kokorog2p.ko.g2pk import G2p

    converter = G2p(morphology="off")
    return lambda text: converter(text, to_syl=True, use_dict=False)


def _upstream_g2pk_adapter() -> Adapter:
    module = importlib.import_module("g2pk")
    converter = module.G2p()
    return lambda text: converter(text, to_syl=True)


def _kss_adapter(morphology_backend: str) -> Adapter:
    module = importlib.import_module("kss")
    if morphology_backend == "pecab":
        importlib.import_module("pecab")
    converter = module.Kss("g2p")

    def run(text: str) -> str:
        return converter(
            text,
            descriptive=False,
            group_vowels=False,
            to_syllable=True,
            convert_english_to_hangul_phonemes=True,
            convert_numbers_to_hangul_phonemes=True,
            num_workers=1,
            backend=morphology_backend,
            verbose=False,
        )

    return run


def _ko_speech_tools_adapter() -> Adapter:
    module = importlib.import_module("ko_speech_tools")
    converter = module.G2p()
    return converter


def _mecab_ko_adapter() -> Adapter:
    importlib.import_module("mecab_ko")
    from kokorog2p.ko import KoreanG2P

    converter = KoreanG2P(
        morphology="required",
        morphology_backend="mecab-ko",
        output="jamo",
        to_syl=True,
        lexicons=(),
    )
    return converter.phonemize


def _version(distribution: str) -> str | None:
    try:
        return metadata.version(distribution)
    except metadata.PackageNotFoundError:
        return None


def _adapter_specs() -> dict[str, tuple[Callable[[], Adapter], tuple[str, ...]]]:
    return {
        "upstream-g2pK": (
            _upstream_g2pk_adapter,
            ("g2pk", "python-mecab-ko", "nltk"),
        ),
        "KSS-mecab": (
            lambda: _kss_adapter("mecab"),
            ("kss", "python-mecab-ko", "mecab-ko", "konlpy"),
        ),
        "KSS-pecab": (
            lambda: _kss_adapter("pecab"),
            ("kss", "pecab"),
        ),
        "ko-speech-tools": (
            _ko_speech_tools_adapter,
            ("ko-speech-tools", "mecab-ko"),
        ),
        # mecab-ko supplies morphology to the local G2P; it is not itself a G2P.
        "local-g2pkc+mecab-ko": (_mecab_ko_adapter, ("mecab-ko",)),
    }


def _divergence_annotations(data: dict[str, Any]) -> dict[tuple[str, str], str]:
    return {
        (item["backend"], item["case_id"]): item["reason"]
        for item in data.get("intentional_divergences", [])
    }


def _evaluate(
    name: str,
    factory: Callable[[], Adapter],
    distributions: tuple[str, ...],
    cases: list[dict[str, Any]],
    expected: dict[str, str],
    annotations: dict[tuple[str, str], str],
) -> dict[str, Any]:
    versions = {distribution: _version(distribution) for distribution in distributions}
    result: dict[str, Any] = {
        "backend": name,
        "versions": versions,
        "status": "available",
        "matches": 0,
        "total": len(cases),
        "exact_match_percent": 0.0,
        "categories": {},
        "case_results": [],
        "divergences": [],
        "errors": [],
    }
    try:
        converter = factory()
    except (ImportError, LookupError) as exc:
        result.update(status="unavailable", reason=f"{type(exc).__name__}: {exc}")
        return result
    except Exception as exc:
        result.update(status="error", reason=f"{type(exc).__name__}: {exc}")
        return result

    category_counts: dict[str, dict[str, int]] = {}
    for case in cases:
        case_id = case["id"]
        target = expected[case_id]
        category = case["category"]
        counts = category_counts.setdefault(category, {"matches": 0, "total": 0})
        counts["total"] += 1
        try:
            actual = converter(case["source"])
            if not isinstance(actual, str):
                raise TypeError(
                    f"backend returned {type(actual).__name__}, expected str"
                )
        except Exception as exc:
            result["errors"].append(
                {"case_id": case_id, "error": f"{type(exc).__name__}: {exc}"}
            )
            result["case_results"].append(
                {
                    "case_id": case_id,
                    "category": category,
                    "expected": target,
                    "status": "error",
                }
            )
            continue

        matched = actual == target
        if matched:
            counts["matches"] += 1
            result["matches"] += 1
        case_result = {
            "case_id": case_id,
            "category": category,
            "expected": target,
            "actual": actual,
            "status": "match" if matched else "divergence",
        }
        if not matched:
            reason = annotations.get((name, case_id))
            divergence = {
                "case_id": case_id,
                "category": category,
                "expected": target,
                "actual": actual,
                "intentional": reason is not None,
            }
            if reason is not None:
                divergence["reason"] = reason
                case_result["intentional_divergence"] = reason
            result["divergences"].append(divergence)
        result["case_results"].append(case_result)

    result["exact_match_percent"] = (
        result["matches"] / result["total"] * 100 if result["total"] else 0.0
    )
    result["categories"] = {
        category: {
            **counts,
            "exact_match_percent": counts["matches"] / counts["total"] * 100,
        }
        for category, counts in category_counts.items()
    }
    if result["errors"]:
        result["status"] = "partial" if result["matches"] else "error"
    return result


def compare_local(cases: list[dict[str, Any]]) -> dict[str, Any]:
    expected = {case["id"]: case["expected_jamo"] for case in cases}
    return _evaluate(
        "local-g2pkc",
        lambda: local_g2pkc,
        (),
        cases,
        expected,
        {},
    )


def build_report(data: dict[str, Any] | None = None) -> dict[str, Any]:
    data = load_cases() if data is None else data
    _validate_data(data)
    cases = data["cases"]
    expected = {case["id"]: case["expected_jamo"] for case in cases}
    annotations = _divergence_annotations(data)

    snapshot = _evaluate(
        "g2pkc-snapshot",
        _g2pkc_snapshot_adapter,
        (),
        cases,
        expected,
        annotations,
    )
    baseline_outputs = {
        item["case_id"]: item.get("actual", expected[item["case_id"]])
        for item in snapshot["case_results"]
    }
    backends = {}
    for name, (factory, distributions) in _adapter_specs().items():
        backends[name] = _evaluate(
            name, factory, distributions, cases, baseline_outputs, annotations
        )

    table_bytes = TABLE.read_bytes()
    local_table_sha256 = hashlib.sha256(table_bytes).hexdigest()
    canonical_source_bytes = table_bytes.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    if canonical_source_bytes.endswith(b"\n"):
        canonical_source_bytes = canonical_source_bytes[:-1]
    canonical_source_bytes = canonical_source_bytes.replace(b"\n", b"\r\n")
    canonical_source_sha256 = hashlib.sha256(canonical_source_bytes).hexdigest()
    return {
        "schema_version": OUTPUT_SCHEMA_VERSION,
        "metadata": {
            "python_version": platform.python_version(),
            "baseline_repository": "https://github.com/5Hyeons/StyleTTS2",
            "baseline_branch": "vocos",
            "baseline_revision": SNAPSHOT_REVISION,
            "local_table_sha256": local_table_sha256,
            "source_table_sha256": SNAPSHOT_TABLE_SHA256,
            "canonical_source_table_sha256": canonical_source_sha256,
            "table_matches_snapshot": canonical_source_sha256 == SNAPSHOT_TABLE_SHA256,
        },
        "local": compare_local(cases),
        "g2pkc_snapshot": snapshot,
        "optional_backends": backends,
        "intentional_divergences": [
            {"backend": name, **divergence}
            for name, result in backends.items()
            for divergence in result["divergences"]
            if divergence["intentional"]
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--json", action="store_true", help="Print machine-readable output"
    )
    args = parser.parse_args()

    result = build_report()
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(
            "Local g2pkc fixture agreement: "
            f"{result['local']['exact_match_percent']:.1f}%"
        )
        print(
            "Vendored g2pkc snapshot fixture agreement: "
            f"{result['g2pkc_snapshot']['exact_match_percent']:.1f}%"
        )
        for name, backend in result["optional_backends"].items():
            print(
                f"{name}: {backend['status']} "
                f"({backend.get('exact_match_percent', 0.0):.1f}% agreement)"
            )
        print(
            "Intentional divergences recorded: "
            f"{len(result['intentional_divergences'])}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
