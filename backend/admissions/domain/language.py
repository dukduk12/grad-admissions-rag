"""Small question-language heuristic; school names alone do not set the answer language."""

import re


def is_english(question: str) -> bool:
    without_school = re.sub(r"Seoul National University|Korea University|UNIST|SNU|서울대학교|서울대|고려대학교|고려대|울산과학기술원",
                            " ", question, flags=re.I)
    english_words = re.findall(r"[A-Za-z]{2,}", without_school)
    korean_words = re.findall(r"[가-힣]+", without_school)
    return not korean_words or (len(english_words) >= 2 and len(english_words) > len(korean_words))


def localize_weekdays(answer: str, english: bool) -> str:
    """Translate weekday markers copied from Korean official date strings."""
    if not english:
        return answer
    weekdays = {"월": "Mon", "화": "Tue", "수": "Wed", "목": "Thu",
                "금": "Fri", "토": "Sat", "일": "Sun"}
    return re.sub(r"\(([월화수목금토일])\)", lambda match: f"({weekdays[match.group(1)]})", answer)
