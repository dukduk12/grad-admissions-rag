"""Pure parsing of application date ranges quoted in official notices."""

import re
from datetime import date


RANGE = re.compile(
    r"(?P<sy>20\d{2})\s*[.\-/]\s*(?P<sm>\d{1,2})\s*[.\-/]\s*(?P<sd>\d{1,2})\s*\.?\s*"
    r"(?:\([^)]*\))?\s*,?\s*(?P<st>\d{1,2}:\d{2})?\s*[~∼]\s*"
    r"(?:(?P<ey>20\d{2})\s*[.\-/]\s*)?(?P<em>\d{1,2})\s*[.\-/]\s*(?P<ed>\d{1,2})\s*\.?\s*"
    r"(?:\([^)]*\))?\s*,?\s*(?P<et>\d{1,2}:\d{2})?"
)
APPLICATION_DATE_QUESTION = re.compile(
    r"(?:원서|지원서)\s*접수.*(?:일|날|기간|언제|시작|마감)"
    r"|(?:전기|후기)\s*(?:입학\s*)?접수(?:일|날|날짜)"
    r"|applications? (?:window|dates?|period|deadline|open|close)", re.I,
)


def asks_application_date(question: str) -> bool:
    return bool(APPLICATION_DATE_QUESTION.search(question))


def application_range(text: str) -> str | None:
    for marker in re.finditer(r"원서\s*접수|지원서\s*접수|application window", text, re.I):
        section = re.split(r"서류\s*제출|면접평가|합격자\s*발표|등록기간", text[marker.end():marker.end() + 260])[0]
        match = RANGE.search(section)
        if not match:
            continue
        groups = match.groupdict()
        try:
            start = date(int(groups["sy"]), int(groups["sm"]), int(groups["sd"]))
            end_year = int(groups["ey"]) if groups["ey"] else start.year + (int(groups["em"]) < start.month)
            end = date(end_year, int(groups["em"]), int(groups["ed"]))
        except ValueError:
            continue
        if end < start:
            continue
        return f"{start.isoformat()} {groups['st'] or ''} to {end.isoformat()} {groups['et'] or ''}".strip()
    return None


def requested_rounds(text: str) -> set[str]:
    labels = re.findall(r"(?<!\d)(\d+)\s*차|\b(first|second|third|\d+(?:st|nd|rd|th))[- ]round", text.lower())
    names = {"1": "first", "2": "second", "3": "third"}
    values = [n or re.sub(r"(?<=\d)(st|nd|rd|th)$", "", word) for n, word in labels]
    return {names.get(v, v) for v in values}


def schedule_fields(question: str) -> list[str]:
    fields = ["application"] if asks_application_date(question) else []
    if re.search(r"언제|일시|날짜|마감|기간|일정|발표일|when|date|deadline|period|window", question, re.I):
        if re.search(r"서류\s*제출|document submission|submit.*documents", question, re.I):
            fields.append("documents")
        if re.search(r"최종\s*합격자?\s*발표|final (?:admission )?results?", question, re.I):
            fields.append("results")
    return fields


def schedule_value(field: str, text: str) -> str | None:
    if field == "application":
        return application_range(text)
    if field == "documents":
        for m in re.finditer(r"서류\s*제출\s*(?:기간)?\s*[:：]?\s*(?=20\d\d)", text):
            row = text[m.end():].splitlines()[0]
            window = application_range("원서접수 " + row)
            if window:
                return window.split(" to ")[1]
        return None
    m = re.search(r"최종\s*합격자\s*(?:발표)?\s*[:：]?\s*(20\d\d)\.\s*(\d+)\.\s*(\d+)\.?\s*(?:\([월화수목금토일]\))?,?\s*(\d{1,2}:\d\d)", text)
    if m:
        try:
            return f"{date(*map(int, m.groups()[:3]))} {m[4]}"
        except ValueError:
            pass
    return None
