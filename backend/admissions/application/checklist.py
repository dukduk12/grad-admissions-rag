"""Render a concise checklist only after verifying the corresponding official rows."""
import re
import time

from ..domain.requirements import FORM, TRACK
from .discovery import GUIDE, result, step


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
