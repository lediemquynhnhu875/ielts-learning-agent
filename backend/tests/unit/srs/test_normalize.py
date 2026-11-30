from ielts_agent.modules.srs.normalize import normalize_word


def test_normalize_word():
    assert normalize_word("  Undertake ") == "undertake"
    assert normalize_word("Make   a\tdecision") == "make a decision"
    assert normalize_word("ＡＢＣ") == "abc"          # full-width -> ASCII (NFKC)
    assert normalize_word("") == "" and normalize_word(None) == ""
    assert normalize_word("Compose") == normalize_word("compose")