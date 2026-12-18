from dataclasses import asdict, dataclass
from typing import Any, Protocol


@dataclass
class Evidence:
    source: str
    title: str
    url: str
    snippet: str
    score: float
    published_at: str | None = None
    academic_year: int | None = None
    collected_at: str | None = None
    source_type: str = "html"
    parent_url: str | None = None
    admission_round: str | None = None
    page_number: int | None = None
    retrieval_method: str | None = None
    vector_score: float | None = None
    lexical_score: float | None = None
    rrf_score: float | None = None
    rerank_score: float | None = None
    ranking_bonus: float | None = None
    prompt_excerpt: str | None = None
    chunk_id: int | None = None
    chunk_index: int | None = None
    context_indices: tuple[int, ...] = ()
    context_pages: tuple[int, ...] = ()
    context_text: str | None = None

    def json(self) -> dict[str, Any]:
        return asdict(self)


class KnowledgePort(Protocol):
    def checklist_pages(self, school: str, year: int, rounds: set[str]) -> list[Evidence]: ...
    def checklist(self, kind: str) -> tuple[Evidence, bool]: ...
    def university_profiles(self, schools: list[str], category: str, campus: str) -> list[tuple]: ...
    def search(self, query: str, limit: int = 5) -> list[Evidence]: ...
    def live_search(self, query: str, limit: int = 2, *, fallback: bool = False) -> list[Evidence]: ...
    def program_rows(self, school, year, term, number, degree) -> list[tuple]: ...
    def directory(self, school: str, refresh: bool = False) -> tuple: ...
    def lab_notices(self, school: str, rows: list[dict]) -> list[tuple]: ...
    def by_url(self, url: str) -> Evidence | None: ...
    def refresh(self, url: str) -> dict[str, Any]: ...
    def status(self) -> dict[str, Any]: ...
    def log_step(self, session_id: str, name: str, reason: str, duration_ms: int, data: dict[str, Any]) -> None: ...


class ModelPort(Protocol):
    model_name: str
    def choose(self, question: str, history: list[dict[str, str]]) -> tuple[str, dict[str, Any], str, dict[str, Any]]: ...
    def answer(self, question: str, history: list[dict[str, str]], evidence: list[Evidence]) -> tuple[str, dict[str, Any]]: ...
