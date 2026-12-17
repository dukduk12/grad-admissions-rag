from backend.admissions.infrastructure import knowledge as module


def test_full_english_snu_name_selects_snu_corpus_without_changing_question(monkeypatch):
    seen = {}

    def fake_candidates(query, vector, source, year, count):
        seen.update(query=query, source=source, year=year, count=count)
        return []

    monkeypatch.setattr(module, "_vectors", lambda _url, _texts: [[0.0]])
    monkeypatch.setattr(module, "candidates", fake_candidates)
    knowledge = module.PgKnowledge.__new__(module.PgKnowledge)
    knowledge.ollama_url = "unused"
    knowledge.reranker_enabled = False

    assert knowledge.search("When is the 2027 graduate deadline for Seoul National University?") == []
    assert seen["source"] == "snu"
    assert seen["year"] == 2027
    assert seen["query"] == "When is the 2027 graduate deadline for Seoul National University?"


def test_school_aliases_map_to_the_same_source():
    assert module.source_for_school("서울대학교 대학원") == "snu"
    assert module.source_for_school("SNU graduate admissions") == "snu"
    assert module.source_for_school("Seoul National University graduate admissions") == "snu"
