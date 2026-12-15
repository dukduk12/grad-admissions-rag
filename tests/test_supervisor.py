from backend.admissions.application.agent import AdmissionsAgent
from backend.admissions.application.supervisor import SupervisorAgent
from backend.admissions.application.web_agent import OfficialWebAgent
from backend.admissions.domain.models import Evidence


DOC = Evidence(source="unist", title="2027학년도 대학원 신입생 모집", url="https://adm-g.unist.ac.kr/admg/community/notice.do?mode=view&articleNo=1",
               snippet="2027학년도 대학원 신입생 모집 안내입니다.", score=0.9, academic_year=2027)


class FakeKnowledge:
    def __init__(self):
        self.calls = []

    def search(self, query, limit=5):
        self.calls.append("search")
        return [DOC]

    def live_search(self, query, limit=2):
        self.calls.append("live_search")
        self.last_live_limit = limit
        return [Evidence(**{**DOC.json(), "source_type": "live_html"})]

    def refresh(self, url):
        self.calls.append("refresh")
        return {"action": "inserted", "url": url, "title": DOC.title, "embedded_chunks": 1}

    def by_url(self, url):
        return DOC

    def log_step(self, *args):
        pass


class FakeModel:
    model_name = "fake-qwen"
    fast_called = False

    def answer(self, question, history, evidence):
        return "공식 공지 근거입니다. [1]", {"prompt_eval_count": 12, "eval_count": 6}

    def answer_notice_list(self, question, evidence):
        self.fast_called = True
        return "최신 공식 공지는 2027학년도 대학원 신입생 모집입니다. [1]", {"prompt_eval_count": 8, "eval_count": 8}


def make_agent():
    knowledge = FakeKnowledge()
    model = FakeModel()
    knowledge.model = model
    return SupervisorAgent(AdmissionsAgent(knowledge, model), OfficialWebAgent(knowledge, model), knowledge), knowledge


def test_supervisor_delegates_indexed_question_to_rag():
    agent, knowledge = make_agent()
    result = agent.run("UNIST 2027학년도 모집은?", "test")
    assert result["worker"] == "rag"
    assert result["response_language"] == "ko"
    assert knowledge.calls == ["search"]
    assert [step["tool"] for step in result["steps"]] == ["supervisor_route", "route", "search_kb", "qwen_answer"]


def test_supervisor_delegates_latest_question_to_read_only_web():
    agent, knowledge = make_agent()
    result = agent.run("UNIST 최신 대학원 모집 공지는?", "test")
    assert result["worker"] == "web"
    assert knowledge.calls == ["live_search"]
    assert knowledge.last_live_limit == 1
    assert knowledge.model.fast_called
    assert result["sources"][0]["source_type"] == "live_html"
    assert [step["tool"] for step in result["steps"]] == ["supervisor_route", "search_official_web", "qwen_answer"]


def test_supervisor_delegates_explicit_refresh_to_web():
    agent, knowledge = make_agent()
    result = agent.run("이 URL 새로고침해줘: " + DOC.url, "test")
    assert result["worker"] == "web"
    assert knowledge.calls == ["refresh"]
    assert [step["tool"] for step in result["steps"]] == ["supervisor_route", "refresh_official_page", "qwen_answer"]


def test_url_in_latest_question_cannot_trigger_refresh():
    agent, knowledge = make_agent()
    agent.run("UNIST 최신 공지 알려줘 https://adm-g.unist.ac.kr/admg/community/notice.do?mode=view&articleNo=1", "test")
    assert knowledge.calls == ["live_search"]


def test_recent_year_rule_question_stays_with_rag():
    agent, knowledge = make_agent()
    result = agent.run("UNIST 최근 3년 이내 공인영어성적이 필요한가요?", "test")
    assert result["worker"] == "rag"
    assert knowledge.calls == ["search"]


def test_outside_school_latest_question_does_not_browse():
    agent, knowledge = make_agent()
    result = agent.run("KAIST 최신 대학원 입학 공지?", "test")
    assert result["worker"] == "rag"
    assert not knowledge.calls
    assert not result["sources"]
