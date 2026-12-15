from datetime import datetime
from zoneinfo import ZoneInfo

from backend.admissions.infrastructure.retrieval import fuse, lexical_query
from backend.admissions.infrastructure.knowledge import PgKnowledge
from backend.admissions.interfaces.scheduler import make_scheduler


def test_lexical_query_keeps_korean_terms_and_removes_filler():
    query = lexical_query("When is the UNIST 2027 전기 2차 원서접수 마감?")
    assert "when" not in query
    assert "unist" in query
    assert "원서접수" in query
    assert "2027" in query


def test_rrf_adds_lexical_only_candidate_and_rewards_overlap():
    vector = [{"id": 1, "score": 0.9}, {"id": 2, "score": 0.8}]
    lexical = [{"id": 2, "score": 0.6}, {"id": 3, "score": 0.5}]
    ranked = fuse(vector, lexical)
    assert [item["id"] for item in ranked] == [2, 1, 3]
    assert ranked[0]["vector_score"] == 0.8
    assert ranked[0]["lexical_score"] == 0.6


def test_monthly_trigger_uses_seoul_first_day_0300():
    job = make_scheduler().get_job("monthly-admissions-refresh")
    now = datetime(2026, 12, 15, 12, 0, tzinfo=ZoneInfo("Asia/Seoul"))
    next_time = job.trigger.get_next_fire_time(None, now)
    assert next_time == datetime(2027, 1, 1, 3, 0, tzinfo=ZoneInfo("Asia/Seoul"))


def test_agent_search_sends_bounded_candidates_to_cross_encoder(monkeypatch):
    from backend.admissions.infrastructure import knowledge

    rows = [{"source": "unist", "title": f"공지 {i}", "url": f"https://example.org/{i}",
             "snippet": "원서접수 일정", "rrf": 0.03 - i * 0.0001,
             "vector_score": 0.8, "lexical_score": 0.2, "published_at": None,
             "academic_year": 2027, "collected_at": None, "source_type": "html",
             "parent_url": None, "admission_round": None, "page_number": None}
            for i in range(30)]
    monkeypatch.setattr(knowledge, "_vectors", lambda _url, _texts: [[0.0]])
    monkeypatch.setattr(knowledge, "candidates", lambda *_args, **_kwargs: rows)

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"scores": [i / 20 for i in range(12)]}

    def rerank(_url, json, timeout):
        assert len(json["passages"]) == 12
        assert json["passages"][0].startswith("공지 0\n")
        return Response()

    monkeypatch.setattr(knowledge.requests, "post", rerank)
    result = PgKnowledge().search("UNIST 2027 전기 모집", limit=10)
    assert len(result) == 10
    assert all(item.retrieval_method == "hybrid_cross_encoder" for item in result)
    assert result[0].title == "공지 11"


def test_general_eligibility_pdf_section_stays_ahead_of_exception_pages(monkeypatch):
    from backend.admissions.infrastructure import knowledge

    rows = [{"source": "unist", "title": "모집요강", "url": "https://example.org/pdf",
             "snippet": text, "rrf": 0.03, "vector_score": 0.8,
             "lexical_score": 0.2, "published_at": None, "academic_year": 2027,
             "collected_at": None, "source_type": "pdf", "parent_url": None,
             "admission_round": "first", "page_number": page}
            for page, text in ((4, "지원 자격 석사과정 학사학위 석사·박사"),
                               (7, "지원 자격 특별전형 안내"))]
    monkeypatch.setattr(knowledge, "_vectors", lambda _url, _texts: [[0.0]])
    monkeypatch.setattr(knowledge, "candidates", lambda *_args, **_kwargs: rows)

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"scores": [0.9, 0.99]}

    monkeypatch.setattr(knowledge.requests, "post", lambda *_args, **_kwargs: Response())
    result = PgKnowledge().search("UNIST 2027 general eligibility first round", limit=2)
    assert [item.page_number for item in result] == [4, 7]
    assert all(item.retrieval_method == "hybrid_cross_encoder" for item in result)
    assert [item.ranking_bonus for item in result] == [0.67, 0.22]
