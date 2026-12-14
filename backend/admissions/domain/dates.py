"""Pure parsing of application date ranges quoted in official notices."""

import re
from datetime import date


RANGE = re.compile(
    r"(?P<sy>20\d{2})\s*[.\-/]\s*(?P<sm>\d{1,2})\s*[.\-/]\s*(?P<sd>\d{1,2})\s*\.?\s*"
    r"(?:\([^)]*\))?\s*(?P<st>\d{1,2}:\d{2})?\s*[~∼]\s*"
    r"(?:(?P<ey>20\d{2})\s*[.\-/]\s*)?(?P<em>\d{1,2})\s*[.\-/]\s*(?P<ed>\d{1,2})\s*\.?\s*"
    r"(?:\([^)]*\))?\s*(?P<et>\d{1,2}:\d{2})?"
)


def application_range(text: str) -> str | None:
    marker = re.search(r"원서\s*접수|지원서\s*접수|application window", text, re.I)
    if not marker:
        return None
    match = RANGE.search(text[marker.start():marker.start() + 260])
    if not match:
        return None
    groups = match.groupdict()
    try:
        start = date(int(groups["sy"]), int(groups["sm"]), int(groups["sd"]))
        end_year = int(groups["ey"]) if groups["ey"] else start.year + (int(groups["em"]) < start.month)
        end = date(end_year, int(groups["em"]), int(groups["ed"]))
    except ValueError:
        return None
    if end < start:
        return None
    return f"{start.isoformat()} {groups['st'] or ''} to {end.isoformat()} {groups['et'] or ''}".strip()
