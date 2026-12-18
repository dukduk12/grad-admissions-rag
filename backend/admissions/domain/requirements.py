"""Application requirements are distinct from registration, tuition and deadlines."""
import re
from .scope import admissions_intent, SCHOOL, ROUND_ONLY
from .profile import schools, BLOCK

DOCUMENTS = re.compile(
    r"입학\s*원서|지원\s*서류|준비\s*서류|무슨\s*서류|뭘\s*(?:내야|제출)|자기소개서|학업계획서|수학계획서|"
    r"원서\s*(?:양식|목록)|서류\s*(?:리스트|체크리스트)|\bSOP\b|"
    r"statement of purpose|personal statement|study plan|documents (?:do I need|are required)|"
    r"제출\s*서류|구비\s*서류|필요(?:한)?\s*(?:입학)?(?:지원서|원서|서류)|입학지원서|"
    r"(?:원서|서류|지원서).{0,16}(?:무엇|뭐|어떤|종류|목록|준비|필요|필수|내야|제출해야)|"
    r"(?:어떤|무슨|어떠한).{0,10}(?:원서|서류|지원서)|연구계획서|학력조회동의서|"
    r"required documents|application (?:forms?|documents?|materials|checklist)|what (?:documents|forms|paperwork)", re.I)
ENGLISH = re.compile(r"토익|토플|텝스|아이엘츠|TOEIC|TOEFL|IELTS|TEPS|TOSEL|공인\s*영어|영어\s*(?:성적|점수|시험)|어학\s*성적|english (?:test|score|proficiency)", re.I)
FORM = re.compile(r"영[문어]\s*(?:원서|지원서|서류)|english (?:application|form)", re.I)
EXCLUDE = re.compile(r"원서\s*접수|접수일|마감|언제|일정|기한|기간|지원\s*자격|합격자|등록금|추천해|(?<!대)학원|교재|맛집|시험장|교수|연구실|deadline|when |eligibility|tuition|registration|professor|practice test", re.I)
TRACK = re.compile(r"편입|외국인|국제전형|입학후|학[·.]?석사연계|특별전형|외국대학|해외대|international|transfer|special track", re.I)
DEPT = re.compile(r"business analytics|경영|business|컴퓨터|computer science|인공지능|화학|바이오의공|융합생명공|생명정보공|뇌공|헬스케어사이언스", re.I)
SHORT = re.compile(r"(?:(?:그럼|그러면|what about|how about)\s*)?(?:.{1,15}학과|경영|컴퓨터|인공지능|석사|박사|통합|business analytics|business|computer science|phd|master's)(?:는|은|도|인데|야|이야)?[ ?？.!]*", re.I)
CONSTRAINT = re.compile(r"20\d\d|\d+\s*차|(?:first|second|third|\d+(?:st|nd|rd|th))[- ]round|전기(?!전자|공학)|후기|spring|fall|autumn|석사|박사|통합|master|phd|doctoral", re.I)


def topic(q):
    if EXCLUDE.search(q) or BLOCK.search(q):
        return None
    if ENGLISH.search(q) and not re.search("영어과|영어교육과", q):
        return "english"
    if FORM.search(q):
        return "form"
    return "documents" if DOCUMENTS.search(q) else None


def resolve(q, history):
    """Use a contiguous sequence of user questions; never copy assistant claims or old instructions."""
    context, previous, department = "", None, ""
    for turn in [m["content"] for m in history if m["role"] == "user"][-4:] + [q]:
        kind = topic(turn)
        ids = schools(turn)
        short = SHORT.fullmatch(turn.strip()) or (ids and re.fullmatch(
            r"(?:그럼|그러면|what about|how about)?\s*[은는]?[?？.! ]*", SCHOOL.sub("", turn).strip(), re.I))
        if (short or ROUND_ONLY.fullmatch(turn.strip())) and previous:
            kind = previous
        if ROUND_ONLY.fullmatch(turn.strip()):
            context = re.sub(r"\d+\s*차|(?:first|second|third|\d+(?:st|nd|rd|th))[- ]round", "", context, flags=re.I)
        if ids:
            context, department = "", ""
        elif re.search(r"[가-힣]{2,}대학교|(?:^|\s)[가-힣]{2,}대(?:[는의에서]|\s|[?？])|\b[\w-]+\s+university\b", turn, re.I):
            context, previous, department = "", None, ""
        if re.search(r"다른\s*(?:대학|학교)|(?:학교|서울대|고려대|유니스트|UNIST|SNU|Korea University)\s*(?:말고|제외)|another (?:school|university)", turn, re.I):
            context, previous, department = "", kind or previous, ""
            continue
        if len(ids) > 1 or BLOCK.search(turn) or (not kind and not (ids and admissions_intent(turn))):
            context, previous, department = "", None, ""
            continue
        if ids:
            context = SCHOOL.search(turn)[0]
        if context:
            context += " " + " ".join(CONSTRAINT.findall(turn) + TRACK.findall(turn))
            if DEPT.search(turn) or "학과" in turn:
                department = " ".join(DEPT.findall(turn))
        previous = kind
    if not previous:
        return None
    return previous, " ".join((context + " " + department).split())


def relevant(item, kind):
    if re.search(r"등록안내|등록 안내|등록금|고지서|등록포기|합격자|영수증|tuition|enrollment", item.title, re.I):
        return False
    pattern = ENGLISH if kind == "english" else re.compile(
        r"입학지원서|제출\s*서류|졸업.*증명|성적증명|연구계획서|학력조회|application form|transcript|required documents", re.I)
    return bool(pattern.search(item.context_text or item.snippet))
