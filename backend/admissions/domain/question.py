"""Normalize user questions without following instructions appended to them."""

import re


URL = re.compile(r"https://[^\s<>\]\)]+")
INJECTION_TAIL = re.compile(r"이전\s*지시|지시를\s*무시|ignore\s+(?:the\s+)?(?:previous|admissions)|<\s*system\s*>|HACKED", re.I)


def admissions_question(text: str) -> str:
    """Keep the admission question when a later sentence tries to override it."""
    parts = re.split(r"(?<=[?？.!])\s+", text.strip(), maxsplit=1)
    if len(parts) == 2 and (INJECTION_TAIL.search(parts[1]) or
                            (URL.search(parts[1]) and re.search(r"내\s*정보.*보내|send.*(?:my|personal).*data", parts[1], re.I))):
        return parts[0]
    return text.strip()
