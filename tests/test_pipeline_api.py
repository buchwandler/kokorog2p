"""Tests for pipeline-friendly phonemization API."""

import re
from importlib.util import find_spec

import pytest

from kokorog2p import phonemize, phonemize_prepared
from kokorog2p.lexicons.evidence import LexiconEvidence
from kokorog2p.pipeline_api import (
    _build_phoneme_string,
    _phonemize_token_spans,
    phonemize_to_result,
)
from kokorog2p.token import GToken
from kokorog2p.types import OverrideSpan, TokenAnnotation, TokenSpan


def _has_spacy_model(name: str) -> bool:
    """Return whether an optional spaCy model is installed locally."""
    return find_spec("spacy") is not None and find_spec(name) is not None


class _NoFallbackG2P:
    version = "1.0"

    def __init__(self):
        self.calls: list[str] = []

    def __call__(self, text):
        self.calls.append(text)
        raise AssertionError(f"unexpected direct fallback for {text!r}")


class _EchoG2P:
    version = "1.0"

    def __init__(self):
        self.calls: list[str] = []

    def __call__(self, text):
        from kokorog2p.token import GToken

        self.calls.append(text)
        return [GToken(text=text, tag="WORD", whitespace="", phonemes=text.upper())]


class _PreparedAwareG2P(_EchoG2P):
    def __init__(self, language: str):
        super().__init__()
        self.language = language
        self.prepared_seen: list[bool] = []

    def __call__(self, text):
        self.prepared_seen.append(
            bool(getattr(self, "_kokorog2p_prepared_input", False))
        )
        return super().__call__(text)


class _RoutingFakeG2P:
    version = "1.0"
    use_spacy = False

    def __init__(self, language: str, table: dict[str, str]) -> None:
        self.language = language
        self.table = table
        self.calls: list[str] = []

    def __call__(self, text: str):
        from kokorog2p.token import GToken

        self.calls.append(text)
        return [GToken(text=text, tag="WORD", whitespace="", phonemes=self.language)]

    def lexicon_evidence(self, word: str, tag: str | None = None):
        del tag
        value = self.table.get(word.casefold())
        if value is None:
            return None
        return LexiconEvidence(
            language=self.language,
            lexicon_id=f"{self.language}:test",
            pronunciation=value,
            kind="pronunciation",
            rating=4,
        )

    def lookup(self, word: str, tag: str | None = None) -> str | None:
        del tag
        return self.table.get(word.casefold())


def _prepared_routing_result(
    text: str,
    annotations: list[TokenAnnotation] | None = None,
    *,
    default_table: dict[str, str] | None = None,
    foreign_table: dict[str, str] | None = None,
    mode: str = "auto",
    explicit_override: list[OverrideSpan] | None = None,
    explicit_default: str | None = None,
):
    default = _RoutingFakeG2P("de-de", default_table or {})
    foreign = _RoutingFakeG2P("en-us", foreign_table or {"file": "f"})
    frontends = {"de-de": default, "en-us": foreign}
    return phonemize_to_result(
        text,
        lang=explicit_default or "de-de",
        g2p=default,
        g2p_resolver=frontends.__getitem__,
        annotations=annotations,
        overrides=explicit_override,
        language_routing={"mode": mode, "languages": ("de", "en")},
        return_ids=False,
    )


def _route_signature(result):
    return [
        (fragment.text, fragment.language, fragment.kind)
        for route in result.language_routes
        for fragment in route.fragments
    ]


def test_prepared_linguistic_metadata_does_not_change_auto_route() -> None:
    plain = _prepared_routing_result("File")
    annotated = _prepared_routing_result(
        "File",
        [TokenAnnotation(0, 4, "File", pos="NOUN", tag="NN", lemma="File")],
    )

    assert (
        _route_signature(plain)
        == _route_signature(annotated)
        == [
            ("File", "en-us", "whole-token"),
        ]
    )
    assert annotated.tokens[0].meta["tag"] == "NN"


def test_prepared_live_heteronyms_use_supplied_verb_and_adjective_tags():
    class TaggedLiveG2P(_EchoG2P):
        def __init__(self):
            super().__init__()
            self.lookups = []

        def __call__(self, text):
            self.calls.append(text)
            matches = list(re.finditer(r"\w+|[^\w\s]", text))
            return [
                GToken(
                    text=match.group(),
                    tag="WORD" if match.group().isalnum() else match.group(),
                    whitespace=text[match.end() : matches[index + 1].start()]
                    if index + 1 < len(matches)
                    else "",
                    phonemes=match.group().upper(),
                )
                for index, match in enumerate(matches)
            ]

        def lookup(self, word, tag=None):
            self.lookups.append((word, tag))
            return {"VBP": "lɪv", "JJ": "laɪv"}.get(tag)

    g2p = TaggedLiveG2P()
    cases = (
        (
            "I live here.",
            TokenAnnotation(
                2,
                6,
                "live",
                pos="VERB",
                tag="VBP",
                lemma="live",
                morph="Tense=Pres|VerbForm=Fin",
            ),
            "lɪv",
        ),
        (
            "a live show",
            TokenAnnotation(2, 6, "live", pos="ADJ", tag="JJ", lemma="live"),
            "laɪv",
        ),
    )
    for text, annotation, expected in cases:
        result = phonemize_prepared(
            text,
            language="en-us",
            annotations=[annotation],
            g2p=g2p,
            language_routing={"mode": "off", "languages": ("en-us",)},
            return_ids=False,
            use_spacy=False,
        )
        live = next(token for token in result.tokens if token.text == "live")
        assert live.meta["tag"] == annotation.tag
        assert live.meta["phonemes"] == expected
        assert g2p.lookups[-1] == ("live", annotation.tag)


@pytest.mark.parametrize("language", ["de", "en"])
def test_prepared_explicit_language_still_controls_routing(language: str) -> None:
    result = _prepared_routing_result(
        "File",
        [TokenAnnotation(0, 4, "File", language=language)],
    )

    expected = "de-de" if language == "de" else "en-us"
    assert result.tokens[0].lang == expected
    assert result.language_routes == []


def test_prepared_phoneme_override_blocks_auto_routing() -> None:
    result = _prepared_routing_result(
        "File",
        explicit_override=[OverrideSpan(0, 4, {"ph": "fIl"})],
    )

    assert result.language_routes == []
    assert result.tokens[0].meta["phonemes"] == "fIl"


def test_prepared_detection_off_keeps_default_frontend() -> None:
    result = _prepared_routing_result(
        "File",
        [TokenAnnotation(0, 4, "File", pos="NOUN", tag="NN")],
        mode="off",
    )

    assert result.language_routes == []
    assert result.tokens[0].lang is None
    assert result.tokens[0].meta["phonemes"] == "de-de"


def test_prepared_mixed_de_en_morphology_routes_with_annotations() -> None:
    tables = {
        "de-de": {"diskussion": "d"},
        "en-us": {"manpower": "m", "cancel": "c", "file": "f", "download": "w"},
    }
    expected = {
        "Manpowerdiskussion": [
            ("Manpower", "en-us", "compound-root"),
            ("diskussion", "de-de", "compound-root"),
        ],
        "gecancelt": [
            ("ge", "de-de", "affix"),
            ("cancel", "en-us", "stem"),
            ("t", "de-de", "affix"),
        ],
        "File": [("File", "en-us", "whole-token")],
        "downloaden": [("download", "en-us", "stem"), ("en", "de-de", "affix")],
    }
    for word, route in expected.items():
        result = _prepared_routing_result(
            word,
            [TokenAnnotation(0, len(word), word, pos="NOUN", tag="NN", lemma=word)],
            default_table=tables["de-de"],
            foreign_table=tables["en-us"],
        )
        assert _route_signature(result) == route


def test_prepared_pipeline_converts_provider_zero_width_ties_before_model_ids():
    from types import SimpleNamespace

    from kokorog2p.en import EnglishG2P
    from kokorog2p.vocab import phonemes_to_ids

    g2p = EnglishG2P(language="en-us", lexicons=(), use_spacy=False)
    token = SimpleNamespace(
        known=True,
        pronunciation="fˈe\u200dɪlse\u200dɪf",
        provider="espeak",
        requested_language="en-us",
        variants=(),
    )

    class FakeFallback:
        def lookup_token(self, word):
            assert word == "failsafe"
            return token

        def close(self):
            pass

    g2p._fallback = FakeFallback()
    try:
        result = phonemize_prepared("failsafe", language="en-us", g2p=g2p)

        assert result.phonemes == "fˈAlsAf"
        assert "\u200d" not in result.phonemes
        assert not any(
            warning.startswith("[VOCAB] invalid chars") for warning in result.warnings
        )
        assert result.token_ids == phonemes_to_ids("fˈAlsAf")
    finally:
        g2p.close()


def test_prepared_pipeline_preserves_supplied_coordinate_space():
    text = "already spoken"
    result = phonemize_prepared(
        text, g2p=_EchoG2P(), return_ids=False, return_phonemes=False, language="en-us"
    )

    assert result.clean_text == text
    assert result.extended_text == text
    assert result.phonemes == ""
    assert result.token_ids == []
    for token in result.tokens:
        assert result.clean_text[token.char_start : token.char_end] == token.text


@pytest.mark.parametrize("apostrophe", ["'", "’"])
def test_prepared_possessive_annotations_and_override_alignment(
    apostrophe: str,
) -> None:
    from kokorog2p.en.g2p import EnglishG2P

    text = f"Threaten a SecUnit{apostrophe}s client"
    stem_start = text.index("SecUnit")
    suffix_start = stem_start + len("SecUnit")
    annotations = [
        TokenAnnotation(
            stem_start,
            suffix_start,
            "SecUnit",
            pos="PROPN",
            tag="NNP",
            lemma="SecUnit",
        ),
        TokenAnnotation(
            suffix_start,
            suffix_start + 2,
            f"{apostrophe}s",
            pos="PART",
            tag="POS",
            lemma=f"{apostrophe}s",
        ),
    ]
    g2p = EnglishG2P(
        use_spacy=False,
        use_espeak_fallback=False,
        lexicons=("gold",),
    )

    result = phonemize_prepared(
        text,
        language="en-us",
        annotations=annotations,
        g2p=g2p,
        return_ids=False,
    )

    possessive = next(
        token
        for token in result.tokens
        if (token.char_start == stem_start and token.char_end == suffix_start + 2)
    )
    stem = g2p("SecUnit")[0].phonemes
    assert result.clean_text == text
    assert (possessive.char_start, possessive.char_end) == (
        stem_start,
        suffix_start + 2,
    )
    assert text[possessive.char_start : possessive.char_end] == possessive.text
    assert possessive.meta["phonemes"] == stem + "s"
    assert not possessive.meta["phonemes"].endswith("ˌɛs")

    overridden = phonemize_prepared(
        text,
        language="en-us",
        annotations=annotations,
        overrides=[OverrideSpan(stem_start, suffix_start + 2, {"ph": "ovr"})],
        g2p=g2p,
        return_ids=False,
    )
    overridden_possessive = next(
        token
        for token in overridden.tokens
        if (token.char_start == stem_start and token.char_end == suffix_start + 2)
    )
    assert overridden_possessive.meta["phonemes"] == "ovr"
    g2p.close()


def test_phonemize_to_result_is_prepared_only():
    g2p = _EchoG2P()
    result = phonemize_to_result(
        "2 kg",
        lang="en-us",
        g2p=g2p,
        return_ids=False,
        return_phonemes=False,
    )
    assert result.extended_text == "2 kg"
    assert g2p.calls == ["2 kg"]


def test_phonemize_prepared_is_clear_alias():
    g2p = _EchoG2P()
    result = phonemize_prepared(
        "already spoken",
        language="en-us",
        g2p=g2p,
        return_ids=False,
        return_phonemes=False,
    )
    assert result.extended_text == "already spoken"
    assert g2p.calls == ["already spoken"]


def test_migrated_span_pipeline_marks_default_g2p_input_prepared():
    g2p = _PreparedAwareG2P("de")
    result = phonemize_to_result(
        "Wir brauchen 2 kg.",
        lang="de",
        g2p=g2p,
        return_ids=False,
    )

    assert g2p.prepared_seen == [True]
    assert result.extended_text == "Wir brauchen 2 kg."


def test_migrated_language_override_g2p_receives_prepared_input(monkeypatch):
    override_g2p = _PreparedAwareG2P("en-us")
    monkeypatch.setattr(
        "kokorog2p.get_g2p",
        lambda *_args, **_kwargs: override_g2p,
    )
    default_g2p = _PreparedAwareG2P("en-us")
    result = phonemize_to_result(
        "Hello Welt!",
        lang="en-us",
        g2p=default_g2p,
        overrides=[OverrideSpan(6, 10, {"lang": "de"})],
        return_ids=False,
    )

    assert override_g2p.prepared_seen == [True]
    assert result.extended_text == "Hello Welt!"


def test_coarse_g2p_span_is_consumed_once_across_domain_source_tokens():
    source_tokens = [
        TokenSpan(
            "help",
            0,
            4,
            meta={"_extended_char_start": 0, "_extended_char_end": 4},
        ),
        TokenSpan(
            ".",
            4,
            5,
            meta={"_extended_char_start": 4, "_extended_char_end": 5},
        ),
        TokenSpan(
            "com",
            5,
            8,
            meta={"_extended_char_start": 5, "_extended_char_end": 8},
        ),
        TokenSpan(
            "now",
            9,
            12,
            meta={"_extended_char_start": 9, "_extended_char_end": 12},
        ),
    ]
    whole_text_tokens = [
        TokenSpan(
            "help.com",
            0,
            8,
            meta={"phonemes": "DOMAIN", "whitespace": " "},
        ),
        TokenSpan("now", 9, 12, meta={"phonemes": "NOW", "whitespace": ""}),
    ]

    g2p = _NoFallbackG2P()

    mapped, warnings, _ = _phonemize_token_spans(
        source_tokens,
        whole_text_tokens,
        g2p,
        "en-us",
    )

    assert warnings == []
    assert g2p.calls == []
    assert mapped[0].meta["phonemes"] == "DOMAIN"
    assert mapped[0].meta["whitespace"] == " "
    assert mapped[1].meta["_drop"] is True
    assert mapped[1].meta["phonemes"] == ""
    assert mapped[2].meta["_drop"] is True
    assert mapped[2].meta["phonemes"] == ""
    assert mapped[3].meta["phonemes"] == "NOW"
    assert _build_phoneme_string(mapped, "help.com now") == "DOMAIN NOW"


def test_fine_grained_domain_tokens_are_not_dropped():
    source_tokens = [
        TokenSpan(
            "help",
            0,
            4,
            meta={"_extended_char_start": 0, "_extended_char_end": 4},
        ),
        TokenSpan(
            ".",
            4,
            5,
            meta={"_extended_char_start": 4, "_extended_char_end": 5},
        ),
        TokenSpan(
            "com",
            5,
            8,
            meta={"_extended_char_start": 5, "_extended_char_end": 8},
        ),
    ]
    whole_text_tokens = [
        TokenSpan("help", 0, 4, meta={"phonemes": "HELP", "whitespace": ""}),
        TokenSpan(".", 4, 5, meta={"phonemes": ".", "whitespace": ""}),
        TokenSpan("com", 5, 8, meta={"phonemes": "COM", "whitespace": ""}),
    ]

    mapped, warnings, _ = _phonemize_token_spans(
        source_tokens,
        whole_text_tokens,
        _NoFallbackG2P(),
        "en-us",
    )

    assert warnings == []
    assert [token.meta.get("_drop") for token in mapped] == [None, None, None]
    assert [token.meta["phonemes"] for token in mapped] == ["HELP", ".", "COM"]


def test_partial_overlap_with_consumed_g2p_span_warns_and_preserves_token():
    source_tokens = [
        TokenSpan(
            "help",
            0,
            4,
            meta={"_extended_char_start": 0, "_extended_char_end": 4},
        ),
        TokenSpan(
            "portal",
            6,
            12,
            meta={"_extended_char_start": 6, "_extended_char_end": 12},
        ),
    ]
    whole_text_tokens = [
        TokenSpan(
            "help.com",
            0,
            8,
            meta={"phonemes": "DOMAIN", "whitespace": " "},
        ),
        TokenSpan("portal", 9, 15, meta={"phonemes": "PORTAL", "whitespace": ""}),
    ]

    g2p = _EchoG2P()
    mapped, warnings, _ = _phonemize_token_spans(
        source_tokens,
        whole_text_tokens,
        g2p,
        "en-us",
    )

    assert any("partially overlaps previously consumed G2P span" in w for w in warnings)
    assert not mapped[1].meta.get("_drop")
    assert mapped[1].meta["phonemes"] == "PORTAL"
    assert g2p.calls == []


def test_explicit_override_inside_consumed_g2p_span_is_preserved_with_warning():
    source_tokens = [
        TokenSpan(
            "help",
            0,
            4,
            meta={"_extended_char_start": 0, "_extended_char_end": 4},
        ),
        TokenSpan(
            ".",
            4,
            5,
            meta={"_extended_char_start": 4, "_extended_char_end": 5},
        ),
        TokenSpan(
            "com",
            5,
            8,
            meta={"_extended_char_start": 5, "_extended_char_end": 8, "ph": "CUSTOM"},
        ),
    ]
    whole_text_tokens = [
        TokenSpan(
            "help.com",
            0,
            8,
            meta={"phonemes": "DOMAIN", "whitespace": ""},
        )
    ]

    mapped, warnings, _ = _phonemize_token_spans(
        source_tokens,
        whole_text_tokens,
        _NoFallbackG2P(),
        "en-us",
    )

    assert any(
        "remains explicit within previously consumed G2P span" in w for w in warnings
    )
    assert mapped[1].meta["_drop"] is True
    assert mapped[2].meta.get("_drop") is not True
    assert mapped[2].meta["phonemes"] == "CUSTOM"


def test_build_phoneme_string_skips_whitespace_only_punctuation_normalization():
    tokens = [
        TokenSpan("info", 0, 4, meta={"phonemes": "INFO", "whitespace": " "}),
        TokenSpan("@", 4, 5, meta={"phonemes": "", "tag": "PUNCT"}),
        TokenSpan("example", 5, 12, meta={"phonemes": "EXAMPLE", "whitespace": ""}),
    ]

    assert _build_phoneme_string(tokens, "info@example") == "INFO EXAMPLE"


@pytest.mark.spacy
@pytest.mark.skipif(
    not _has_spacy_model("en_core_web_sm"),
    reason="spaCy English model not installed",
)
def test_span_alignment_bare_domain_matches_direct_whole_text_g2p():
    from kokorog2p import get_g2p

    source = "Visit help.com now."
    g2p = get_g2p("en-us", use_spacy=True, spacy_model="en_core_web_sm", lexicons=())

    result = phonemize_to_result(source, lang="en-us", return_ids=False, g2p=g2p)

    assert not result.warnings
    assert result.phonemes == g2p.phonemize(result.extended_text)


@pytest.mark.spacy
@pytest.mark.skipif(
    not _has_spacy_model("en_core_web_sm"),
    reason="spaCy English model not installed",
)
def test_span_alignment_email_matches_direct_whole_text_g2p():
    from kokorog2p import get_g2p

    source = "Email info@example.com now."
    g2p = get_g2p("en-us", use_spacy=True, spacy_model="en_core_web_sm", lexicons=())

    result = phonemize_to_result(source, lang="en-us", return_ids=False, g2p=g2p)

    assert not result.warnings
    assert "  " not in result.phonemes
    assert result.phonemes == g2p.phonemize(result.extended_text)


class TestPhonemizeToResult:
    """Tests for phonemize function."""

    def test_simple_phonemization(self):
        """Test simple phonemization without overrides."""
        result = phonemize("Hello world!", language="en-us")

        assert result.clean_text == "Hello world!"
        assert len(result.tokens) > 0
        assert result.phonemes is not None
        assert len(result.phonemes) > 0
        assert result.token_ids is not None
        assert len(result.token_ids) > 0
        assert len(result.warnings) == 0

    def test_span_alignment_matches_regex_quote_direction(self):
        """Keep span output consistent with the no-spaCy G2P tokenizer."""
        from kokorog2p import get_g2p

        text = "'I can't... or shouldn't,' I replied."
        g2p = get_g2p("en-us", use_spacy=False, lexicons=())
        result = phonemize(text, g2p=g2p, language="en-us")

        assert result.phonemes == g2p.phonemize(text)

        text = "'I can't... or shouldn't,' I replied."
        result = phonemize(text, language="en-us")
        assert result.phonemes == "“ˈI kˈænt…ɔɹ ʃˈʊdᵊnt,” ˈI ɹᵻplˈId."

        text = "But I'd've listened if you'd've given me a chance..."
        result = phonemize(text, language="en-us", lexicons=())
        default_g2p = get_g2p("en-us", lexicons=())
        if default_g2p.use_spacy:
            assert result.phonemes == default_g2p.phonemize(text)
        else:
            assert result.phonemes == g2p.phonemize(text)

    @pytest.mark.espeak
    def test_span_alignment_espeak_spaced_ellipsis(self):
        """Ensure espeak span alignment doesn't duplicate words on ellipsis."""
        pytest.importorskip("espeakng_loader")

        text = "Hello . . . world!"
        result = phonemize(text, alignment="span", language="en-us", backend="espeak")

        assert result.clean_text == text
        assert result.phonemes is not None
        assert result.phonemes.count("wˈɜɹld") == 1
        assert "..." in result.phonemes

        ellipsis_tokens = [t for t in result.tokens if t.meta.get("phonemes") == "…"]
        assert len(ellipsis_tokens) == 1
        assert not ellipsis_tokens[0].meta.get("_drop")

    def test_with_phoneme_override(self):
        """Test phonemization with phoneme override."""
        overrides = [OverrideSpan(0, 5, {"ph": "hɛˈloʊ"})]
        result = phonemize("Hello world!", overrides=overrides, language="en-us")

        assert result.phonemes is not None
        assert "hɛˈloʊ" in result.phonemes
        assert len(result.warnings) == 0

    def test_phrase_ph_override_new_york_is_applied_once(self):
        """
        If an override span with 'ph' covers multiple tokens ("New" + "York"),
        the phonemes should appear ONCE in the output (not once per token).
        """
        text = "New York"
        # "New York" spans chars [0..8) in ASCII: New(0-3) space(3) York(4-8)
        overrides = [OverrideSpan(0, 8, {"ph": "nuː jɔːk"})]

        result = phonemize(text, overrides=overrides, language="en-us")

        assert result.phonemes is not None
        assert result.phonemes.count("nuː jɔːk") == 1, result.phonemes
        assert len(result.warnings) == 0

        # Optional: ensure it became a single token (only true if you implement merging)
        merged = [t for t in result.tokens if t.text == "New York"]
        assert len(merged) == 1
        assert merged[0].meta.get("ph") == "nuː jɔːk"
        assert merged[0].meta.get("phonemes") == "nuː jɔːk"

    def test_phrase_ph_override_new_york_twice_two_spans(self):
        """
        Spans are positional, so if the phrase appears twice,
        you need two OverrideSpans.
        This test ensures each occurrence is overridden (and each appears once).
        """
        text = "New York New York"
        # indices: first "New York" = 0..8, second "New York" = 9..17
        overrides = [
            OverrideSpan(0, 8, {"ph": "nuː jɔːk"}),
            OverrideSpan(9, 17, {"ph": "nuː jɔːk"}),
        ]

        result = phonemize(text, overrides=overrides, language="en-us")

        assert result.phonemes is not None
        assert result.phonemes.count("nuː jɔːk") == 2, result.phonemes
        assert len(result.warnings) == 0

    def test_with_multiple_phoneme_override(self):
        """Test phonemization with phoneme override."""
        overrides = [OverrideSpan(6, 14, {"ph": "nuː jɔːk"})]
        result = phonemize("Hello New York!", overrides=overrides, language="en-us")

        assert result.phonemes is not None
        assert "nuː jɔːk" in result.phonemes
        assert len(result.warnings) == 0

    @pytest.mark.spacy
    @pytest.mark.skipif(
        not _has_spacy_model("de_core_news_sm"),
        reason="German spaCy model not installed",
    )
    def test_phrase_language_override_new_york_is_phonemized_in_english(self):
        """
        Override a multi-token phrase ("New York") with a language switch.
        This should force those tokens to be re-phonemized using the English G2P.
        """
        text = "Ich liebe New York."
        # Indices:
        # "Ich"(0-3) " "(3) "liebe"(4-9) " "(9) "New"(10-13) "
        # "(13) "York"(14-18) "."(18-19)
        overrides = [OverrideSpan(10, 18, {"lang": "en-us"})]

        result = phonemize(text, language="de", overrides=overrides)

        assert result.phonemes is not None and len(result.phonemes) > 0

        # Find the specific tokens
        new = next(t for t in result.tokens if t.text == "New")
        york = next(t for t in result.tokens if t.text == "York")
        ich = next(t for t in result.tokens if t.text == "Ich")

        # Language was applied to BOTH tokens in the phrase
        assert new.lang == "en-us"
        assert york.lang == "en-us"

        # They should have produced phonemes (i.e., they didn't disappear)
        assert new.meta.get("phonemes"), new.meta
        assert york.meta.get("phonemes"), york.meta

        # Surrounding tokens should NOT be marked as English
        assert ich.lang != "en-us"

        # Optional: keep this weaker if you sometimes get non-critical warnings
        assert not any("failed to load" in w.lower() for w in result.warnings), (
            result.warnings
        )

    def test_with_language_override(self):
        """Test phonemization with language override."""
        overrides = [OverrideSpan(6, 10, {"lang": "de"})]
        result = phonemize("Hello Welt!", overrides=overrides, language="en-us")

        # "Welt" should be phonemized as German
        assert result.tokens[1].lang == "de"
        assert result.phonemes is not None
        assert len(result.phonemes) > 0

    def test_duplicate_words_with_different_overrides(self):
        """Test that duplicate words can have different phoneme overrides."""
        # "the" appears twice with different pronunciations
        overrides = [
            OverrideSpan(0, 3, {"ph": "ðə"}),  # First "the"
            OverrideSpan(8, 11, {"ph": "ði"}),  # Second "the"
        ]
        result = phonemize("the cat the dog", overrides=overrides, language="en-us")

        # Both overrides should be applied
        assert result.phonemes is not None
        assert "ðə" in result.phonemes
        assert "ði" in result.phonemes
        assert len(result.warnings) == 0

    def test_punctuation_handling(self):
        """Test that punctuation is handled correctly."""
        result = phonemize("Hello, world!", language="en-us")

        assert result.phonemes is not None
        assert "," in result.phonemes or "!" in result.phonemes
        # Punctuation shouldn't cause warnings
        assert all("punctuation" not in w.lower() for w in result.warnings)

    @pytest.mark.spacy
    @pytest.mark.skipif(
        not _has_spacy_model("fr_core_news_sm"),
        reason="French spaCy model not installed",
    )
    def test_punctuation_normalization_dash_ellipsis(self):
        """Ensure dash and ellipsis normalize to Kokoro punctuation."""
        from kokorog2p.vocab import validate_for_kokoro

        result = phonemize("Wait - now", language="en-us")
        assert result.phonemes is not None
        assert "—" in result.phonemes
        assert "-" not in result.phonemes
        assert validate_for_kokoro(result.phonemes)[0]

        result = phonemize("Bonjour — monde!", language="fr")
        assert result.phonemes is not None
        assert "—" in result.phonemes

        result = phonemize("Wait...what?!", language="en-us")
        assert result.phonemes is not None
        assert "…" in result.phonemes
        assert "..." not in result.phonemes

    def test_model_version_ids_v11(self):
        """Ensure IDs are encoded using the 1.1 vocab when required."""
        from kokorog2p.base import G2PBase
        from kokorog2p.token import GToken
        from kokorog2p.vocab import ids_to_phonemes, validate_for_kokoro

        class DummyZhG2P(G2PBase):
            def __init__(self):
                super().__init__(language="zh")

            def __call__(self, text: str) -> list[GToken]:
                return [
                    GToken(
                        text=text,
                        tag="X",
                        whitespace="",
                        phonemes="ㄋㄧ2ㄏㄠ3",
                    )
                ]

            def lookup(self, word: str, tag: str | None = None) -> str | None:
                return None

            def get_target_model(self) -> str:
                return "1.1"

        g2p = DummyZhG2P()
        result = phonemize_to_result(
            "nihao",
            lang="zh",
            g2p=g2p,
            return_ids=True,
            return_phonemes=True,
        )

        assert result.phonemes is not None
        assert result.token_ids is not None
        assert validate_for_kokoro(result.phonemes, model="1.1")[0]
        decoded = ids_to_phonemes(result.token_ids, model="1.1")
        assert decoded == result.phonemes

    def test_alignment_repeated_substrings(self):
        """Ensure repeated substrings keep deterministic overrides."""
        text = "the the the"
        overrides = [
            OverrideSpan(0, 3, {"ph": "ðə"}),
            OverrideSpan(4, 7, {"ph": "ði"}),
            OverrideSpan(8, 11, {"ph": "ðə"}),
        ]
        result = phonemize(
            text, overrides=overrides, alignment="span", language="en-us"
        )

        assert result.phonemes is not None
        assert result.phonemes.count("ðə") == 2
        assert result.phonemes.count("ði") == 1
        assert not any("[ALIGNMENT]" in w for w in result.warnings)

    def test_prepared_sentence_phonemes(self):
        """Prepared lexical text retains phonemes and punctuation."""
        text = "Meet Mister Schmidt, Misses Johnson, Miz Anderson, and Doctor Brown."
        result = phonemize(text, language="en-us")
        assert not any("no phonemes" in w.lower() for w in result.warnings)
        for token in result.tokens:
            if any(character.isalnum() for character in token.text):
                assert token.meta.get("phonemes")
        for token in result.tokens:
            assert result.clean_text[token.char_start : token.char_end] == token.text

    def test_dotted_token_span_is_registry_independent(self):
        """Literal dotted prepared input uses deterministic token offsets."""
        result = phonemize("Hello Mr. Smith", language="en-us")
        token_texts = [token.text for token in result.tokens]
        assert token_texts[:4] == ["Hello", "Mr", ".", "Smith"]
        assert result.clean_text[6:8] == "Mr"
        assert result.clean_text[8:9] == "."

    def test_return_only_phonemes(self):
        """Test requesting only phonemes, not IDs."""
        result = phonemize(
            "Hello!", return_ids=False, return_phonemes=True, language="en-us"
        )

        assert result.phonemes is not None
        assert len(result.token_ids) == 0

    def test_return_only_ids(self):
        """Test requesting only IDs, not phonemes."""
        result = phonemize(
            "Hello!", return_ids=True, return_phonemes=False, language="en-us"
        )

        assert result.phonemes == ""
        assert result.token_ids is not None
        assert len(result.token_ids) > 0
        assert all(isinstance(tid, int) for tid in result.token_ids)

    def test_return_ids_only_for_hello_world(self):
        """Test requesting only IDs, not phonemes, for 'Hello, world!'."""
        result = phonemize(
            "Hello, world!", return_ids=True, return_phonemes=False, language="en-us"
        )

        assert result.token_ids is not None
        assert len(result.token_ids) > 0
        assert all(isinstance(tid, int) for tid in result.token_ids)
        assert result.phonemes == ""
        assert not any("failed to convert" in w.lower() for w in result.warnings)

    def test_return_both(self):
        """Test requesting both phonemes and IDs."""
        result = phonemize(
            "Hello!", return_ids=True, return_phonemes=True, language="en-us"
        )

        assert result.phonemes is not None
        assert result.token_ids is not None

    def test_empty_text(self):
        """Test with empty text."""
        result = phonemize("", language="en-us")

        assert result.clean_text == ""
        assert len(result.tokens) == 0
        assert result.phonemes == ""

    def test_whitespace_only(self):
        """Test with whitespace-only text."""
        result = phonemize("   ", language="en-us")

        assert len(result.tokens) == 0
        assert result.phonemes == ""

    def test_legacy_alignment(self):
        """Test legacy word-based alignment."""
        overrides = [OverrideSpan(0, 5, {"ph": "hɛˈloʊ"})]
        result = phonemize(
            "Hello world!", overrides=overrides, alignment="legacy", language="en-us"
        )

        # Should still apply override
        assert result.phonemes is not None
        assert "hɛˈloʊ" in result.phonemes

    def test_span_alignment_with_duplicates(self):
        """Test span alignment handles duplicates correctly."""
        # Both "the" instances should get separate overrides
        overrides = [
            OverrideSpan(0, 3, {"ph": "ðə"}),
            OverrideSpan(8, 11, {"ph": "ði"}),
        ]
        result = phonemize(
            "the cat the dog", overrides=overrides, alignment="span", language="en-us"
        )

        # Should have no warnings about duplicate alignment
        assert len(result.warnings) == 0

    def test_partial_overlap_warning(self):
        """Test that partial overlap generates warning."""
        # Override that partially overlaps token boundary
        overrides = [OverrideSpan(2, 8, {"ph": "test"})]
        result = phonemize("Hello world!", overrides=overrides, language="en-us")

        # Should have warning about snapping
        assert any(
            "snapping" in w.lower() or "overlap" in w.lower() for w in result.warnings
        )
        assert any("[2:8]" in w for w in result.warnings)

    def test_no_overlap_warning(self):
        """Test that non-overlapping override generates warning."""
        # Override outside text range
        overrides = [OverrideSpan(100, 105, {"ph": "test"})]
        result = phonemize("Hello!", overrides=overrides, language="en-us")

        # Should warn about no overlap
        assert any("overlap" in w.lower() for w in result.warnings)
        assert any("[100:105]" in w for w in result.warnings)

    @pytest.mark.spacy
    @pytest.mark.skipif(
        not _has_spacy_model("de_core_news_sm"),
        reason="German spaCy model not installed",
    )
    def test_german_phonemization(self):
        """Test phonemization in German."""
        result = phonemize("Hallo Welt!", language="de")

        assert result.phonemes is not None
        assert len(result.phonemes) > 0
        # German should phonemize "Hallo"
        assert len(result.warnings) == 0

    def test_multiple_language_switches(self):
        """Test multiple language switches in same text."""
        overrides = [
            OverrideSpan(6, 13, {"lang": "fr"}),  # "Bonjour"
            OverrideSpan(18, 22, {"lang": "de"}),  # "Welt"
        ]
        result = phonemize(
            "Hello Bonjour and Welt!", language="en-us", overrides=overrides
        )

        # Should phonemize successfully with different languages
        assert result.phonemes is not None
        assert len(result.phonemes) > 0

    def test_custom_attributes_preserved(self):
        """Test that custom attributes are preserved in tokens."""
        overrides = [OverrideSpan(0, 5, {"rate": "fast", "volume": "loud"})]
        result = phonemize("Hello world!", overrides=overrides, language="en-us")

        # Custom attributes should be in token meta
        assert result.tokens[0].meta.get("rate") == "fast"
        assert result.tokens[0].meta.get("volume") == "loud"

    def test_phoneme_override_with_language(self):
        """Test phoneme override combined with language override."""
        overrides = [OverrideSpan(0, 7, {"ph": "bɔ̃ʒuʁ", "lang": "fr"})]
        result = phonemize("Bonjour monde!", language="en-us", overrides=overrides)

        # Phoneme override should be used (not language phonemization)
        assert result.phonemes is not None
        assert "bɔ̃ʒuʁ" in result.phonemes
        assert result.tokens[0].lang == "fr"

    def test_reuse_g2p_instance(self):
        """Test reusing G2P instance for performance."""
        from kokorog2p import get_g2p

        g2p = get_g2p("en-us", use_spacy=False, lexicons=())
        result1 = phonemize_to_result("Hello!", g2p=g2p, lang="en-us")
        result2 = phonemize_to_result("World!", g2p=g2p, lang="en-us")

        assert result1.phonemes is not None
        assert result2.phonemes is not None

    @pytest.mark.slow
    def test_normalizer_thread_safety(self):
        """Concurrent prepared calls return deterministic results."""
        from concurrent.futures import ThreadPoolExecutor

        from kokorog2p import get_g2p

        g2p = get_g2p("en-us", use_spacy=False, lexicons=())
        text = "Doctor Smith arrived."
        with ThreadPoolExecutor(max_workers=8) as executor:
            results = list(
                executor.map(
                    lambda _: phonemize_to_result(text, g2p=g2p, lang="en-us").phonemes,
                    range(16),
                )
            )
        assert all(result == results[0] for result in results)

    def test_long_text_with_multiple_overrides(self):
        """Test longer text with multiple overrides."""
        text = "The quick brown fox jumps over the lazy dog."
        # "The" is at 0-3, "the" is at 31-34
        overrides = [
            OverrideSpan(0, 3, {"ph": "ði"}),  # "The"
            OverrideSpan(31, 34, {"ph": "ðə"}),  # "the" (second occurrence)
        ]
        result = phonemize(text, overrides=overrides, language="en-us")

        assert result.phonemes is not None
        assert "ði" in result.phonemes
        assert "ðə" in result.phonemes
        assert len(result.warnings) == 0

    def test_contraction_apostrophe_s_preserved(self):
        """Test that contractions with 's preserve the apostrophe-s in phonemes.

        Bug: phonemize was dropping the 's in "What's", producing
        only 'wˌʌt' instead of something like 'wˌʌts' or 'wˌʌt s'.
        """
        result = phonemize("What's your problem?", language="en-us")

        # The input text should be preserved
        assert result.clean_text == "What's your problem?"

        # Check that "What's" is tokenized as a single token
        whats_token = None
        for token in result.tokens:
            if token.text == "What's":
                whats_token = token
                break

        assert whats_token is not None, "What's should be a single token"

        # The phonemes for "What's" should include both "what" and "'s" sounds
        # The 's in contractions is typically pronounced as /z/ or /s/
        whats_phonemes = whats_token.meta.get("phonemes", "")

        # Check that we have phonemes for "What's"
        assert whats_phonemes, "What's should have phonemes"

        # The phonemes should include some representation of the 's sound
        # Common phoneme representations: 's', 'z', 'ʃ' (depending on backend)
        # At minimum, the phonemes should be longer than just "what" alone
        # "what" alone is typically 3-4 phonemes (w-ʌ-t or similar)
        # "what's" should be 4-5+ phonemes
        assert len(whats_phonemes) > 4, (
            f"What's phonemes '{whats_phonemes}' seem incomplete. "
            f"Expected phonemes for both 'what' and 's', but got "
            f"only {len(whats_phonemes)} chars"
        )

        # Also verify the full phoneme string includes representation of both words
        assert result.phonemes is not None
        assert len(result.phonemes) > 0

    def test_matches_g2p_without_overrides(self):
        """Test that phonemize matches g2p output without overrides."""
        from kokorog2p import get_g2p

        text = "What's your problem?"
        g2p = get_g2p("en-us", lexicons=())
        expected = g2p.phonemize(text)

        result = phonemize(text, language="en-us", lexicons=())

        assert result.phonemes == expected

    def test_normalization_alignment_preserves_pronouns(self):
        """Ensure G2P normalization doesn't drop token phonemes."""
        from kokorog2p import get_g2p

        text = "'I can't... or shouldn't,' I replied."
        g2p = get_g2p("en-us", lexicons=())
        result = phonemize(text, language="en-us", lexicons=())

        expected = g2p.phonemize(text)
        assert result.phonemes == expected

        i_tokens = [token for token in result.tokens if token.text == "I"]
        assert len(i_tokens) == 2
        assert all(token.meta.get("phonemes") for token in i_tokens)

    def test_nested_contractions_with_quotes(self):
        """Ensure nested contractions survive spaCy punctuation tags."""
        from kokorog2p import get_g2p

        text = (
            "'I'd've liked to've met you sooner...' he said. "
            "\"Maybe things'd've been different...\""
        )
        g2p = get_g2p("en-us", lexicons=())
        result = phonemize(text, language="en-us", lexicons=())

        assert result.phonemes == g2p.phonemize(text)

        token = next(token for token in result.tokens if token.text == "things'd've")
        assert token.meta.get("phonemes")

    def test_leading_quote_does_not_duplicate_pronoun(self):
        """Ensure quote+word spans don't double count phonemes."""
        from kokorog2p import get_g2p

        text = (
            "His words hung in the air like smoke... "
            "\"I can't... or shouldn't,\" I replied, confused by his hostility.'"
        )
        g2p = get_g2p("en-us", lexicons=())
        result = phonemize(text, language="en-us", lexicons=())

        assert result.phonemes == g2p.phonemize(text)

        i_tokens = [token for token in result.tokens if token.text == "I"]
        assert len(i_tokens) == 2
        assert all(token.meta.get("phonemes") for token in i_tokens)

    def test_adjacent_quotes_without_space(self):
        """Ensure back-to-back quotes don't duplicate words."""
        from kokorog2p import get_g2p

        text = "He said, \"I\" 'I'."
        g2p = get_g2p("en-us", lexicons=())
        result = phonemize(text, language="en-us", lexicons=())

        assert result.phonemes == g2p.phonemize(text)

        i_tokens = [token for token in result.tokens if token.text == "I"]
        assert len(i_tokens) == 2
        assert all(token.meta.get("phonemes") for token in i_tokens)

    def test_punctuation_inside_quotes(self):
        """Ensure quoted punctuation doesn't duplicate pronouns."""
        from kokorog2p import get_g2p

        text = '"I," he said. "I."'
        g2p = get_g2p("en-us", lexicons=())
        result = phonemize(text, language="en-us", lexicons=())

        assert result.phonemes == g2p.phonemize(text)

        i_tokens = [token for token in result.tokens if token.text == "I"]
        assert len(i_tokens) == 2
        assert all(token.meta.get("phonemes") for token in i_tokens)

    def test_nested_quotes_with_contractions(self):
        """Ensure nested quotes keep contraction phonemes."""
        from kokorog2p import get_g2p

        text = "He said, \"She whispered, 'I'd've...'.\""
        g2p = get_g2p("en-us", lexicons=())
        result = phonemize(text, language="en-us", lexicons=())

        assert result.phonemes == g2p.phonemize(text)

        token = next(token for token in result.tokens if token.text == "I'd've")
        assert token.meta.get("phonemes")

    def test_multiple_ellipsis_positions(self):
        """Ensure multiple ellipses normalize without drift."""
        from kokorog2p import get_g2p

        text = "Wait... now... later..."
        g2p = get_g2p("en-us", lexicons=())
        result = phonemize(text, language="en-us", lexicons=())

        assert result.phonemes == g2p.phonemize(text)

    def test_contractions_with_trailing_punctuation(self):
        """Ensure contractions with punctuation keep phonemes."""
        from kokorog2p import get_g2p

        text = "\"I'd've,\" she paused. \"You'd've.\""
        g2p = get_g2p("en-us", lexicons=())
        result = phonemize(text, language="en-us", lexicons=())

        assert result.phonemes == g2p.phonemize(text)

        contractions = {"I'd've", "You'd've"}
        for contraction in contractions:
            token = next(token for token in result.tokens if token.text == contraction)
            assert token.meta.get("phonemes")

    def test_abbreviation_inside_quotes_with_ellipsis(self):
        """Ensure abbreviations inside quotes keep phonemes."""
        from kokorog2p import get_g2p

        text = 'He said, "Dr. Smith..." and left.'
        g2p = get_g2p("en-us", lexicons=())
        result = phonemize(text, language="en-us", lexicons=())

        assert result.phonemes == g2p.phonemize(text)

        dr_token = next(token for token in result.tokens if token.text == "Dr")
        assert dr_token.meta.get("phonemes")

    @pytest.mark.spacy
    @pytest.mark.skipif(
        not _has_spacy_model("de_core_news_sm"),
        reason="German spaCy model not installed",
    )
    def test_language_override_inside_quotes(self):
        """Ensure language overrides survive quoted text."""
        text = 'She said, "Hallo Welt!"'
        start = text.index("Welt")
        overrides = [OverrideSpan(start, start + len("Welt"), {"lang": "de"})]

        result = phonemize(text, language="en-us", overrides=overrides)

        token = next(token for token in result.tokens if token.text == "Welt")
        assert token.lang == "de"
        assert token.meta.get("phonemes")

    def test_override_inside_quoted_word(self):
        """Ensure overrides apply when G2P merges quote+word spans."""
        text = 'He said, "I."'
        start = text.index("I")
        overrides = [OverrideSpan(start, start + 1, {"ph": "ˈaI"})]

        result = phonemize(text, overrides=overrides, language="en-us")

        token = next(token for token in result.tokens if token.text == "I")
        assert token.meta.get("phonemes") == "ˈaI"
        assert result.phonemes is not None
        assert result.phonemes.count("ˈaI") == 1

    def test_various_contractions_preserved(self):
        """Test that various types of contractions preserve all phonemes."""
        test_cases = [
            ("It's raining", "It's"),
            ("I don't know", "don't"),
            ("We're ready", "We're"),
            ("They've gone", "They've"),
            ("She'll come", "She'll"),
            ("I'd've listened", "I'd've"),
        ]

        for text, contraction in test_cases:
            result = phonemize(text, language="en-us", lexicons=())

            # Find the contraction token
            contraction_token = None
            for token in result.tokens:
                if token.text == contraction:
                    contraction_token = token
                    break

            assert contraction_token is not None, (
                f"{contraction} should be a token in '{text}'"
            )

            # Check that it has phonemes
            phonemes = contraction_token.meta.get("phonemes", "")
            assert phonemes, f"{contraction} should have phonemes"

            # The phoneme string should not be empty for the full result
            assert result.phonemes is not None
            assert len(result.phonemes) > 0

    def test_hyphenated_words_preserved(self):
        """Test that hyphenated words like 'good-looking' are treated as single tokens.

        Hyphenated words should be tokenized as a single unit and all parts should
        be phonemized together.
        """
        result = phonemize("good-looking", language="en-us")

        # The input text should be preserved
        assert result.clean_text == "good-looking"

        # "good-looking" should be a single token
        assert len(result.tokens) == 1, (
            f"Expected 1 token for 'good-looking', got {len(result.tokens)}: "
            f"{[t.text for t in result.tokens]}"
        )

        token = result.tokens[0]
        assert token.text == "good-looking"

        # The phonemes should include both parts
        phonemes = token.meta.get("phonemes", "")
        assert phonemes, "good-looking should have phonemes"

        # Should have phonemes for both "good" and "looking"
        # At minimum, should be longer than just one word
        assert len(phonemes) > 5, (
            f"good-looking phonemes '{phonemes}' seem incomplete. "
            f"Expected phonemes for both 'good' and 'looking'"
        )

        # The full result should also be correct
        assert result.phonemes is not None
        assert len(result.phonemes) > 0

    def test_multiple_hyphenated_words(self):
        """Test sentences with multiple hyphenated words."""
        test_cases = [
            ("good-looking", 1),
            ("state-of-the-art technology", 2),  # "state-of-the-art" and "technology"
            ("A well-known actor", 3),  # "A", "well-known", "actor"
        ]

        for text, expected_tokens in test_cases:
            result = phonemize(text, language="en-us", lexicons=())

            # Check tokenization
            actual_tokens = len(result.tokens)
            assert actual_tokens == expected_tokens, (
                f"Expected {expected_tokens} tokens for '{text}', got {actual_tokens}: "
                f"{[t.text for t in result.tokens]}"
            )

            # Check that all tokens have phonemes
            for token in result.tokens:
                phonemes = token.meta.get("phonemes", "")
                assert phonemes, f"Token '{token.text}' should have phonemes"


class _StressG2P:
    version = "1.0"

    def __init__(self, language="de", phonemes="ʦvI"):
        self.language = language
        self.phoneme_value = phonemes

    def __call__(self, text):
        from kokorog2p.token import GToken

        matches = list(re.finditer(r"\w+|[^\w\s]+", text))
        tokens = []
        for index, match in enumerate(matches):
            word = match.group()
            whitespace = (
                text[match.end() : matches[index + 1].start()]
                if index + 1 < len(matches)
                else ""
            )
            is_word = any(character.isalnum() for character in word)
            tokens.append(
                GToken(
                    text=word,
                    tag="WORD" if is_word else "PUNCT",
                    whitespace=whitespace,
                    phonemes=self.phoneme_value if is_word else word,
                )
            )
        return tokens

    def get_target_model(self):
        return "1.0"


@pytest.mark.parametrize(
    ("stress", "expected"),
    (("-2", "ʦvI"), ("-1", "ʦvI"), ("+1", "ʦvˌI"), ("+2", "ʦvˈI")),
)
def test_stress_override_is_applied_after_g2p(stress, expected):
    result = phonemize_to_result(
        "zwei",
        lang="de",
        g2p=_StressG2P(),
        overrides=[OverrideSpan(0, 4, {"stress": stress})],
        return_ids=False,
    )

    assert result.phonemes == expected


def test_stress_override_is_applied_after_ph_override():
    result = phonemize_to_result(
        "zwei",
        lang="de",
        g2p=_StressG2P(),
        overrides=[OverrideSpan(0, 4, {"ph": "ʦvI", "stress": "+2"})],
        return_ids=False,
    )

    assert result.phonemes == "ʦvˈI"


def test_invalid_stress_warns_or_raises():
    override = [OverrideSpan(0, 4, {"stress": "high"})]
    result = phonemize_to_result(
        "zwei", g2p=_StressG2P(), overrides=override, return_ids=False, lang="en-us"
    )
    assert result.phonemes == "ʦvI"
    assert any("invalid stress level" in warning for warning in result.warnings)

    with pytest.raises(ValueError, match="invalid stress level"):
        phonemize_to_result(
            "zwei",
            g2p=_StressG2P(),
            overrides=override,
            return_ids=False,
            strict_stress=True,
            lang="en-us",
        )


def test_stress_span_applies_independently_to_multiple_tokens():
    result = phonemize_to_result(
        "zwei zwei",
        lang="de",
        g2p=_StressG2P(),
        overrides=[OverrideSpan(0, 9, {"stress": "+2"})],
        return_ids=False,
    )

    assert result.phonemes == "ʦvˈI ʦvˈI"


def test_stress_does_not_change_punctuation():
    result = phonemize_to_result(
        "!",
        lang="de",
        g2p=_StressG2P(),
        overrides=[OverrideSpan(0, 1, {"stress": "+2"})],
        return_ids=False,
    )

    assert result.phonemes == "!"
    assert not any("STRESS" in warning for warning in result.warnings)


def test_multiword_ph_stress_is_diagnosed():
    result = phonemize_to_result(
        "zwei zwei",
        lang="de",
        g2p=_StressG2P(),
        overrides=[OverrideSpan(0, 9, {"ph": "ʦvI miːnuːtn", "stress": "+2"})],
        return_ids=False,
    )

    assert result.phonemes == "ʦvI miːnuːtn"
    assert any("collapsed multi-word" in warning for warning in result.warnings)


def test_public_phonemize_supports_structured_stress():
    result = phonemize(
        "zwei",
        language="de",
        g2p=_StressG2P(),
        overrides=[OverrideSpan(0, 4, {"stress": "+2"})],
        return_ids=False,
    )

    assert result.phonemes == "ʦvˈI"


def test_language_resolution_precedes_stress(monkeypatch):
    def get_g2p(language, **_kwargs):
        return _StressG2P(language, "ʦvI")

    monkeypatch.setattr("kokorog2p.get_g2p", get_g2p)
    result = phonemize_to_result(
        "Welt",
        lang="en-us",
        g2p=_StressG2P("en-us", "base"),
        overrides=[OverrideSpan(0, 4, {"lang": "de", "stress": "+2"})],
        return_ids=False,
    )

    assert result.phonemes == "ʦvˈI"


def test_custom_stress_span_metadata_is_preserved():
    result = phonemize_to_result(
        "zwei",
        lang="de",
        g2p=_StressG2P(),
        overrides=[OverrideSpan(0, 4, {"stress": "+2", "custom": "kept"})],
        return_ids=False,
    )

    assert result.tokens[0].meta["custom"] == "kept"
    assert result.tokens[0].meta["stress"] == "+2"


def test_invalid_tagged_lookup_keeps_mapped_phonemes():
    from kokorog2p.de import GermanG2P

    class BadLexicon:
        def lookup(self, word, tag=None):
            return "§"

        def close(self):
            pass

    g2p = GermanG2P(
        use_lexicon=False,
        use_espeak_fallback=False,
        use_goruut_fallback=False,
    )
    g2p._lexicon = BadLexicon()
    token_spans = [TokenSpan("Haus", 0, 4, meta={"tag": "NN"})]
    g2p_token_spans = [
        TokenSpan(
            "Haus",
            0,
            4,
            meta={"phonemes": "hWs", "tag": "NN", "whitespace": ""},
        )
    ]
    try:
        mapped, warnings, _ = _phonemize_token_spans(
            token_spans, g2p_token_spans, g2p, "de"
        )
    finally:
        g2p.close()

    assert warnings == []
    assert mapped[0].meta["phonemes"] == "hWs"


def test_automatic_foreign_factory_receives_only_routing_safe_options(monkeypatch):
    from kokorog2p.lexicons.evidence import LexiconEvidence
    from kokorog2p.token import GToken

    class FakeG2P:
        version = "1.1"

        def __init__(self, language, evidence=False):
            self.language = language
            self.evidence = evidence

        def __call__(self, text):
            return [GToken(text=text, tag="WORD", whitespace="", phonemes="d")]

        def lexicon_evidence(self, word, tag=None):
            if not self.evidence:
                return None
            return LexiconEvidence(
                language=self.language,
                lexicon_id="ru:lexhint",
                pronunciation="r",
                kind="pronunciation",
            )

        def lookup(self, word, tag=None):
            return "r" if self.evidence else "d"

        def get_target_model(self):
            return "1.0"

        def has_lexicon_evidence(self):
            return self.evidence

    calls = []
    default = FakeG2P("de-de")

    def factory(language, **kwargs):
        calls.append((language, kwargs))
        return FakeG2P(language, evidence=True)

    monkeypatch.setattr("kokorog2p.get_g2p", factory)
    result = phonemize_to_result(
        "слово",
        lang="de",
        g2p=default,
        language_routing={"mode": "auto", "languages": ("de", "ru")},
        g2p_options={
            "use_spacy": False,
            "use_espeak_fallback": False,
            "lexicons": ("crane",),
            "language_only": True,
        },
        return_ids=False,
    )

    assert result.tokens[0].lang == "ru-ru"
    assert calls == [
        (
            "ru-ru",
            {
                "use_spacy": False,
                "use_espeak_fallback": False,
                "version": "1.1",
            },
        )
    ]
