"""Degree columns in the reviewed spring guides. Skip ambiguous, merged or incomplete rows."""
import re

DEGREE = re.compile(r"석\s*[·ㆍ/]?\s*박(?:사)?\s*통합|석사\s*[·/]?\s*박사\s*통합|석박|통합과정|integrated|combined|석사|master|박사|ph\.?d|doctor", re.I)
UNIT = re.compile(r"학과|학부|모집\s*단위|전공|어떤\s*과|(?:하는|어느|무슨|모집)\s*과(?:는|가|를|야|\s|[?？]|$)|department|program|major|양자대학원|computer science", re.I)
INTAKE = re.compile(r"모집|선발|지원\s*가능|뽑|정원|accept|offer|recruit|admit|intake|openings", re.I)
TERM = re.compile(r"전기(?!전자|공학|정보)|후기|spring|fall|autumn", re.I)
ROUND = re.compile(r"(\d+)\s*차|first round|second round|third round", re.I)
YEAR = re.compile(r"20\d\d")
LABELS = (("석사", "Master's"), ("석박통합", "Integrated"), ("박사", "Doctoral"))
# Unknown editions must be checked before enabling their layout.
GUIDES = {
    ("snu", 2026, "general"): "82dae286489a444a3f0d6c16bab8867f792a097c420136930a8ef4f4bc22b57c",
    ("snu", 2027, "general"): "7bcf2d28d825277db9f1a982b865bb312d9d67922d9739cf0cc813f71f5df7f7",
    ("unist", 2027, "first"): "4aa8cacc2e7bfa41a0b47dc2b60d3b2c6d07ea7d73b84d3ea87524a3aed49c05",
    ("unist", 2027, "second"): "d40b16b80e4708a646f7f800b192c0ce3f36f70bbb91157c17bbf6023b083997",
}


def is_program(q):
    return bool(UNIT.search(q) and (DEGREE.search(q) or INTAKE.search(q)) and
                not re.search(r"연구실|교수|랩실|인재상|교육목표|비전|lab\b|faculty|professor", q, re.I) and
                not re.search(r"접수|일정|기한|날짜|마감|서류|자격|deadline|eligibility|documents", q, re.I))


def slots(q):
    d, t, y, r = DEGREE.search(q), TERM.search(q), YEAR.search(q), ROUND.search(q)
    degree = None
    if d:
        degree = 0 if d[0].lower() == "석사" or d[0].lower().startswith("master") else (
            2 if re.fullmatch("박사|ph\\.?d|doctor", d[0], re.I) else 1)
    term = ("spring" if t[0].lower() in ("전기", "spring") else "fall") if t else None
    number = ({"1": "first", "2": "second"}.get(r[1], "other") if r and r[1]
              else r[0].split()[0].lower() if r else None)
    return int(y[0]) if y else None, term, degree, number


def parse_units(school, page, text):
    if school == "snu" and 4 <= page <= 8 and "석사 석박통합 박사" in text:
        body = text.split("석사 석박통합 박사", 1)[1].split("보건대학원")[0]
        for raw in body.splitlines():
            row = " ".join(raw.split())
            match = re.fullmatch(r"(.+?) (\d+|-) (\d+|-) (\d+|-)", row)
            if not match:
                continue
            label = re.sub(r"^(?:[가-힣] ?)+?대 ?학 ", "", match[1])
            label = re.sub(r" (?:자연과학|인문사회|공 학|예 술|의 학|체 육)$", "", label)
            if re.search("학과|학부|전공|교육과|대학원", label) and "대학원" not in label:
                yield label, tuple(int(x) if x.isdigit() else 0 for x in match.groups()[1:]), row
    if school == "unist" and page == 5 and "석사과정 석사·박사 통합과정 박사과정" in text:
        for raw in text.splitlines():
            marks = re.findall("[○×]", raw)
            if len(marks) != 9:
                continue
            label = re.split("[○×]", raw)[0].strip()
            label = re.sub(r"^(?:공학과|대학) ", "", label)
            if label:
                yield label, tuple(int("○" in marks[i:i+3]) for i in (0, 3, 6)), raw.strip()
