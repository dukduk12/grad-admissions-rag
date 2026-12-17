from backend.admissions.application.conversation_memory import ConversationMemory
from backend.admissions.domain.context import resolve_followup


def test_followup_changes_school_but_keeps_year_and_topic():
    history = [{"role": "user", "content": "서울대 2027학년도 전기 원서접수 기간은?"},
               {"role": "assistant", "content": "2026년 9월에 시작합니다. [1]"}]
    assert resolve_followup("그럼 UNIST는?", history) == "UNIST 2027학년도 전기 원서접수 기간은?"
    assert resolve_followup("그럼 2028학년도는?", history) == "서울대 2028학년도 전기 원서접수 기간은?"


def test_followup_can_change_topic_and_chain_school_switches():
    history = [{"role": "user", "content": "서울대 2027학년도 전기 원서접수 기간은?"},
               {"role": "assistant", "content": "공식 일정입니다. [1]"},
               {"role": "user", "content": "그럼 UNIST는?"},
               {"role": "assistant", "content": "UNIST 일정입니다. [1]"}]
    assert resolve_followup("그럼 제출 서류는?", history) == "UNIST 2027학년도 제출 서류는?"
    assert resolve_followup("그럼 고려대는?", history) == "고려대 2027학년도 전기 원서접수 기간은?"


def test_context_does_not_cross_sessions_or_override_unrelated_question():
    memory = ConversationMemory()
    memory.remember("a", [], "서울대 2027학년도 전기 원서접수 기간은?", "공식 일정입니다. [1]")
    assert memory.history("b") == []
    assert resolve_followup("강남역 맛집", memory.history("a")) == "강남역 맛집"
    assert resolve_followup("그럼 UNIST는?", memory.history("a")) == "UNIST 2027학년도 전기 원서접수 기간은?"


def test_memory_retains_recent_turns_only():
    memory = ConversationMemory(max_messages=4)
    for number in range(3):
        memory.remember("a", memory.history("a"), f"질문 {number}", f"답변 {number}")
    assert [item["content"] for item in memory.history("a")] == ["질문 1", "답변 1", "질문 2", "답변 2"]
