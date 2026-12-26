import pytest

from kokorog2p.en.g2p import EnglishG2P
from kokorog2p.en.lexicon import Lexicon
from kokorog2p.en.subtokens import split_english_lexical_token


def test_split_camel_case_and_acronym_boundaries() -> None:
    assert [item.text for item in split_english_lexical_token("CamelCase")] == [
        "Camel",
        "Case",
    ]
    assert [item.text for item in split_english_lexical_token("ABCWord")] == [
        "ABC",
        "Word",
    ]
    assert [item.text for item in split_english_lexical_token("wordABC")] == [
        "word",
        "ABC",
    ]


def test_split_delimiters_and_letter_digit_boundaries() -> None:
    assert [item.text for item in split_english_lexical_token("GitHub-style")] == [
        "Git",
        "Hub",
        "style",
    ]
    actual = [item.text for item in split_english_lexical_token("mixed_letter9_groups")]
    assert actual == [
        "mixed",
        "letter",
        "9",
        "groups",
    ]


def test_subtoken_offsets_are_source_offsets() -> None:
    subtokens = split_english_lexical_token("A-B")
    assert [(item.text, item.start, item.end) for item in subtokens] == [
        ("A", 0, 1),
        ("B", 2, 3),
    ]


class _ControlledEnglishLexicon:
    _s = Lexicon._s

    def __init__(self) -> None:
        self.british = False
        self.pronunciations = {
            "Sec": "sˌɛk",
            "Unit": "jˈunət",
            "Med": "mˈɛd",
            "Bot": "bˌɑt",
            "Alpha": "ˈælfə",
            "Pet": "pɛt",
            "Dog": "dˈɑd",
            "Bus": "bʌs",
            "he's": "hiz",
            "O": "ˌO",
            "client's": "klˈIənts",
            "Connor": "ˈkɑnəɹ",
        }

    def __call__(self, word, tag=None, stress=None, ctx=None):
        pronunciation = self.pronunciations.get(word)
        return pronunciation, 4 if pronunciation is not None else None

    def lookup(self, word, tag=None, stress=None, ctx=None):
        return self.pronunciations.get(word)

    def lookup_hit(self, word):
        return None

    def close(self):
        pass

    def add_s_suffix(self, stem):
        return self._s(stem)


def _controlled_g2p(*, use_spacy: bool = False) -> EnglishG2P:
    g2p = EnglishG2P(
        use_spacy=use_spacy,
        spacy_model="en_core_web_sm" if use_spacy else None,
        use_espeak_fallback=False,
        resolve_heteronyms=False,
        lexicons=(),
    )
    g2p.lexicon = _ControlledEnglishLexicon()
    return g2p


@pytest.mark.parametrize(
    ("word", "suffix"),
    [
        ("SecUnit's", "s"),
        ("SecUnit’s", "s"),
        ("MedBot's", "s"),
        ("AlphaPet's", "s"),
        ("AlphaDog's", "z"),
        ("AlphaBus's", "ᵻz"),
    ],
)
def test_compound_possessives_use_suffix_allomorph_and_source_span(
    word: str, suffix: str
) -> None:
    g2p = _controlled_g2p()

    token = g2p(word)[0]

    assert token.phonemes.endswith(suffix)
    suffix_subtoken = token.get("subtokens")[-1]
    assert suffix_subtoken == {
        "text": "'s",
        "start": len(word) - 2,
        "end": len(word),
        "phonemes": suffix,
        "source": "suffix",
    }


@pytest.mark.parametrize("use_spacy", [False, True])
def test_english_subtoken_possessive_normal_and_debug_paths_match(
    use_spacy: bool,
) -> None:
    if use_spacy:
        spacy = pytest.importorskip("spacy")
        if not spacy.util.is_package("en_core_web_sm"):
            pytest.skip("en_core_web_sm is not installed")

    g2p = _controlled_g2p(use_spacy=use_spacy)
    try:
        normal = g2p("SecUnit’s")[0]
        debug_result = g2p.process_with_debug("SecUnit’s")
        debug = debug_result.tokens[0]
        subtokens = normal.get("subtokens")

        assert normal.text == "SecUnit's"
        assert normal.phonemes == debug.phoneme
        assert subtokens == debug.language_metadata["subtokens"]
        assert normal.phonemes.endswith("ts")
        assert subtokens[-1] == {
            "text": "'s",
            "start": 7,
            "end": 9,
            "phonemes": "s",
            "source": "suffix",
        }
        assert (normal.get("char_start"), normal.get("char_end")) == (0, 9)
        assert (debug.char_start, debug.char_end) == (0, 9)
        assert debug_result.original == "SecUnit’s"
        assert debug_result.normalized == "SecUnit's"
    finally:
        g2p.close()


def test_subtoken_fallback_preserves_words_contractions_and_names() -> None:
    g2p = _controlled_g2p()

    plain = g2p("SecUnit")[0]
    contraction = g2p("he's")[0]
    name = g2p("O'Connor")[0]
    unresolved = g2p("UnlistedThing's")[0]

    assert plain.get("subtokens")[-1]["source"] == "lexicon"
    assert not any(item["source"] == "suffix" for item in plain.get("subtokens"))
    assert contraction.phonemes == "hiz"
    assert contraction.get("subtokens") is None
    assert [item["text"] for item in name.get("subtokens")] == ["O", "Connor"]
    assert not any(item["source"] == "suffix" for item in name.get("subtokens"))
    assert unresolved.phonemes == g2p.unk
    assert unresolved.get("subtokens") is None


def test_possessives_stay_local_around_punctuation() -> None:
    g2p = _controlled_g2p()
    text = "\"SecUnit's, SecUnit’s. MedBot's! client's he's O'Connor.\""

    tokens = g2p(text)
    possessives = [
        token
        for token in tokens
        if token.get("subtokens")
        if token.get("subtokens") and token.get("subtokens")[-1]["source"] == "suffix"
    ]

    assert [token.text for token in possessives] == [
        "SecUnit's",
        "SecUnit's",
        "MedBot's",
    ]
    assert all(
        token.get("subtokens")[-1]["start"] == len(token.text) - 2
        for token in possessives
    )
    assert g2p("client's")[0].phonemes == "klˈIənts"
    assert g2p("he's")[0].phonemes == "hiz"


@pytest.mark.parametrize("use_spacy", [False, True])
def test_possessive_fallback_works_with_real_tokenizer_paths(use_spacy: bool) -> None:
    if use_spacy:
        spacy = pytest.importorskip("spacy")
        if not spacy.util.is_package("en_core_web_sm"):
            pytest.skip("en_core_web_sm is not installed")

    g2p = _controlled_g2p(use_spacy=use_spacy)
    try:
        tokens = g2p("SecUnit's, SecUnit’s. client's he's O'Connor UnlistedThing's")
        by_text = {
            token.text: token
            for token in tokens
            if token.text.isalnum() or "'" in token.text
        }
        possessives = [token for token in tokens if token.text == "SecUnit's"]

        assert len(possessives) == 2
        assert all(token.phonemes.endswith("ts") for token in possessives)
        assert all(
            token.get("subtokens")[-1]["source"] == "suffix" for token in possessives
        )
        assert by_text["client's"].phonemes == "klˈIənts"
        assert by_text["client's"].get("subtokens") is None
        assert by_text["he's"].phonemes == "hiz"
        assert by_text["he's"].get("subtokens") is None
        assert [item["text"] for item in by_text["O'Connor"].get("subtokens")] == [
            "O",
            "Connor",
        ]
        assert by_text["UnlistedThing's"].phonemes == g2p.unk
        assert by_text["UnlistedThing's"].get("subtokens") is None
    finally:
        g2p.close()
