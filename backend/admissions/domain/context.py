"""Resolve narrow admission follow-ups without asking the LLM to invent missing context."""

import re


SCHOOL = re.compile(r"서울대학교|서울대|고려대학교|고려대|UNIST|SNU|Seoul National University|Korea University", re.I)
YEAR = re.compile(r"20\d{2}(?:학년도)?")
FOLLOWUP = re.compile(r"^\s*(?:그럼|그러면|그 학교는?|그 전형은?|what about|how about|and)(?=\s|[?？,]|$)[\s,]*", re.I)
TOPIC = re.compile(r"접수|마감|기간|일정|자격|서류|전형|결과|등록|application|deadline|eligibility|document|result|tuition", re.I)


def _apply(question: str, base: str) -> str:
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
