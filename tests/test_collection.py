from bs4 import BeautifulSoup

from backend.admissions.infrastructure.database import chunks
from backend.admissions.infrastructure.scraper import Collector


def test_chunking_preserves_short_document():
    assert list(chunks("입학 모집 요강", size=100)) == ["입학 모집 요강"]


def test_canonical_detail_links_drop_pagination():
    collector = object.__new__(Collector)
    collector.config = {
        "list_url": "https://adm-g.unist.ac.kr/admg/community/notice.do",
        "domain": "adm-g.unist.ac.kr",
    }
    html = BeautifulSoup('<a href="?mode=view&articleNo=123&article.offset=20">공지</a>', "html.parser")
    assert collector.detail_links("unist", html) == [
        "https://adm-g.unist.ac.kr/admg/community/notice.do?mode=view&articleNo=123"
    ]


def test_extract_ignores_navigation_and_rejects_off_topic():
    collector = object.__new__(Collector)
    relevant = BeautifulSoup('''<div class="board_view"><h3 class="title">[입학]2027학년도 신입생 모집</h3>
      <div class="contents_info"><nav>메뉴</nav>2027학년도 신입생 모집을 안내합니다.
      지원 기간과 제출 서류를 확인해 주시기 바랍니다. 지원 전에 모집요강을 읽으세요.
      <p>접수는 온라인으로 진행하며, 이후 서류 평가 일정을 공지합니다.</p></div></div>''', "html.parser")
    doc = collector.extract("korea", "https://graduate.korea.ac.kr/community/notice_view.html?no=1", relevant)
    assert doc and "메뉴" not in doc["text_content"] and doc["academic_year"] == 2027
    irrelevant = BeautifulSoup('''<div class="board_view"><h3 class="title">학적변동 및 수료연구생 등록 안내</h3>
      <div class="contents_info">''' + "학사 안내 내용 " * 20 + "</div></div>", "html.parser")
    assert collector.extract("korea", "https://graduate.korea.ac.kr/community/notice_view.html?no=2", irrelevant) is None
