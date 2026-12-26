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

    def lookup_hit(self, word):
        return None

    def add_s_suffix(self, stem):
        return self._s(stem)


def _controlled_g2p() -> EnglishG2P:
    g2p = EnglishG2P(
        use_spacy=False,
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


def test_english_subtoken_possessive_normal_and_debug_paths_match() -> None:
    g2p = _controlled_g2p()

    normal = g2p("SecUnit's")[0]
    debug = g2p.process_with_debug("SecUnit's").tokens[0]

    assert normal.phonemes == debug.phoneme
    assert normal.get("subtokens") == debug.language_metadata["subtokens"]
    assert normal.phonemes.endswith("ts")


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
