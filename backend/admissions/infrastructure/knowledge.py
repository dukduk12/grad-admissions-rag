"""PostgreSQL, pgvector and public-page refresh adapter."""

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse

import numpy as np
import requests
import yaml
from pgvector.psycopg import register_vector

from ..domain.models import Evidence
from ..domain.aliases import normalize
from ..domain.dates import requested_rounds, schedule_fields, schedule_value
from . import database, profiles, directory, requirements
from ..domain.programs import GUIDES, parse_units
from ..domain.profile import HYBRID, topics
from .embedding import MODEL as EMBEDDING_MODEL, _vectors
from .scraper import Collector
from .retrieval import adjacent_chunks, candidates
from ..domain.windows import expand_windows
from . import telemetry


def source_for_school(query: str) -> str | None:
    """Resolve full English names, acronyms, and Korean aliases to one corpus source."""
    aliases = (
        (r"서울대|서울대학교|\bSNU\b|\bSeoul\s+National(?:\s+University)?\b", "snu"),
        (r"고려대|고려대학교|\bKorea\s+University\b", "korea"),
        (r"(?<![a-z])UNIST(?![a-z])|울산과학기술원|유니스트", "unist"),
    )
    query = normalize(query)
    return next((source for pattern, source in aliases if re.search(pattern, query, re.I)), None)


class PgKnowledge:
    checklist = staticmethod(requirements.checklist)

    def checklist_pages(self, school, year, rounds):
        """Only serve reviewed editions. Read complete pages so rows survive chunk boundaries."""
        with database.connection() as conn:
            docs = conn.execute("""SELECT title,url,admission_round,collected_at,file_sha256,text_content
                FROM documents WHERE source_type='pdf' AND source=%s AND academic_year=%s
                AND semester='spring' AND admission_round=ANY(%s) ORDER BY admission_round""",
                (school, year, sorted(rounds))).fetchall()
        items = []
        for title, url, rnd, collected, digest, body in docs:
            if not digest or digest != GUIDES.get((school, year, rnd)):
                continue
            for match in re.finditer(r"(?ms)^Page (\d+)\n(.*?)(?=^Page \d+\n|\Z)", body):
                text = match[2].strip()
                compact = re.sub(r"\s+", "", text)
                if school == "snu":
                    if not all(t in compact for t in ("공통서류", "입학지원서", "수학계획서", "성적증명서", "TEPS", "TOEFL")):
                        continue
                elif not (all(t in compact for t in ("제출서류항목", "입학원서", "학업계획서", "에너지화학공학과"))
                          or all(t in compact for t in ("학위등록번호", "졸업증명서", "TOEIC", "제출면제요건"))):
                    continue
                items.append(Evidence(school, title, url, text, 1, academic_year=year,
                                      collected_at=collected.isoformat(), admission_round=rnd,
                                      page_number=int(match[1]), source_type="pdf", retrieval_method="pdf_checklist"))
        return items
    lab_notices = staticmethod(directory.lab_notices)
    board_url = staticmethod(directory.BOARDS.__getitem__)
    directory_url = staticmethod(directory.URLS.__getitem__)
    lab_url = directory.LABS
    directory = staticmethod(directory.directory)

    def program_rows(self, school, year, term, number, degree):
        with database.connection() as conn:
            docs = conn.execute("""SELECT title,url,admission_round,collected_at,file_sha256,text_content
                FROM documents WHERE source_type='pdf' AND source=%s AND academic_year=%s AND semester=%s
                AND (%s::text IS NULL OR admission_round=%s) ORDER BY admission_round""",
                (school, year, term, number, number)).fetchall()
        rows = []
        for title, url, rnd, collected, digest, body in docs:
            expected = GUIDES.get((school, year, rnd))
            if not expected or digest != expected:
                continue
            for match in re.finditer(r"(?ms)^Page (\d+)\n(.*?)(?=^Page \d+\n|\Z)", body):
                page = int(match[1])
                verified = [(name, counts[degree], raw) for name, counts, raw in parse_units(school, page, match[2])
                            if counts[degree] > 0]
                if verified:
                    item = Evidence(source=school, title=title, url=url, admission_round=rnd,
                                    academic_year=year, page_number=page, source_type="pdf",
                                    collected_at=collected.isoformat(), score=1, retrieval_method="degree_table",
                                    snippet="\n".join(raw for _, _, raw in verified))
                    rows.append((item, [f"{name} ({count})" if school == "snu" else name
                                        for name, count, _ in verified]))
        return rows

    university_profiles = staticmethod(profiles.lookup)

    def __init__(self):
        self.ollama_url = os.getenv("OLLAMA_URL", "http://ollama:11434").rstrip("/")
        self.reranker_url = os.getenv("RERANKER_URL", "http://reranker:8001").rstrip("/")
        self.reranker_enabled = os.getenv("RERANK_ENABLED", "true").lower() == "true"
        self.sources = yaml.safe_load(Path("backend/config/sources.yaml").read_text(encoding="utf-8"))["sources"]

    def corpus_revision(self):
        """Change token for answer-cache invalidation after inserts or updates."""
        with database.connection() as conn:
            count, latest = conn.execute("SELECT count(*), max(updated_at) FROM documents").fetchone()
        return count, latest.isoformat() if latest else ""

    def search(self, query, limit=5):
        rounds = requested_rounds(query)
        fields = schedule_fields(query)
        general_eligibility = bool(re.search(r"지원\s*자격|eligibility", query, re.I)) and not re.search(r"특별전형|SK온|삼성|LG전자|special track", query, re.I)
        source = source_for_school(query)
        year_match = re.search(r"20\d{2}", query)
        year = int(year_match.group()) if year_match else None
        # The answer worker requires a literal topic match. Avoid embedding and
        # reranking if no chunk could possibly survive that same filter.
        for key in topics(query):
            if source and key in HYBRID:
                with database.connection() as conn:
                    exists = conn.execute("""SELECT EXISTS (
                        SELECT 1 FROM chunks c JOIN documents d ON d.id=c.document_id
                        WHERE d.source=%s AND (%s::int IS NULL OR d.academic_year=%s)
                          AND c.text_content ~* %s)""", (source, year, year, HYBRID[key])).fetchone()[0]
                if not exists:
                    return []
        if fields and not (source and year):
            return []
        if fields:
            semester = "spring" if "전기" in query or re.search(r"spring", query, re.I) else "fall" if "후기" in query or re.search(r"fall", query, re.I) else None
            with database.connection() as conn:
                rows = conn.execute("""SELECT d.source,d.title,d.url,c.text_content,d.published_at,
                                            d.academic_year,d.collected_at,d.source_type,d.parent_url,
                                            d.admission_round,c.page_number
                                       FROM chunks c JOIN documents d ON d.id=c.document_id
                                       WHERE d.source=%s AND d.academic_year=%s
                                         AND (%s::text IS NULL OR d.semester=%s)
                                       ORDER BY CASE WHEN d.source_type='pdf' THEN 0 ELSE 1 END,
                                                d.updated_at DESC,c.page_number NULLS LAST,c.chunk_index
                                       """, (source, year, semester, semester)).fetchall()
            verified = []
            seen = set()
            for row in rows:
                (row_source,title,url,snippet,published,academic_year,collected,source_type,
                 parent_url,admission_round,page_number) = row
                inferred = requested_rounds(title)
                if not admission_round and len(inferred) == 1:
                    admission_round = next(iter(inferred))
                if rounds and admission_round not in rounds:
                    continue
                matches = {(admission_round, field) for field in fields if schedule_value(field, snippet)}
                if matches - seen:
                    seen.update(matches)
                    verified.append(Evidence(source=row_source,title=title,url=url,snippet=snippet,score=1.0,
                                     published_at=published.isoformat() if published else None,
                                     academic_year=academic_year,collected_at=collected.isoformat() if collected else None,
                                     source_type=source_type,parent_url=parent_url,admission_round=admission_round,
                                     page_number=page_number,retrieval_method="verified_date_lookup"))
            # Never relax semester or round constraints after an empty schedule lookup.
            return sorted(verified, key=lambda item: {"first": 0, "second": 1}.get(item.admission_round, 2))[:limit]
        vector = np.array(_vectors(self.ollama_url, [query])[0], dtype=np.float32)
        rows = candidates(query, vector, source, year=year, count=50)
        evidence = [Evidence(source=r["source"], title=r["title"], url=r["url"],
                         chunk_id=r.get("id"), chunk_index=r.get("chunk_index"),
                         snippet=r["snippet"], score=round(r["rrf"], 6),
                         published_at=r["published_at"].isoformat() if r["published_at"] else None,
                         academic_year=r["academic_year"],
                         collected_at=r["collected_at"].isoformat() if r["collected_at"] else None,
                         source_type=r["source_type"], parent_url=r["parent_url"],
                         admission_round=r["admission_round"], page_number=r["page_number"],
                         retrieval_method="hybrid_rrf", vector_score=r["vector_score"],
                         lexical_score=r["lexical_score"], rrf_score=r["rrf"])
                    for r in rows]
        if rounds:
            evidence = [item for item in evidence if item.admission_round in rounds or (not item.admission_round and requested_rounds(item.title) & rounds)]
        if general_eligibility:
            def eligibility_score(item):
                score = item.score
                if item.source_type == "pdf" and item.page_number and item.page_number <= 8:
                    score += 0.22
                    if re.search(r"지원\s*자격", item.snippet) and re.search(r"석사과정|석사·박사", item.snippet):
                        score += 0.45
                return score

            evidence.sort(key=eligibility_score, reverse=True)
        evidence = evidence[:min(max(limit + 2, 12), 20)]
        if self.reranker_enabled and evidence:
            try:
                response = requests.post(f"{self.reranker_url}/rerank",
                    json={"query": query, "passages": [f"{item.title}\n{item.snippet[:1800]}" for item in evidence]}, timeout=90)
                response.raise_for_status()
                scores = response.json()["scores"]
                if len(scores) != len(evidence):
                    raise ValueError("reranker returned a different score count")
                for item, score in zip(evidence, scores):
                    item.rerank_score = float(score)
                    item.score = round(float(score), 4)
                    item.retrieval_method = "hybrid_cross_encoder"
                    if general_eligibility:
                        item.ranking_bonus = round(eligibility_score(item) - item.score, 2)
                evidence.sort(key=lambda item: item.rerank_score + (item.ranking_bonus or 0), reverse=True)
            except (requests.RequestException, KeyError, ValueError):
                pass
        hits = evidence[:limit]
        return expand_windows(hits, adjacent_chunks(hits))

    def live_search(self, query, limit=2, *, fallback=False):
        """Read recent notices from one approved official listing without changing the index."""
        source = source_for_school(query)
        if source is None:
            raise ValueError("학교명을 포함해 주세요: 서울대, 고려대, UNIST")
        config = self.sources[source]
        collector = Collector(config)
        listing = collector.get(collector.list_url(source, 1))
        links = collector.detail_links(source, listing)
        title_by_id = {}
        for anchor in listing.select("a[href]"):
            candidate = urljoin(config["list_url"], anchor["href"])
            candidate_id = parse_qs(urlparse(candidate).query).get({"snu": "bbsidx", "korea": "no", "unist": "articleNo"}[source])
            if candidate_id:
                label = anchor.get_text(" ", strip=True)
                if len(label) > len(title_by_id.get(candidate_id[0], "")):
                    title_by_id[candidate_id[0]] = label
        def notice_id(url):
            query_params = parse_qs(urlparse(url).query)
            key = {"snu": "bbsidx", "korea": "no", "unist": "articleNo"}[source]
            try:
                return int(query_params[key][0])
            except (KeyError, ValueError):
                return -1
        links.sort(key=notice_id, reverse=True)
        requested_year = re.search(r"20\d{2}", query)
        found = []
        attempts = 0
        for url in links[:8]:
            title = title_by_id.get(str(notice_id(url)), "")
            if fallback:
                if attempts >= 2:
                    break
                if requested_year and re.search(r"20\d\d학년도", title) and requested_year[0] not in title:
                    continue
                if ("후기" in query and "전기" in title) or ("전기" in query and "후기" in title):
                    continue
                if re.search("기숙사|생활관|housing|dormitor", query, re.I) and not re.search("기숙사|생활관|housing|dormitor", title, re.I):
                    continue
            if title and (re.search(r"U-WURF|OPEN-LAB|토크\s*콘서트", title, re.I)
                          or not re.search(r"입학|모집|전형|원서|신입생|admission|application", title, re.I)):
                continue
            try:
                attempts += 1
                doc = collector.extract(source, url, collector.get(url))
            except (requests.RequestException, RuntimeError, ValueError):
                continue
            if not doc or re.search(r"^\[프로그램\]", doc["title"]):
                continue
            if not re.search(r"입학|모집|전형|원서|신입생|admission|application", doc["title"], re.I):
                continue
            if requested_year and doc["academic_year"] != int(requested_year.group()):
                continue
            found.append(Evidence(source=source, title=doc["title"], url=url,
                                  snippet=doc["text_content"][:3000], score=1.0,
                                  published_at=doc["published_at"].isoformat() if doc["published_at"] else None,
                                  academic_year=doc["academic_year"],
                                  collected_at=datetime.now(timezone.utc).isoformat(), source_type="live_html"))
            if len(found) >= limit:
                break
        return found

    def _source_for_url(self, url):
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.fragment:
            raise ValueError("An HTTPS official notice URL is required")
        for name, config in self.sources.items():
            if parsed.netloc != config["domain"]:
                continue
            q = parse_qs(parsed.query)
            if name == "snu" and parsed.path == "/graduate/general/notice" and q.get("md") == ["v"] and "bbsidx" in q:
                return name, config
            if name == "korea" and parsed.path == "/community/notice_view.html" and "no" in q:
                return name, config
            if name == "unist" and parsed.path == "/admg/community/notice.do" and q.get("mode") == ["view"] and "articleNo" in q:
                return name, config
        raise ValueError("URL is outside the configured official notice paths")

    def by_url(self, url):
        with database.connection() as conn:
            row = conn.execute("""SELECT d.source,d.title,d.url,c.text_content,d.published_at,d.academic_year,d.collected_at,
                    d.source_type,d.parent_url,d.admission_round,c.page_number
                FROM documents d JOIN chunks c ON c.document_id=d.id
                WHERE d.url=%s ORDER BY c.chunk_index LIMIT 1""", (url,)).fetchone()
        if not row:
            return None
        return Evidence(source=row[0], title=row[1], url=row[2], snippet=row[3], score=1.0,
                        published_at=row[4].isoformat() if row[4] else None, academic_year=row[5],
                        collected_at=row[6].isoformat() if row[6] else None,
                        source_type=row[7], parent_url=row[8], admission_round=row[9], page_number=row[10])

    def refresh(self, url):
        name, config = self._source_for_url(url)
        with database.connection() as conn:
            known = conn.execute("SELECT 1 FROM documents WHERE url=%s", (url,)).fetchone() is not None
        if not known and url not in config.get("holdout_urls", []):
            raise ValueError("Only indexed or preapproved demo URLs can be refreshed")
        collector = Collector(config)
        doc = collector.extract(name, url, collector.get(url))
        if doc is None:
            raise ValueError("The page has no usable admissions body")
        action = database.save_document(doc)
        if action == "duplicate":
            raise ValueError("The same notice content is already indexed under another official URL")
        with database.connection() as conn:
            document_id, = conn.execute("SELECT id FROM documents WHERE url=%s", (url,)).fetchone()
            rows = conn.execute("SELECT id,text_content FROM chunks WHERE document_id=%s AND embedding IS NULL ORDER BY id", (document_id,)).fetchall()
        if rows:
            vectors = _vectors(self.ollama_url, [row[1] for row in rows])
            with database.connection() as conn:
                register_vector(conn)
                with conn.cursor() as cur:
                    for row, vector in zip(rows, vectors):
                        cur.execute("UPDATE chunks SET embedding=%s WHERE id=%s", (np.array(vector, dtype=np.float32), row[0]))
        database.event(name, url, action, "agent refresh")
        return {"action": action, "url": url, "title": doc["title"], "embedded_chunks": len(rows)}

    def status(self):
        data = database.stats()
        data["embedding_model"] = EMBEDDING_MODEL
        data["generation_model"] = os.getenv("QWEN_MODEL", "qwen2.5:3b")
        data["prompt_version"] = os.getenv("PROMPT_VERSION", "v4")
        data["supervisor_prompt_version"] = os.getenv("SUPERVISOR_PROMPT_VERSION", "v3")
        data["retrieval"] = "pgvector + PostgreSQL FTS + RRF"
        data["reranker_model"] = "BAAI/bge-reranker-v2-m3" if self.reranker_enabled else None
        try:
            data["reranker_status"] = requests.get(f"{self.reranker_url}/health", timeout=2).json().get("state", "unknown") if self.reranker_enabled else "disabled"
        except requests.RequestException:
            data["reranker_status"] = "unavailable"
        try:
            models = requests.get(f"{self.ollama_url}/api/ps", timeout=5).json().get("models", [])
            matching = [m for m in models if m.get("name", "").startswith(data["generation_model"])]
            vram_bytes = sum(int(m.get("size_vram") or 0) for m in matching)
            telemetry.OLLAMA_VRAM.set(vram_bytes)
            data["runtime"] = "GPU" if vram_bytes > 0 else "CPU / no measured GPU allocation"
        except requests.RequestException:
            data["runtime"] = "Ollama status unavailable"
        return data

    def log_step(self, session_id, name, reason, duration_ms, data):
        # Keep operational metadata without retaining the user's raw chat text.
        event_data = {key: value for key, value in data.items()
                      if key not in {"query", "question", "answer", "history", "prompt"}}
        with database.connection() as conn:
            conn.execute("INSERT INTO agent_events(session_id,tool_name,reason,duration_ms,event_data) VALUES (%s,%s,%s,%s,%s::jsonb)",
                         (session_id, name, reason, duration_ms, json.dumps(event_data, ensure_ascii=False, default=str)))
        telemetry.observe_tool(name, duration_ms, "error" if "error" in data else "ok")

    def collect_metrics(self):
        with database.connection() as conn:
            for source, count in conn.execute("SELECT source,count(*) FROM documents GROUP BY source"):
                telemetry.DOCUMENTS.labels(source).set(count)
            total, embedded = conn.execute("SELECT count(*),count(embedding) FROM chunks").fetchone()
            telemetry.CHUNKS.labels("total").set(total)
            telemetry.CHUNKS.labels("embedded").set(embedded)
            for status, count in conn.execute("SELECT status,count(*) FROM crawl_events GROUP BY status"):
                telemetry.CRAWL_EVENTS.labels(status).set(count)
        telemetry.collect_cgroup()
