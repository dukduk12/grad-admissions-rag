from backend.admissions.application.conversation_memory import ConversationMemory
from backend.admissions.interfaces import api


def test_api_reuses_history_for_same_session_only(monkeypatch):
    calls = []

    class Agent:
        def run(self, question, session_id, history):
            calls.append((question, session_id, history))
            return {"answer": f"answered: {question}", "sources": [], "steps": []}

    monkeypatch.setattr(api, "services", lambda: (None, Agent()))
    monkeypatch.setattr(api, "conversation_memory", ConversationMemory())
    api._run_chat(api.ChatRequest(question="서울대 2027학년도 원서접수 기간은?", session_id="a"))
    api._run_chat(api.ChatRequest(question="그럼 UNIST는?", session_id="a"))
    api._run_chat(api.ChatRequest(question="그럼 UNIST는?", session_id="b"))
    assert calls[1][2] == [
        {"role": "user", "content": "서울대 2027학년도 원서접수 기간은?"},
        {"role": "assistant", "content": "answered: 서울대 2027학년도 원서접수 기간은?"},
    ]
    assert calls[2][2] == []
