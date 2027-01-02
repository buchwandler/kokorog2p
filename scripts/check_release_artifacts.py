"""Check distribution contents and unrelated runtime release gates."""

from __future__ import annotations

import argparse
import tarfile
import zipfile
from email.parser import Parser
from pathlib import Path

STATIC_REQUIRED_WHEEL_FILES = {
    "kokorog2p/data/kokoro_config.json",
    "kokorog2p/data/kokoro_config_v1.1_de.json",
    "kokorog2p/data/kokoro_config_v1.1_zh.json",
    "kokorog2p/ko/data/table.csv",
}
LEGACY_SOURCE_ROOTS = (
    "kokorog2p/de/data/",
    "kokorog2p/en/data/",
    "kokorog2p/fr/data/",
    "kokorog2p/ja/data/",
)
FORBIDDEN_PACKAGE_PREFIXES = ("kokorog2p/lexicons/data/", "lexicons/")


def _normalize_sdist_member(member: str) -> str:
    """Remove an sdist root prefix before checking package-relative paths."""
    for marker in ("kokorog2p/", "lexicons/"):
        index = member.find(marker)
        if index >= 0:
            return member[index:]
    return member


def _forbidden_source_members(members: set[str]) -> list[str]:
    return sorted(
        member
        for member in members
        if any(member.startswith(root) for root in LEGACY_SOURCE_ROOTS)
        and Path(member).suffix in {".json", ".txt", ".dict"}
    )

def _forbidden_development_artifacts(members: set[str]) -> list[str]:
    return sorted(
        member
        for member in members
        if member.endswith((".pyc", ".pyo", ".g2lex"))
        or "__pycache__" in member.split("/")
        or "/.lexphon" in member
        or member.endswith("/.lexphon")
    )


def _check_jsonschema_requirement(path: Path, requires_dist: tuple[str, ...]) -> None:
    from packaging.requirements import InvalidRequirement, Requirement

    for raw in requires_dist:
        try:
            requirement = Requirement(raw)
        except InvalidRequirement:
            continue
        if requirement.name.lower() != "jsonschema":
            continue
        marker = requirement.marker
        marker_text = str(marker) if marker is not None else ""
        if marker is None or "extra" not in marker_text or "dev" not in marker_text:
            raise SystemExit(
                f"{path}: jsonschema must remain a development-only dependency"
            )
def _forbidden_lexicon_members(members: set[str]) -> list[str]:
    return sorted(
        member
        for member in members
        if any(member.startswith(prefix) for prefix in FORBIDDEN_PACKAGE_PREFIXES)
    )


def check_wheel(path: Path, *, require_release_version: bool) -> None:
    """Check required package files and reject migrated lexicon payloads."""
    with zipfile.ZipFile(path) as wheel:
        members = set(wheel.namelist())
        metadata_name = next(
            name for name in members if name.endswith(".dist-info/METADATA")
        )
        metadata = Parser().parsestr(wheel.read(metadata_name).decode("utf-8"))

    missing = sorted(STATIC_REQUIRED_WHEEL_FILES - members)
    if missing:
        raise SystemExit(f"{path}: missing required files: {', '.join(missing)}")
    forbidden = _forbidden_lexicon_members(members)
    if forbidden:
        raise SystemExit(
            f"{path}: migrated lexicon payloads are forbidden: {', '.join(forbidden)}"
        )
    development_members = sorted(
        member
        for member in members
        if member.startswith(("conformance/", "tests/")) or "/conformance/" in member
    )
    if development_members:
        raise SystemExit(
            f"{path}: conformance tooling must not be in the wheel: "
            f"{', '.join(development_members)}"
        )
    development_artifacts = _forbidden_development_artifacts(members)
    if development_artifacts:
        raise SystemExit(
            f"{path}: development artifacts must not be in the wheel: "
            f"{', '.join(development_artifacts)}"
        )
    requires_dist = tuple(metadata.get_all("Requires-Dist") or ())
    _check_jsonschema_requirement(path, requires_dist)
    if not any(
        requirement.lower().startswith("lexphon") for requirement in requires_dist
    ):
        raise SystemExit(f"{path}: Lexphon runtime dependency is missing")
    source_payloads = _forbidden_source_members(members)
    if source_payloads:
        raise SystemExit(
            f"{path}: forbidden source resources: {', '.join(source_payloads)}"
        )
    if require_release_version and metadata.get("Version") == "0.0.0":
        raise SystemExit(f"{path}: release artifacts must not use version 0.0.0")


def check_sdist(path: Path, *, require_release_version: bool = False) -> None:
    """Reject migrated lexicon payloads from a source distribution."""
    with tarfile.open(path, "r:gz") as sdist:
        members = {
            _normalize_sdist_member(member.name) for member in sdist.getmembers()
        }
    source_payloads = _forbidden_source_members(members)
    if source_payloads:
        raise SystemExit(
            f"{path}: forbidden source resources: {', '.join(source_payloads)}"
        )

    forbidden = _forbidden_lexicon_members(members)
    if forbidden:
        raise SystemExit(
            f"{path}: migrated lexicon payloads are forbidden: {', '.join(forbidden)}"
        )
    required_corpus_members = (
        "conformance/manifest.toml",
        "conformance/README.md",
        "conformance/schemas/manifest.schema.json",
        "conformance/schemas/cases.raw.schema.json",
        "conformance/schemas/cases.effective.schema.json",
        "conformance/schemas/cases.taplo.schema.json",
        "conformance/tooling/validate.py",
        "conformance/tooling/loader.py",
        "conformance/tooling/adapter.py",
        "conformance/tooling/audit_python_outputs.py",
        "conformance/cases/es-es/pilot.toml",
        "conformance/cases/es-es/rules.toml",
        "conformance/cases/en-us/lexical-baseline.toml",
        "conformance/cases/en-us/regressions.toml",
        "conformance/cases/it-it/rules.toml",
        "conformance/cases/cs-cz/rules.toml",
        "conformance/migrations/phase-1-inventory.md",
        "conformance/migrations/pilot-v1.md",
        "conformance/migrations/phase-1-report.md",
        "conformance/migrations/phase-2-inventory.md",
        "conformance/migrations/phase-2-report.md",
        "tests/test_conformance.py",
        "tests/test_conformance_adapter.py",
        "tests/test_conformance_validation.py",
        "tests/test_audit_python_outputs.py",
    )
    development_artifacts = _forbidden_development_artifacts(members)
    if development_artifacts:
        raise SystemExit(
            f"{path}: development artifacts must not be in the source distribution: "
            f"{', '.join(development_artifacts)}"
        )
    missing_corpus = sorted(
        required
        for required in required_corpus_members
        if not any(
            member == required or member.endswith("/" + required) for member in members
        )
    )
    if missing_corpus:
        raise SystemExit(
            f"{path}: source distribution is missing conformance members: "
            f"{', '.join(missing_corpus)}"
        )
    if require_release_version and not any(
        member.endswith("/PKG-INFO") for member in members
    ):
        raise SystemExit(f"{path}: source distribution metadata is missing")


def check_installed(*, require_release_version: bool) -> None:
    """Check package configuration and a no-data runtime path."""
    import kokorog2p
    from kokorog2p import available_lexicons, get_g2p
    from kokorog2p.data import (
        load_kokoro_config,
        load_kokoro_v11_de_config,
        load_kokoro_v11_zh_config,
    )

    if require_release_version and kokorog2p.__version__ == "0.0.0":
        raise SystemExit("release artifacts must not use version 0.0.0")
    assert load_kokoro_config()["vocab"]
    assert load_kokoro_v11_de_config()["vocab"]
    assert load_kokoro_v11_zh_config()["vocab"]
    assert "gold" in available_lexicons("en")

    g2p = get_g2p(
        "en-us",
        lexicons=(),
        use_spacy=False,
        use_espeak_fallback=False,
    )
    try:
        assert g2p("unlistedword")
    finally:
        g2p.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, help="wheel to inspect")
    parser.add_argument("--sdist", type=Path, help="source distribution to inspect")
    parser.add_argument("--release", action="store_true", help="reject version 0.0.0")
    args = parser.parse_args()
    if args.wheel:
        check_wheel(args.wheel, require_release_version=args.release)
    if args.sdist:
        check_sdist(args.sdist, require_release_version=args.release)
    check_installed(require_release_version=args.release)


if __name__ == "__main__":
    main()
