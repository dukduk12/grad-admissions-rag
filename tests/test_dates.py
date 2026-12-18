from backend.admissions.domain.dates import application_range


def test_snu_application_range():
    text = "지원서 접수 : 2026. 9. 28.(월) 10:00 ~ 10. 2.(금) 17:00까지"
    assert application_range(text) == "2026-09-28 10:00 to 2026-10-02 17:00"


def test_unist_application_range():
    text = "원서접수 기간: 2026.10.6.(화) 10:00 ~ 10.15.(목) 18:00"
    assert application_range(text) == "2026-10-06 10:00 to 2026-10-15 18:00"


def test_pdf_intro_mentions_application_before_actual_schedule():
    text = ("지원서 접수 시 화상 면접을 신청할 수 있습니다. " + "안내 " * 80 +
            "5 지원서 접수(인터넷)\n가. 일 시 : 2025. 9. 22.(월) 10:00 ~ 9. 26.(금) 17:00")
    assert application_range(text) == "2025-09-22 10:00 to 2025-09-26 17:00"


def test_unist_pdf_commas_after_weekdays():
    text = "원서접수 2026. 7. 6.(월), 10:00 ~ 7. 15.(수), 18:00"
    assert application_range(text) == "2026-07-06 10:00 to 2026-07-15 18:00"
