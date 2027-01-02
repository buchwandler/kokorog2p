from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from types import MappingProxyType, SimpleNamespace
from typing import Any

import pytest

from conformance.tooling import adapter
from conformance.tooling.adapter import (
    ResourceUnavailableError,
    assert_conforms,
    conformance_failures,
    execute_case,
    predicate_failures,
    verify_profile_resources,
)
from conformance.tooling.validate import CaseRecord

ROOT = Path(__file__).resolve().parents[1]

CORE_PROFILE = MappingProxyType(
    {
        "kind": "core",
        "description": "offline core",
        "backend": "kokorog2p",
        "resources": (),
        "options": MappingProxyType(
            {
                "lexicons": (),
                "backend": "kokorog2p",
                "use_espeak_fallback": False,
                "use_goruut_fallback": False,
                "use_spacy": False,
                "use_cli": False,
                "use_normalizer_rules": True,
                "strict_stress": False,
                "return_ids": False,
                "return_phonemes": True,
            }
        ),
    }
)


def make_case(
    *,
    input_text: str = "hola",
    locale: str = "es-es",
    config: dict[str, Any] | None = None,
    outputs: list[str] | None = None,
    predicates: list[dict[str, str]] | None = None,
    case_id: str = "es-adapter",
    profile_definition: Any = CORE_PROFILE,
    profile: str = "core",
) -> CaseRecord:
    values: dict[str, Any] = {
        "id": case_id,
        "locale": locale,
        "operation": "phonemize_prepared",
        "input": input_text,
        "resource_profile": profile,
        "config": config or {},
    }
    if outputs is not None:
        values["outputs"] = tuple(outputs)
    if predicates is not None:
        values["predicates"] = tuple(MappingProxyType(item) for item in predicates)
    return CaseRecord(
        id=case_id,
        source="conformance/cases/es-es/adapter.toml",
        locale=locale,
        maturity="stable",
        values=MappingProxyType(values),
        index=3,
        profile=profile,
        profile_definition=profile_definition,
    )


def test_execute_case_passes_only_explicit_public_api_options(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: dict[str, Any] = {}

    def fake_phonemize_prepared(text: str, **kwargs: Any) -> Any:
        calls["text"] = text
        calls["kwargs"] = kwargs
        return SimpleNamespace(phonemes="ola")

    monkeypatch.setattr(adapter, "phonemize_prepared", fake_phonemize_prepared)
    case = make_case(config={"use_normalizer_rules": False, "strict_stress": True})
    assert execute_case(case) == "ola"
    assert calls == {
        "text": "hola",
        "kwargs": {
            "language": "es-es",
            "lexicons": (),
            "backend": "kokorog2p",
            "use_espeak_fallback": False,
            "use_goruut_fallback": False,
            "use_spacy": False,
            "use_cli": False,
            "use_normalizer_rules": False,
            "strict_stress": True,
            "return_ids": False,
            "return_phonemes": True,
        },
    }


def test_runtime_exception_is_not_swallowed(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: object, **kwargs: object) -> object:
        raise LookupError("runtime failure")

    monkeypatch.setattr(adapter, "phonemize_prepared", fail)
    with pytest.raises(
        RuntimeError, match="es-adapter.*LookupError: runtime failure"
    ) as error:
        execute_case(make_case())
    assert isinstance(error.value.__cause__, LookupError)


def test_non_string_public_output_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        adapter,
        "phonemize_prepared",
        lambda *args, **kwargs: SimpleNamespace(phonemes=3),
    )
    with pytest.raises(TypeError, match="non-string phonemes 3"):
        execute_case(make_case())


def test_adapter_rejects_unknown_or_incompatible_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        adapter,
        "phonemize_prepared",
        lambda *args, **kwargs: SimpleNamespace(phonemes="ola"),
    )
    with pytest.raises(ValueError, match="unsupported config fields"):
        execute_case(make_case(config={"use_espeak_fallback": True}))
    with pytest.raises(ValueError, match="unsupported config fields"):
        execute_case(make_case(config={"callback": "anything"}))
    with pytest.raises(TypeError, match="expected boolean"):
        execute_case(make_case(config={"use_normalizer_rules": 1}))

    bad_profile = MappingProxyType(
        {
            **dict(CORE_PROFILE),
            "options": MappingProxyType(
                {**dict(CORE_PROFILE["options"]), "arbitrary": True}
            ),
        }
    )
    with pytest.raises(ValueError, match="unsupported options"):
        execute_case(make_case(profile_definition=bad_profile))
    missing_profile = MappingProxyType(
        {
            **dict(CORE_PROFILE),
            "options": MappingProxyType({"backend": "kokorog2p", "lexicons": ()}),
        }
    )
    with pytest.raises(ValueError, match="missing explicit options"):
        execute_case(make_case(profile_definition=missing_profile))


@pytest.mark.parametrize(
    ("kind", "value", "positive", "negative"),
    [
        ("prefix", "ol", "olá", "hola"),
        ("suffix", "á", "olá", "ola"),
        ("contains", "ol", "hola", "adios"),
        ("not_contains", "bad", "good", "bad result"),
        ("not_equals", "bad", "good", "bad"),
        ("not_equals", "", "nonempty", ""),
    ],
)
def test_string_predicates_are_exact_and_conjunctive(
    kind: str, value: str, positive: str, negative: str
) -> None:
    predicate = [{"kind": kind, "value": value}]
    assert predicate_failures(positive, predicate) == ()
    assert predicate_failures(negative, predicate)


def test_nfc_predicate_does_not_normalize_output() -> None:
    composed = "caf\u00e9"
    decomposed = "cafe\u0301"
    assert predicate_failures(composed, [{"kind": "nfc"}]) == ()
    assert predicate_failures(decomposed, [{"kind": "nfc"}])
    assert predicate_failures(composed, [{"kind": "nfc", "value": ""}])
    assert decomposed == "cafe\u0301"


def test_exact_alternatives_and_predicates_are_conjunctive() -> None:
    case = make_case(
        outputs=["actual", "alternate"],
        predicates=[{"kind": "contains", "value": "missing"}],
    )
    failures = conformance_failures(case, "actual")
    assert len(failures) == 1
    assert "missing" in failures[0]
    assert conformance_failures(case, "alternate")
    assert conformance_failures(make_case(outputs=["actual"]), "actual") == ()


def test_exact_mismatch_distinguishes_whitespace_stress_and_combining_chars(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_phonemize_prepared(text: str, **kwargs: Any) -> Any:
        return SimpleNamespace(phonemes="a  b")

    monkeypatch.setattr(adapter, "phonemize_prepared", fake_phonemize_prepared)
    case = make_case(input_text="a b", outputs=["a b"])
    with pytest.raises(AssertionError) as error:
        assert_conforms(case)
    message = str(error.value)
    assert "es-adapter" in message
    assert "conformance/cases/es-es/adapter.toml" in message
    assert "index=3" in message
    assert "profile='core'" in message
    assert "input='a b'" in message
    assert "visible actual='a··b'" in message
    assert "index 2" in message
    assert "U+0020" in message
    assert "accepted outputs=['a b']" in message

    decomposed = "cafe\u0301"
    case = make_case(
        outputs=[decomposed],
        predicates=[{"kind": "nfc"}],
    )
    assert conformance_failures(case, decomposed)
    assert conformance_failures(case, "caf\u00e9")


def test_predicate_failure_diagnostic_lists_each_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        adapter,
        "phonemize_prepared",
        lambda *args, **kwargs: SimpleNamespace(phonemes="ola"),
    )
    case = make_case(
        predicates=[
            {"kind": "prefix", "value": "x"},
            {"kind": "suffix", "value": "z"},
            {"kind": "not_equals", "value": "ola"},
        ]
    )
    with pytest.raises(AssertionError) as error:
        assert_conforms(case)
    message = str(error.value)
    assert "predicate" in message
    assert "prefix" in message and "suffix" in message and "not_equals" in message


def test_empty_input_and_output_are_supported(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    def fake_phonemize_prepared(text: str, **kwargs: Any) -> Any:
        seen["text"] = text
        return SimpleNamespace(phonemes="")

    monkeypatch.setattr(adapter, "phonemize_prepared", fake_phonemize_prepared)
    case = make_case(input_text="", outputs=[""])
    assert_conforms(case)
    assert seen["text"] == ""


def test_missing_selected_resource_fails_clearly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called = False

    def fake_phonemize_prepared(*args: object, **kwargs: object) -> object:
        nonlocal called
        called = True
        return SimpleNamespace(phonemes="ola")

    monkeypatch.setattr(adapter, "phonemize_prepared", fake_phonemize_prepared)
    profile = MappingProxyType(
        {
            **dict(CORE_PROFILE),
            "kind": "lexical",
            "resources": (MappingProxyType({"id": "definitely-missing:asset"}),),
        }
    )
    with pytest.raises(ResourceUnavailableError, match="definitely-missing:asset"):
        execute_case(make_case(profile_definition=profile, profile="lexical"))
    assert not called


def test_resource_release_and_digest_mismatches_fail_clearly(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import hashlib

    asset = tmp_path / "asset.g2lex"
    asset.write_bytes(b"installed-asset")
    asset_digest = hashlib.sha256(asset.read_bytes()).hexdigest()

    class FakeStore:
        def metadata(self, resource_id: str) -> dict[str, str]:
            assert resource_id == "en-us:gold"
            return {
                "release_tag": "2026.12.20",
                "data_version": "2026.12.20",
                "logical_sha256": "a" * 64,
                "asset_sha256": asset_digest,
            }

        def path(self, resource_id: str) -> Path:
            assert resource_id == "en-us:gold"
            return asset

    import lexphon

    monkeypatch.setattr(lexphon, "DataStore", FakeStore)
    profile = MappingProxyType(
        {
            "resources": (
                MappingProxyType(
                    {
                        "id": "en-us:gold",
                        "release": "2026.12.20",
                        "digest": "a" * 64,
                    }
                ),
            )
        }
    )
    verify_profile_resources(profile, "lexical")

    wrong_release = MappingProxyType(
        {"resources": (MappingProxyType({"id": "en-us:gold", "release": "1999"}),)}
    )
    with pytest.raises(ResourceUnavailableError, match="release '1999'"):
        verify_profile_resources(wrong_release, "lexical")
    wrong_digest = MappingProxyType(
        {"resources": (MappingProxyType({"id": "en-us:gold", "digest": "c" * 64}),)}
    )
    with pytest.raises(ResourceUnavailableError, match="digest"):
        verify_profile_resources(wrong_digest, "lexical")
    wrong_digest_type = MappingProxyType(
        {"resources": (MappingProxyType({"id": "en-us:gold", "digest": "A" * 64}),)}
    )
    with pytest.raises(TypeError, match="64 lowercase hexadecimal"):
        verify_profile_resources(wrong_digest_type, "lexical")
    asset.unlink()
    with pytest.raises(ResourceUnavailableError, match="bytes are missing"):
        verify_profile_resources(profile, "lexical")
    asset.write_bytes(b"corrupted-asset")
    with pytest.raises(ResourceUnavailableError, match="bytes are corrupt"):
        verify_profile_resources(profile, "lexical")


def test_execution_is_independent_of_case_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    outputs = {"hola": "ola", "casa": "kasa"}

    def fake_phonemize_prepared(text: str, **kwargs: Any) -> Any:
        return SimpleNamespace(phonemes=outputs[text])

    monkeypatch.setattr(adapter, "phonemize_prepared", fake_phonemize_prepared)
    cases = (
        make_case(input_text="hola", outputs=["ola"], case_id="es-hola"),
        make_case(input_text="casa", outputs=["kasa"], case_id="es-casa"),
    )
    forward = {case.id: execute_case(case) for case in cases}
    reverse = {case.id: execute_case(case) for case in reversed(cases)}
    assert forward == reverse


@pytest.mark.parametrize(
    "arguments",
    [
        ["--conformance-locale", "zz"],
        ["--conformance-locale", "en-us"],
        ["--conformance-profile", "missing"],
        ["--conformance-locale", ""],
    ],
)
def test_pytest_selector_errors_fail_collection(arguments: list[str]) -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "tests/test_conformance.py",
            "-q",
            *arguments,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    output = result.stdout + result.stderr
    assert any(
        phrase in output
        for phrase in (
            "unknown conformance locale",
            "unknown conformance profile",
            "no executable conformance cases",
            "invalid locale selector",
        )
    )


def test_pytest_locale_alias_and_profile_selectors_execute_stable_core() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "tests/test_conformance.py",
            "-q",
            "--conformance-locale",
            "spanish",
            "--conformance-profile",
            "core",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "49 passed" in result.stdout
    assert "es-basic-hola" in result.stdout or "49 passed" in result.stdout
