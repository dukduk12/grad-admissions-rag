from bs4 import BeautifulSoup
import pytest

from backend.admissions.application.discovery import resolve_query, fallback
from backend.admissions.domain.programs import parse_units, slots, is_program
from backend.admissions.domain.models import Evidence
from backend.admissions.domain.faculty import matches
from backend.admissions.infrastructure.directory import parse


def test_snu_degree_order_and_excluded_schools():
    content = "석사 석박통합 박사\n컴퓨터공학부 24 42 10\n통계학과 - 7 5\n보건대학원 보건학과 14 - -"
    assert [x[:2] for x in parse_units("snu", 5, content)] == [
        ("컴퓨터공학부", (24, 42, 10)), ("통계학과", (0, 7, 5))]
    assert not list(parse_units("snu", 9, content))


def test_unist_does_not_count_funding_symbols_as_seats():
    content = ("석사과정 석사·박사 통합과정 박사과정\n양자대학원 × × × ○ × × ○ × ×\n"
               "혁신의학(E) × ○ ○ × × × × × ×\n표깨짐 ○ ○")
    assert [x[:2] for x in parse_units("unist", 5, content)] == [
        ("양자대학원", (0, 1, 1)), ("혁신의학(E)", (1, 0, 0))]


@pytest.mark.parametrize("q", ["서울대 석사 모집 학과 접수일", "UNIST 연구실 석사 모집", "서울대 학과별 지원 자격"])
def test_program_guard(q):
    assert not is_program(q)


def test_clarification_and_replacement():
    history = [{"role": "user", "content": "이번에 석사 모집하는 과는?"}]
    assert slots(resolve_query("서울대 2027 전기", history)) == (2027, "spring", 0, None)
    history = [{"role": "user", "content": "UNIST 2027 전기 1차 석사 모집 학과"}]
    assert slots(resolve_query("그럼 2차 박사는?", history)) == (2027, "spring", 2, "second")


def test_program_followup_accumulates_constraints_across_turns():
    history = [{"role": "user", "content": q} for q in
               ["이번에 석사 모집하는 과는 어디야?", "서울대", "2027 전기"]]
    query = resolve_query("그럼 박사는?", history)
    assert is_program(query) and "서울대" in query
    assert slots(query) == (2027, "spring", 2, None)
    assert resolve_query("서울대 인재상", history) == "서울대 인재상"


def test_program_followup_does_not_recover_expired_or_interrupted_topic():
    history = [{"role": "user", "content": q} for q in
               ["석사 모집 학과", "서울대", "2027", "전기", "그럼 박사는?"]]
    assert not is_program(resolve_query("그럼 석사는?", history))
    assert resolve_query("2027 전기", history[:2] + [{"role": "user", "content": "날씨"}]) == "2027 전기"


def test_directory_rejects_offsite_profile_and_private_email():
    page = BeautifulSoup("""
        <div class="pro_list"><a href="https://example.org/"><dl><dt>가나다</dt></dl></a>
        <a href="?mode=view&amp;articleNo=1"><dl><dt>홍길동</dt><dd>private@example.org</dd>
        <dd>자연어처리 연구실</dd></dl></a></div>""", "html.parser")
    rows = list(parse("korea", page))
    assert len(rows) == 1 and not rows[0]["email"]
    assert matches("고려대 NLP 교수", rows) == rows
    assert matches("고려대 없는이름 교수", rows) == []


def test_web_fallback_does_not_relax_intake():
    class Source:
        def live_search(self, q, limit, *, fallback):
            return [Evidence("snu", "2027 전기 모집", "https://admission.snu.ac.kr/", "모집학과", 1, academic_year=2027)]

        def log_step(self, *args):
            pass

    state = {"language": "ko", "progress": lambda *_: None, "session_id": "unit"}
    answer = fallback(Source(), state, {"answer": "", "steps": []}, "서울대 2027 후기 석사 모집 학과")
    assert not answer["sources"] and answer["steps"][-1]["result"]["checked"] == 1
