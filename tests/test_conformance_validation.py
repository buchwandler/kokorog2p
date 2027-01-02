from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib  # type: ignore[no-redef]
from jsonschema import Draft4Validator, Draft202012Validator

from conformance.tooling.loader import CorpusValidationError, load_records
from conformance.tooling.validate import (
    ROOT,
    main,
    resolve_locales,
    select_records,
    validate_corpus,
)

CORE_PROFILE = """[resource_profiles.core]
kind = "core"
description = "Offline native core"
backend = "kokorog2p"
resources = []

[resource_profiles.core.options]
lexicons = []
backend = "kokorog2p"
use_espeak_fallback = false
use_goruut_fallback = false
use_spacy = false
use_cli = false
use_normalizer_rules = true
strict_stress = false
return_ids = false
return_phonemes = true
"""

VALID_CASE = """[defaults]
locale = "es-es"
operation = "phonemize_prepared"
resource_profile = "core"
config = { use_normalizer_rules = true, strict_stress = true }

[[test]]
id = "es-one"
input = "hola"
outputs = ["ola"]
"""


def make_corpus(
    tmp_path: Path,
    case_text: str = VALID_CASE,
    *,
    maturity: str = "stable",
    required_ids: list[str] | None = None,
    extra_profile: str = "",
) -> Path:
    root = tmp_path / "project"
    conformance = root / "conformance"
    shutil.copytree(ROOT / "conformance" / "schemas", conformance / "schemas")
    cases = conformance / "cases" / "es-es"
    cases.mkdir(parents=True)
    (cases / "pilot.toml").write_text(case_text, encoding="utf-8")
    ids = ["es-one"] if required_ids is None else required_ids
    ids_text = "[" + ", ".join(json.dumps(item) for item in ids) + "]"
    (conformance / "manifest.toml").write_text(
        f"""schema_version = 1
case_version = 1

[locale_aliases]
spanish = "es-es"

{extra_profile}
{CORE_PROFILE}
[locales.es-es]
maturity = "{maturity}"
required_files = ["cases/es-es/pilot.toml"]
optional_files = []
required_ids = {ids_text}

[locales.en-us]
maturity = "planned"
required_files = []
optional_files = []
required_ids = []

[locales.de-de]
maturity = "planned"
required_files = []
optional_files = []
required_ids = []
""",
        encoding="utf-8",
    )
    return root


def test_committed_corpus_validates_with_expected_counts_and_immutability() -> None:
    report = validate_corpus()
    assert report.errors == ()
    assert report.gaps == ()
    assert report.case_count == 99
    assert report.by_locale == {
        "cs-cz": 16,
        "en-us": 2,
        "es-es": 49,
        "it-it": 32,
    }
    assert report.by_maturity == {"stable": 99}
    assert report.by_profile == {"core": 97, "en-us-gold-expanded": 2}
    record = next(record for record in report.records if record.id == "es-basic-hola")
    assert record.values["outputs"] == ("ola",)
    assert record.profile == "core"
    with pytest.raises(TypeError):
        record.values["outputs"] = ("changed",)  # type: ignore[index]


def test_manifest_locales_match_runtime_support_and_aliases_resolve_directly() -> None:
    from kokorog2p import normalize_language_code, supported_languages

    manifest = tomllib.loads(
        (ROOT / "conformance" / "manifest.toml").read_text(encoding="utf-8")
    )
    assert set(manifest["locales"]) == set(supported_languages())
    aliases = manifest["locale_aliases"]
    assert resolve_locales(["SPANISH"], manifest["locales"], aliases) == frozenset(
        {"es-es"}
    )
    assert resolve_locales(["en"], manifest["locales"], aliases) == frozenset({"en-us"})
    assert resolve_locales(["pt-pt"], manifest["locales"], aliases) == frozenset(
        {"pt-pt"}
    )
    assert normalize_language_code("es") == "es-es"


def test_valid_minimal_and_full_cases_empty_and_unicode_preserve_exact_values(
    tmp_path: Path,
) -> None:
    case_text = """[[test]]
id = "es-empty"
locale = "es-es"
operation = "phonemize_prepared"
input = ""
outputs = [""]

[[test]]
id = "es-full"
locale = "es-es"
operation = "phonemize_prepared"
resource_profile = "core"
input = "cafe\\u0301  "
outputs = ["cafe\\u0301  "]
predicates = [
  { kind = "prefix", value = "caf" },
  { kind = "suffix", value = "  " },
  { kind = "contains", value = "\\u0301" },
  { kind = "not_contains", value = "xyz" },
  { kind = "not_equals", value = "" },
]
config = { use_normalizer_rules = false }
note = "documentation only; never forwarded"

[[test]]
id = "es-nfc"
locale = "es-es"
operation = "phonemize_prepared"
input = "caf\\u00e9  "
outputs = ["caf\\u00e9  "]
predicates = [
  { kind = "prefix", value = "caf" },
  { kind = "suffix", value = "  " },
  { kind = "not_equals", value = "" },
  { kind = "nfc" },
]

[[test]]
id = "es-alternatives"
locale = "es-es"
operation = "phonemize_prepared"
input = "hola"
outputs = ["hola", "ola"]
predicates = [
  { kind = "contains", value = "ol" },
  { kind = "not_equals", value = "" },
]
"""
    root = make_corpus(
        tmp_path,
        case_text,
        required_ids=["es-empty", "es-full", "es-nfc", "es-alternatives"],
    )
    report = validate_corpus(root)
    assert report.errors == ()
    assert report.case_count == 4
    full = next(record for record in report.records if record.id == "es-full")
    assert full.values["input"] == "cafe\u0301  "
    assert full.values["outputs"] == ("cafe\u0301  ",)
    assert full.values["config"] == {"use_normalizer_rules": False}
    assert full.values["note"].startswith("documentation only")
    alternatives = next(
        record for record in report.records if record.id == "es-alternatives"
    )
    assert alternatives.values["outputs"] == ("hola", "ola")


def test_shallow_config_replacement_and_not_equals_empty(tmp_path: Path) -> None:
    case_text = (
        VALID_CASE.replace(
            'outputs = ["ola"]',
            'outputs = ["ola"]\nconfig = { use_normalizer_rules = false }',
        )
        + """
[[test]]
id = "es-not-equals"
input = "hola"
predicates = [{ kind = "not_equals", value = "" }]
config = { strict_stress = false }
"""
    )
    root = make_corpus(tmp_path, case_text, required_ids=["es-one", "es-not-equals"])
    report = validate_corpus(root)
    assert report.errors == ()
    first = next(record for record in report.records if record.id == "es-one")
    second = next(record for record in report.records if record.id == "es-not-equals")
    assert dict(first.values["config"]) == {"use_normalizer_rules": False}
    assert dict(second.values["config"]) == {"strict_stress": False}


def test_duplicate_effective_requests_rejected_even_when_expectations_match(
    tmp_path: Path,
) -> None:
    case_text = (
        VALID_CASE
        + """
[[test]]
id = "es-copy"
input = "hola"
outputs = ["different"]
"""
    )
    report = validate_corpus(make_corpus(tmp_path, case_text, required_ids=["es-one"]))
    assert any("duplicate effective request" in error for error in report.errors)
    assert any("es-copy" in error for error in report.errors)


def test_global_duplicate_ids_and_inconsistent_outputs_predicates_are_rejected(
    tmp_path: Path,
) -> None:
    case_text = (
        VALID_CASE
        + """
[[test]]
id = "es-one"
input = "otra"
outputs = ["otra"]

[[test]]
id = "es-inconsistent"
input = "inconsistente"
outputs = ["value"]
predicates = [{ kind = "contains", value = "missing" }]
"""
    )
    report = validate_corpus(
        make_corpus(tmp_path, case_text, required_ids=["es-one", "es-inconsistent"])
    )
    assert any("duplicate global case id" in error for error in report.errors)
    assert any("does not satisfy predicates[0]" in error for error in report.errors)


@pytest.mark.parametrize(
    ("case_text", "expected"),
    [
        ('[[test]\nid = "broken"\n', "TOML parse failed"),
        (VALID_CASE.replace('outputs = ["ola"]', "outputs = []"), "outputs"),
        (
            VALID_CASE.replace('outputs = ["ola"]', 'outputs = ["ola", "ola"]'),
            "outputs",
        ),
        (VALID_CASE.replace('input = "hola"', "input = 4"), "input"),
        (VALID_CASE.replace('outputs = ["ola"]', 'outputs = "ola"'), "outputs"),
        (VALID_CASE.replace('id = "es-one"', 'id = "Upper"'), "id"),
        (
            VALID_CASE.replace(
                "use_normalizer_rules = true",
                "use_normalizer_rules = 1",
            ),
            "use_normalizer_rules",
        ),
        (
            VALID_CASE.replace(
                "use_normalizer_rules = true",
                "mystery = true",
            ),
            "mystery",
        ),
        (
            VALID_CASE.replace(
                'operation = "phonemize_prepared"', 'operation = "prepare"'
            ),
            "prepare",
        ),
        (
            VALID_CASE.replace("strict_stress = true", "strict_stress = 1"),
            "strict_stress",
        ),
        (VALID_CASE.replace('locale = "es-es"', 'locale = "zz"'), "locale"),
        (
            VALID_CASE.replace(
                'resource_profile = "core"', 'resource_profile = "missing"'
            ),
            "unknown execution profile",
        ),
    ],
)
def test_invalid_case_data_is_rejected(
    tmp_path: Path, case_text: str, expected: str
) -> None:
    report = validate_corpus(make_corpus(tmp_path, case_text))
    assert report.errors
    assert any(expected in error for error in report.errors)


def test_unknown_fields_in_defaults_and_effective_records_are_rejected(
    tmp_path: Path,
) -> None:
    defaults_with_id = VALID_CASE.replace(
        'locale = "es-es"',
        'locale = "es-es"\nid = "not-allowed"',
    )
    report = validate_corpus(make_corpus(tmp_path, defaults_with_id))
    assert any(
        "defaults" in error
        and "not-allowed" in error
        or "additionalProperties" in error
        for error in report.errors
    )
    invalid_nested = VALID_CASE.replace(
        "config = { use_normalizer_rules = true, strict_stress = true }",
        "config = { nested = { arbitrary = true } }",
    )
    report = validate_corpus(make_corpus(tmp_path / "nested", invalid_nested))
    assert report.errors
    assert any("config" in error for error in report.errors)


def test_invalid_versions_missing_files_ids_and_development_gaps(
    tmp_path: Path,
) -> None:
    root = make_corpus(tmp_path)
    manifest_path = root / "conformance" / "manifest.toml"
    text = manifest_path.read_text(encoding="utf-8")
    manifest_path.write_text(
        text.replace("case_version = 1", "case_version = 2"), encoding="utf-8"
    )
    report = validate_corpus(root)
    assert any("case_version" in error for error in report.errors)

    root = make_corpus(tmp_path / "missing")
    case_path = root / "conformance" / "cases" / "es-es" / "pilot.toml"
    case_path.unlink()
    report = validate_corpus(root)
    assert any("missing required case file" in error for error in report.errors)
    assert any("missing required case id 'es-one'" in error for error in report.errors)

    root = make_corpus(tmp_path / "dev", maturity="development")
    case_path = root / "conformance" / "cases" / "es-es" / "pilot.toml"
    case_path.unlink()
    report = validate_corpus(root)
    assert report.errors == ()
    assert any("development gap" in gap for gap in report.gaps)
    assert any("missing required case id" in gap for gap in report.gaps)


def test_aliases_cycles_collisions_and_unknown_targets_are_rejected(
    tmp_path: Path,
) -> None:
    root = make_corpus(tmp_path)
    manifest_path = root / "conformance" / "manifest.toml"
    text = manifest_path.read_text(encoding="utf-8")
    manifest_path.write_text(
        text.replace(
            'spanish = "es-es"',
            'spanish = "es-es"\nes-es = "es-es"\na = "b"\nb = "a"\n'
            'unknown = "not-real"',
        ),
        encoding="utf-8",
    )
    report = validate_corpus(root)
    assert any("collides with canonical" in error for error in report.errors)
    assert any("alias cycle" in error for error in report.errors)
    assert any("unknown locale target" in error for error in report.errors)


def test_paths_symlinks_unlisted_files_and_locale_mismatch_are_rejected(
    tmp_path: Path,
) -> None:
    root = make_corpus(tmp_path)
    manifest_path = root / "conformance" / "manifest.toml"
    text = manifest_path.read_text(encoding="utf-8")
    manifest_path.write_text(
        text.replace("cases/es-es/pilot.toml", "../escape.toml"), encoding="utf-8"
    )
    report = validate_corpus(root)
    assert any("traversal" in error for error in report.errors)

    root = make_corpus(tmp_path / "unlisted")
    cases = root / "conformance" / "cases"
    (cases / "es-es" / "extra.toml").write_text(
        VALID_CASE.replace('id = "es-one"', 'id = "es-extra"'), encoding="utf-8"
    )
    (cases / "fr-fr").mkdir()
    report = validate_corpus(root)
    assert any("unlisted corpus file" in error for error in report.errors)
    assert any("unknown locale directory" in error for error in report.errors)
    assert any("locale" in error and "directory" in error for error in report.errors)

    root = make_corpus(
        tmp_path / "mismatch",
        VALID_CASE.replace('locale = "es-es"', 'locale = "en-us"'),
    )
    report = validate_corpus(root)
    assert any("expected 'es-es'" in error for error in report.errors)

    root = make_corpus(tmp_path / "symlink")
    target = tmp_path / "outside.toml"
    target.write_text(VALID_CASE, encoding="utf-8")
    case_path = root / "conformance" / "cases" / "es-es" / "pilot.toml"
    try:
        case_path.unlink()
        case_path.symlink_to(target)
    except OSError:
        pytest.skip("symlinks are not supported on this platform")
    report = validate_corpus(root)
    assert any("symlink" in error for error in report.errors)


def test_predicate_validation_and_unknown_profile_configuration(tmp_path: Path) -> None:
    case_text = VALID_CASE.replace(
        'outputs = ["ola"]',
        "predicates = [\n"
        '  { kind = "contains", value = "" },\n'
        '  { kind = "mystery", value = "x" },\n'
        '  { kind = "nfc", value = "not-allowed" },\n'
        "]\n",
    )
    report = validate_corpus(make_corpus(tmp_path, case_text))
    assert any("empty operand" in error for error in report.errors)
    assert any("unsupported predicate kind" in error for error in report.errors)
    assert any(
        "nfc predicate does not accept a value" in error for error in report.errors
    )

    root = make_corpus(tmp_path / "profile")
    manifest_path = root / "conformance" / "manifest.toml"
    manifest = manifest_path.read_text(encoding="utf-8").replace(
        "use_spacy = false",
        "use_spacy = true",
    )
    manifest_path.write_text(manifest, encoding="utf-8")
    report = validate_corpus(root)
    assert any("core profile must be offline" in error for error in report.errors)

    extra = """[resource_profiles.extra]
kind = "core"
description = "bad unselected profile"
backend = "kokorog2p"
resources = []
[resource_profiles.extra.options]
lexicons = []
backend = "kokorog2p"
use_espeak_fallback = false
use_goruut_fallback = false
use_spacy = false
use_cli = false
use_normalizer_rules = true
strict_stress = false
return_ids = false
return_phonemes = true
unknown = true
"""
    root = make_corpus(tmp_path / "unselected", extra_profile=extra)
    report = validate_corpus(root)
    assert any("unselected" in error or "unknown" in error for error in report.errors)


def test_filtering_and_selection_rules_and_unselected_invalid_file(
    tmp_path: Path,
) -> None:
    root = make_corpus(tmp_path)
    report = validate_corpus(root, ["spanish"])
    assert report.errors == ()
    assert report.case_count == 1
    filtered = validate_corpus(root, ["en-us"])
    assert filtered.errors == ()
    assert filtered.case_count == 0

    with pytest.raises(ValueError, match="no executable conformance cases"):
        load_records(root, locales=["en-us"])
    selected = load_records(root, locales=["spanish"])
    assert [record.id for record in selected] == ["es-one"]
    with pytest.raises(ValueError, match="unknown conformance profile"):
        load_records(root, profiles=["missing"])
    with pytest.raises(ValueError, match="no executable conformance cases"):
        load_records(root, locales=["de-de"])
    with pytest.raises(ValueError, match="unknown conformance locale"):
        load_records(root, locales=["zz"])

    root = make_corpus(tmp_path / "invalid")
    manifest_path = root / "conformance" / "manifest.toml"
    manifest_path.write_text(
        manifest_path.read_text(encoding="utf-8").replace(
            '[locales.de-de]\nmaturity = "planned"\nrequired_files = []\n'
            "optional_files = []\nrequired_ids = []",
            '[locales.de-de]\nmaturity = "planned"\nrequired_files = []\n'
            'optional_files = ["cases/de-de/bad.toml"]\nrequired_ids = []',
        ),
        encoding="utf-8",
    )
    bad = root / "conformance" / "cases" / "de-de"
    bad.mkdir(parents=True)
    (bad / "bad.toml").write_text("[[test]\n", encoding="utf-8")
    report = validate_corpus(root)
    assert any("TOML parse failed" in error for error in report.errors)
    with pytest.raises(CorpusValidationError, match="TOML parse failed"):
        load_records(root, locales=["spanish"])


def test_development_and_planned_selection_rules(tmp_path: Path) -> None:
    root = make_corpus(tmp_path, maturity="development")
    report = validate_corpus(root)
    assert report.errors == ()
    with pytest.raises(ValueError, match="no executable"):
        load_records(root)
    selected = load_records(root, include_development=True)
    assert [record.id for record in selected] == ["es-one"]

    planned = make_corpus(tmp_path / "planned", maturity="planned")
    report = validate_corpus(planned)
    assert report.errors == ()
    with pytest.raises(ValueError, match="no executable"):
        load_records(planned, include_development=True)


def test_report_json_is_deterministic_and_contains_no_absolute_paths(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make_corpus(tmp_path)
    assert main(["--json", "--root", str(root)]) == 0
    first = capsys.readouterr().out
    assert main(["--json", "--root", str(root)]) == 0
    second = capsys.readouterr().out
    assert first == second
    payload = json.loads(first)
    assert set(payload) == {
        "status",
        "case_count",
        "by_locale",
        "by_maturity",
        "by_profile",
        "diagnostics",
        "development_gaps",
    }
    assert str(root) not in first
    assert payload["status"] == "valid"

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "conformance.tooling.validate",
            "--json",
            "--root",
            str(root),
            "--locale",
            "spanish",
        ],
        cwd=tmp_path,
        env={"PYTHONPATH": str(ROOT)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["case_count"] == 1


def test_schema_files_are_valid_local_draft_schemas() -> None:
    schema_dir = ROOT / "conformance" / "schemas"
    raw = json.loads((schema_dir / "cases.raw.schema.json").read_text(encoding="utf-8"))
    effective = json.loads(
        (schema_dir / "cases.effective.schema.json").read_text(encoding="utf-8")
    )
    manifest = json.loads(
        (schema_dir / "manifest.schema.json").read_text(encoding="utf-8")
    )
    taplo = json.loads(
        (schema_dir / "cases.taplo.schema.json").read_text(encoding="utf-8")
    )
    Draft202012Validator.check_schema(raw)
    Draft202012Validator.check_schema(effective)
    Draft202012Validator.check_schema(manifest)
    Draft4Validator.check_schema(taplo)
    case = tomllib.loads(VALID_CASE)
    assert Draft202012Validator(raw).is_valid(case)
    assert Draft4Validator(taplo).is_valid(case)
    invalid = {**case, "unknown": True}
    assert not Draft202012Validator(raw).is_valid(invalid)
    assert not Draft4Validator(taplo).is_valid(invalid)


def test_validator_does_not_import_runtime_or_optional_dependencies() -> None:
    code = r"""
import sys
class Blocker:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'kokorog2p', 'lexphon', 'g2lex', 'spacy'}:
            raise AssertionError(f'forbidden runtime import: {fullname}')
        return None
sys.meta_path.insert(0, Blocker())
from conformance.tooling.validate import ROOT, validate_corpus
report = validate_corpus(ROOT)
assert not report.errors, report.errors
print(report.case_count)
"""
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "99"


def test_select_records_rejects_empty_profile_selector() -> None:
    manifest = tomllib.loads(
        (ROOT / "conformance" / "manifest.toml").read_text(encoding="utf-8")
    )
    report = validate_corpus()
    with pytest.raises(ValueError, match="invalid profile selector"):
        select_records(
            report.records,
            manifest["locales"],
            manifest["locale_aliases"],
            manifest["resource_profiles"],
            requested_profiles=[""],
        )
    with pytest.raises(ValueError, match="invalid locale selector"):
        resolve_locales([""], manifest["locales"], manifest["locale_aliases"])
