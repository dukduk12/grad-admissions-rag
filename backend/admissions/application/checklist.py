"""Render a concise checklist only after verifying the corresponding official rows."""
import re
import time

from ..domain.requirements import FORM, TRACK
from ..domain.dates import requested_rounds
from ..domain.profile import schools
from ..domain.programs import GUIDES
from .discovery import GUIDE, result, step


def use_pdf(state):
    kind, _ = state["requirement"]
    return kind != "english" or not re.search(
        r"년\s*이내|유효|점수|최저|몇\s*점|valid|minimum|how long|cutoff", state["question"], re.I)


def pdf_answer(knowledge, state):
    kind, context = state["requirement"]
    school, = schools(context)
    en = state["language"] == "en"
    start = time.monotonic()
    years = {int(y) for y in re.findall(r"20\d\d", context)}
    year = max(years or {y for s, y, _ in GUIDES if s == school})
    rounds = requested_rounds(context) or ({"general"} if school == "snu" else {"first", "second"})
    invalid = len(years) > 1 or TRACK.search(context) or re.search("후기|fall|autumn", context, re.I)
    items = [] if invalid else knowledge.checklist_pages(school, year, rounds)
    steps = [step(knowledge, state, "check_application_requirements", start,
                  "Read the reviewed application table and exceptions from indexed PDF pages",
                  {"school": school, "year": year, "rounds": sorted(rounds),
                   "pages": [i.page_number for i in items]})]
    if invalid or any(len({i.page_number for i in items if i.admission_round == rnd}) !=
                      (2 if school == "unist" else 1) for rnd in rounds):
        return result([("I could not verify the document list for this intake. " if en else
                        "해당 전형의 제출서류 표를 확인하지 못했습니다. ") + GUIDE[school]], [], steps)
    label = "UNIST" if school == "unist" else ("SNU" if en else "서울대")
    if school == "unist":
        names = {"first": "1", "second": "2"}
        label += (" rounds " if en else " ") + "·".join(names[r] for r in sorted(rounds)) + ("" if en else "차")
    lines = [f"{label} · Spring {year}" if en else f"{label} · {year}학년도 전기"]
    refs = " ".join(f"[{i}]" for i in range(1, len(items) + 1))
    if kind == "documents":
        if school == "unist":
            lines.append(("Submit the application, document checklist (Form 1), undergraduate transcript and graduation certificate, and study plan with personal statement (Form 2). Doctoral applicants also need master’s records. Domestic graduates with a degree registration number on the transcript can omit the corresponding degree certificate. Expected graduates may use an expected graduation or enrollment certificate." if en else
                          "공통 서류는 입학원서, 제출서류 목록(양식 1), 학사 성적증명서·졸업증명서, 학업계획서 및 자기소개서(양식 2)입니다. 박사 지원자는 석사 성적증명서·졸업증명서도 필요합니다. 국내 대학 졸업자는 성적증명서에 학위등록번호가 있으면 해당 졸업증명서를 생략할 수 있고, 졸업예정자는 졸업예정증명서나 재학증명서를 냅니다.") + " " + refs)
        else:
            lines.append(("Submit the online application, personal statement and study plan, and undergraduate transcript. Doctoral applicants also submit a master’s transcript. SNU graduates may be exempt from transcript submission. Check department-specific additions." if en else
                          "인터넷 입학지원서, 자기소개서 및 수학계획서, 학사과정 전 학년 성적증명서가 공통 서류입니다. 박사 지원자는 석사과정 성적증명서도 냅니다. 본교 졸업생은 모집단위가 별도로 요구하지 않으면 성적증명서를 생략할 수 있습니다. 모집단위별 추가 서류도 확인하세요.") + " " + refs)
    if kind != "form":
        if school == "unist":
            english = ("TOEIC is one accepted test. Domestic Energy and Chemical Engineering applicants need English scores unless exempt. Other domestic applicants must submit proof if they enter a score. Scholarship categories may require additional documents." if en else
                       "토익은 인정 시험 중 하나입니다. 내국인은 에너지화학공학과 지원 시 면제 대상 외에는 공인영어성적표가 필수이고, 그 외 학과는 원서에 성적을 기재하면 제출해야 합니다. 장학생 유형별 추가 서류가 있을 수 있습니다.")
        else:
            english = ("SNU checks TEPS directly. Submit the TOEFL report by hand or mail. The common table does not list TOEIC." if en else
                       "TEPS는 학교에서 직접 조회하며 TOEFL은 성적표를 직접 또는 우편으로 제출합니다. 공통서류 표에서 토익은 확인되지 않습니다.")
        lines.append(english + " " + refs)
    if kind == "form" or FORM.search(state["question"]):
        lines.append(("I could not verify a separate English application requirement in this table." if en else
                      "공통 표에서 별도 영문 입학원서가 필수인지는 확인되지 않습니다.") + " " + refs)
    return result(lines, items, steps)


def render(kind, context, question, en):
    title = ("Korea University · Spring 2027 domestic graduate admission" if en else
             "고려대 일반대학원 2027학년도 전기 내국인 신입학 기준")
    if kind == "english":
        lines = ["TOEIC itself is not mandatory. Accepted tests include TOEFL, TEPS, IELTS, TOEIC and TOSEL. [1]" if en else
                 "토익이 필수는 아닙니다. 공인영어성적이 필요하다면 TOEIC 외에 TOEFL·TEPS·IELTS·TOSEL도 인정됩니다. [1]"]
        if re.search("경영|business", context, re.I):
            lines.append("Business generally requires an original English score report, with exemptions. Business Analytics recommends it. [1]" if en else
                         "경영학과는 공인영어성적표 원본이 원칙적으로 필수이며 면제 조건이 있습니다. Business Analytics 전공은 제출을 권장합니다. [1]")
        elif re.search("컴퓨터|computer science|인공지능", context, re.I):
            lines.append("For Computer Science and AI, scores are optional and considered if submitted. [1]" if en else
                         "컴퓨터학과와 인공지능학과는 제출이 선택이고, 제출하면 평가에 반영합니다. [1]")
        else:
            lines.append("English scores are optional for Computer Science and AI, but generally required for Business, with exceptions. Which department are you applying to? [1]" if en else
                         "공인영어성적표가 필요한지는 학과마다 다릅니다. 컴퓨터·인공지능학과는 선택 제출 시 평가에 반영하고, 경영학과는 일부 예외를 제외하고 필수입니다. 어느 학과에 지원하시나요? [1]")
    elif kind == "form":
        lines = []
    elif en:
        lines = ["Submit a signed document checklist, a signed application with photo, a signed academic verification consent form and a research plan. [1]",
                 "Master’s and integrated applicants also need an undergraduate graduation or expected graduation certificate and transcript. Doctoral applicants need both undergraduate and master’s records and a master’s thesis summary (or an explanation if there is no thesis). [1]",
                 "Use original certificates issued within three months. Departments may require additional documents. [1]"]
    else:
        lines = ["입학지원서는 온라인으로 작성하고 사진을 첨부한 뒤 출력해 서명합니다. 아래 서류를 함께 준비하세요. [1]",
                 "- 공통: 서명한 제출서류 목록, 학력조회동의서(서명), 연구계획서 [1]\n"
                 "- 석사·석박통합: 학부 졸업(예정)증명서와 성적증명서 [1]\n"
                 "- 박사: 학부와 석사의 졸업(예정)·성적증명서, 석사학위논문개요(논문이 없으면 사유 기재) [1]",
                 "졸업·성적증명서는 3개월 이내 발급한 원본을 준비하세요. 학과별 추가 서류가 있을 수 있습니다. [1]"]
    if kind == "form" or FORM.search(question):
        lines.append("If you meant a separate application in English, I could not verify that requirement in the common checklist. [1]" if en else
                     "‘영어 원서’가 영문 입학지원서를 뜻한다면, 공통 필수 목록에서 별도 영문 지원서 제출 요건은 확인되지 않습니다. [1]")
    return [title, *lines]


def run(knowledge, state):
    kind, context = state["requirement"]
    en = state["language"] == "en"
    q = state["question"]
    steps = []
    start = time.monotonic()
    if not re.search("고려대|Korea University", q, re.I):
        steps.append(step(knowledge, state, "context_resolve", start, "Recover university from recent applicant questions",
                          {"school": "korea", "topic": kind}))
    year = re.findall(r"20\d\d", context)
    different = (any(y != "2027" for y in year) or re.search(r"후기|fall|autumn", context, re.I) or TRACK.search(context))
    if different:
        return result([("I cannot verify that intake or track using the domestic Spring 2027 checklist. " if en else
                        "2027학년도 전기 내국인 신입학 서류 목록을 이 전형에 적용할 수 없어 별도 확인이 필요합니다. ") + GUIDE["korea"]], [], steps)
    state["progress"]("web", "고려대 신입학 안내의 공통 및 학과별 제출서류 표를 확인합니다")
    try:
        item, hit = knowledge.checklist("both" if kind == "english" and FORM.search(q) else kind)
        data = {"url": item.url, "topic": kind, "cache_hit": hit, "fetched_at": item.collected_at}
        lines, sources = render(kind, context, q, en), [item]
    except Exception as exc:
        data = {"error": type(exc).__name__}
        lines, sources = [("I could not verify the official checklist. " if en else
                           "공식 제출서류 표를 확인하지 못했습니다. ") + GUIDE["korea"]], []
    steps.append(step(knowledge, state, "check_application_requirements", start,
                      "Check the official domestic intake table, including departmental exceptions", data))
    return result(lines, sources, steps)
