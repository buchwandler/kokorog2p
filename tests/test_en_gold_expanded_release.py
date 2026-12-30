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
def test_released_en_us_gold_expanded_uses_layered_v2_or_rejects_v1() -> None:
    store = DataStore()
    installed = {item["id"]: item for item in store.installed()}
    baseline_info = installed["en-us:gold"]
    assert baseline_info["phoneme_encoding"] == "kokoro-v1"

    baseline = g2lex.open(store.path("en-us:gold"))
    expanded = g2lex.open(store.path("en-us:gold-expanded"))
    try:
        contract = expanded.metadata.get("transform", {}).get("layer_contract", {})
        if contract.get("contract_version") != 2:
            with pytest.raises(
                ValueError, match="requires layered asset contract version 2"
            ):
                Lexicon(lexicons=("gold-expanded",), store=store)
            return

        assert contract["asset_role"] == "generated-only"
        assert contract["baseline"]["asset_id"] == "en-us:gold"
        assert contract["generated"]["entry_count"] == len(expanded)
        assert expanded.get("walked") is None

        lexicon = Lexicon(lexicons=("gold-expanded",), store=store)
        try:
            walked = lexicon.resolve("walked")
            assert walked.phonemes == baseline.get("walked")
            assert walked.source == "baseline-exact"

            standalone = lexicon.resolve("unlived")
            assert standalone.phonemes == "ʌnlˈɪvd"
            assert standalone.source == "reviewed-exception"

            contextual = lexicon.resolve("unlived", standalone=False)
            if (
                contract.get("reviewed_exception_payload", {})
                .get("records", [{}])[0]
                .get("scope")
                == "lexical_token"
            ):
                assert contextual.phonemes == "ʌnlˈɪvd"
                assert contextual.source == "reviewed-exception"
            else:
                assert contextual.source == "baseline-derivation"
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
def test_historical_v1_sidecar_marks_unlived_generated() -> None:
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
