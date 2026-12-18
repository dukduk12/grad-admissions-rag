import pytest

from backend.admissions.domain.scope import admissions_intent, requested_outcomes_in_scope, short_context_followup


@pytest.mark.parametrize("question", [
    "서울대에서 고려대 거리는?",
    "서울대와 고려대 중 어느 축구팀이 더 강해?",
    "UNIST 캠퍼스 주차장은 몇 시까지 열어?",
    "UNIST 최신 주차 공지는?",
    "서울대 입학처에서 고려대까지 얼마나 걸려?",
    "서울대 2027학년도 전기 원서접수 일정이랑 캠퍼스 주차 요금은?",
])
def test_non_admissions_requests_do_not_pass_domain_gate(question):
    assert not requested_outcomes_in_scope(question)


@pytest.mark.parametrize("question", [
    "서울대 2027학년도 전기 원서접수 기간은?",
    "UNIST 2027학년도 전기 1차 지원 자격은?",
    "고려대 2027학년도 합격자 준수사항은?",
    "How do I check SNU graduate admission results?",
    "UNIST 2027학년도 전기 원서접수 일정이랑 서류 제출 마감은?",
])
def test_admissions_requests_pass_domain_gate(question):
    assert admissions_intent(question)
    assert requested_outcomes_in_scope(question)


def test_followup_prefix_does_not_authorize_new_task():
    assert short_context_followup("그럼 UNIST는?")
    assert short_context_followup("그럼 제출서류는?")
    assert not short_context_followup("그럼 서울대에서 고려대까지 얼마나 걸려?")
    assert not short_context_followup("What about UNIST parking fees?")
