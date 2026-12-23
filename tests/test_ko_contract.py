"""Korean resource, representation, and model-contract regressions."""

import importlib.resources
import sys
import types

import pytest

pytest.importorskip("jamo")

from kokorog2p.ko import KoreanG2P
from kokorog2p.ko.g2pk import G2p
from kokorog2p.ko.jamo_to_ipa import jamo_to_ipa
from kokorog2p.ko.model_profile import KOKORO_V1_VOICE, encode_for_model, model_vocab


def test_korean_rule_table_is_packaged() -> None:
    resource = importlib.resources.files("kokorog2p.ko.data").joinpath("table.csv")
    assert resource.is_file()
    assert resource.read_text(encoding="utf-8").strip()


@pytest.mark.parametrize(
    ("text", "ending"),
    [("강", "ŋ"), ("안녕", "ŋ"), ("국", "k̚"), ("밥", "p̚"), ("옷", "t̚")],
)
def test_jamo_to_ipa_preserves_coda_classes(text: str, ending: str) -> None:
    assert jamo_to_ipa(text).endswith(ending) or ending in jamo_to_ipa(text)


@pytest.mark.parametrize("text", ["강", "안녕", "국", "밥", "옷", "강", "국"])
def test_model_output_matches_kokoro_v1_vocab(text: str) -> None:
    output = KoreanG2P(morphology="off").phonemize(text)
    assert set(output) <= model_vocab()
    assert encode_for_model(output) == output


def test_model_output_uses_explicit_lossy_symbols() -> None:
    assert encode_for_model("k͈uk̚") == "kuk"
    with pytest.raises(ValueError, match="does not support"):
        encode_for_model("§")


def test_default_korean_voice_is_jf_alpha() -> None:
    assert KoreanG2P(morphology="off").voice == KOKORO_V1_VOICE == "jf_alpha"


def test_korean_morphology_off_is_deterministic() -> None:
    g2p = KoreanG2P(morphology="off")
    assert g2p.g2pk.mecab is None
    assert g2p.phonemize("안녕하세요")


def test_unknown_korean_options_are_rejected() -> None:
    with pytest.raises(TypeError, match="Unsupported KoreanG2P options"):
        KoreanG2P(unsupported_option=True, lexicons=())


def test_factory_forwards_korean_voice() -> None:
    from kokorog2p import clear_cache, get_g2p

    clear_cache()
    assert get_g2p("ko", voice="jf_alpha", lexicons=()).voice == "jf_alpha"


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("학교", "학꾜"),
        ("국밥", "국빱"),
        ("굳이", "구지"),
        ("옷이", "오시"),
        ("놓고", "노코"),
        ("신라", "실라"),
        ("먹는", "멍는"),
        ("옷", "옫"),
        ("앉다", "안다"),
        ("갇혀", "가처"),
        ("곧이어", "고디어"),
        ("10월", "시월"),
        ("6월", "유월"),
        ("123", "백이십삼"),
        ("3D", "쓰리디"),
        ("mp3", "엠피쓰리"),
        ("책 안", "책 안"),
    ],
    ids=lambda case: case[0],
)
def test_g2pkc_intermediate_regressions(source: str, expected: str) -> None:
    g2p = KoreanG2P(morphology="off", output="jamo", to_syl=True)
    assert g2p.phonemize(source) == expected



def test_exact_counter_and_time_intermediate_outputs(monkeypatch) -> None:
    class FakeMeCab:
        def pos(self, text: str) -> list[tuple[str, str]]:
            if text == "3개":
                return [("3", "SN"), ("개", "NNBC")]
            return [("3", "SN"), ("시", "NNBC"), ("30", "SN"), ("분", "NNBC")]

    fake_mecab = types.ModuleType("mecab")
    fake_mecab.MeCab = FakeMeCab
    monkeypatch.setitem(sys.modules, "mecab", fake_mecab)
    g2p = G2p(morphology="required", morphology_backend="python-mecab-ko")
    assert g2p("3개", use_dict=True, to_syl=True) == "세개"
    assert g2p("3시 30분", use_dict=True, to_syl=True) == "세시 삼십뿐"

def test_morphology_modes_without_backend(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "mecab", None)
    monkeypatch.setitem(sys.modules, "mecab_ko", None)
    with pytest.warns(UserWarning, match="morphology is unavailable"):
        assert G2p(morphology="auto").mecab is None
    with pytest.raises(ImportError, match="requires python-mecab-ko or mecab-ko"):
        G2p(morphology="required")
    assert G2p(morphology="off").mecab is None
    with pytest.raises(ValueError, match="morphology_backend"):
        KoreanG2P(morphology_backend="mecab-python3", lexicons=())


def test_python_mecab_ko_contract(monkeypatch) -> None:
    class FakeMeCab:
        def pos(self, text: str) -> list[tuple[str, str]]:
            return [(text, "NNG")]

    fake_mecab = types.ModuleType("mecab")
    fake_mecab.MeCab = FakeMeCab
    monkeypatch.setitem(sys.modules, "mecab", fake_mecab)

    g2p = G2p(morphology="required", morphology_backend="python-mecab-ko")
    assert isinstance(g2p.mecab, FakeMeCab)


def test_mecab_ko_adapter_provides_pos_contract(monkeypatch) -> None:
    class FakeTagger:
        def parse(self, text: str) -> str:
            return f"{text}\tNNG,*,*\nEOS"

    fake_mecab_ko = types.ModuleType("mecab_ko")
    fake_mecab_ko.Tagger = FakeTagger
    monkeypatch.setitem(sys.modules, "mecab_ko", fake_mecab_ko)

    g2p = G2p(morphology="required", morphology_backend="mecab-ko")
    assert g2p.mecab.pos("국밥") == [("국밥", "NNG")]


def test_legacy_morphology_options_warn_and_map() -> None:
    with pytest.warns(DeprecationWarning, match="use_dict"):
        assert KoreanG2P(use_dict=False, lexicons=()).morphology == "off"
    with pytest.warns(DeprecationWarning, match="use_mecab"):
        assert KoreanG2P(use_mecab=True, lexicons=()).morphology == "required"
    with pytest.warns(DeprecationWarning, match="use_mecab"):
        assert KoreanG2P(use_mecab=False, lexicons=()).morphology == "off"
    with pytest.warns(DeprecationWarning, match="use_mecab"):
        with pytest.raises(ValueError, match="conflicts"):


            KoreanG2P(morphology="off", use_mecab=True, lexicons=())
def _install_fake_nltk_cmudict(monkeypatch, cmudict) -> None:
    fake_nltk = types.ModuleType("nltk")
    fake_nltk.__path__ = []
    fake_corpus = types.ModuleType("nltk.corpus")
    fake_corpus.cmudict = cmudict
    fake_nltk.corpus = fake_corpus
    monkeypatch.setitem(sys.modules, "nltk", fake_nltk)
    monkeypatch.setitem(sys.modules, "nltk.corpus", fake_corpus)


def test_pure_hangul_does_not_load_cmudict() -> None:
    g2p = G2p(morphology="off")
    assert g2p("안녕하세요", use_dict=False)
    assert g2p._cmu is None


def test_latin_input_loads_cmudict_on_demand(monkeypatch) -> None:
    calls = 0

    def load_cmudict():
        nonlocal calls
        calls += 1
        return {"cat": [["K", "AE1", "T"]]}

    _install_fake_nltk_cmudict(monkeypatch, types.SimpleNamespace(dict=load_cmudict))
    g2p = G2p(morphology="off")
    assert g2p("안녕", use_dict=False)
    assert calls == 0
    assert g2p("cat", use_dict=False) == "캗"
    assert g2p("cat", use_dict=False) == "캗"
    assert calls == 1


def test_missing_cmudict_error_is_actionable(monkeypatch) -> None:
    def missing_cmudict():
        raise LookupError("resource not found")

    _install_fake_nltk_cmudict(monkeypatch, types.SimpleNamespace(dict=missing_cmudict))
    g2p = G2p(morphology="off")
    with pytest.raises(LookupError, match="NLTK CMUdict is not installed"):
        g2p("hello", use_dict=False)


def test_descriptive_pronunciation_is_public_and_tested() -> None:
    plain = KoreanG2P(
        morphology="off", output="jamo", to_syl=True, lexicons=()
    )
    descriptive = KoreanG2P(
        morphology="off", descriptive=True, output="jamo", to_syl=True, lexicons=()
    )
    assert plain.phonemize("회의") == "회의"
    assert descriptive.phonemize("회의") == "회이"
