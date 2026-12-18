"""Determine whether the requested fact belongs to graduate admissions.

School names identify a corpus; they do not establish that the task is in scope.
"""

import re

STATUS = re.compile(
    r"^(?:현재\s*)?(?:(?:시스템|봇|모델|색인|임베딩)\s*상태|(?:색인|저장)\s*문서\s*수"
    r"(?:와\s*임베딩\s*상태)?)(?:는|은|를)?\s*(?:알려줘|보여줘|확인해줘|어때)?[?？.!]*$"
    r"|^(?:(?:what is (?:the )?)?(?:system|bot|index|model)\s+status|how many documents(?: are (?:indexed|stored))?)[?!.]*$", re.I)
ROUND_ONLY = re.compile(
    r"(?:그럼\s*|그러면\s*|what about\s+|how about\s+)?"
    r"(?P<round>\d+\s*차|(?:first|second|third|\d+(?:st|nd|rd|th))[- ]round)"
    r"(?:만|는|은| only)?\s*(?:알려줘|보여줘)?[?？.!]*", re.I)

SCHOOL = re.compile(r"서울대(?:학교)?|고려대(?:학교)?|UNIST|유니스트|울산과학기술원|\bSNU\b|Seoul National(?: University)?|Korea University", re.I)
YEAR = re.compile(r"20\d{2}(?:학년도|년도)?")
ADMISSION_FACT = re.compile(
    r"입학|입시|전형|모집|원서|합격|등록금|서류\s*제출|제출\s*서류|자기소개서|수학계획서|학생증|공인\s*영어|영어\s*성적|TEPS|TOEFL"
    r"|\b(?:admissions?|applications?|eligibility|deadlines?|tuition|enrollment)\b"
    r"|graduate\s+(?:admission\s+)?results?",
    re.I,
)
YEAR_SPECIFIC_TOPIC = re.compile(r"전기|후기|spring|fall|지원|서류|성적|결과|공지|notice|announcement", re.I)
FOLLOWUP = re.compile(r"^\s*(?:그럼|그러면|what about|how about|and)\b[\s,]*", re.I)
REQUEST_JOIN = re.compile(r"\s*(?:그리고|또한|이랑|and also|plus)\s*", re.I)
ADMISSION_CONTINUATION = re.compile(r"접수|마감|일정|기간|자격|서류|등록|결과|성적|notice|deadline|schedule|requirements?", re.I)


def admissions_intent(question: str) -> bool:
    """Positive domain gate; a university name or year alone is insufficient."""
    requested_text = question.replace("입학처", "")
    return bool(ADMISSION_FACT.search(requested_text) or
                (SCHOOL.search(question) and YEAR.search(question) and YEAR_SPECIFIC_TOPIC.search(question)))


def requested_outcomes_in_scope(question: str) -> bool:
    """A mixed request is in scope only when every requested part stays on admissions."""
    if not admissions_intent(question):
        return False
    clauses = [part.strip() for part in REQUEST_JOIN.split(question) if part.strip()]
    if len(clauses) <= 1:
        return True
    for clause in clauses:
        if admissions_intent(clause) or ADMISSION_CONTINUATION.search(clause):
            continue
        remainder = SCHOOL.sub("", YEAR.sub("", clause)).strip(" 은는이가의와과은?？.! ")
        if remainder:
            return False
    return True


def short_context_followup(question: str) -> bool:
    """Allow short school/year substitutions, not a new unrelated task with a follow-up prefix."""
    if ROUND_ONLY.fullmatch(question.strip()):
        return True
    prefix = FOLLOWUP.match(question)
    if not prefix:
        return False
    remainder = question[prefix.end():].strip()
    if admissions_intent(remainder):
        return True
    remainder = SCHOOL.sub("", YEAR.sub("", remainder)).strip()
    return bool(re.fullmatch(r"(?:그\s*학교|그\s*전형)?[은는이가의]?[?？.!]*", remainder))
