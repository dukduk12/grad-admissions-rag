"""Bounded in-process cache for repeated, source-grounded current-year questions."""

from copy import deepcopy
from datetime import datetime
from threading import Lock
from time import monotonic
from zoneinfo import ZoneInfo
import re


SCHOOL = re.compile(r"서울대|서울대학교|고려대|고려대학교|UNIST|SNU|Seoul National|Korea University", re.I)
YEAR = re.compile(r"20\d{2}")
VOLATILE = re.compile(r"최신|최근|현재|오늘|지금|실시간|새로|갱신|재수집|latest|recent|current|today|now|refresh|https?://", re.I)


class ResponseCache:
    def __init__(self, ttl_seconds=3600, max_entries=128):
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._entries = {}
        self._lock = Lock()

    @staticmethod
    def key(question, history):
        if history or VOLATILE.search(question) or not SCHOOL.search(question):
            return None
        year = YEAR.search(question)
        today = datetime.now(ZoneInfo("Asia/Seoul"))
        admission_year = today.year + (today.month >= 7)
        if not year or int(year.group()) != admission_year:
            return None
        return " ".join(question.casefold().split())

    def get(self, key, revision):
        with self._lock:
            entry = self._entries.get(key)
            if not entry:
                return None
            expires, saved_revision, result = entry
            if expires <= monotonic() or saved_revision != revision:
                self._entries.pop(key, None)
                return None
            return deepcopy(result)

    def put(self, key, revision, result):
        if not result.get("sources") or not re.search(r"\[\d+\]", result.get("answer", "")):
            return
        with self._lock:
            if len(self._entries) >= self.max_entries:
                self._entries.pop(next(iter(self._entries)))
            self._entries[key] = (monotonic() + self.ttl_seconds, revision, deepcopy(result))
