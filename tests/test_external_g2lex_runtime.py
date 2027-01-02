import hashlib
import json
from pathlib import Path

import pytest
from lexphon.errors import LexiconNotInstalledError

from kokorog2p.lexicons import runtime
from kokorog2p.lexicons.registry import get_lexicon_spec


class FakeStore:
    def __init__(self, root: Path, available: bool = True) -> None:
        self.root = root
        self.available = available

    def path(self, identifier: str) -> Path:
        if not self.available:
            raise LexiconNotInstalledError(identifier)
        return self.root / f"{identifier.replace(':', '_')}.g2lex"

    def metadata(self, identifier: str) -> dict[str, object]:
        if identifier == "en-us:gold":
            return {
                "id": identifier,
                "entry_count": 1,
                "logical_sha256": "b" * 64,
            }
        return {"id": identifier}


class FakeLexicon(dict):
    def __init__(self, asset_id: str = "en-us:gold") -> None:
        super().__init__({"hello": "hɛˈloʊ"})
        self.metadata = {"id": asset_id}
        self.closed = False

    def close(self) -> None:
        self.closed = True


class FakeAsset:
    def __init__(self, metadata: dict[str, object]) -> None:
        self.metadata = metadata
        self.closed = False

    def close(self) -> None:
        self.closed = True


def test_external_runtime_opens_read_only_and_keys_cache_by_store(
    monkeypatch, tmp_path
) -> None:
    runtime.clear_resource_cache()
    handles = []

    def fake_open(path):
        handle = FakeLexicon()
        handles.append(handle)
        return handle

    monkeypatch.setattr(runtime.g2lex, "open", fake_open)
    first_store = FakeStore(tmp_path / "one")
    second_store = FakeStore(tmp_path / "two")
    for store in (first_store, second_store):
        store.root.mkdir()
        store.path("en-us:gold").write_bytes(b"gold")

    first = runtime.open_selected("en-us", ("gold",), store=first_store)
    second = runtime.open_selected("en-us", ("gold",), store=second_store)
    assert first.get_hit("hello").lexicon_id == "en-us:gold"
    assert second.get_hit("hello").lexicon_id == "en-us:gold"
    assert len(handles) == 2
    assert runtime.resource_cache_info().currsize == 2
    first.close()
    second.close()
    runtime.clear_resource_cache()
    assert all(handle.closed for handle in handles)


def test_gold_expanded_resource_cache_includes_baseline_identity(
    monkeypatch, tmp_path
) -> None:
    runtime.clear_resource_cache()
    handles = []

    def fake_open(path):
        asset_id = path.name.removesuffix(".g2lex").replace("_", ":")
        handle = FakeLexicon(asset_id)
        handles.append(handle)
        return handle

    monkeypatch.setattr(runtime.g2lex, "open", fake_open)
    monkeypatch.setattr(runtime, "_validate_gold_expanded_contract", lambda *args: {})
    store = FakeStore(tmp_path)
    store.root.mkdir(exist_ok=True)
    store.path("en-us:gold-expanded").write_bytes(b"expanded")
    baseline_path = store.path("en-us:gold")
    baseline_path.write_bytes(b"baseline-one")

    first = runtime.open_selected("en-us", ("gold-expanded",), store=store)
    baseline_path.write_bytes(b"baseline-two")
    second = runtime.open_selected("en-us", ("gold-expanded",), store=store)

    assert len(handles) == 2
    assert runtime.resource_cache_info().currsize == 2
    first.close()
    second.close()
    runtime.clear_resource_cache()
    assert all(handle.closed for handle in handles)


def test_missing_external_asset_is_actionable(tmp_path) -> None:
    with pytest.raises(
        LexiconNotInstalledError,
        match="lexphon data install en-us:gold",
    ):
        runtime.open_selected(
            "en-us", ("gold",), store=FakeStore(tmp_path, available=False)
        )


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("0.9.21", (0, 9, 21)),
        ("0.9.23.dev0+g2eea97329", (0, 9, 23)),
        ("0.1.dev1+g9c91cdce6", (0, 1, 0)),
    ],
)
def test_version_parts(version: str, expected: tuple[int, int, int]) -> None:
    assert runtime._version_parts(version, label="consumer") == expected


def test_gold_expanded_contract_accepts_replacement_data_version(
    monkeypatch, tmp_path
) -> None:
    record = {
        "id": "unlived-lexical-token-v2",
        "spelling": "unlived",
        "normalized_key": "unlived",
        "phoneme_encoding": "kokoro-v1",
        "kokoro_v1": "ʌnlˈɪvd",
        "scope": "lexical_token",
        "scope_definition": (
            "one lexical token after consumer tokenization, whether standalone or "
            "in sentence context; does not override an exact baseline entry"
        ),
        "selectors": [],
        "evidence": "owner-confirmed regression contexts",
        "review_status": "owner_confirmed_lexical_token_scope",
        "overrides_exact_baseline": False,
    }
    exception_body = {"schema_version": 2, "records": [record]}
    exception_hash = hashlib.sha256(
        json.dumps(
            exception_body, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
    ).hexdigest()
    contract = {
        "contract_version": 2,
        "schema_version": 1,
        "asset_role": "generated-only",
        "phoneme_encoding": "kokoro-v1",
        "minimum_consumer_version": "0.9.21",
        "generated": {
            "asset_id": "en-us:gold-expanded",
            "entry_count": 1,
            "logical_sha256": "a" * 64,
        },
        "baseline": {
            "asset_id": "en-us:gold",
            "entry_count": 1,
            "logical_sha256": "b" * 64,
        },
        "reviewed_exception_payload": {
            "schema_version": 2,
            "records": [record],
            "sha256": exception_hash,
        },
    }
    expanded = FakeAsset(
        {
            "id": "en-us:gold-expanded",
            "contract_version": 2,
            "entry_count": 1,
            "logical_sha256": "a" * 64,
            "data_version": "task-0025-v2",
            "transform": {"layer_contract": contract},
        }
    )
    baseline = FakeAsset(
        {
            "id": "en-us:gold",
            "entry_count": 1,
            "logical_sha256": "b" * 64,
            "data_version": "data-2026.12.20",
        }
    )
    monkeypatch.setattr(runtime.importlib.metadata, "version", lambda _: "0.9.21")
    monkeypatch.setattr(runtime.g2lex, "open", lambda path: baseline)

    validated = runtime._validate_gold_expanded_contract(
        get_lexicon_spec("en-us", "gold-expanded"),
        FakeStore(tmp_path),
        expanded,
    )

    assert validated["minimum_consumer_version"] == "0.9.21"
    assert baseline.closed
    monkeypatch.setattr(runtime.importlib.metadata, "version", lambda _: "0.9.20")
    with pytest.raises(ValueError, match="requires KokoroG2P >= 0.9.21"):
        runtime._validate_gold_expanded_contract(
            get_lexicon_spec("en-us", "gold-expanded"),
            FakeStore(tmp_path),
            expanded,
        )
