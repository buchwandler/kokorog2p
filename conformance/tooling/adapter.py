"""Execute portable KokoroG2P cases through the public prepared API."""

from __future__ import annotations

import unicodedata
from collections.abc import Mapping
from typing import Any

from kokorog2p import phonemize_prepared

from .validate import CONFIG_FIELDS, PROFILE_OPTION_FIELDS, CaseRecord


class ResourceUnavailableError(RuntimeError):
    """Raised when a selected execution profile requires unavailable assets."""


def _validate_profile_options(case: CaseRecord) -> dict[str, Any]:
    definition = case.profile_definition
    if not isinstance(definition, Mapping) or not definition:
        raise ValueError(
            f"case {case.id!r} has no manifest resource profile definition"
        )
    options = definition.get("options")
    if not isinstance(options, Mapping):
        raise TypeError(
            f"case {case.id!r} profile {case.profile!r} options must be an object"
        )
    unknown = sorted(set(options) - PROFILE_OPTION_FIELDS)
    if unknown:
        raise ValueError(
            f"case {case.id!r} profile {case.profile!r} has unsupported options "
            f"{unknown!r}"
        )
    missing = sorted(PROFILE_OPTION_FIELDS - set(options))
    if missing:
        raise ValueError(
            f"case {case.id!r} profile {case.profile!r} is missing explicit options "
            f"{missing!r}"
        )
    merged = dict(options)
    config = case.values.get("config", {})
    if not isinstance(config, Mapping):
        raise TypeError(f"case {case.id!r} config must be an object")
    unknown_config = sorted(set(config) - CONFIG_FIELDS)
    if unknown_config:
        raise ValueError(
            f"case {case.id!r} has unsupported config fields {unknown_config!r}"
        )
    for key, value in config.items():
        if type(value) is not bool:
            raise TypeError(
                f"case {case.id!r} config field {key!r} expected boolean, got {value!r}"
            )
    merged.update(config)
    if not isinstance(merged["backend"], str) or merged["backend"] not in {
        "kokorog2p",
        "espeak",
        "goruut",
    }:
        raise ValueError(
            f"case {case.id!r} profile has unsupported backend {merged['backend']!r}"
        )
    lexicons = merged["lexicons"]
    if not isinstance(lexicons, (list, tuple)) or not all(
        isinstance(item, str) and item for item in lexicons
    ):
        raise TypeError(
            f"case {case.id!r} profile lexicons must be an array of nonempty strings"
        )
    merged["lexicons"] = tuple(lexicons)
    for key in (
        "use_espeak_fallback",
        "use_goruut_fallback",
        "use_spacy",
        "use_cli",
        "use_normalizer_rules",
        "strict_stress",
        "return_ids",
        "return_phonemes",
    ):
        if type(merged[key]) is not bool:
            raise TypeError(
                f"case {case.id!r} profile option {key!r} expected boolean, "
                f"got {merged[key]!r}"
            )
    return merged


def _file_sha256(path: Any) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_profile_resources(
    profile: Mapping[str, Any], profile_name: str = "core"
) -> None:
    """Verify declared resource metadata and installed asset bytes without downloads."""
    resources = profile.get("resources", ())
    if not isinstance(resources, (list, tuple)):
        raise TypeError(
            f"conformance profile {profile_name!r} resources must be an array"
        )
    if not resources:
        return
    try:
        from lexphon import DataStore
    except ImportError as exc:
        resource_ids = [
            resource.get("id")
            for resource in resources
            if isinstance(resource, Mapping)
        ]
        raise ResourceUnavailableError(
            f"conformance profile {profile_name!r} requires resources "
            f"{resource_ids!r}, but Lexphon metadata support is unavailable: "
            f"{type(exc).__name__}: {exc}"
        ) from exc
    store = DataStore()
    for index, resource in enumerate(resources):
        if not isinstance(resource, Mapping):
            raise TypeError(
                f"conformance profile {profile_name!r} resources[{index}] "
                f"must be an object, got {resource!r}"
            )
        resource_id = resource.get("id")
        if not isinstance(resource_id, str) or not resource_id:
            raise TypeError(
                f"conformance profile {profile_name!r} resources[{index}].id "
                f"must be a nonempty string"
            )
        expected_release = resource.get("release")
        if expected_release is not None and (
            not isinstance(expected_release, str) or not expected_release
        ):
            raise TypeError(
                f"conformance profile {profile_name!r} resource {resource_id!r} "
                f"release must be a nonempty string, got {expected_release!r}"
            )
        expected_digest = resource.get("digest")
        if expected_digest is not None and (
            not isinstance(expected_digest, str)
            or len(expected_digest) != 64
            or any(character not in "0123456789abcdef" for character in expected_digest)
        ):
            raise TypeError(
                f"conformance profile {profile_name!r} resource {resource_id!r} "
                f"digest must be 64 lowercase hexadecimal characters, got "
                f"{expected_digest!r}"
            )
        try:
            metadata = store.metadata(resource_id)
        except Exception as exc:
            raise ResourceUnavailableError(
                f"conformance profile {profile_name!r} requires resource "
                f"{resource_id!r}, but it is not available in installed Lexphon "
                f"metadata: {type(exc).__name__}: {exc}"
            ) from exc
        if not isinstance(metadata, Mapping):
            raise ResourceUnavailableError(
                f"conformance profile {profile_name!r} resource {resource_id!r} "
                f"has invalid installed metadata {metadata!r}"
            )
        if expected_release is not None:
            installed_releases = {
                value
                for value in (
                    metadata.get("release_tag"),
                    metadata.get("data_version"),
                )
                if isinstance(value, str)
            }
            if expected_release not in installed_releases:
                raise ResourceUnavailableError(
                    f"conformance profile {profile_name!r} requires resource "
                    f"{resource_id!r} release {expected_release!r}, but installed "
                    f"metadata reports {sorted(installed_releases)!r}"
                )
        if expected_digest is not None:
            installed_digests = {
                value
                for value in (
                    metadata.get("logical_sha256"),
                    metadata.get("asset_sha256"),
                )
                if isinstance(value, str)
            }
            if expected_digest not in installed_digests:
                raise ResourceUnavailableError(
                    f"conformance profile {profile_name!r} requires resource "
                    f"{resource_id!r} digest {expected_digest!r}, but installed "
                    f"metadata reports {sorted(installed_digests)!r}"
                )
        try:
            asset_path = store.path(resource_id)
        except Exception as exc:
            raise ResourceUnavailableError(
                f"conformance profile {profile_name!r} requires resource "
                f"{resource_id!r}, but its installed bytes are unavailable: "
                f"{type(exc).__name__}: {exc}"
            ) from exc
        if not asset_path.is_file():
            raise ResourceUnavailableError(
                f"conformance profile {profile_name!r} resource {resource_id!r} "
                f"installed bytes are missing at {str(asset_path)!r}"
            )
        metadata_asset_digest = metadata.get("asset_sha256")
        if isinstance(metadata_asset_digest, str):
            actual_asset_digest = _file_sha256(asset_path)
            if actual_asset_digest != metadata_asset_digest:
                raise ResourceUnavailableError(
                    f"conformance profile {profile_name!r} resource {resource_id!r} "
                    f"installed bytes are corrupt: metadata asset_sha256 "
                    f"{metadata_asset_digest!r}, actual {actual_asset_digest!r}"
                )


def execute_case(case: CaseRecord) -> str:
    """Return public ``phonemize_prepared(...).phonemes`` for one case."""
    values = case.values
    if values["operation"] != "phonemize_prepared":
        raise ValueError(
            f"case {case.id!r} has unsupported operation {values['operation']!r}; "
            f"expected 'phonemize_prepared'"
        )
    options = _validate_profile_options(case)
    try:
        verify_profile_resources(case.profile_definition, case.profile)
    except ResourceUnavailableError as exc:
        raise ResourceUnavailableError(
            f"conformance case {case.id!r} locale={case.locale!r} "
            f"profile={case.profile!r}: {exc}"
        ) from exc
    try:
        result = phonemize_prepared(
            values["input"],
            language=case.locale,
            lexicons=options["lexicons"],
            backend=options["backend"],
            use_espeak_fallback=options["use_espeak_fallback"],
            use_goruut_fallback=options["use_goruut_fallback"],
            use_spacy=options["use_spacy"],
            use_cli=options["use_cli"],
            use_normalizer_rules=options["use_normalizer_rules"],
            strict_stress=options["strict_stress"],
            return_ids=options["return_ids"],
            return_phonemes=options["return_phonemes"],
        )
    except Exception as exc:
        raise RuntimeError(
            f"conformance case {case.id!r} from {case.source} raised "
            f"{type(exc).__name__}: {exc}"
        ) from exc
    actual = result.phonemes
    if not isinstance(actual, str):
        raise TypeError(
            f"conformance case {case.id!r} from {case.source} returned "
            f"non-string phonemes {actual!r}"
        )
    return actual


def _visible(text: str) -> str:
    visible: list[str] = []
    for character in text:
        if character == " ":
            visible.append("·")
        elif character == "\t":
            visible.append("⇥")
        elif character == "\n":
            visible.append("↵\n")
        elif character == "\r":
            visible.append("␍")
        elif character == "\u00a0":
            visible.append("⍽")
        else:
            visible.append(character)
    return "".join(visible)


def predicate_failures(actual: str, predicates: object) -> tuple[str, ...]:
    """Evaluate all predicates conjunctively without changing the output."""
    if predicates is None:
        return ()
    if not isinstance(predicates, (list, tuple)):
        return (f"invalid predicates container {predicates!r}",)
    failures: list[str] = []
    for predicate in predicates:
        if not isinstance(predicate, Mapping):
            failures.append(f"invalid predicate record {predicate!r}")
            continue
        kind = predicate.get("kind")
        value = predicate.get("value")
        if kind == "prefix":
            matches = isinstance(value, str) and actual.startswith(value)
        elif kind == "suffix":
            matches = isinstance(value, str) and actual.endswith(value)
        elif kind == "contains":
            matches = isinstance(value, str) and value in actual
        elif kind == "not_contains":
            matches = isinstance(value, str) and value not in actual
        elif kind == "not_equals":
            matches = isinstance(value, str) and actual != value
        elif kind == "nfc":
            matches = (
                unicodedata.normalize("NFC", actual) == actual
                and "value" not in predicate
            )
        else:
            matches = False
        if not matches:
            failures.append(
                f"predicate {dict(predicate)!r} failed in character comparison; "
                f"actual={actual!r}, visible={_visible(actual)!r}"
            )
    return tuple(failures)


def _first_difference(expected: str, actual: str) -> str:
    for index, (want, got) in enumerate(zip(expected, actual, strict=False)):
        if want != got:
            return (
                f"index {index}: expected U+{ord(want):04X} {want!r}, "
                f"got U+{ord(got):04X} {got!r}"
            )
    if len(expected) != len(actual):
        index = min(len(expected), len(actual))
        if len(expected) > index:
            want = expected[index]
            return (
                f"index {index}: actual ended early, expected "
                f"U+{ord(want):04X} {want!r}"
            )
        got = actual[index]
        return f"index {index}: expected ended early, got U+{ord(got):04X} {got!r}"
    return "strings are equal"


def conformance_failures(case: CaseRecord, actual: str) -> tuple[str, ...]:
    """Return exact-output and predicate failures for a result string."""
    failures: list[str] = []
    outputs = case.values.get("outputs")
    if isinstance(outputs, (list, tuple)) and actual not in outputs:
        failures.append(
            f"actual output {actual!r} is not one of accepted outputs {list(outputs)!r}"
        )
    failures.extend(predicate_failures(actual, case.values.get("predicates")))
    return tuple(failures)


def assert_conforms(case: CaseRecord) -> None:
    """Execute one case and raise a context-rich exact mismatch diagnostic."""
    actual = execute_case(case)
    failures = conformance_failures(case, actual)
    if not failures:
        return
    values: Mapping[str, Any] = case.values
    outputs = list(values.get("outputs", ()))
    details = list(failures)
    if outputs:
        details.extend(
            f"comparison against expected output {index} {expected!r}: "
            f"{_first_difference(expected, actual)}"
            for index, expected in enumerate(outputs)
        )
    raise AssertionError(
        f"conformance case {case.id!r} failed\n"
        f"source={case.source!r} index={case.index}\n"
        f"locale={case.locale!r}\n"
        f"profile={case.profile!r}\n"
        f"config={values.get('config', {})!r}\n"
        f"input={values.get('input')!r}\n"
        f"actual={actual!r}\n"
        f"accepted outputs={outputs!r}\n"
        f"visible actual={_visible(actual)!r}\n"
        f"visible accepted outputs={[_visible(value) for value in outputs]!r}\n"
        f"failures={details!r}"
    )
