from backend.admissions.domain.dates import application_range


def test_snu_application_range():
    text = "지원서 접수 : 2026. 9. 28.(월) 10:00 ~ 10. 2.(금) 17:00까지"
    assert application_range(text) == "2026-09-28 10:00 to 2026-10-02 17:00"


def test_unist_application_range():
    text = "원서접수 기간: 2026.10.6.(화) 10:00 ~ 10.15.(목) 18:00"
    assert application_range(text) == "2026-10-06 10:00 to 2026-10-15 18:00"
