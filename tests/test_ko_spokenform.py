"""Korean Spokenform handoff and source-alignment regressions."""

from __future__ import annotations

import pytest

spokenform = pytest.importorskip("spokenform")
from spokenform import PreparationConfig, prepare_for_kokorog2p

from kokorog2p.ko import KoreanG2P


def _prepare(text: str):
    return prepare_for_kokorog2p(
        text,
        language="ko",
        config=PreparationConfig.for_kokorog2p("ko-kr"),
    )


def test_korean_counters_and_time_keep_source_provenance() -> None:
    source = "사과 3개, 2명, 20살, 18시 20분"
    prepared = _prepare(source)

    assert prepared.spoken_text == "사과 세개, 두명, 스무살, 열여덟시 이십분"
    assert [
        (
            item.source,
            item.replacement,
            item.source_start,
            item.source_end,
            item.rule,
            item.kind,
        )
        for item in prepared.source_replacements
    ] == [
        ("3개", "세개", 3, 5, "ko.counter", "structured"),
        ("2명", "두명", 7, 9, "ko.counter", "structured"),
        ("20살", "스무살", 11, 14, "ko.counter", "structured"),
        ("18시 20분", "열여덟시 이십분", 16, 23, "ko.time", "structured"),
    ]
    assert all(
        source[item.source_start : item.source_end] == item.source
        and item.language == "ko"
        for item in prepared.source_replacements
    )


def test_korean_dates_and_time_are_structured_replacements() -> None:
    source = "2026년 8월 30일 18시 20분"
    prepared = _prepare(source)

    assert prepared.spoken_text == "이천이십육년 팔월 삼십일 열여덟시 이십분"
    assert [
        (item.source, item.replacement, item.source_start, item.source_end, item.rule)
        for item in prepared.source_replacements
    ] == [
        ("2026년 8월 30일", "이천이십육년 팔월 삼십일", 0, 12, "ko.date"),
        ("18시 20분", "열여덟시 이십분", 13, 20, "ko.time"),
    ]
    assert all(
        source[item.source_start : item.source_end] == item.source
        for item in prepared.source_replacements
    )


def test_korean_money_and_units_preserve_replacement_offsets() -> None:
    source = "₩12,500, 2kg, 30cm"
    prepared = _prepare(source)

    assert prepared.spoken_text == "만 이천오백 원, 이 킬로그램, 삼십 센티미터"
    assert [
        (
            item.source,
            item.replacement,
            item.source_start,
            item.source_end,
            item.output_start,
            item.output_end,
            item.rule,
        )
        for item in prepared.source_replacements
    ] == [
        ("₩12,500", "만 이천오백 원", 0, 7, 0, 8, "ko.currency"),
        ("2kg", "이 킬로그램", 9, 12, 10, 16, "ko.quantity"),
        ("30cm", "삼십 센티미터", 14, 18, 18, 25, "ko.quantity"),
    ]
    assert all(
        source[item.source_start : item.source_end] == item.source
        for item in prepared.source_replacements
    )


def test_korean_identifiers_and_ordinary_numbers_keep_provenance() -> None:
    identifier = _prepare("KTX 123")
    assert identifier.spoken_text == "케이티엑스 백이십삼"
    assert [
        (
            item.source,
            item.replacement,
            item.source_start,
            item.source_end,
            item.output_start,
            item.output_end,
            item.kind,
            item.stages,
        )
        for item in identifier.source_replacements
    ] == [
        ("KTX", "케이티엑스", 0, 3, 0, 5, "abbreviation", ("abbreviations",)),
        ("123", "백이십삼", 4, 7, 6, 10, "numbers", ("numbers",)),
    ]

    number = _prepare("123")
    assert number.spoken_text == "백이십삼"
    assert number.source_replacements[0].source == "123"
    assert number.source_replacements[0].kind == "numbers"


def test_prepared_korean_text_hands_off_without_reinterpretation() -> None:
    prepared = _prepare("사과 3개")
    g2p = KoreanG2P(morphology="off", lexicons=(), output="jamo", to_syl=True)

    assert prepared.spoken_text == "사과 세개"
    assert g2p.phonemize(prepared.spoken_text) == prepared.spoken_text
