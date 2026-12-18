"""Fixed CS directories only. Never fetch a URL from a prompt or from a lab card."""
from datetime import datetime, timezone
import json
from urllib.parse import urljoin, urlsplit
import re

from .database import connection
from .scraper import Collector

URLS = {
    "snu": "https://cse.snu.ac.kr/ko/people/faculty",
    "korea": "https://cs.korea.ac.kr/cs/intro/fulltime_faculty.do?mode=list&articleLimit=100&article.offset=0",
    "unist": "https://cse.unist.ac.kr/cse/people/people.do",
}
LABS = "https://cse.unist.ac.kr/cse/research/lab.do?articleLimit=100&article.offset=0&mode=list"


def install():
    with connection() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS faculty_cache (
            school text PRIMARY KEY, fetched_at timestamptz NOT NULL, records jsonb NOT NULL)""")


def text(card, selector):
    tag = card.select_one(selector)
    return " ".join(tag.stripped_strings)[:240] if tag else ""


def parse(school, soup, labs=None):
    url = URLS[school]
    if school == "unist":
        by_name = {}
        for card in labs.select(".b-item-lab"):
            key = text(card, ".b-info-list li span:last-child").casefold()
            area = text(card, ".fr-view p:nth-of-type(2)")
            by_name[key] = (text(card, ".b-link a"), area if len(area) <= 145 else "")
    for card in soup.select({"snu": "article", "korea": ".pro_list a:has(dl)", "unist": "li:has(> .b-con-box)"}[school]):
        lab = area = email = alias = ""
        if school == "snu":
            name = text(card, ".type-item")
            anchor = card.select_one('a[href^="/ko/people/faculty/"]')
            lab = text(card, 'a[href^="/ko/research/labs/"]')
            email = text(card, 'a[href^="mailto:"]')
        elif school == "korea":
            name, anchor = text(card, "dt"), card
            for dd in card.select("dd"):
                value = dd.get_text(" ", strip=True)
                if "@" in value:
                    email = value
                elif value and not value.startswith(("http", "www.")):
                    lab = value[:160]
        else:
            name, alias = text(card, ".txt-ko"), text(card, ".txt-en")
            anchor = card.select_one(".ico-view a")
            lab, area = by_name.get(alias.casefold(), ("", ""))
            primary = text(card, ".b-research p:last-child")
            if primary not in area:
                area = " · ".join(filter(None, [primary, area]))
        if not name or not anchor or not anchor.get("href"):
            continue
        link = urljoin(url, anchor["href"])
        if urlsplit(link).netloc != urlsplit(url).netloc or not link.startswith("https://"):
            continue
        if not re.fullmatch(r"[\w.+-]+@(?:[\w-]+\.)*(?:snu|korea)\.ac\.kr", email, re.I):
            email = ""
        if any(re.search(r"[@<>\[\]\x00]|https?://", v) for v in (name, alias, lab, area)):
            continue
        yield dict(name=name, alias=alias, lab=lab, area=area, email=email, url=link)


def directory(school, refresh=False):
    url = URLS[school]
    with connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ("faculty:" + school,))
        row = conn.execute("""SELECT records, fetched_at FROM faculty_cache
            WHERE school=%s AND fetched_at > now()-interval '24 hours'""", (school,)).fetchone()
        if row and not refresh:
            return row[0], row[1].isoformat(), True
        collector = Collector({"domain": urlsplit(url).netloc, "list_url": url})
        soup = collector.get(url)
        labs = collector.get(LABS) if school == "unist" else None
        records = list(parse(school, soup, labs))
        if not records:
            raise ValueError("Directory layout changed")
        now = datetime.now(timezone.utc)
        conn.execute("""INSERT INTO faculty_cache VALUES (%s,%s,%s::jsonb)
            ON CONFLICT (school) DO UPDATE SET fetched_at=excluded.fetched_at,records=excluded.records""",
                     (school, now, json.dumps(records)))
        return records, now.isoformat(), False


BOARDS = {
    "snu": "https://cse.snu.ac.kr/ko/community/notice",
    "korea": "https://cs.korea.ac.kr/cs/board/notice_grad.do",
    "unist": "https://cse.unist.ac.kr/cse/community/notice.do",
}


def lab_notices(school, rows):
    url = BOARDS[school]
    collector = Collector({"domain": urlsplit(url).netloc, "list_url": url})
    notices = []
    for a in collector.get(url).select("a[href]"):
        title = " ".join(a.stripped_strings)
        link = urljoin(url, a["href"])
        if not (link.startswith(url + "?") or link.startswith(url + "/")):
            continue
        if not re.search("모집|recruit|openings?", title, re.I):
            continue
        if not re.search("석사|박사|대학원생|연구생|인턴|graduate|doctoral|phd|intern", title, re.I):
            continue
        if any(x and x in title for row in rows for x in (row["name"], row["alias"], row["lab"])):
            notices.append((title[:180], link))
    return notices[:3]
