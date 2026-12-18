"""Read only the approved domestic freshman checklist. Fail closed on a different edition/layout."""
from datetime import datetime, timezone
import re
from threading import Lock
import time
from .scraper import Collector
from ..domain.models import Evidence

URL = "https://graduate.korea.ac.kr/matriculate/koreans_n.html"
_lock = Lock()
_cached = None


def parse(soup):
    heading = "2027학년도 전기 내국인전형 신입학"
    if heading not in " ".join(soup.stripped_strings):
        raise ValueError("Unreviewed admission cycle")
    rows = [" ".join(" ".join(tr.stripped_strings).split()) for tr in soup.select("table tr")]
    def find(*tokens):
        for row in rows:
            compact = re.sub(r"\s+", "", row)
            if all(t in compact for t in tokens):
                return row
        raise ValueError("Missing required checklist field")
    common = [find("제출서류목록", "서명"), find("입학지원서", "사진", "서명"),
              find("졸업(예정)증명서", "성적증명서", "석사", "박사과정", "3개월"),
              find("학력조회동의서", "서명"), find("연구계획서", "소정양식"),
              find("박사과정지원자만", "석사학위논문개요", "사유")]
    tests = find("공인영어성적표", "제출필수아님", "컴퓨터", "인공지능", "TOEFL", "TEPS", "IELTS", "TOEIC", "TOSEL")
    business = find("경영", "공인영어성적표", "BusinessAnalytics", "권장", "면제")
    return {"documents": "\n".join(common), "english": tests + "\n" + business,
            "both": "\n".join([tests, business, *common])}


def checklist(kind):
    global _cached
    with _lock:
        hit = _cached is not None and time.monotonic() < _cached[0]
        if not hit:
            collector = Collector({"domain": "graduate.korea.ac.kr", "list_url": URL})
            values = parse(collector.get(URL))
            _cached = time.monotonic() + 3600, values, datetime.now(timezone.utc).isoformat()
        _, values, fetched = _cached
    return Evidence(source="korea", title="고려대학교 일반대학원 2027학년도 전기 내국인전형 신입학 · 제출서류",
                    snippet=values["documents" if kind == "form" else kind], url=URL,
                    academic_year=2027, collected_at=fetched, source_type="live_html",
                    retrieval_method="official_checklist", score=1), hit
