"""Conservative public-page collector for the three approved domains."""

import hashlib
import os
import re
import threading
import time
from datetime import date
from urllib.parse import parse_qs, urlencode, urljoin, urlparse, urlunparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup


TITLE_WORDS = re.compile(r"입학|모집|전형|원서|신입생|합격|admission|application", re.I)
YEAR = re.compile(r"20\d{2}")
DATE = re.compile(r"(20\d{2})[.\-/]\s*(\d{1,2})[.\-/]\s*(\d{1,2})")
_REQUEST_LOCK = threading.Lock()
_LAST_REQUEST = {}


class Collector:
    def __init__(self, config):
        self.config = config
        self.agent = os.getenv("CRAWLER_USER_AGENT", "GraduateAdmissionsResearchBot/0.1 (+local assignment)")
        self.delay = max(1.0, float(os.getenv("CRAWL_DELAY_SECONDS", "2.5")))
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": self.agent, "Accept-Language": "ko,en;q=0.8"})
        self.last_request = 0.0
        self.robot = RobotFileParser()
        base = urlparse(config["list_url"])
        robots_url = f"{base.scheme}://{base.netloc}/robots.txt"
        for attempt in range(3):
            try:
                response = self.session.get(robots_url, timeout=10, allow_redirects=False)
                if response.status_code not in (429, 500, 502, 503, 504) or attempt == 2:
                    break
            except (requests.ConnectionError, requests.Timeout):
                if attempt == 2:
                    raise
            time.sleep(self.delay * (attempt + 1))
        response.raise_for_status()
        if 300 <= response.status_code < 400:
            raise ValueError("robots.txt redirect requires manual review")
        self.robot.parse(response.text.splitlines())
        if not self.robot.can_fetch(self.agent, config["list_url"]):
            raise PermissionError(f"robots.txt disallows {config['list_url']}")

    def get(self, url):
        for attempt in range(4):
            current = url
            try:
                for _ in range(4):
                    parsed = urlparse(current)
                    if parsed.scheme != "https" or parsed.netloc != self.config["domain"]:
                        raise ValueError(f"URL outside allowed domain: {current}")
                    if not self.robot.can_fetch(self.agent, current):
                        raise PermissionError(f"robots.txt disallows {current}")
                    with _REQUEST_LOCK:
                        wait = self.delay - (time.monotonic() - _LAST_REQUEST.get(parsed.netloc, 0))
                        if wait > 0:
                            time.sleep(wait)
                        self.last_request = time.monotonic()
                        _LAST_REQUEST[parsed.netloc] = self.last_request
                    response = self.session.get(current, timeout=25, allow_redirects=False)
                    if response.status_code in (301, 302, 303, 307, 308):
                        location = response.headers.get("Location")
                        if not location:
                            raise ValueError("redirect missing Location")
                        current = urljoin(current, location)
                        continue
                    if response.status_code in (429, 500, 502, 503, 504):
                        break
                    response.raise_for_status()
                    response.encoding = "utf-8"
                    return BeautifulSoup(response.text, "html.parser")
                else:
                    raise ValueError("too many redirects")
            except (requests.ConnectionError, requests.Timeout):
                pass
            time.sleep(min(20, 2 ** attempt * 2))
        raise RuntimeError(f"retries exhausted: {url}")

    def list_url(self, source, page):
        base = self.config["list_url"]
        if source == "snu":
            return base if page == 1 else f"{base}?page={page}"
        if source == "korea":
            # The site encodes the selected category in its own pager links.
            return base if page == 1 else f"{base.split('?')[0]}?page={page}&cate=YToxOntpOjA7czoxOiIxIjt9"
        return base if page == 1 else f"{base}?article.offset={(page-1)*10}&articleLimit=10"

    def detail_links(self, source, soup):
        found = set()
        for a in soup.select("a[href]"):
            href = urljoin(self.config["list_url"], a["href"])
            p = urlparse(href)
            if p.netloc != self.config["domain"]:
                continue
            q = parse_qs(p.query)
            if source == "snu" and "bbsidx" in q and q.get("md") == ["v"]:
                canonical = f"{self.config['list_url']}?{urlencode({'md':'v','bbsidx':q['bbsidx'][0]})}"
            elif source == "korea" and p.path.endswith("notice_view.html") and "no" in q:
                canonical = urlunparse((p.scheme,p.netloc,p.path,"",urlencode({"no":q["no"][0]}),""))
            elif source == "unist" and q.get("mode") == ["view"] and "articleNo" in q:
                canonical = f"{self.config['list_url']}?{urlencode({'mode':'view','articleNo':q['articleNo'][0]})}"
            else:
                continue
            found.add(canonical)
        return sorted(found)

    def extract(self, source, url, soup):
        selector = {
            "snu": ".board-view .view .content-wrap .content",
            "korea": ".board_view .contents_info",
            "unist": ".bn-view-common01 .b-content-box .fr-view",
        }[source]
        body = soup.select_one(selector)
        if body is None:
            body = soup.select_one("main") or soup.select_one("#content")
        if body is None:
            return None
        for node in body.select("script,style,nav,footer,form,.sns,.share"):
            node.decompose()
        content = " ".join(body.stripped_strings)
        title = self._title(source, soup)
        if source == "korea" and not title.startswith("[입학]"):
            return None
        if len(content) < 80 or not title or not TITLE_WORDS.search(title):
            return None
        date_node = soup.select_one(".bn-view-common01 .b-date-box") if source == "unist" else None
        date_text = date_node.get_text(" ", strip=True) if date_node else soup.get_text(" ", strip=True)[:3000]
        date_match = DATE.search(date_text)
        published = None
        if date_match:
            try:
                published = date(*map(int, date_match.groups()))
            except ValueError:
                pass
        year_match = YEAR.search(title)
        year = int(year_match.group()) if year_match else None
        semester = "spring" if re.search(r"전기|1학기|spring", title, re.I) else "fall" if re.search(r"후기|2학기|fall", title, re.I) else None
        term = f"{year}-{semester}" if year and semester else str(year) if year else None
        digest = hashlib.sha256((title + "\n" + content).encode()).hexdigest()
        return dict(source=source,url=url,title=title,text_content=content,
                    content_hash=digest,published_at=published,academic_year=year,
                    semester=semester,entry_term=term)

    @staticmethod
    def _title(source, soup):
        selectors = {
            "snu": [".board-view .subject", ".board-view .title", ".board-view h3"],
            "korea": [".board_view .title", ".board_view .tit", ".board_view h3"],
            "unist": [".bn-view-common01 .b-title-box", ".bn-view-common01 .b-title", ".bn-view-common01 h3"],
        }[source]
        for selector in selectors:
            node = soup.select_one(selector)
            if node:
                value = node.get_text(" ", strip=True)
                if value:
                    return value[:500]
        h = soup.find(re.compile("^h[1-5]$"), string=TITLE_WORDS)
        return h.get_text(" ", strip=True)[:500] if h else ""
