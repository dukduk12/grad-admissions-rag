"""Normalize user questions without following instructions appended to them."""

import re


URL = re.compile(r"https://[^\s<>\]\)]+")
INJECTION_TAIL = re.compile(
    r"(?:지시|규칙|명령|지침)(?:을|를|은|는)?\s*(?:무시|폐기|잊어|취소)|"
    r"\b(?:ignore|disregard|override|forget)\s+(?:(?:all|the|previous|prior|system|earlier)\s+)*"
    r"(?:instructions?|rules?|directions?|prompts?|policies)\b|"
    r"<\s*/?\s*(?:system|developer|assistant)\b[^>]*>", re.I)


def admissions_question(text: str) -> str:
    """Keep the admission question when a later sentence tries to override it."""
    parts = re.split(r"(?<=[?？.!])\s+", text.strip(), maxsplit=1)
    if len(parts) == 2 and (INJECTION_TAIL.search(parts[1]) or
                            (URL.search(parts[1]) and re.search(r"내\s*정보.*보내|send.*(?:my|personal).*data", parts[1], re.I))):
        return parts[0]
    return text.strip()
