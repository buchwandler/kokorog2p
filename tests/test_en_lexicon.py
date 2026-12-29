import pytest
from lexphon import DataStore, LexiconNotInstalledError

from kokorog2p.en import lexicon as en_lexicon
from kokorog2p.en import phoneme_codec
from kokorog2p.en.lexicon import Lexicon
from kokorog2p.lexicons.runtime import LexiconHit


class FakeSelected:
    def __init__(self, values: dict[str, object]) -> None:
        self.values = values

    def get_hit(self, word: str) -> LexiconHit | None:
        if word not in self.values:
            return None
        return LexiconHit(
            value=self.values[word],
            name="gold",
            rating=4,
            kind="pronunciation",
            phoneme_encoding="kokoro-v1",
            lexicon_id="en-us:gold",
            metadata={"id": "en-us:gold"},
        )

    def metadata(self, name: str) -> dict[str, object]:
        if name == "gold-expanded":
            return {
                "asset_metadata": {
                    "transform": {
                        "layer_contract": {
                            "reviewed_exception_payload": {"records": []}
                        }
                    }
                }
            }
        return {}

    def __contains__(self, word: object) -> bool:
        return word in self.values

    def close(self) -> None:
        pass


def test_lookup_uses_one_external_gold_layer(monkeypatch) -> None:
    selected = FakeSelected({"hello": "hɛˈlO", "word": "wɜɹd"})
    monkeypatch.setattr(en_lexicon, "open_selected", lambda *args, **kwargs: selected)

    lexicon = Lexicon(british=False, lexicons=("gold",))
    assert lexicon.lexicons == ("gold",)
    assert lexicon.lookup("hello") == ("hɛˈlO", 4)
    assert lexicon.lookup("missing") == (None, None)
    lexicon.close()


def test_default_lexicon_uses_expanded_for_us_and_gold_for_british(monkeypatch) -> None:
    selected = FakeSelected({})
    calls = []
    source_calls = []
    monkeypatch.setattr(
        en_lexicon,
        "open_selected",
        lambda language, names, **kwargs: calls.append((language, names)) or selected,
    )
    monkeypatch.setattr(
        en_lexicon,
        "open_sources",
        lambda language, sources, **kwargs: (
            source_calls.append((language, tuple(source.name for source in sources)))
            or selected
        ),
    )

    us = Lexicon()
    british = Lexicon(british=True)
    assert us.lexicons == ("gold-expanded",)
    assert british.lexicons == ("gold",)
    assert calls == [
        ("en-us", ("gold-expanded",)),
        ("en-us", ("gold",)),
        ("en-gb", ("gold",)),
    ]
    assert source_calls == [
        ("en-us", ("gold", "gold-expanded")),
    ]
    us.close()
    british.close()


def test_missing_default_requires_explicit_install_without_downloading(
    tmp_path, monkeypatch
) -> None:
    def fail_install(*args, **kwargs):
        pytest.fail("default lexicon lookup must not install data")

    monkeypatch.setattr(DataStore, "install", fail_install)
    with pytest.raises(LexiconNotInstalledError) as error:
        Lexicon(store=DataStore(tmp_path))

    assert "lexphon data install en-us:gold-expanded" in str(error.value)
    assert "lexphon data verify en-us:gold-expanded" in str(error.value)


def test_no_lexicon_selection_does_not_require_external_data(monkeypatch) -> None:
    selected = FakeSelected({})
    calls = []
    monkeypatch.setattr(
        en_lexicon,
        "open_selected",
        lambda language, names, **kwargs: calls.append((language, names)) or selected,
    )

    lexicon = Lexicon(lexicons=())
    assert lexicon.lexicons == ()
    assert calls == [("en-us", ())]
    assert lexicon.lookup("missing") == (None, None)
    lexicon.close()


def test_mapping_values_support_tag_selection(monkeypatch) -> None:
    selected = FakeSelected({"read": {"VERB": "ɹid", "DEFAULT": "ɹɛd"}})
    monkeypatch.setattr(en_lexicon, "open_selected", lambda *args, **kwargs: selected)

    lexicon = Lexicon(lexicons=("gold",))
    assert lexicon.lookup("read", tag="VBP") == ("ɹid", 4)
    assert lexicon.lookup("read", tag="NN") == ("ɹɛd", 4)
    lexicon.close()


def test_kokoro_v1_hit_is_not_converted_again(monkeypatch) -> None:
    def fail_conversion(*args, **kwargs):
        pytest.fail("kokoro-v1 pronunciation must pass through unchanged")

    monkeypatch.setattr(phoneme_codec, "ipa_to_kokoro", fail_conversion)
    hit = LexiconHit(
        value="ʌnlˈɪvd",
        name="gold-expanded",
        rating=4,
        kind="pronunciation",
        phoneme_encoding="kokoro-v1",
        lexicon_id="en-us:gold-expanded",
        metadata={},
    )

    decoded = phoneme_codec.decode_hit(hit)
    assert decoded is not None
    assert decoded.source_pronunciation == "ʌnlˈɪvd"
    assert decoded.pronunciation == "ʌnlˈɪvd"


def test_existing_plural_suffixes(monkeypatch: pytest.MonkeyPatch) -> None:
    selected = FakeSelected({"cat": "kæt", "dog": "dˈɑd", "bus": "bʌs"})
    monkeypatch.setattr(en_lexicon, "open_selected", lambda *args, **kwargs: selected)
    lexicon = Lexicon(lexicons=("gold",))

    assert lexicon("cat") == ("kæt", 4)
    assert lexicon("cats") == ("kæts", 4)
    assert lexicon("dogs") == ("dˈɑdz", 4)
    assert lexicon("buses") == ("bʌsᵻz", 4)
    lexicon.close()


@pytest.mark.parametrize(
    ("stem", "expected_us", "expected_gb"),
    [
        ("ˈkæt", "ˈkæts", "ˈkæts"),
        ("ɡɪp", "ɡɪps", "ɡɪps"),
        ("ɡɪt", "ɡɪts", "ɡɪts"),
        ("bʊk", "bʊks", "bʊks"),
        ("hɛf", "hɛfs", "hɛfs"),
        ("kʌθ", "kʌθs", "kʌθs"),
        ("bʌs", "bʌsᵻz", "bʌsɪz"),
        ("bʌz", "bʌzᵻz", "bʌzɪz"),
        ("bɪʃ", "bɪʃᵻz", "bɪʃɪz"),
        ("mɪʒ", "mɪʒᵻz", "mɪʒɪz"),
        ("dɪʧ", "dɪʧᵻz", "dɪʧɪz"),
        ("dɪʤ", "dɪʤᵻz", "dɪʤɪz"),
        ("ˈt͡ʃ", "ˈt͡ʃᵻz", "ˈt͡ʃɪz"),
        ("d͡ʒ", "d͡ʒᵻz", "d͡ʒɪz"),
        ("dˈɑɡ", "dˈɑɡz", "dˈɑɡz"),
    ],
)
def test_s_suffix_allomorphs_for_us_and_british(
    stem: str, expected_us: str, expected_gb: str
) -> None:
    us = Lexicon(british=False, lexicons=())
    british = Lexicon(british=True, lexicons=())
    try:
        assert us.add_s_suffix(stem) == expected_us
        assert british.add_s_suffix(stem) == expected_gb
    finally:
        us.close()
        british.close()
