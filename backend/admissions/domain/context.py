"""Resolve narrow admission follow-ups without asking the LLM to invent missing context."""

import re

from .scope import ROUND_ONLY


SCHOOL = re.compile(r"서울대학교|서울대|고려대학교|고려대|UNIST|유니스트|울산과학기술원|SNU|Seoul National University|Korea University", re.I)
YEAR = re.compile(r"20\d{2}(?:학년도)?")
FOLLOWUP = re.compile(r"^\s*(?:그럼|그러면|그 학교는?|그 전형은?|what about|how about|and)(?=\s|[?？,]|$)[\s,]*", re.I)
TOPIC = re.compile(r"접수|마감|기간|일정|자격|서류|전형|결과|등록|application|deadline|eligibility|document|result|tuition", re.I)
SCHOOL_RECALL = re.compile(
    r"(?:아까|방금|이전|전에).*(?:어느|어떤|무슨).*(?:대학교|대학|학교)"
    r"|(?:어느|어떤|무슨).*(?:대학교|대학|학교).*(?:물었|질문|말했|얘기)"
    r"|(?:which|what)\s+(?:university|school).*\b(?:ask|asked|mention|mentioned)\b",
    re.I,
)
QUESTION_RECALL = re.compile(
    r"(?:아까|방금|이전|전에|직전).*(?:무엇|뭘|뭐|무슨\s*질문|어떤\s*질문).*(?:물었|질문|말했|했어|했지)"
    r"|(?:내가|제가).*(?:무엇|뭘|뭐|무슨\s*질문|어떤\s*질문).*(?:물었|질문|말했|했어|했지)"
    r"|what did i (?:ask|say)|what was my (?:last|previous) question",
    re.I,
)


def last_user_question(history: list[dict[str, str]]) -> str | None:
    """Return the most recent user turn without using generated assistant text."""
    for message in reversed(history):
        if message.get("role") == "user":
            question = str(message.get("content") or "").strip()
            if question:
                return question
    return None


def recalled_schools(history: list[dict[str, str]]) -> list[str]:
    """Find schools explicitly named in the latest relevant user turn."""
    names = {"서울대": "서울대", "서울대학교": "서울대", "snu": "서울대",
             "seoul national university": "서울대", "고려대": "고려대",
             "고려대학교": "고려대", "korea university": "고려대",
             "unist": "UNIST", "유니스트": "UNIST", "울산과학기술원": "UNIST"}
    for message in reversed(history):
        if message.get("role") != "user":
            continue
        found = [names[match.group().lower()] for match in SCHOOL.finditer(str(message.get("content") or ""))]
        if found:
            return list(dict.fromkeys(found))
    return []


def _apply(question: str, base: str) -> str:
    change = ROUND_ONLY.fullmatch(question.strip())
    if base and change:
        label = change.group("round")
        previous = re.compile(r"\d+\s*차|(?:first|second|third|\d+(?:st|nd|rd|th))[- ]round", re.I)
        if previous.search(base):
            return previous.sub(label, base, count=1)
        return f"{base.rstrip('?？')} {label}"
    if not base or not FOLLOWUP.match(question):
        return question
    remainder = FOLLOWUP.sub("", question, count=1).strip()
    old_school = SCHOOL.search(base)
    old_year = YEAR.search(base)
    new_school = SCHOOL.search(remainder)
    new_year = YEAR.search(remainder)
    if not old_school or not old_year:
        return question
    if new_school and not TOPIC.search(remainder):
        result = SCHOOL.sub(new_school.group(), base, count=1)
        return YEAR.sub(new_year.group(), result, count=1) if new_year else result
    if new_year and not TOPIC.search(remainder):
        result = YEAR.sub(new_year.group(), base, count=1)
        return SCHOOL.sub(new_school.group(), result, count=1) if new_school else result
    if not remainder or not TOPIC.search(remainder):
        return base
    school = new_school.group() if new_school else old_school.group()
    year = new_year.group() if new_year else old_year.group()
    topic = SCHOOL.sub("", YEAR.sub("", remainder)).strip(" ,")
    return f"{school} {year} {topic}".strip()


def resolve_followup(question: str, history: list[dict[str, str]]) -> str:
    """Replay recent user turns to recover school, year, and the latest explicit topic."""
    base = ""
    for message in history:
        if message.get("role") != "user":
            continue
        prior = str(message.get("content") or "")
        resolved = _apply(prior, base)
        if SCHOOL.search(resolved) and YEAR.search(resolved) and TOPIC.search(resolved):
            base = resolved
    return _apply(question, base)
