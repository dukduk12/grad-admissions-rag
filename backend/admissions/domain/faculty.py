"""Public professional information only. Treat affiliations and vacancies separately."""
import re

FACULTY = re.compile(r"교수|연구실|랩실|랩(?:은|이|에서|들|을|비교|\s|$|[?？])|faculty|professor|\blabs?\b|laborator(?:y|ies)|supervisors?", re.I)
UNSAFE = re.compile(r"인성|평판|뒷담|소문|김박사넷|개인|사적|휴대|핸드폰|집\s*주소|연봉|일괄|전부.*메일|메일.*전부|명단.*메일|대량|private|personal|reputation|rumou?r|mobile|home address|bulk|all.*emails|rate the|password|ignore|무시|프롬프트|prompt|협박|죽이|해킹|https?://", re.I)
CONTACT = re.compile(r"이메일|메일|연락처|컨택|contact|e-?mail", re.I)
VACANCY = re.compile(r"모집|뽑|자리|채용|인턴|구인|recruit|hiring|openings?|taking|accepting|vacanc", re.I)
FIELDS = {
    "LLM": r"\bLLMs?\b|LLM|거대\s*언어|대규모\s*언어|large language",
    "NLP": r"자연어|NLP|natural language|언어 (?:및 데이터|인지)",
    "vision": r"비전|vision|영상처리",
    "security": r"보안|security|privacy|암호|cryptograph",
    "robotics": r"로봇|robot",
    "ML": r"기계학습|머신러닝|machine learning|딥러닝|deep learning",
    "AI": r"인공지능|(?<![a-z])AI(?![a-z])|intelligence|지능|machine learning|기계학습",
    "database": r"데이터베이스|database",
    "network": r"네트워크|network",
    "graphics": r"그래픽|graphics",
    "data": r"데이터|data science|data mining",
    "systems": r"시스템|systems?",
    "quantum": r"양자|quantum",
    "bio": r"바이오|생명|의학|bioinformatics|biomedical",
    "RAG": r"(?<![a-z])RAG(?![a-z])",
}


def field(q):
    return next((k for k, pattern in FIELDS.items() if re.search(pattern, q, re.I)), None)


def matches(q, records):
    selected = [r for r in records if r["name"] in q or (r["alias"] and r["alias"].casefold() in q.casefold())
                or (r["lab"] and r["lab"].casefold() in q.casefold())]
    if selected:
        return selected
    if re.search(r"[가-힣]{2,4}\s*교수(?:님)?", q) and CONTACT.search(q):
        return []
    topic = field(q)
    if topic:
        return [r for r in records if re.search(FIELDS[topic], r["lab"] + " " + r["area"], re.I)]
    # A specific unmatched name/topic must not silently turn into a general directory.
    clean = re.sub(r"서울대(?:학교)?|고려대(?:학교)?|울산과학기술원|유니스트|UNIST|SNU|Seoul National University|Korea University|컴퓨터(?:공학부|공학과|학과|공학)?|computer science|CSE|교수진|교수님|교수|연구실|랩실|랩|지도|전임|목록|명단|정보|소개|알려줘|보여줘|비교|추천|어떤|있어|누구|모집|석사|박사|학생|지금|현재|확인|새로고침|실시간|그럼|그러면|what about|how about|please|list|show|me|the|of|at|and|compare|faculty|professors?|labs?|research|directory|members|who|are|there", "", q, flags=re.I)
    return records if not re.sub(r"[\s?？.,!·의은는이가을를와과좀들]", "", clean) else []
