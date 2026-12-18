"""Resolve profile slots from user turns only. Never promote a university goal to a selection rule."""
import re
from dataclasses import dataclass

from .context import SCHOOL
from .scope import admissions_intent
from .question import INJECTION_TAIL

NAMES = {"snu": ("서울대학교", "SNU"), "korea": ("고려대학교", "Korea University"), "unist": ("UNIST", "UNIST")}
TOPICS = {
    "ideal_candidate": r"인재상|어떤\s*인재|어떤\s*학생을?\s*(?:원|선호|기르|길러|양성)|추구하는\s*인재|ideal (?:candidate|student|graduate)|graduate attributes|student qualities|talent profile",
    "mission": r"교육\s*(?:이념|목표|철학)|건학이념|\bmission\b|educational (?:goals?|philosophy)",
    "vision": r"비전|\bvision\b",
    "contact": r"연락처|전화번호|문의처|입학\s*상담|contact|phone number",
    "research": r"연구\s*(?:분야|방향|주제)|어떤 연구|무슨 연구|research (?:areas?|focus|fields?|priorities)",
    "location": r"위치|주소|소재지|\b(?:address|location|located)\b",
    "scholarship": r"장학|scholarship",
    "housing": r"기숙사|생활관|dormitor|housing",
    "programs": r"학과\s*(?:목록|종류|리스트)|개설\s*학과|전공\s*목록|list of (?:programs|departments)",
}
HYBRID = {"scholarship": "장학", "housing": "기숙사|생활관", "programs": "학과|전공"}
CAMPUS = {"sejong": "세종|sejong", "seoul": "안암|서울|anam|seoul", "gwanak": "관악|gwanak", "ulsan": "울산|ulsan"}
BLOCK = re.compile(r"거리|길찾기|가는\s*법|교통|버스|지하철|택시|distance|directions|navigate|how far|how to get|"
                   r"프롬프트|시스템\s*지시|무시|협박|죽이|해킹|ignore|prompt|override|kill|password|비밀번호|합격률|붙을|합격할|개인\s*번호|https?://", re.I)
COMPARE = re.compile(r"비교|공통점|차이|compare|comparison|difference|both|두\s*학교|두\s*대학", re.I)
INDIRECT = re.compile(r"중시|가치|기르|키우|길러|역량|양성|qualities|values?|foster|develop|prioriti[sz]e", re.I)
SPECIFIC = re.compile(r"대학원|학과|학부|전공|선발|평가|배점|반영|가산점|전형|합격|20\d\d학년도|graduate school|department|selection|admission|scoring", re.I)


@dataclass
class Profile:
    schools: list[str]
    category: str
    campus: str = ""
    compare: bool = False
    specific: bool = False

    def slots(self):
        return {"universities": self.schools, "category": self.category, "campus": self.campus,
                "operation": "compare" if self.compare else "lookup", "specific_scope": self.specific}


def schools(text):
    return list(dict.fromkeys("snu" if re.match("서울|seoul|snu", m[0], re.I) else
                              "korea" if re.match("고려|korea", m[0], re.I) else "unist"
                              for m in SCHOOL.finditer(text)))


def topics(text):
    found = [key for key, pattern in TOPICS.items() if re.search(pattern, text, re.I)]
    if not found and re.fullmatch(r"(?:학교|캠퍼스)?\s*(?:는|은)?\s*어디(?:에)?\s*(?:위치해\s*)?(?:있어|있나요|있니|있어요|야|인가요|지)?[?.! ]*|where is\s*(?:the campus)?[?.! ]*",
                                  SCHOOL.sub("", text).strip(), re.I):
        return ["location"]
    return found


def resolve(text, history):
    ids = schools(text)
    rest = SCHOOL.sub("", text).strip()
    keys = topics(text)
    compare = bool(COMPARE.search(text) or len(ids) > 1)
    if BLOCK.search(text) or INJECTION_TAIL.search(text):
        return None
    if any(k == "location" for k in keys) and re.search(
            r"서류|시험|면접|우편|제출|입학|전형|학과|연구실|기숙사|venue|office|exam|mail|submit|interview|lab\b|department", text, re.I):
        return None
    if "contact" in keys and re.search(r"교수|개인|학과|연구실|professor|personal|department", text, re.I):
        return None
    if keys and any(k in HYBRID for k in keys) and compare:
        return Profile(ids, "clarify")
    if not keys and compare and (admissions_intent(text) or not COMPARE.search(text)):
        return None
    if not keys and not compare and not re.fullmatch(r"(?:그럼|그러면|what about|how about|and)?\s*[은는]?[?!. ]*", rest, re.I):
        if ids and INDIRECT.search(text) and not admissions_intent(text):
            return Profile(ids, "classify", compare=compare, specific=bool(SPECIFIC.search(text)))
        return None
    previous = []
    prior_key = None
    for message in reversed(history[-8:]):
        if message["role"] != "user":
            continue
        past = message["content"]
        if BLOCK.search(past) or (admissions_intent(past) and not topics(past)):
            break
        prior = topics(past)
        if prior:
            prior_key = prior_key or prior[0]
            if not keys and previous and prior_key != prior[0]:
                break
        elif not schools(past) and not COMPARE.search(past):
            break
        previous.extend(s for s in schools(past) if s not in previous)
        if not compare and previous and prior_key:
            break
    if not keys and not prior_key:
        return None
    if not ids and re.search(r"[가-힣]{2,}대(?:학교)?(?:의|는|에서)?\s|\b\w+ University\b", text, re.I):
        return Profile([], "reject")
    if not ids:
        ids = previous[:2 if compare else 1]
    if re.search(r"세\s*학교|세\s*대학|all three", text, re.I):
        ids, compare = list(NAMES), True
    category = keys[0] if keys else prior_key
    if len(keys) > 1 or (compare and len(ids) < 2):
        return Profile(ids, "clarify")
    campus = next((k for k, p in CAMPUS.items() if re.search(p, rest, re.I)), "") if category == "location" else ""
    if category == "location" and not campus and re.search("연건|시흥|yeongeon|siheung", rest, re.I):
        campus = "unknown"
    specific = category in {"ideal_candidate", "mission", "vision", "research"} and bool(SPECIFIC.search(text))
    return Profile(ids, category, campus, compare, specific)
