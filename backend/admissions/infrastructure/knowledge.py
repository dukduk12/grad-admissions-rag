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
from ..domain.dates import application_range, asks_application_date
from . import database
from .embedding import MODEL as EMBEDDING_MODEL, _vectors
from .scraper import Collector
from .retrieval import candidates
from . import telemetry


def source_for_school(query: str) -> str | None:
    """Resolve full English names, acronyms, and Korean aliases to one corpus source."""
    aliases = (
        (r"서울대|서울대학교|\bSNU\b|\bSeoul\s+National(?:\s+University)?\b", "snu"),
        (r"고려대|고려대학교|\bKorea\s+University\b", "korea"),
        (r"\bUNIST\b|울산과학기술원", "unist"),
    )
    return next((source for pattern, source in aliases if re.search(pattern, query, re.I)), None)


class PgKnowledge:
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
        requested_round = "first" if re.search(r"1\s*차|first round", query, re.I) else "second" if re.search(r"2\s*차|second round", query, re.I) else None
        general_eligibility = bool(re.search(r"지원\s*자격|eligibility", query, re.I)) and not re.search(r"특별전형|SK온|삼성|LG전자|special track", query, re.I)
        source = source_for_school(query)
        year_match = re.search(r"20\d{2}", query)
        year = int(year_match.group()) if year_match else None
        if source and year and asks_application_date(query):
            semester = "spring" if "전기" in query or re.search(r"spring", query, re.I) else "fall" if "후기" in query or re.search(r"fall", query, re.I) else None
            with database.connection() as conn:
                rows = conn.execute("""SELECT d.source,d.title,d.url,c.text_content,d.published_at,
                                            d.academic_year,d.collected_at,d.source_type,d.parent_url,
                                            d.admission_round,c.page_number
                                       FROM chunks c JOIN documents d ON d.id=c.document_id
                                       WHERE d.source=%s AND d.academic_year=%s
                                         AND (%s::text IS NULL OR d.semester=%s)
                                         AND (c.text_content ILIKE '%%원서%%접수%%'
                                              OR c.text_content ILIKE '%%지원서%%접수%%'
                                              OR c.text_content ILIKE '%%application window%%')
                                       ORDER BY CASE WHEN d.source_type='pdf' THEN 0 ELSE 1 END,
                                                c.page_number NULLS LAST,c.chunk_index
                                       LIMIT 200""", (source, year, semester, semester)).fetchall()
            verified = []
            seen_rounds = set()
            for row in rows:
                (row_source,title,url,snippet,published,academic_year,collected,source_type,
                 parent_url,admission_round,page_number) = row
                if requested_round and admission_round not in (requested_round, None):
                    continue
                if source == "unist" and not requested_round and admission_round not in {"first", "second"}:
                    continue
                if application_range(snippet) and admission_round not in seen_rounds:
                    verified.append(Evidence(source=row_source,title=title,url=url,snippet=snippet,score=1.0,
                                     published_at=published.isoformat() if published else None,
                                     academic_year=academic_year,collected_at=collected.isoformat() if collected else None,
                                     source_type=source_type,parent_url=parent_url,admission_round=admission_round,
                                     page_number=page_number,retrieval_method="verified_date_lookup"))
                    seen_rounds.add(admission_round)
                    if source != "unist" or requested_round or len(verified) == 2:
                        break
            if verified:
                return sorted(verified, key=lambda item: {"first": 0, "second": 1}.get(item.admission_round, 2))
        vector = np.array(_vectors(self.ollama_url, [query])[0], dtype=np.float32)
        rows = candidates(query, vector, source, year=year, count=50)
        evidence = [Evidence(source=r["source"], title=r["title"], url=r["url"],
                         snippet=r["snippet"], score=round(r["rrf"], 6),
                         published_at=r["published_at"].isoformat() if r["published_at"] else None,
                         academic_year=r["academic_year"],
                         collected_at=r["collected_at"].isoformat() if r["collected_at"] else None,
                         source_type=r["source_type"], parent_url=r["parent_url"],
                         admission_round=r["admission_round"], page_number=r["page_number"],
                         retrieval_method="hybrid_rrf", vector_score=r["vector_score"],
                         lexical_score=r["lexical_score"], rrf_score=r["rrf"])
                    for r in rows]
        if requested_round:
            evidence = [item for item in evidence if item.source_type != "pdf" or item.admission_round == requested_round]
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
        if (evidence and evidence[0].source_type == "pdf"
                and evidence[0].parent_url
                and asks_application_date(query)):
            parent = self.by_url(evidence[0].parent_url)
            if parent and parent.academic_year == year and application_range(parent.snippet):
                parent.retrieval_method = "verified_parent_notice"
                return [parent]
        return evidence[:limit]

    def live_search(self, query, limit=2):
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
                title_by_id[candidate_id[0]] = anchor.get_text(" ", strip=True)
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
        for url in links[:8]:
            title = title_by_id.get(str(notice_id(url)), "")
            if title and (re.search(r"U-WURF|OPEN-LAB|토크\s*콘서트", title, re.I)
                          or not re.search(r"입학|모집|전형|원서|신입생|admission|application", title, re.I)):
                continue
            try:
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
