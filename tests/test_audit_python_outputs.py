from __future__ import annotations

from conformance.tooling.audit_python_outputs import (
    audit_source,
    stale_allowlist_entries,
)


def test_true_positive_and_multiple_assertions_and_unicode() -> None:
    source = '''def test_outputs(g2p):
    assert g2p.phonemize("hola") == "ola"
    result = g2p.phonemize_prepared("niño")
    assert result.phonemes == "niɲo"
    assert result.phonemes != "other"
'''
    findings = audit_source(source, path="tests/example.py")
    assert len(findings) == 3
    assert findings[0].expression == "g2p.phonemize('hola') == 'ola'"
    assert any("niɲo" in item.reason for item in findings)
    assert all(item.function == "test_outputs" for item in findings)


def test_non_phoneme_literal_is_false_positive() -> None:
    source = '''def test_structure(lexicon, g2p):
    assert lexicon.lookup("hello") == "hɛˈlO"
    assert g2p.lexicons == ("gold",)
    assert "value" == "value"
'''
    assert audit_source(source, path="tests/example.py") == []


def test_approved_exception_and_stale_exception() -> None:
    source = '''def test_private(g2p):
    assert g2p.phonemize("hola") == "ola"
'''
    key = ("tests/example.py", "test_private", "g2p.phonemize('hola') == 'ola'")
    allowlist = {key: "private frontend option"}
    findings = audit_source(source, path="tests/example.py", allowlist=allowlist)
    assert findings == []
    assert stale_allowlist_entries(findings, allowlist=allowlist) == [key]

    stale = {("tests/example.py", "removed", "x == 'y'"): "removed test"}
    findings = audit_source(source, path="tests/example.py", allowlist=stale)
    assert len(findings) == 1
    assert stale_allowlist_entries(findings, allowlist=stale) == list(stale)
