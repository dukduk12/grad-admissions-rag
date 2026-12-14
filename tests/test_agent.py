from backend.admissions.application.agent import AdmissionsAgent
from backend.admissions.domain.models import Evidence


DOC = Evidence(source="snu", title="2027학년도 대학원 신입생 모집", url="https://admission.snu.ac.kr/graduate/general/notice?md=v&bbsidx=1",
               snippet="2027학년도 신입생 모집 안내입니다.", score=0.9, academic_year=2027)


class FakeKnowledge:
    last_query = None

    def search(self, query, limit=5):
        self.last_query = query
        return [DOC]

    def by_url(self, url):
        return DOC

    def refresh(self, url):
        return {"action": "inserted", "url": url, "title": DOC.title, "embedded_chunks": 1}

    def status(self):
        return {"documents": {"snu": 1}, "chunks": 1, "embedded_chunks": 1,
                "generation_model": "qwen2.5:3b", "runtime": "CPU"}

    def log_step(self, *args):
        pass


class FakeModel:
    model_name = "qwen2.5:3b"

    def choose(self, question, history):
        return "search_kb", {"query": question}, "Search official evidence", {}

    def answer(self, question, history, evidence):
        return "공식 공지에 모집 안내가 있습니다. [1]", {"prompt_eval_count": 30, "eval_count": 10}


class NoRouterModel(FakeModel):
    def choose(self, question, history):
        raise AssertionError("a clear admissions question should not call Qwen for routing")


def test_search_tool_and_sources_visible():
    result = AdmissionsAgent(FakeKnowledge(), NoRouterModel()).run("서울대 2027학년도 모집 공지는?", "test")
    assert result["sources"][0]["url"] == DOC.url
    assert [step["tool"] for step in result["steps"]] == ["route", "search_kb", "qwen_answer"]


def test_clarification_and_out_of_scope_do_not_use_model():
    agent = AdmissionsAgent(FakeKnowledge(), FakeModel())
    assert "어느 대학" in agent.run("대학원 입학 알려줘", "test")["answer"]
    assert not agent.run("POSTECH 2027학년도 전기 모집은?", "test")["sources"]


def test_refresh_then_uses_refreshed_page_as_first_source():
    agent = AdmissionsAgent(FakeKnowledge(), FakeModel())
    result = agent.run("이 URL 새로고침: " + DOC.url, "test")
    assert [step["tool"] for step in result["steps"]] == ["route", "refresh_official_page", "search_kb", "qwen_answer"]
    assert result["sources"][0]["url"] == DOC.url


def test_followup_keeps_previous_year_and_topic():
    knowledge = FakeKnowledge()
    agent = AdmissionsAgent(knowledge, FakeModel())
    history = [{"role": "user", "content": "서울대 2027학년도 전기 원서접수 기간은?"},
               {"role": "assistant", "content": "공식 일정입니다. [1]"}]
    agent.run("그럼 UNIST는?", "test", history)
    assert knowledge.last_query == "UNIST 2027학년도 전기 원서접수 기간은?"


def test_general_pdf_eligibility_prioritizes_requirements_page():
    pdf = Evidence(source="unist", title="2027 전기 1차 모집요강", url="https://example.org/guide.pdf",
                   snippet="장학생 설명\n지원 자격\n석사과정: 학사학위\n박사과정: 석사학위\n지원자 유의사항\n기타",
                   score=0.7, academic_year=2027, source_type="pdf", admission_round="first", page_number=4)

    class PdfKnowledge(FakeKnowledge):
        def search(self, query, limit=5):
            return [pdf, DOC]

    class CaptureModel(FakeModel):
        def answer(self, question, history, evidence):
            assert len(evidence) == 1
            assert evidence[0].page_number == 4
            return "석사는 학사학위, 박사는 석사학위가 필요합니다. [1]", {}

    result = AdmissionsAgent(PdfKnowledge(), CaptureModel()).run("UNIST 2027학년도 1차 일반 지원 자격은?", "test")
    assert result["sources"][0]["page_number"] == 4
