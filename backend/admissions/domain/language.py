"""Choose the answer language from the question, independent of source-language text."""

import re
import string
import unicodedata
from typing import Literal

from langdetect import DetectorFactory, LangDetectException, detect_langs

from .question import admissions_question


DetectorFactory.seed = 0
Language = Literal["ko", "en", "unsupported"]
SCHOOL = re.compile(r"Seoul National University|Korea University|KAIST|POSTECH|Yonsei|Hanyang|Sungkyunkwan|UNIST|유니스트|울산과학기술원|SNU|서울대학교|서울대|고려대학교|고려대", re.I)
URL = re.compile(r"https?://\S+", re.I)
ASCII_LETTERS = frozenset(string.ascii_letters)


def question_language(question: str) -> Language:
    """Compare Korean/English letter counts; reject other scripts and clear other languages."""
    core = admissions_question(question)
    without_names = SCHOOL.sub(" ", URL.sub(" ", core))
    korean = sum("가" <= char <= "힣" for char in without_names)
    english = sum(char in ASCII_LETTERS for char in without_names)
    other_letters = any(unicodedata.category(char).startswith("L") and not
                        ("가" <= char <= "힣" or char in ASCII_LETTERS)
                        for char in without_names)
    if other_letters:
        return "unsupported"
    if korean:
        return "ko" if korean >= english else "en"
    if not english:
        if SCHOOL.search(core):
            return "ko" if re.search(r"[가-힣]", core) else "en"
        return "unsupported"
    words = re.findall(r"[A-Za-z]{2,}", without_names)
    if len(words) >= 3 and english >= 18:
        try:
            detected = detect_langs(without_names)[0]
            if detected.lang != "en" and detected.prob >= 0.9:
                return "unsupported"
        except LangDetectException:
            pass
    return "en"


def is_english(question: str) -> bool:
    """Compatibility helper for answer workers after Supervisor validation."""
    return question_language(question) == "en"


def localize_weekdays(answer: str, english: bool) -> str:
    """Translate weekday markers copied from Korean official date strings."""
    if not english:
        return answer
    weekdays = {"월": "Mon", "화": "Tue", "수": "Wed", "목": "Thu",
                "금": "Fri", "토": "Sat", "일": "Sun"}
    return re.sub(r"\(([월화수목금토일])\)", lambda match: f"({weekdays[match.group(1)]})", answer)
