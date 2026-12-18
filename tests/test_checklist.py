import pytest
from bs4 import BeautifulSoup

from backend.admissions.domain.requirements import resolve, relevant, topic
from backend.admissions.domain.models import Evidence
from backend.admissions.infrastructure.requirements import parse, URL
from backend.admissions.application.supervisor import SupervisorAgent

FIRST = "고려대 대학원 입학 시 필요한 원서는 무엇이 있어?"
NEXT = "토익이나 영어 원서는 필수야?"


def history(*turns):
    return [{"role": "user", "content": q} for q in turns]


class Store:
    def log_step(self, *args):
        pass

    def checklist(self, kind):
        return Evidence("korea", "2027 전기", URL, kind, 1), False


def test_actual_followups_use_the_official_table_and_replace_department():
    agent = SupervisorAgent(None, None, Store())
    first = agent.run(FIRST, "test")
    assert all(x in first["answer"] for x in ("입학지원서", "성적증명서", "연구계획서", "학력조회동의서"))
    assert "고지서" not in first["answer"]
    follow = agent.run(NEXT, "test", history(FIRST))
    assert follow["sources"][0]["url"] == URL
    assert follow["sources"][0]["snippet"] == "both"
    assert all(x in follow["answer"] for x in ("고려대", "토익이 필수는 아닙니다", "영문 입학지원서"))
    assert [s["tool"] for s in follow["steps"]] == ["supervisor_route", "context_resolve", "check_application_requirements"]
    result = agent.run("컴퓨터학과는?", "test", history(FIRST, NEXT, "경영학과는?"))
    assert "선택" in result["answer"] and "경영학과" not in result["answer"]


@pytest.mark.parametrize("q", ["고려대 2026 전기 제출서류", "고려대 후기 제출서류", "고려대 외국인 입학지원서", "고려대 편입 제출서류"])
def test_no_scope_substitution(q):
    answer = SupervisorAgent(None, None, Store()).run(q, "test")
    assert not answer["sources"] and "별도 확인" in answer["answer"]


def test_no_stale_context_or_assistant_facts():
    assert resolve(NEXT, history(FIRST, "날씨 알려줘")) == ("english", "")
    assert resolve(NEXT, [{"role": "assistant", "content": FIRST}]) == ("english", "")
    assert resolve("서울대 토익 필수야?", history(FIRST)) == ("english", "서울대")
    assert SupervisorAgent(None, None, Store()).run(NEXT, "new")["worker"] == "clarify"


def test_english_query():
    response = SupervisorAgent(None, None, Store()).run("Is TOEIC required?", "test", history(FIRST))
    assert "TOEIC itself is not mandatory" in response["answer"]


def test_registration_and_payment_cannot_ground_a_checklist():
    assert not relevant(Evidence("korea", "신입생 등록안내", URL, "제출서류 고지서", 1), "documents")
    assert not relevant(Evidence("korea", "대학원 신입생", URL, "등록확인 영수증", 1), "documents")
    assert topic("고려대 2027 전기 원서접수 마감일") is None


def test_changed_html_cannot_silently_reuse_the_checklist():
    with pytest.raises(ValueError):
        parse(BeautifulSoup("2027학년도 전기 내국인전형 신입학 <table><tr>등록안내</tr></table>", "html.parser"))
