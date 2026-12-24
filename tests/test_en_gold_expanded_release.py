from __future__ import annotations

import gzip
import hashlib
import json
import os
from pathlib import Path

import g2lex
import pytest
from lexphon import DataStore

from kokorog2p.en.lexicon import Lexicon

_RELEASE = "2026.12.20"
_EXPANDED_SHA256 = "044648fb11751b4a80b91831746d545ebf5e89bf76ad0cfa59bc53464b646592"
_BASELINE_SHA256 = "b216320b34bf856fe9be41f3aaec00702ff9f65d4ae7708d6972c3afe73d2e55"
_SIDECAR_SHA256 = "744e432c218e438be1ade1decb65a2eb7642959c210e57293f1fbed3d615d980"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@pytest.mark.integration
@pytest.mark.skipif(
    not os.environ.get("KOKOROG2P_EXTERNAL_LEXPHON_DATA"),
    reason="released Lexphon data is not provisioned",
)
def test_released_en_us_gold_expanded_preserves_gold_and_decodes_once() -> None:
    store = DataStore()
    installed = {item["id"]: item for item in store.installed()}
    baseline_info = installed["en-us:gold"]
    expanded_info = installed["en-us:gold-expanded"]
    assert baseline_info["data_version"] == _RELEASE
    assert baseline_info["asset_sha256"] == _BASELINE_SHA256
    assert expanded_info["data_version"] == _RELEASE
    assert expanded_info["asset_sha256"] == _EXPANDED_SHA256

    baseline = g2lex.open(store.path("en-us:gold"))
    expanded = g2lex.open(store.path("en-us:gold-expanded"))
    try:
        assert len(baseline) == 356_764
        assert len(expanded) == 752_041
        assert all(expanded.get(key) == value for key, value in baseline.items())
        assert expanded.get("unlived") == "ʌnlˈɪvd"

        lexicon = Lexicon(lexicons=("gold-expanded",), store=store)
        try:
            hit = lexicon.lookup_hit("unlived")
            assert hit is not None
            assert hit.phoneme_encoding == "kokoro-v1"
            assert lexicon.pronunciation_from_hit(hit) == "ʌnlˈɪvd"
        finally:
            lexicon.close()
    finally:
        baseline.close()
        expanded.close()


@pytest.mark.integration
@pytest.mark.skipif(
    not os.environ.get("KOKOROG2P_EN_US_GOLD_EXPANDED_SIDECAR_PATH"),
    reason="released pronunciation provenance sidecar is not provisioned",
)
def test_released_en_us_gold_expanded_sidecar_marks_unlived_generated() -> None:
    path = Path(os.environ["KOKOROG2P_EN_US_GOLD_EXPANDED_SIDECAR_PATH"])
    assert _sha256(path) == _SIDECAR_SHA256

    metadata = None
    unlived = None
    record_count = 0
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        metadata = json.loads(next(stream))
        for line in stream:
            record = json.loads(line)
            record_count += 1
            if record.get("normalized_key") == "unlived":
                unlived = record

    assert metadata["asset_sha256"] == _EXPANDED_SHA256
    assert metadata["data_version"] == _RELEASE
    assert metadata["record_count"] == 1_374_675
    assert record_count == metadata["record_count"]
    assert unlived is not None
    pronunciation = unlived["output_pronunciations"][0]
    assert pronunciation["kokoro_v1"] == "ʌnlˈɪvd"
    assert pronunciation["provenance_status"] == "generated_unreviewed"
    source = pronunciation["source_references"][0]
    assert source["source"] == "eSpeak-NG"
    assert source["review_status"] == "unreviewed"
