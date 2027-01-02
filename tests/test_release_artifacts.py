"""Direct tests for wheel and source-distribution payload gates."""

import io
import tarfile
import zipfile
from pathlib import Path

import pytest

from scripts.check_release_artifacts import check_sdist, check_wheel

WHEEL_MEMBERS = {
    "kokorog2p/data/kokoro_config.json",
    "kokorog2p/data/kokoro_config_v1.1_de.json",
    "kokorog2p/data/kokoro_config_v1.1_zh.json",
    "kokorog2p/ko/data/table.csv",
    "kokorog2p-0.9.4.dist-info/METADATA",
}


def _write_wheel(path: Path, extra: str | None = None) -> None:
    members = WHEEL_MEMBERS | ({extra} if extra else set())
    with zipfile.ZipFile(path, "w") as wheel:
        for member in members:
            content = (
                "Metadata-Version: 2.1\nName: kokorog2p\nVersion: 0.9.4\n"
                "Requires-Dist: lexphon>=0.2.2,<0.3\n"
                if member.endswith("METADATA")
                else "content"
            )
            wheel.writestr(member, content)


def _write_sdist(path: Path, member: str) -> None:
    with tarfile.open(path, "w:gz") as archive:
        info = tarfile.TarInfo(f"kokorog2p-0.9.4/{member}")
        payload = b"forbidden"
        info.size = len(payload)
        archive.addfile(info, io.BytesIO(payload))


def test_wheel_gate_rejects_forbidden_lexicon_payload(tmp_path: Path) -> None:
    wheel = tmp_path / "kokorog2p.whl"
    _write_wheel(wheel, "kokorog2p/lexicons/data/generated.g2lex")

    with pytest.raises(SystemExit, match="migrated lexicon payloads are forbidden"):
        check_wheel(wheel, require_release_version=True)


def test_sdist_gate_normalizes_prefixed_lexicon_root(tmp_path: Path) -> None:
    sdist = tmp_path / "kokorog2p.tar.gz"
    _write_sdist(sdist, "kokorog2p/lexicons/data/generated.g2lex")

    with pytest.raises(SystemExit, match="migrated lexicon payloads are forbidden"):
        check_sdist(sdist, require_release_version=True)


def _write_release_sdist(path: Path) -> None:
    root = "kokorog2p-0.9.4"
    members = {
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
        "PKG-INFO",
    }
    with tarfile.open(path, "w:gz") as archive:
        for member in sorted(members):
            payload = b"content"
            info = tarfile.TarInfo(f"{root}/{member}")
            info.size = len(payload)
            archive.addfile(info, io.BytesIO(payload))


def test_sdist_gate_requires_conformance_payload(tmp_path: Path) -> None:
    sdist = tmp_path / "kokorog2p.tar.gz"
    _write_release_sdist(sdist)
    check_sdist(sdist, require_release_version=True)

    incomplete = tmp_path / "incomplete.tar.gz"
    with tarfile.open(incomplete, "w:gz") as archive:
        info = tarfile.TarInfo("kokorog2p-0.9.4/PKG-INFO")
        info.size = 7
        archive.addfile(info, io.BytesIO(b"content"))
    with pytest.raises(SystemExit, match="missing conformance members"):
        check_sdist(incomplete, require_release_version=True)


def test_wheel_gate_rejects_tooling_and_jsonschema_runtime_dependency(
    tmp_path: Path,
) -> None:
    wheel = tmp_path / "kokorog2p.whl"
    _write_wheel(wheel, "conformance/tooling/validate.py")
    with pytest.raises(
        SystemExit, match="conformance tooling must not be in the wheel"
    ):
        check_wheel(wheel, require_release_version=True)

    wheel = tmp_path / "jsonschema.whl"
    _write_wheel(wheel)
    with zipfile.ZipFile(wheel) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    metadata_name = next(name for name in members if name.endswith("METADATA"))
    members[metadata_name] = (
        members[metadata_name].decode("utf-8") + "Requires-Dist: jsonschema>=4.0\n"
    ).encode("utf-8")
    with zipfile.ZipFile(wheel, "w") as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    with pytest.raises(SystemExit, match="jsonschema must remain"):
        check_wheel(wheel, require_release_version=True)


def _rewrite_wheel_metadata(wheel: Path, suffix: str) -> None:
    with zipfile.ZipFile(wheel) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    metadata_name = next(name for name in members if name.endswith("METADATA"))
    members[metadata_name] = (
        members[metadata_name].decode("utf-8") + suffix
    ).encode("utf-8")
    with zipfile.ZipFile(wheel, "w") as archive:
        for name, content in members.items():
            archive.writestr(name, content)


def test_wheel_gate_allows_dev_only_jsonschema_and_absent_dependency(
    tmp_path: Path,
) -> None:
    wheel = tmp_path / "dev-only.whl"
    _write_wheel(wheel)
    _rewrite_wheel_metadata(
        wheel, 'Requires-Dist: jsonschema>=4.0; extra == "dev"\n'
    )
    check_wheel(wheel, require_release_version=True)

    absent = tmp_path / "absent.whl"
    _write_wheel(absent)
    check_wheel(absent, require_release_version=True)


def test_wheel_gate_rejects_non_dev_marker_and_development_artifacts(
    tmp_path: Path,
) -> None:
    wheel = tmp_path / "test-extra.whl"
    _write_wheel(wheel)
    _rewrite_wheel_metadata(
        wheel, 'Requires-Dist: jsonschema>=4.0; extra == "test"\n'
    )
    with pytest.raises(SystemExit, match="jsonschema must remain"):
        check_wheel(wheel, require_release_version=True)

    pycache = tmp_path / "pycache.whl"
    _write_wheel(pycache, "kokorog2p/__pycache__/module.cpython-313.pyc")
    with pytest.raises(SystemExit, match="development artifacts"):
        check_wheel(pycache, require_release_version=True)
