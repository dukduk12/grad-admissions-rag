"""Bounded, process-local chat history for a browser session."""

from copy import deepcopy
from threading import Lock
from time import monotonic


class ConversationMemory:
    def __init__(self, ttl_seconds: int = 3600, max_sessions: int = 128, max_messages: int = 8):
        self.ttl_seconds = ttl_seconds
        self.max_sessions = max_sessions
        self.max_messages = max_messages
        self._sessions: dict[str, tuple[float, list[dict[str, str]]]] = {}
        self._lock = Lock()

    def history(self, session_id: str) -> list[dict[str, str]]:
        with self._lock:
            entry = self._sessions.get(session_id)
            if not entry:
                return []
            expires, messages = entry
            if expires <= monotonic():
                self._sessions.pop(session_id, None)
                return []
            return deepcopy(messages)

    def remember(self, session_id: str, history: list[dict[str, str]], question: str, answer: str) -> None:
        messages = [item for item in history if item.get("role") in {"user", "assistant"}
                    and isinstance(item.get("content"), str)]
        messages.extend([{"role": "user", "content": question},
                         {"role": "assistant", "content": answer}])
        with self._lock:
            now = monotonic()
            for key, (expires, _) in list(self._sessions.items()):
                if expires <= now:
                    self._sessions.pop(key, None)
            if session_id not in self._sessions and len(self._sessions) >= self.max_sessions:
                oldest = min(self._sessions, key=lambda key: self._sessions[key][0])
                self._sessions.pop(oldest, None)
            self._sessions[session_id] = (now + self.ttl_seconds, deepcopy(messages[-self.max_messages:]))
