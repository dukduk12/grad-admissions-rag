import pytest

from backend.admissions.application.supervisor import SupervisorAgent
from backend.admissions.domain.aliases import normalize
from backend.admissions.domain.models import Evidence
from backend.admissions.infrastructure.knowledge import source_for_school


class Store:
    def log_step(self, *args):
        pass

    def checklist_pages(self, school, year, rounds):
        return [Evidence(school, "guide", "url", "table", 1, admission_round=r, page_number=p)
                for r in sorted(rounds) for p in ([7, 8] if school == "unist" else [22])
                if year == 2027 and r in {"general", "first", "second"}]


@pytest.mark.parametrize("name,source", [
    ("설대", "snu"), ("샤대", "snu"), ("SNU는", "snu"), ("고대", "korea"),
    ("KU의", "korea"), ("Korea Univ.", "korea"), ("울과원", "unist"),
    ("울산과학기술대학교", "unist"), ("Ulsan National Institute of Science and Technology", "unist"),
])
def test_aliases(name, source):
    assert source_for_school(name) == source
    assert normalize(normalize(name)) == normalize(name)


def test_no_substring_or_link_rewrites():
    for q in ("고대사", "고대문명", "울대", "KUMC", "https://example.org/KU"):
        assert normalize(q) == q


def test_pdf_documents_and_context():
    agent = SupervisorAgent(None, None, Store())
    q = "울과원 2027 전기 1차 대학원 입학 시 필요한 원서는 무엇이 있어?"
    first = agent.run(q, "test")
    assert "입학원서" in first["answer"] and "학업계획서" in first["answer"]
    assert [s["page_number"] for s in first["sources"]] == [7, 8]
    history = [{"role": "user", "content": q}]
    follow = agent.run("토익이나 영어 원서는 필수야?", "test", history)
    assert "에너지화학공학과" in follow["answer"] and "영문" in follow["answer"]
    assert "2차" in agent.run("그럼 2차는?", "test", history)["answer"]
    assert "수학계획서" in agent.run("그럼 설대는?", "test", history)["answer"]
    assert not agent.run("연대 제출서류는?", "test", history)["sources"]
    assert not agent.run("전남대 제출서류는?", "test", history)["sources"]
    assert agent.run("다른 대학원에서 입학 시 필요한 원서는?", "test", history)["worker"] == "clarify"
    assert not agent.run("UNIST 2028 전기 제출서류", "test")["sources"]
    assert not agent.run("UNIST 2027 후기 제출서류", "test")["sources"]


def test_english_document_list():
    answer = SupervisorAgent(None, None, Store()).run(
        "What documents do I need to apply to Ulsan National Institute of Science and Technology?", "test")
    assert "Form 2" in answer["answer"] and len(answer["sources"]) == 4
