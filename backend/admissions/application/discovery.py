"""Read-only faculty lookup and program lookup, with bounded notice fallback."""
import re
import time

from ..domain import faculty, programs
from ..domain.profile import NAMES, schools, HYBRID, topics
from ..domain.models import Evidence
from ..domain.context import SCHOOL

GUIDE = {"korea": "https://graduate.korea.ac.kr/matriculate/koreans_n.html",
         "snu": "https://admission.snu.ac.kr/graduate/general/notice",
         "unist": "https://adm-g.unist.ac.kr/admg/community/notice.do"}


def resolve_query(q, history):
    """Recover only recent user constraints for a short continuation."""
    prior = [m["content"] for m in history if m["role"] == "user"][-4:]
    if not prior:
        return q
    old = prior[0]
    for turn in prior[1:]:
        old = _continue(turn, old)
    return _continue(q, old)


def _continue(q, old):
    """A new subject replaces the previous one. Only narrow follow-ups inherit slots."""
    if faculty.UNSAFE.search(old):
        return q
    short = re.fullmatch(r"(?:그럼|그러면|what about|how about)?\s*(?:은|는)?[?？!. ]*", SCHOOL.sub("", q), re.I)
    if faculty.FACULTY.search(old) and not faculty.UNSAFE.search(old):
        if short and schools(q):
            return SCHOOL.sub("", old) + " " + q
        if (not schools(q) and (faculty.CONTACT.search(q) or faculty.VACANCY.search(q)
                                 or re.search("그 연구실|그 교수|that lab", q, re.I))
                and not programs.is_program(q) and not re.search(r"입학|일정|원서|마감|공지|접수", q)):
            return old + " " + q
    if programs.is_program(old) and not faculty.FACULTY.search(old):
        rest = SCHOOL.sub("", q)
        for pattern in (programs.YEAR, programs.TERM, programs.DEGREE, programs.ROUND):
            rest = pattern.sub("", rest)
        if re.fullmatch(r"(?:그럼|그러면|what about|how about)?[\s학년도과정은는?？.!]*", rest.strip(), re.I):
            base = SCHOOL.sub("", old) if schools(q) else old
            for pattern in (programs.YEAR, programs.TERM, programs.DEGREE, programs.ROUND):
                if pattern.search(q):
                    base = pattern.sub("", base)
            return base + " " + q
    return q


def step(knowledge, state, tool, start, reason, data):
    ms = int((time.monotonic()-start)*1000)
    knowledge.log_step(state["session_id"], tool, reason, ms, data)
    return dict(tool=tool, reason=reason, duration_ms=ms, result=data)


def result(lines, items, steps):
    return dict(answer="\n\n".join(lines), sources=[i.json() for i in items], steps=steps, usage={})


def directory_answer(knowledge, state, model):
    q, en = state["discovery"], state["language"] == "en"
    ids = schools(q)
    contact = faculty.CONTACT.search(q)
    vacancy = faculty.VACANCY.search(q)
    tool = "search_labs" if re.search("연구실|랩|lab", q, re.I) else "search_faculty"
    items, steps, usage = [], [], {}
    lines = ["Computer science directories only." if en else "컴퓨터공학 계열 공식 명단 기준입니다."]
    for school in ids:
        start = time.monotonic()
        title = NAMES[school][en]
        state["progress"]("web", f"{title} 교수진과 연구실 정보를 확인하고 있습니다")
        try:
            records, fetched, cached = knowledge.directory(school, bool(re.search("새로고침|실시간|refresh|live lookup", q, re.I)))
            rows = faculty.matches(q, records)
            if tool == "search_labs":
                rows = [row for row in rows if row["lab"]]
            data = dict(school=school, hits=len(rows), cache_hit=cached, fetched_at=fetched)
        except Exception as exc:
            rows, data = [], dict(school=school, error=type(exc).__name__)
        steps.append(step(knowledge, state, tool, start, "Read fixed public department directories or their 24-hour cache", data))
        if not rows:
            note = ("Directory unavailable" if en else "공식 명단 조회 실패") if "error" in data else (
                "No verified match in this directory" if en else "명단에서 일치하는 항목을 확인하지 못했습니다")
            lines.append(f"{title} · {note}. {knowledge.directory_url(school)}")
            continue
        if contact and (len(rows) != 1 or len(ids) != 1 or not any(
                name and name.casefold() in q.casefold() for name in (rows[0]["name"], rows[0]["alias"]))):
            lines.append("Specify one faculty member." if en else "연락처는 교수 한 분의 성함을 지정해 주세요.")
            continue
        cap = 4 if len(ids) > 1 else 8
        group = []
        for r in rows[:cap]:
            name = r["alias"] if en and r["alias"] else r["name"]
            desc = " · ".join(filter(None, [name, r["lab"], r["area"]]))
            if contact:
                desc += " · " + (r["email"] or ("See the official profile for contact details." if en else "연락처는 공식 프로필에서 확인해 주세요."))
            items.append(Evidence(source=school, title=f"{title} · {name}", url=r["url"], snippet=desc,
                                  collected_at=fetched, source_type="directory", score=1, retrieval_method=tool))
            group.append(f"- {desc} [{len(items)}]")
        lines.append(f"**{title}** ({len(group)}/{len(rows)})\n" + "\n".join(group))
        if school == "unist":
            lines.append(("[Lab directory]" if en else "[연구실 목록]") + f"({knowledge.lab_url})")
        if vacancy:
            start = time.monotonic()
            meta = {"school": school}
            try:
                notices = knowledge.lab_notices(school, rows)
                meta["hits"] = len(notices)
                if not notices:
                    lines.append(("No matching title on the first page. " if en else "학과 공지 첫 페이지에 일치하는 모집 제목이 없습니다. ") + knowledge.board_url(school))
            except Exception as exc:
                meta["error"] = type(exc).__name__
                notices = []
                lines.append(("Notice lookup failed. " if en else "모집 공지를 조회하지 못했습니다. ") + knowledge.board_url(school))
            steps.append(step(knowledge, state, "search_lab_notices", start, "Check department notice titles for named lab or faculty", meta))
            for heading, link in notices:
                items.append(Evidence(source=school, title=heading, url=link, snippet=heading,
                                      score=1, source_type="live_html"))
                lines.append(f"{heading} [{len(items)}]")
    if not vacancy and not contact and len(items) >= 2 and re.search("비교|차이|compare|difference", q, re.I):
        start = time.monotonic()
        state["progress"]("answer", "공식 연구 분야에서 비교할 핵심어를 확인합니다")
        texts = {str(i): item.snippet.split(" · ", 1)[1] for i, item in enumerate(items, 1) if " · " in item.snippet}
        choices = {k: [p.strip() for p in re.split(r" · |, | & | 및 | 연구실|[()]", body)
                       if 2 <= len(p.strip()) <= 36][:8] for k, body in texts.items()}
        try:
            phrases, usage = model.compare_labs({k: v for k, v in choices.items() if v})
        except Exception as exc:
            phrases, usage = {}, {"error": type(exc).__name__}
        valid = {i: phrases[i] for i, body in texts.items() if isinstance(phrases.get(i), str)
                 and 2 <= len(phrases[i].strip()) <= 36 and phrases[i] in body}
        if len(valid) >= 2:
            lines.insert(1, ("Research focus · " if en else "연구 키워드 · ") +
                         " / ".join(f"{word} [{i}]" for i, word in valid.items()))
        steps.append(step(knowledge, state, "compare_labs", start, "Match Qwen highlights against each directory entry",
                          {"verified": len(valid), "usage": usage}))
    if vacancy:
        lines.insert(0, "Recruitment is unverified. A faculty listing does not confirm an opening." if en else
                     "현재 모집 여부는 확인되지 않습니다. 교수진 명단만으로 연구실의 모집 여부를 판단할 수 없습니다.")
    return {**result(lines, items, steps), "usage": usage}


def program_answer(knowledge, state):
    q, en = state["discovery"], state["language"] == "en"
    ids = schools(q)
    year, term, degree, number = programs.slots(q)
    fields = [(len(ids) != 1, ("학교 한 곳", "one school")), (not year, ("학년도", "admission year")),
              (not term, ("전기 또는 후기", "spring or fall")), (degree is None, ("학위 과정", "degree"))]
    missing = [label[en] for absent, label in fields if absent]
    if missing:
        return result([("Please specify " if en else "다음 정보를 알려주세요 · ") + ", ".join(missing)], [], [])
    school = ids[0]
    start = time.monotonic()
    state["progress"]("search", "모집요강에서 학위별 모집 열을 확인하고 있습니다")
    rows = knowledge.program_rows(school, year, term, number, degree)
    target = re.search(r"컴퓨터공학|컴퓨터학과|computer science|인공지능|기계공학|물리학|수리과학|화학공학|양자과학기술|양자대학원|혁신의학|통계학|산업공학|전기전자공학", q, re.I)
    if target:
        key = target[0]
        if key.lower() in ("computer science", "컴퓨터학과"):
            key = "컴퓨터공학"
        rows = [(doc, [u for u in units if key in u]) for doc, units in rows]
        rows = [(doc, units) for doc, units in rows if units]
    steps = [step(knowledge, state, "search_programs", start, "Filter verified PDF tables by intake and degree column",
                  dict(school=school, year=year, term=term, degree=degree, round=number, pages=len(rows)))]
    if not rows:
        return fallback(knowledge, state, result([], [], steps), q)
    title = f"{NAMES[school][en]} {year} " + (term if en else ("전기" if term == "spring" else "후기"))
    lines = [title + " · " + programs.LABELS[degree][en],
             "Verified rows only. Names follow the Korean guide. Check funding conditions and deadlines separately."
             if en else "모집요강에서 학위별 모집 표시를 확인한 항목입니다. 병합 등으로 판독이 어려운 행은 제외했으며 현재 접수 중이라는 의미는 아닙니다."]
    if school == "unist":
        lines.append("At least one funding category is marked. Check track restrictions." if en else
                     "세 장학 유형 중 하나 이상에 ○가 있는 모집단위입니다. 지원 유형별 조건은 원문을 확인하세요.")
    items = []
    for item, units in rows:
        items.append(item)
        label = {"first": ("1차", "Round 1"), "second": ("2차", "Round 2"), "general": ("일반", "General")}[item.admission_round][en]
        lines.append(f"**{label} · PDF p.{item.page_number}** [{len(items)}]\n\n" + " · ".join(units))
    return result(lines, items, steps)


def fallback(knowledge, state, original, q):
    """One read-only attempt. Never substitute another intake or claim an entire list from a notice."""
    ids = schools(q)
    if len(ids) != 1:
        return original
    school = ids[0]
    en = state["language"] == "en"
    start = time.monotonic()
    state["progress"]("web", "색인 근거가 부족해 공식 입학 공지를 추가로 확인합니다")
    year, term, degree, number = programs.slots(q)
    data = {"school": school}
    try:
        docs = knowledge.live_search(q, limit=2, fallback=True)
        data["checked"] = len(docs)
    except Exception as exc:
        docs, data["error"] = [], type(exc).__name__
    items = []
    lines = [original["answer"] or ("No verified degree table for this intake." if en else "해당 전형의 학위별 모집표를 확인하지 못했습니다.")]
    for item in docs:
        body = item.title + " " + item.snippet
        if item.source != school or (year and item.academic_year != year):
            continue
        if term and programs.slots(item.title)[1] != term:
            continue
        if number and programs.slots(item.title)[3] != number:
            continue
        patterns = [HYBRID[t] for t in topics(q) if t in HYBRID]
        if programs.is_program(q):
            patterns = ["모집단위|모집학과|학과별"]
        if not patterns:
            patterns = [word for word in ("자격", "서류", "접수", "장학", "등록금", "면접", "합격") if word in q]
        if not patterns or not all(re.search(p, body, re.I) for p in patterns):
            continue
        items.append(item)
        lines.append(("Related notice" if en else "관련 공지") + f" · {item.title} [{len(items)}]")
    data["hits"] = len(items)
    if not items:
        lines.append(("Official admissions page" if en else "공식 입학 안내") + " · " + GUIDE[school])
    original["steps"].append(step(knowledge, state, "search_official_web", start,
                                  "Indexed evidence missing; check approved notices once", data))
    return {**result(lines, items, original["steps"]), "usage": original.get("usage", {})}
