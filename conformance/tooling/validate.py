"""Validate the portable KokoroG2P conformance corpus without running it."""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath, PureWindowsPath
from types import MappingProxyType
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib  # type: ignore[no-redef]

from jsonschema import Draft4Validator, Draft202012Validator
from jsonschema.exceptions import SchemaError

ROOT = Path(__file__).resolve().parents[2]
LOCALE_PATTERN = re.compile(r"[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{2,8})*\Z")
CASE_ID_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
PROFILE_NAME_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
SUBSTRING_PREDICATES = frozenset({"prefix", "suffix", "contains", "not_contains"})
PREDICATES = SUBSTRING_PREDICATES | {"not_equals", "nfc"}
CONFIG_FIELDS = frozenset({"use_normalizer_rules", "strict_stress"})
PROFILE_OPTION_FIELDS = frozenset(
    {
        "lexicons",
        "backend",
        "use_espeak_fallback",
        "use_goruut_fallback",
        "use_spacy",
        "use_cli",
        "use_normalizer_rules",
        "strict_stress",
        "return_ids",
        "return_phonemes",
    }
)


@dataclass(frozen=True, slots=True)
class CaseRecord:
    """One validated effective case and its source location."""

    id: str
    source: str
    locale: str
    maturity: str
    values: Mapping[str, Any]
    index: int = 0
    profile: str = "core"
    profile_definition: Mapping[str, Any] = field(
        default_factory=lambda: MappingProxyType({})
    )


@dataclass(frozen=True, slots=True)
class ValidationReport:
    """Deterministic corpus validation result."""

    records: tuple[CaseRecord, ...]
    errors: tuple[str, ...]
    gaps: tuple[str, ...]
    by_locale: Mapping[str, int]
    by_maturity: Mapping[str, int]
    by_profile: Mapping[str, int]

    @property
    def case_count(self) -> int:
        return len(self.records)


SCHEMAS = {
    "manifest": ("manifest.schema.json", Draft202012Validator),
    "raw": ("cases.raw.schema.json", Draft202012Validator),
    "effective": ("cases.effective.schema.json", Draft202012Validator),
    "taplo": ("cases.taplo.schema.json", Draft4Validator),
}


def _property_path(parts: Sequence[object]) -> str:
    path = "$"
    for part in parts:
        path += f"[{part}]" if isinstance(part, int) else f".{part}"
    return path


def _schema_errors(
    validator_type: Any, schema: dict[str, Any], value: Any, source: str
) -> list[str]:
    try:
        problems = validator_type(schema).iter_errors(value)
        return [
            f"{source} {_property_path(problem.absolute_path)}: "
            f"constraint {problem.validator!r} failed: {problem.message}"
            for problem in sorted(
                problems,
                key=lambda problem: (
                    _property_path(problem.absolute_path),
                    problem.message,
                ),
            )
        ]
    except Exception as exc:  # noqa: BLE001 - report schema failures as diagnostics
        return [f"{source} $: schema evaluation failed: {type(exc).__name__}: {exc}"]


def _schema_reference_errors(schema: Any, source: str) -> list[str]:
    errors: list[str] = []

    def visit(value: Any, location: str) -> None:
        if isinstance(value, dict):
            for reference_key in ("$ref", "$dynamicRef"):
                reference = value.get(reference_key)
                if reference is None:
                    continue
                if not isinstance(reference, str) or not reference.startswith("#/"):
                    errors.append(
                        f"{source} {location}.{reference_key}: only local schema "
                        f"references are allowed, got {reference!r}"
                    )
                    continue
                target = schema
                for segment in reference[2:].split("/"):
                    segment = segment.replace("~1", "/").replace("~0", "~")
                    if isinstance(target, dict) and segment in target:
                        target = target[segment]
                    elif isinstance(target, list) and segment.isdigit():
                        index = int(segment)
                        if index < len(target):
                            target = target[index]
                        else:
                            errors.append(
                                f"{source} {location}.{reference_key}: unresolved "
                                f"reference {reference!r}"
                            )
                            break
                    else:
                        errors.append(
                            f"{source} {location}.{reference_key}: unresolved "
                            f"reference {reference!r}"
                        )
                        break
            for key, child in value.items():
                visit(child, f"{location}.{key}")
        elif isinstance(value, list):
            for index, child in enumerate(value):
                visit(child, f"{location}[{index}]")

    visit(schema, "$")
    return errors


def _read_toml(path: Path) -> dict[str, Any]:
    with path.open("rb") as stream:
        value = tomllib.load(stream)
    if not isinstance(value, dict):
        raise TypeError("TOML root must be a table")
    return value


def _load_schemas(
    schema_dir: Path, errors: list[str]
) -> dict[str, tuple[Any, dict[str, Any]]]:
    loaded: dict[str, tuple[Any, dict[str, Any]]] = {}
    for name, (filename, validator_type) in SCHEMAS.items():
        path = schema_dir / filename
        source = f"conformance/schemas/{filename}"
        try:
            with path.open(encoding="utf-8") as stream:
                schema = json.load(stream)
            if not isinstance(schema, dict):
                raise TypeError("schema root must be an object")
            validator_type.check_schema(schema)
            errors.extend(_schema_reference_errors(schema, source))
            loaded[name] = (validator_type, schema)
        except (
            OSError,
            UnicodeError,
            json.JSONDecodeError,
            SchemaError,
            TypeError,
            ValueError,
        ) as exc:
            errors.append(f"{source} $: invalid schema: {type(exc).__name__}: {exc}")
    return loaded


def _normalize_locale(value: str) -> str:
    return value.replace("-", "_").casefold()


def _freeze(value: Any) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    return value


def _safe_case_path(
    value: Any, locale: str, conformance: Path
) -> tuple[Path | None, str | None]:
    if not isinstance(value, str) or not value:
        return None, f"expected a nonempty relative POSIX path, got {value!r}"
    if (
        "\\" in value
        or PureWindowsPath(value).is_absolute()
        or PureWindowsPath(value).drive
    ):
        return None, f"expected a relative POSIX path, got {value!r}"
    if any(part in {"", ".", ".."} for part in value.split("/")):
        return None, f"expected a normalized path without traversal, got {value!r}"
    relative = PurePosixPath(value)
    if relative.is_absolute() or len(relative.parts) != 3:
        return None, f"expected cases/{locale}/<file>.toml, got {value!r}"
    if relative.parts[0] != "cases" or relative.parts[1] != locale:
        return None, f"expected locale-owned path cases/{locale}/..., got {value!r}"
    if relative.suffix != ".toml":
        return None, f"expected a .toml file, got {value!r}"
    candidate = conformance.joinpath(*relative.parts)
    current = conformance
    for part in (*relative.parts[:2], relative.parts[2]):
        current = current / part
        if current.is_symlink():
            return None, f"symlink path components are not allowed: {value!r}"
    try:
        candidate.resolve().relative_to(conformance.resolve())
    except (OSError, RuntimeError, ValueError):
        return None, f"path escapes the corpus root: {value!r}"
    return candidate, None


def _validate_aliases(
    locales: Mapping[str, Any], aliases: Any, source: str, errors: list[str]
) -> None:
    if not isinstance(aliases, dict):
        errors.append(
            f"{source} locale_aliases: expected a table of alias strings, "
            f"got {aliases!r}"
        )
        return
    canonical: dict[str, str] = {}
    for locale in locales:
        if not isinstance(locale, str):
            continue
        key = _normalize_locale(locale)
        if key in canonical:
            errors.append(
                f"{source} locales.{locale}: canonical locale collides with "
                f"{canonical[key]!r}"
            )
        canonical[key] = locale
    alias_map: dict[str, str] = {}
    for alias, target in sorted(aliases.items(), key=lambda item: str(item[0])):
        if not isinstance(alias, str) or not alias or not isinstance(target, str):
            errors.append(
                f"{source} locale_aliases.{alias}: expected nonempty alias and "
                f"string target, got {target!r}"
            )
            continue
        key = _normalize_locale(alias)
        if key in canonical:
            errors.append(
                f"{source} locale_aliases.{alias}: alias collides with canonical "
                f"locale {canonical[key]!r}"
            )
        if key in alias_map:
            errors.append(
                f"{source} locale_aliases.{alias}: ambiguous normalized alias "
                f"{key!r} (first target {alias_map[key]!r})"
            )
        alias_map[key] = target

    for alias_key in sorted(alias_map):
        seen: set[str] = set()
        raw_target_key = _normalize_locale(alias_map[alias_key])
        target_key = raw_target_key
        cycle = False
        while target_key in alias_map:
            if target_key in seen:
                errors.append(
                    f"{source} locale_aliases.{alias_key}: alias cycle detected"
                )
                cycle = True
                break
            seen.add(target_key)
            target_key = _normalize_locale(alias_map[target_key])
        if raw_target_key in alias_map and not cycle:
            errors.append(
                f"{source} locale_aliases.{alias_key}: alias target "
                f"{alias_map[alias_key]!r} must resolve directly to a canonical locale"
            )
        if target_key not in canonical:
            errors.append(
                f"{source} locale_aliases.{alias_key}: unknown locale target "
                f"{alias_map[alias_key]!r}"
            )


def _validate_profiles(  # noqa: C901
    profiles: Any, source: str, errors: list[str]
) -> dict[str, Mapping[str, Any]]:
    if not isinstance(profiles, dict):
        errors.append(f"{source} resource_profiles: expected a table, got {profiles!r}")
        return {}
    valid_profiles: dict[str, Mapping[str, Any]] = {}
    if "core" not in profiles:
        errors.append(
            f"{source} resource_profiles: default execution profile 'core' is required"
        )
    for name, config in sorted(profiles.items()):
        field = f"{source} resource_profiles.{name}"
        if not isinstance(name, str) or not PROFILE_NAME_PATTERN.fullmatch(name):
            errors.append(
                f"{field}: profile name must be a lowercase ASCII slug, got {name!r}"
            )
            continue
        if not isinstance(config, dict):
            errors.append(f"{field}: expected a table, got {config!r}")
            continue
        kind = config.get("kind")
        if kind not in {"core", "lexical", "backend"}:
            errors.append(
                f"{field}.kind: expected one of ['core', 'lexical', 'backend'], "
                f"got {kind!r}"
            )
        description = config.get("description")
        if not isinstance(description, str) or not description.strip():
            errors.append(
                f"{field}.description: expected a nonempty string, got {description!r}"
            )
        backend = config.get("backend")
        options = config.get("options")
        resources = config.get("resources")
        if not isinstance(options, dict):
            errors.append(f"{field}.options: expected a table, got {options!r}")
            options = {}
        else:
            missing_options = sorted(PROFILE_OPTION_FIELDS - set(options))
            if missing_options:
                errors.append(
                    f"{field}.options: explicit options missing {missing_options!r}; "
                    f"expected all profile option keys"
                )
            unknown_options = sorted(set(options) - PROFILE_OPTION_FIELDS)
            if unknown_options:
                errors.append(
                    f"{field}.options: unknown profile options {unknown_options!r}; "
                    f"allowed={sorted(PROFILE_OPTION_FIELDS)!r}"
                )
            if options.get("backend") != backend:
                errors.append(
                    f"{field}.options.backend: expected profile backend {backend!r}, "
                    f"got {options.get('backend')!r}"
                )
        if not isinstance(resources, list):
            errors.append(f"{field}.resources: expected array, got {resources!r}")
            resources = []
        resource_ids: set[str] = set()
        for index, resource in enumerate(resources):
            resource_field = f"{field}.resources[{index}]"
            if not isinstance(resource, dict):
                errors.append(f"{resource_field}: expected table, got {resource!r}")
                continue
            resource_id = resource.get("id")
            if not isinstance(resource_id, str) or not resource_id:
                errors.append(
                    f"{resource_field}.id: expected nonempty string, "
                    f"got {resource_id!r}"
                )
            elif resource_id in resource_ids:
                errors.append(
                    f"{resource_field}.id: duplicate resource identifier "
                    f"{resource_id!r}"
                )
            else:
                resource_ids.add(resource_id)
            for key in ("release", "digest"):
                if key in resource and (
                    not isinstance(resource[key], str) or not resource[key]
                ):
                    errors.append(
                        f"{resource_field}.{key}: expected nonempty string, "
                        f"got {resource[key]!r}"
                    )
                elif (
                    key == "digest"
                    and isinstance(resource[key], str)
                    and (
                        len(resource[key]) != 64
                        or any(c not in "0123456789abcdef" for c in resource[key])
                    )
                ):
                    errors.append(
                        f"{resource_field}.{key}: expected 64 lowercase hexadecimal "
                        f"characters, got {resource[key]!r}"
                    )
        if kind == "lexical":
            if not resources:
                errors.append(
                    f"{field}.resources: lexical profile must declare its resources"
                )
            lexicons = options.get("lexicons")
            if not isinstance(lexicons, list) or not lexicons:
                errors.append(
                    f"{field}.options.lexicons: lexical profile must declare its "
                    f"public lexicon selectors"
                )
            else:
                resource_names = {
                    item.get("id")
                    for item in resources
                    if isinstance(item, dict) and isinstance(item.get("id"), str)
                }
                resource_short_names = {
                    item.split(":", 1)[1] if ":" in item else item
                    for item in resource_names
                }
                for selector in lexicons:
                    if (
                        isinstance(selector, str)
                        and selector not in resource_names
                        and selector not in resource_short_names
                    ):
                        errors.append(
                            f"{field}.options.lexicons: selector {selector!r} does "
                            f"not correspond to declared resources "
                            f"{sorted(resource_names)!r}"
                        )
        if kind == "core":
            restrictions = {
                "resources": ([], resources),
                "options.lexicons": ([], options.get("lexicons")),
                "options.backend": ("kokorog2p", options.get("backend")),
                "options.use_espeak_fallback": (
                    False,
                    options.get("use_espeak_fallback"),
                ),
                "options.use_goruut_fallback": (
                    False,
                    options.get("use_goruut_fallback"),
                ),
                "options.use_spacy": (False, options.get("use_spacy")),
                "options.use_cli": (False, options.get("use_cli")),
                "options.return_phonemes": (True, options.get("return_phonemes")),
                "options.return_ids": (False, options.get("return_ids")),
            }
            for key, (expected, actual) in restrictions.items():
                if actual != expected:
                    errors.append(
                        f"{field}.{key}: core profile must be offline and asset-free; "
                        f"expected {expected!r}, got {actual!r}"
                    )
        if not isinstance(backend, str) or backend not in {
            "kokorog2p",
            "espeak",
            "goruut",
        }:
            errors.append(
                f"{field}.backend: expected one of ['kokorog2p', 'espeak', 'goruut'], "
                f"got {backend!r}"
            )
        valid_profiles[name] = config
    return valid_profiles


def _validate_predicates(
    values: Mapping[str, Any], source: str, errors: list[str]
) -> None:
    predicates = values.get("predicates")
    if not isinstance(predicates, list):
        return
    for index, predicate in enumerate(predicates):
        field = f"{source} predicates[{index}]"
        if not isinstance(predicate, dict):
            errors.append(f"{field}: expected a predicate table, got {predicate!r}")
            continue
        unknown = sorted(set(predicate) - {"kind", "value"})
        if unknown:
            errors.append(
                f"{field}: unknown predicate fields {unknown!r}; "
                f"expected ['kind', 'value']"
            )
        kind = predicate.get("kind")
        if not isinstance(kind, str) or kind not in PREDICATES:
            errors.append(
                f"{field}.kind: unsupported predicate kind {kind!r}; "
                f"expected one of {sorted(PREDICATES)!r}"
            )
        elif kind == "nfc":
            if "value" in predicate:
                errors.append(
                    f"{field}.value: nfc predicate does not accept a value, "
                    f"got {predicate.get('value')!r}"
                )
        else:
            value = predicate.get("value")
            if not isinstance(value, str):
                errors.append(
                    f"{field}.value: expected a string operand, got {value!r}"
                )
            elif kind in SUBSTRING_PREDICATES and not value:
                errors.append(
                    f"{field}.value: empty operand is not allowed for {kind}; "
                    f"expected nonempty string, got {value!r}"
                )


def _predicate_matches(actual: str, predicate: Mapping[str, Any]) -> bool:
    kind = predicate.get("kind")
    value = predicate.get("value")
    if kind == "prefix":
        return isinstance(value, str) and actual.startswith(value)
    if kind == "suffix":
        return isinstance(value, str) and actual.endswith(value)
    if kind == "contains":
        return isinstance(value, str) and value in actual
    if kind == "not_contains":
        return isinstance(value, str) and value not in actual
    if kind == "not_equals":
        return isinstance(value, str) and actual != value
    if kind == "nfc":
        return (
            unicodedata.normalize("NFC", actual) == actual and "value" not in predicate
        )
    return False


def _json_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


def _validate_case_semantics(  # noqa: C901
    effective: Mapping[str, Any],
    *,
    case_source: str,
    declared_locale: str,
    locales: Mapping[str, Any],
    profiles: Mapping[str, Mapping[str, Any]],
    global_ids: dict[str, str],
    observed_ids: dict[str, set[str]],
    semantic_cases: dict[str, str],
    errors: list[str],
) -> CaseRecord | None:
    case_errors: list[str] = []
    case_id = effective.get("id")
    valid_id = isinstance(case_id, str) and bool(CASE_ID_PATTERN.fullmatch(case_id))
    if not valid_id:
        case_errors.append(
            f"{case_source} id: expected lowercase ASCII slug, got {case_id!r}"
        )
    elif case_id in global_ids:
        case_errors.append(
            f"{case_source} id: duplicate global case id {case_id!r}; "
            f"first seen in {global_ids[case_id]}"
        )
    else:
        global_ids[case_id] = case_source

    case_locale = effective.get("locale")
    if not isinstance(case_locale, str) or case_locale not in locales:
        case_errors.append(
            f"{case_source} locale: unknown canonical locale {case_locale!r}; "
            f"expected one of {sorted(locales)!r}"
        )
    elif case_locale != declared_locale:
        case_errors.append(
            f"{case_source} locale: expected {declared_locale!r} for its directory, "
            f"got {case_locale!r}"
        )
    if valid_id and isinstance(case_locale, str) and case_locale in locales:
        observed_ids.setdefault(case_locale, set()).add(case_id)

    operation = effective.get("operation")
    if operation != "phonemize_prepared":
        case_errors.append(
            f"{case_source} operation: expected 'phonemize_prepared', got {operation!r}"
        )

    raw_input = effective.get("input")
    if not isinstance(raw_input, str):
        case_errors.append(f"{case_source} input: expected a string, got {raw_input!r}")

    outputs = effective.get("outputs")
    if isinstance(outputs, list):
        if not outputs:
            case_errors.append(
                f"{case_source} outputs: expected nonempty array, got []"
            )
        if not all(isinstance(value, str) for value in outputs):
            case_errors.append(
                f"{case_source} outputs: expected array of strings, got {outputs!r}"
            )
        elif len(outputs) != len(set(outputs)):
            case_errors.append(
                f"{case_source} outputs: expected distinct strings, got {outputs!r}"
            )

    _validate_predicates(effective, case_source, case_errors)

    predicates = effective.get("predicates")
    if (
        isinstance(outputs, list)
        and isinstance(predicates, list)
        and all(isinstance(value, str) for value in outputs)
    ):
        for output_index, output in enumerate(outputs):
            for predicate_index, predicate in enumerate(predicates):
                if not isinstance(predicate, dict):
                    continue
                kind = predicate.get("kind")
                valid_predicate = kind in PREDICATES and (
                    (kind == "nfc" and "value" not in predicate)
                    or (
                        kind == "not_equals" and isinstance(predicate.get("value"), str)
                    )
                    or (
                        kind in SUBSTRING_PREDICATES
                        and isinstance(predicate.get("value"), str)
                        and bool(predicate.get("value"))
                    )
                )
                if valid_predicate and not _predicate_matches(output, predicate):
                    case_errors.append(
                        f"{case_source} outputs[{output_index}]: output {output!r} "
                        f"does not satisfy predicates[{predicate_index}] "
                        f"{dict(predicate)!r}; expected every accepted output to pass "
                        f"every predicate"
                    )

    profile_name = effective.get("resource_profile", "core")
    resolved_profile: str | None = None
    profile_definition: Mapping[str, Any] = {}
    if not isinstance(profile_name, str) or profile_name not in profiles:
        case_errors.append(
            f"{case_source} resource_profile: unknown execution profile "
            f"{profile_name!r}; expected one of {sorted(profiles)!r}"
        )
    else:
        resolved_profile = profile_name
        profile_definition = profiles[profile_name]
        if isinstance(case_locale, str) and case_locale in locales:
            resources = profile_definition.get("resources", [])
            if isinstance(resources, list):
                for resource in resources:
                    if not isinstance(resource, Mapping):
                        continue
                    resource_id = resource.get("id")
                    if isinstance(resource_id, str) and ":" in resource_id:
                        resource_locale = resource_id.split(":", 1)[0]
                        if resource_locale != case_locale:
                            case_errors.append(
                                f"{case_source} resource_profile {profile_name!r}: "
                                f"resource {resource_id!r} belongs to locale "
                                f"{resource_locale!r}, incompatible with case locale "
                                f"{case_locale!r}"
                            )

    config_value = effective.get("config", {})
    if not isinstance(config_value, dict):
        case_errors.append(
            f"{case_source} config: expected a closed object, got {config_value!r}"
        )
        config_value = {}
    else:
        unknown_config = sorted(set(config_value) - CONFIG_FIELDS)
        if unknown_config:
            case_errors.append(
                f"{case_source} config: unsupported portable config fields "
                f"{unknown_config!r}; allowed={sorted(CONFIG_FIELDS)!r}"
            )
        for key, value in sorted(config_value.items()):
            if key in CONFIG_FIELDS and type(value) is not bool:
                case_errors.append(
                    f"{case_source} config.{key}: expected boolean, got {value!r}"
                )

    if (
        resolved_profile is not None
        and isinstance(operation, str)
        and isinstance(case_locale, str)
        and isinstance(raw_input, str)
    ):
        profile_options = profile_definition.get("options", {})
        if not isinstance(profile_options, Mapping):
            profile_options = {}
        effective_config = {
            **_json_value(profile_options),
            **_json_value(config_value),
        }
        semantic_payload = {
            "operation": operation,
            "locale": case_locale,
            "input": raw_input,
            "config": effective_config,
            "resource_profile": resolved_profile,
        }
        semantic_key = json.dumps(
            semantic_payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        if semantic_key in semantic_cases:
            case_errors.append(
                f"{case_source}: duplicate effective request for id={case_id!r} "
                f"(operation={operation!r}, locale={case_locale!r}, "
                f"input={raw_input!r}, profile={resolved_profile!r}, "
                f"config={effective_config!r}); "
                f"first seen in {semantic_cases[semantic_key]}"
            )
        else:
            semantic_cases[semantic_key] = case_source

    errors.extend(case_errors)
    if case_errors or resolved_profile is None:
        return None
    if (
        valid_id
        and isinstance(case_locale, str)
        and isinstance(raw_input, str)
        and ("outputs" in effective or "predicates" in effective)
    ):
        return CaseRecord(
            id=case_id,
            source=case_source.rsplit(" test[", 1)[0],
            index=0,
            locale=case_locale,
            maturity=locales[case_locale].get("maturity", "planned"),
            values=_freeze(dict(effective)),
            profile=resolved_profile,
            profile_definition=_freeze(dict(profile_definition)),
        )
    return None


def validate_corpus(  # noqa: C901
    root: Path = ROOT, locales: Sequence[str] | None = None
) -> ValidationReport:
    """Validate every manifest and case file, without executing any case."""
    root = root.resolve()
    conformance = root / "conformance"
    errors: list[str] = []
    gaps: list[str] = []
    if not root.is_dir() or not conformance.is_dir():
        return ValidationReport(
            (),
            (f"conformance $: corpus directory is missing: {conformance}",),
            (),
            {},
            {},
            {},
        )

    schemas = _load_schemas(conformance / "schemas", errors)
    manifest_path = conformance / "manifest.toml"
    try:
        manifest = _read_toml(manifest_path)
    except (
        OSError,
        UnicodeError,
        tomllib.TOMLDecodeError,
        TypeError,
        ValueError,
    ) as exc:
        message = (
            f"conformance/manifest.toml $: TOML parse failed; "
            f"expected valid UTF-8 TOML object, got {type(exc).__name__}: {exc}"
        )
        return ValidationReport(
            (), tuple(sorted(set(errors + [message]))), (), {}, {}, {}
        )

    if "manifest" in schemas:
        validator_type, schema = schemas["manifest"]
        errors.extend(
            _schema_errors(
                validator_type, schema, manifest, "conformance/manifest.toml"
            )
        )
    for key in ("schema_version", "case_version"):
        value = manifest.get(key)
        if type(value) is not int or value != 1:
            errors.append(
                f"conformance/manifest.toml {key}: unsupported version {value!r}; "
                f"expected integer 1"
            )

    locales_value = manifest.get("locales")
    if not isinstance(locales_value, dict):
        errors.append(
            f"conformance/manifest.toml locales: expected a table, "
            f"got {locales_value!r}"
        )
        return ValidationReport((), tuple(sorted(set(errors))), (), {}, {}, {})
    locales_table: dict[str, dict[str, Any]] = {}
    for locale, config in sorted(locales_value.items(), key=lambda item: str(item[0])):
        field = f"conformance/manifest.toml locales.{locale}"
        if not isinstance(locale, str) or not LOCALE_PATTERN.fullmatch(locale):
            errors.append(
                f"{field}: invalid canonical locale key; expected e.g. 'es-es', "
                f"got {locale!r}"
            )
            continue
        if not isinstance(config, dict):
            errors.append(f"{field}: expected a table, got {config!r}")
            continue
        locales_table[locale] = config

    aliases = manifest.get("locale_aliases", {})
    if aliases is None:
        aliases = {}
    _validate_aliases(locales_table, aliases, "conformance/manifest.toml", errors)
    profiles = _validate_profiles(
        manifest.get("resource_profiles"),
        "conformance/manifest.toml",
        errors,
    )

    cases_root = conformance / "cases"
    if not cases_root.is_dir() or cases_root.is_symlink():
        errors.append(
            f"conformance/cases $: expected a non-symlink directory, got {cases_root!r}"
        )
        return ValidationReport(
            (), tuple(sorted(set(errors))), tuple(sorted(set(gaps))), {}, {}, {}
        )

    declared: dict[str, str] = {}
    path_records: dict[str, tuple[str, Path, bool, str]] = {}
    required_ids: dict[str, set[str]] = {}
    locale_maturity: dict[str, str] = {}
    canonical_seen: dict[str, str] = {}
    for locale, config in sorted(locales_table.items()):
        normalized = _normalize_locale(locale)
        if normalized in canonical_seen:
            errors.append(
                f"conformance/manifest.toml locales.{locale}: canonical locale "
                f"collides with {canonical_seen[normalized]!r}"
            )
        canonical_seen[normalized] = locale
        field = f"conformance/manifest.toml locales.{locale}"
        maturity = config.get("maturity")
        if maturity not in {"stable", "development", "planned"}:
            errors.append(
                f"{field}.maturity: expected one of "
                f"['stable', 'development', 'planned'], got {maturity!r}"
            )
            continue
        locale_maturity[locale] = maturity
        required_files = config.get("required_files", [])
        optional_files = config.get("optional_files", [])
        ids_value = config.get("required_ids", [])
        if not isinstance(required_files, list) or not all(
            isinstance(item, str) for item in required_files
        ):
            errors.append(
                f"{field}.required_files: expected string array, got {required_files!r}"
            )
            required_files = []
        if not isinstance(optional_files, list) or not all(
            isinstance(item, str) for item in optional_files
        ):
            errors.append(
                f"{field}.optional_files: expected string array, got {optional_files!r}"
            )
            optional_files = []
        if not isinstance(ids_value, list) or not all(
            isinstance(item, str) for item in ids_value
        ):
            errors.append(
                f"{field}.required_ids: expected string array, got {ids_value!r}"
            )
            ids_value = []
        requested_ids = set(ids_value)
        required_ids[locale] = requested_ids
        if set(required_files) & set(optional_files):
            errors.append(
                f"{field}: required_files and optional_files overlap "
                f"{sorted(set(required_files) & set(optional_files))!r}"
            )
        for key, values in (
            ("required_files", required_files),
            ("optional_files", optional_files),
            ("required_ids", ids_value),
        ):
            duplicates = sorted({item for item in values if values.count(item) > 1})
            if duplicates:
                errors.append(
                    f"{field}.{key}: expected unique entries, duplicates={duplicates!r}"
                )
        if maturity == "stable" and (not required_files or not ids_value):
            errors.append(
                f"{field}: stable locale needs nonempty required_files and "
                f"required_ids; got required_files={required_files!r}, "
                f"required_ids={ids_value!r}"
            )
        for required, file_list in ((True, required_files), (False, optional_files)):
            for value in file_list:
                candidate, problem = _safe_case_path(value, locale, conformance)
                if problem:
                    errors.append(f"{field}: {problem}")
                    continue
                if candidate is None:
                    continue
                if value in declared:
                    errors.append(
                        f"{field}: duplicate file declaration {value!r}; "
                        f"first registered by locale {declared[value]!r}"
                    )
                declared[value] = locale
                path_records[value] = (locale, candidate, required, maturity)

    for path in sorted(cases_root.rglob("*")):
        relative = path.relative_to(conformance).as_posix()
        if path.is_symlink():
            errors.append(
                f"conformance/{relative}: symlinks are not allowed in the corpus"
            )
        elif path.is_dir():
            if path.parent == cases_root and path.name not in locales_table:
                errors.append(
                    f"conformance/{relative}: unknown locale directory; expected "
                    f"declared canonical locale one of {sorted(locales_table)!r}"
                )
        elif path.is_file() and relative not in declared:
            errors.append(
                f"conformance/{relative}: unlisted corpus file; "
                f"register it in manifest.toml required_files or optional_files"
            )

    for relative, (locale, path, required, maturity) in sorted(path_records.items()):
        if not path.is_file():
            message = (
                f"conformance/{relative}: missing required case file; "
                f"expected existing file for locale {locale!r}"
            )
            if required:
                if maturity == "development":
                    gaps.append(f"{message} (development gap)")
                else:
                    errors.append(message)
            continue
        try:
            path.relative_to(conformance)
        except ValueError:
            errors.append(
                f"conformance/{relative}: path escapes the corpus root; "
                f"expected path beneath {conformance}"
            )
            continue

    records: list[CaseRecord] = []
    global_ids: dict[str, str] = {}
    observed_ids: dict[str, set[str]] = {}
    semantic_cases: dict[str, str] = {}
    for relative, (declared_locale, path, _required, _maturity) in sorted(
        path_records.items()
    ):
        if not path.is_file() or path.is_symlink():
            continue
        source = f"conformance/{relative}"
        try:
            raw = _read_toml(path)
        except (
            OSError,
            UnicodeError,
            tomllib.TOMLDecodeError,
            TypeError,
            ValueError,
        ) as exc:
            errors.append(
                f"{source} $: TOML parse failed; expected valid UTF-8 TOML object, "
                f"got {type(exc).__name__}: {exc}"
            )
            continue
        raw_schema = schemas.get("raw")
        if raw_schema:
            validator_type, schema = raw_schema
            errors.extend(_schema_errors(validator_type, schema, raw, source))
        defaults = raw.get("defaults", {})
        tests = raw.get("test", [])
        if not isinstance(defaults, dict) or not isinstance(tests, list):
            errors.append(
                f"{source}: expected defaults table and nonempty test array; "
                f"got defaults={type(defaults).__name__}, test={type(tests).__name__}"
            )
            continue
        for index, case in enumerate(tests):
            case_source = f"{source} test[{index}]"
            if not isinstance(case, dict):
                errors.append(f"{case_source}: expected a case table, got {case!r}")
                continue
            effective = dict(defaults)
            effective.update(case)
            case_schema_errors: list[str] = []
            effective_schema = schemas.get("effective")
            if effective_schema:
                validator_type, schema = effective_schema
                case_schema_errors.extend(
                    _schema_errors(validator_type, schema, effective, case_source)
                )
            errors.extend(case_schema_errors)
            record = _validate_case_semantics(
                effective,
                case_source=case_source,
                declared_locale=declared_locale,
                locales=locales_table,
                profiles=profiles,
                global_ids=global_ids,
                observed_ids=observed_ids,
                semantic_cases=semantic_cases,
                errors=errors,
            )
            if record is not None and not case_schema_errors:
                records.append(
                    CaseRecord(
                        id=record.id,
                        source=source,
                        index=index,
                        locale=record.locale,
                        maturity=record.maturity,
                        values=record.values,
                        profile=record.profile,
                        profile_definition=record.profile_definition,
                    )
                )

    for locale, obligations in sorted(required_ids.items()):
        observed = observed_ids.get(locale, set())
        for case_id in sorted(obligations - observed):
            message = (
                f"conformance/manifest.toml locales.{locale}.required_ids: "
                f"missing required case id {case_id!r}; expected case id present "
                f"in declared directory cases/{locale}/"
            )
            if locale_maturity.get(locale) == "development":
                gaps.append(f"{message} (development gap)")
            else:
                errors.append(message)

    if locales is not None:
        try:
            selected_locale_set = resolve_locales(
                locales, locales_table, aliases if isinstance(aliases, dict) else {}
            )
        except ValueError as exc:
            errors.append(
                f"conformance.tooling.validate --locale: {exc}; "
                f"expected canonical locale or declared alias"
            )
        else:
            if selected_locale_set is not None:
                records = [
                    record for record in records if record.locale in selected_locale_set
                ]

    counts_locale = Counter(record.locale for record in records)
    counts_maturity = Counter(record.maturity for record in records)
    counts_profile = Counter(record.profile for record in records)
    return ValidationReport(
        tuple(records),
        tuple(sorted(set(errors))),
        tuple(sorted(set(gaps))),
        dict(sorted(counts_locale.items())),
        dict(sorted(counts_maturity.items())),
        dict(sorted(counts_profile.items())),
    )


def resolve_locales(
    requested: Sequence[str] | None,
    locales: Mapping[str, Any],
    aliases: Mapping[str, str],
) -> frozenset[str] | None:
    """Resolve canonical names and declared aliases to manifest locales."""
    if requested is None:
        return None
    lookup = {_normalize_locale(locale): locale for locale in locales}
    alias_lookup = {
        _normalize_locale(alias): target for alias, target in aliases.items()
    }
    selected: set[str] = set()
    for value in requested:
        if not isinstance(value, str) or not value:
            raise ValueError(f"invalid locale selector {value!r}")
        normalized = _normalize_locale(value)
        canonical = lookup.get(normalized)
        if canonical is None:
            target = alias_lookup.get(normalized)
            if target is not None:
                canonical = lookup.get(_normalize_locale(target))
        if canonical is None:
            raise ValueError(
                f"unknown conformance locale {value!r}; expected one of "
                f"{sorted(locales)!r} or a declared alias"
            )
        selected.add(canonical)
    return frozenset(selected)


def resolve_profiles(
    requested: Sequence[str] | None,
    profiles: Mapping[str, Any],
) -> frozenset[str]:
    """Resolve repeatable profile selectors, defaulting to core."""
    if requested is None:
        requested = ("core",)
    selected: set[str] = set()
    for value in requested:
        if not isinstance(value, str) or not value:
            raise ValueError(
                f"invalid profile selector {value!r}; expected nonempty profile name"
            )
        if value not in profiles:
            raise ValueError(
                f"unknown conformance profile {value!r}; expected one of "
                f"{sorted(profiles)!r}"
            )
        selected.add(value)
    if not selected:
        raise ValueError("no conformance profile selected; expected at least one")
    return frozenset(selected)


def select_records(
    records: Sequence[CaseRecord],
    locales: Mapping[str, Any],
    aliases: Mapping[str, str],
    profiles: Mapping[str, Any],
    requested_locales: Sequence[str] | None = None,
    *,
    requested_profiles: Sequence[str] | None = None,
    include_development: bool = False,
) -> tuple[CaseRecord, ...]:
    """Filter validated cases by locale, maturity and execution profile."""
    selected_locales = resolve_locales(requested_locales, locales, aliases)
    selected_profiles = resolve_profiles(requested_profiles, profiles)
    maturities = {"stable", "development"} if include_development else {"stable"}
    selected = tuple(
        record
        for record in records
        if record.maturity in maturities
        and record.profile in selected_profiles
        and (selected_locales is None or record.locale in selected_locales)
    )
    if not selected:
        locale_text = ", ".join(sorted(selected_locales or ())) or "all locales"
        profile_text = ", ".join(sorted(selected_profiles)) or "none"
        raise ValueError(
            "no executable conformance cases selected for "
            f"locales={locale_text} profiles={profile_text} "
            f"maturity={'stable,development' if include_development else 'stable'}; "
            "planned cases and missing development obligations are not executable"
        )
    return selected


def report_json(report: ValidationReport) -> str:
    payload = {
        "status": "invalid" if report.errors else "valid",
        "case_count": report.case_count,
        "by_locale": dict(report.by_locale),
        "by_maturity": dict(report.by_maturity),
        "by_profile": dict(report.by_profile),
        "diagnostics": list(report.errors),
        "development_gaps": list(report.gaps),
    }
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--json", action="store_true", help="emit a deterministic JSON report"
    )
    parser.add_argument(
        "--locale",
        action="append",
        default=None,
        metavar="LOCALE",
        help="filter reporting to a canonical locale or declared alias; repeatable",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=ROOT,
        help="project root containing conformance/",
    )
    arguments = parser.parse_args(argv)
    try:
        report = validate_corpus(arguments.root, arguments.locale)
    except Exception as exc:  # noqa: BLE001 - keep invalid inputs traceback-free
        report = ValidationReport(
            (),
            (
                (
                    "conformance $: validation failed unexpectedly: "
                    f"{type(exc).__name__}: {exc}"
                ),
            ),
            (),
            {},
            {},
            {},
        )
    if arguments.json:
        print(report_json(report))
    elif report.errors:
        print("Conformance corpus invalid:", file=sys.stderr)
        for error in report.errors:
            print(f"- {error}", file=sys.stderr)
        if report.gaps:
            print("Development gaps:", file=sys.stderr)
            for gap in report.gaps:
                print(f"- {gap}", file=sys.stderr)
    else:
        print(
            f"Conformance corpus valid: {report.case_count} cases; "
            f"maturity={dict(report.by_maturity)}; "
            f"locales={dict(report.by_locale)}; "
            f"profiles={dict(report.by_profile)}"
        )
        for gap in report.gaps:
            print(f"Development gap: {gap}", file=sys.stderr)
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
