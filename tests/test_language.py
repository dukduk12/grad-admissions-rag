from backend.admissions.domain.language import is_english, localize_weekdays


def test_language_follows_question_not_school_spelling():
    assert is_english("서울대 application deadline?")
    assert not is_english("UNIST 최신 대학원 모집 공지는?")
    assert is_english("Seoul National University graduate admission deadline?")
    assert not is_english("Seoul National University 지원 자격은?")


def test_english_answer_translates_source_weekday_markers():
    assert localize_weekdays("2026-09-28 (월) to 2026-10-02 (금) [1]", True) == "2026-09-28 (Mon) to 2026-10-02 (Fri) [1]"
    assert localize_weekdays("2026-09-28 (월) [1]", False) == "2026-09-28 (월) [1]"
