from backend.admissions.domain.language import is_english


def test_language_follows_question_not_school_spelling():
    assert is_english("서울대 application deadline?")
    assert not is_english("UNIST 최신 대학원 모집 공지는?")
    assert is_english("Seoul National University graduate admission deadline?")
    assert not is_english("Seoul National University 지원 자격은?")
