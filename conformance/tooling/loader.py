"""Load execution-ready records after full corpus validation."""

from __future__ import annotations

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib  # type: ignore[no-redef]

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from .validate import ROOT, CaseRecord, select_records, validate_corpus


class CorpusValidationError(ValueError):
    """Raised when execution is attempted with an invalid corpus or selection."""


def load_records(
    root: Path = ROOT,
    *,
    locales: Sequence[str] | None = None,
    include_development: bool = False,
    profiles: Sequence[str] | None = None,
) -> tuple[CaseRecord, ...]:
    """Validate every locale/profile before selecting executable cases."""
    report = validate_corpus(root)
    if report.errors:
        raise CorpusValidationError("\n".join(report.errors))
    try:
        with (
            (ROOT if root is None else root)
            .resolve()
            .joinpath("conformance", "manifest.toml")
            .open("rb") as stream
        ):
            manifest: dict[str, Any] = tomllib.load(stream)
        locale_table = manifest["locales"]
        aliases = manifest.get("locale_aliases", {})
        profiles_table = manifest["resource_profiles"]
        return select_records(
            report.records,
            locale_table,
            aliases,
            profiles_table,
            locales,
            requested_profiles=profiles,
            include_development=include_development,
        )
    except CorpusValidationError:
        raise
    except (
        OSError,
        UnicodeError,
        tomllib.TOMLDecodeError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        raise CorpusValidationError(str(exc)) from exc


def load_selection_manifest(
    root: Path = ROOT,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, str], dict[str, Any]]:
    """Read validated manifest tables for pytest option handling."""
    report = validate_corpus(root)
    if report.errors:
        raise CorpusValidationError("\n".join(report.errors))
    path = (ROOT if root is None else root).resolve() / "conformance" / "manifest.toml"
    try:
        with path.open("rb") as stream:
            manifest: dict[str, Any] = tomllib.load(stream)
        return (
            manifest["locales"],
            manifest["resource_profiles"],
            manifest.get("locale_aliases", {}),
            manifest,
        )
    except (
        OSError,
        UnicodeError,
        tomllib.TOMLDecodeError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        raise CorpusValidationError(str(exc)) from exc
