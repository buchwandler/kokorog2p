from __future__ import annotations

import hashlib
import os
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
from lexphon import DataStore, LexiconNotInstalledError

from kokorog2p.en.g2p import EnglishG2P
from kokorog2p.en.lexicon import Lexicon
from kokorog2p.lexicons import runtime
from kokorog2p.lexicons.registry import FileLexiconSource, NamedLexiconSource
from kokorog2p.lexicons.runtime import LexiconHit

_EXCEPTION = {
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
_EXCEPTION_PAYLOAD = {
    "schema_version": 2,
    "sha256": "exception-payload-hash",
    "records": [_EXCEPTION],
}


class FakeSelected:
    def __init__(
        self,
        name: str,
        values: Mapping[str, object],
        *,
        source_kind: str = "named",
    ) -> None:
        self.name = name
        self.values = values
        self.source_kind = source_kind

    def get_hit(self, word: str) -> LexiconHit | None:
        if word not in self.values:
            return None
        return LexiconHit(
            value=self.values[word],
            name=self.name,
            rating=4,
            kind="pronunciation",
            phoneme_encoding="kokoro-v1",
            lexicon_id=f"en-us:{self.name}",
            metadata={"id": f"en-us:{self.name}"},
            source_kind=self.source_kind,
        )

    def metadata(self, name: str) -> Mapping[str, object]:
        if name == "gold-expanded":
            return {
                "asset_metadata": {
                    "transform": {
                        "layer_contract": {
                            "reviewed_exception_payload": _EXCEPTION_PAYLOAD
                        }
                    }
                }
            }
        if name == "gold":
            return {
                "asset_metadata": {
                    "data_version": "baseline-v1",
                    "logical_sha256": "b" * 64,
                }
            }
        return {}

    def __contains__(self, word: object) -> bool:
        return word in self.values

    def close(self) -> None:
        pass


class CompositeSelected:
    def __init__(self, sources: Sequence[FakeSelected]) -> None:
        self.sources = sources

    def get_hit(self, word: str) -> LexiconHit | None:
        for source in self.sources:
            hit = source.get_hit(word)
            if hit is not None:
                return hit
        return None

    def __contains__(self, word: object) -> bool:
        return any(word in source for source in self.sources)

    def close(self) -> None:
        pass


def _install_sources(
    monkeypatch: Any, assets: Mapping[str, Mapping[str, object]]
) -> None:
    def selected(name: str, *, source_kind: str = "named") -> FakeSelected:
        return FakeSelected(name, assets.get(name, {}), source_kind=source_kind)

    def open_selected(
        language: str, names: tuple[str, ...], **kwargs: object
    ) -> FakeSelected:
        assert language == "en-us"
        return selected(names[0])

    def open_sources(language: str, sources: Sequence[object], **kwargs: object):
        assert language == "en-us"
        resolved = []
        for source in sources:
            if isinstance(source, FileLexiconSource):
                resolved.append(selected("local-g2lex", source_kind="file"))
            elif isinstance(source, NamedLexiconSource):
                resolved.append(selected(source.name))
            else:
                raise TypeError(f"unexpected source: {source!r}")
        return CompositeSelected(resolved)

    monkeypatch.setattr("kokorog2p.en.lexicon.open_selected", open_selected)
    monkeypatch.setattr("kokorog2p.en.lexicon.open_sources", open_sources)


def test_baseline_morphology_and_reviewed_exception_precede_generated_layer(
    monkeypatch: Any,
) -> None:
    _install_sources(
        monkeypatch,
        {
            "gold": {"walk": "sˈi"},
            "gold-expanded": {"walked": "bˈit", "unlived": "bˈit"},
        },
    )
    lexicon = Lexicon()
    try:
        walked = lexicon.resolve("walked")
        assert walked.phonemes == "sˈid"
        assert walked.source == "baseline-derivation"
        assert walked.details["asset_id"] == "en-us:gold"

        standalone = lexicon.resolve("unlived")
        assert standalone.phonemes == "ʌnlˈɪvd"
        assert standalone.source == "reviewed-exception"
        assert (
            standalone.details["exception_payload_sha256"] == "exception-payload-hash"
        )

        contextual = lexicon.resolve("unlived", standalone=False)
        assert contextual.phonemes == "ʌnlˈɪvd"
        assert contextual.source == "reviewed-exception"
    finally:
        lexicon.close()


def test_exact_baseline_and_explicit_sources_keep_precedence(monkeypatch: Any) -> None:
    _install_sources(
        monkeypatch,
        {
            "gold": {"unlived": "bˈi"},
            "gold-expanded": {
                "unlived": "bˈit",
                "walked": "bˈit",
                "blockedword": "bˈit",
            },
            "local-g2lex": {
                "walked": "sˈi",
                "blockedword": None,
                "a": "sˈi",
            },
        },
    )
    lexicon = Lexicon(g2lex_files=(FileLexiconSource("override.g2lex"),))
    try:
        exact_baseline = lexicon.resolve("unlived")
        assert exact_baseline.phonemes == "bˈi"
        assert exact_baseline.source == "baseline-exact"

        explicit = lexicon.resolve("walked")
        assert explicit.phonemes == "sˈi"
        assert explicit.source == "local-g2lex"

        explicit_special = lexicon.resolve("a")
        assert explicit_special.phonemes == "sˈi"
        assert explicit_special.source == "local-g2lex"

        blocked = lexicon.resolve("blockedword")
        assert blocked.phonemes is None
        assert blocked.blocked
        assert blocked.source == "selected-source-block"
    finally:
        lexicon.close()


def test_explicit_named_source_precedes_generated_layer(monkeypatch: Any) -> None:
    _install_sources(
        monkeypatch,
        {
            "gold": {},
            "gold-expanded": {"sharedword": "bˈit"},
            "lexhint": {"sharedword": "sˈi", "lateword": "sˈi"},
        },
    )
    lexicon = Lexicon(lexicons=("gold-expanded", "lexhint"))
    try:
        generated = lexicon.resolve("sharedword")
        assert generated.phonemes == "sˈi"
        assert generated.source == "named-lexicon"

        late = lexicon.resolve("lateword")
        assert late.phonemes == "sˈi"
        assert late.source == "named-lexicon"
    finally:
        lexicon.close()


def test_generated_layer_lookup_normalizes_case(monkeypatch: Any) -> None:
    _install_sources(
        monkeypatch,
        {
            "gold": {},
            "gold-expanded": {"an'gaafaru": "ˈæŋɡɑfˌɑɹɹu"},
        },
    )
    lexicon = Lexicon()
    try:
        resolved = lexicon.resolve("An'gaafaru")
        assert resolved.phonemes == "ˈæŋɡɑfˌɑɹɹu"
        assert resolved.source == "generated-entry"
    finally:
        lexicon.close()


def test_g2p_records_reviewed_exception_in_standalone_and_sentence_contexts(
    monkeypatch: Any,
) -> None:
    _install_sources(
        monkeypatch,
        {
            "gold": {},
            "gold-expanded": {"unlived": "bˈit"},
        },
    )
    g2p = EnglishG2P(use_spacy=False, use_espeak_fallback=False)
    try:
        standalone = next(token for token in g2p("unlived") if token.is_word)
        assert standalone.phonemes == "ʌnlˈɪvd"
        assert standalone.get("pronunciation_source") == "reviewed-exception"
        assert (
            standalone.get("pronunciation_lexicon_id")
            == "en-us:gold-expanded:reviewed-exceptions"
        )

        for text in ("He unlived his former life.", "An unlived life."):
            contextual = next(token for token in g2p(text) if token.text == "unlived")
            assert contextual.phonemes == "ʌnlˈɪvd"
            assert contextual.get("pronunciation_source") == "reviewed-exception"
    finally:
        g2p.lexicon.close()


@pytest.mark.integration
@pytest.mark.skipif(
    not os.environ.get("KOKOROG2P_EN_US_GOLD_EXPANDED_CANDIDATE_PATH"),
    reason="candidate layered asset path is not configured",
)
def test_candidate_asset_runs_through_packed_layered_lookup(monkeypatch: Any) -> None:
    candidate = Path(os.environ["KOKOROG2P_EN_US_GOLD_EXPANDED_CANDIDATE_PATH"])
    store = DataStore()
    try:
        store.path("en-us:gold")
    except LexiconNotInstalledError:
        pytest.skip("en-us:gold is not installed")
    asset_sha256 = hashlib.sha256(candidate.read_bytes()).hexdigest()

    class CandidateStore:
        root = store.root

        def path(self, identifier: str) -> Path:
            if identifier == "en-us:gold-expanded":
                return candidate
            return store.path(identifier)

        def metadata(self, identifier: str) -> Mapping[str, object] | None:
            if identifier == "en-us:gold-expanded":
                return {"id": identifier, "asset_sha256": asset_sha256}
            return store.metadata(identifier)

    monkeypatch.setattr(runtime.importlib.metadata, "version", lambda _: "0.9.21")
    g2p = EnglishG2P(
        use_spacy=False,
        use_espeak_fallback=False,
        store=CandidateStore(),
    )
    try:
        standalone = next(token for token in g2p("unlived") if token.is_word)
        assert standalone.get("pronunciation_source") == "reviewed-exception"
        assert standalone.phonemes == "ʌnlˈɪvd"

        contextual = next(
            token for token in g2p("unlived today") if token.text == "unlived"
        )
        assert contextual.get("pronunciation_source") == "reviewed-exception"
        assert contextual.phonemes == "ʌnlˈɪvd"

        walked = next(token for token in g2p("walked") if token.is_word)
        assert walked.get("pronunciation_source") == "baseline-exact"
    finally:
        g2p.lexicon.close()
        runtime.clear_resource_cache()
