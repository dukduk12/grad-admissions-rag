"""Prometheus metrics for the API, local Ollama, tools and crawl state."""

from pathlib import Path

from prometheus_client import Counter, Gauge, Histogram


CHAT_REQUESTS = Counter("admissions_chat_requests_total", "Completed chat requests", ["outcome"])
CHAT_SECONDS = Histogram("admissions_chat_seconds", "End-to-end chat latency in seconds", buckets=(0.1, 0.5, 1, 2, 5, 10, 20, 40, 80, 160, 320))
TOOL_CALLS = Counter("admissions_tool_calls_total", "Agent tool invocations", ["tool", "outcome"])
TOOL_SECONDS = Histogram("admissions_tool_seconds", "Agent tool latency in seconds", ["tool"], buckets=(0.01, 0.1, 0.5, 1, 2, 5, 10, 20, 40, 80, 160))
OLLAMA_CALLS = Counter("admissions_ollama_calls_total", "Local Ollama chat calls", ["phase", "outcome"])
OLLAMA_TOKENS = Counter("admissions_ollama_tokens_total", "Local Ollama tokens", ["phase", "kind"])
OLLAMA_SECONDS = Histogram("admissions_ollama_seconds", "Local Ollama call duration", ["phase"], buckets=(0.1, 0.5, 1, 2, 5, 10, 20, 40, 80, 160, 320))
DOCUMENTS = Gauge("admissions_documents", "Indexed documents", ["source"])
CHUNKS = Gauge("admissions_chunks", "Indexed text chunks", ["state"])
CRAWL_EVENTS = Gauge("admissions_crawl_events", "Persisted crawl events", ["status"])
CGROUP_MEMORY = Gauge("admissions_container_memory_bytes", "Backend cgroup memory use")
CGROUP_CPU = Gauge("admissions_container_cpu_seconds_total", "Backend cgroup cumulative CPU seconds")
OLLAMA_VRAM = Gauge("admissions_ollama_model_vram_bytes", "Ollama reported model VRAM allocation; zero means no measured allocation")


def observe_tool(name: str, duration_ms: int, outcome: str):
    TOOL_CALLS.labels(name, outcome).inc()
    TOOL_SECONDS.labels(name).observe(max(0, duration_ms) / 1000)


def observe_ollama(phase: str, usage: dict):
    OLLAMA_CALLS.labels(phase, "ok").inc()
    OLLAMA_TOKENS.labels(phase, "input").inc(usage.get("prompt_eval_count") or 0)
    OLLAMA_TOKENS.labels(phase, "output").inc(usage.get("eval_count") or 0)
    OLLAMA_SECONDS.labels(phase).observe((usage.get("total_duration") or 0) / 1e9)


def collect_cgroup():
    memory = Path("/sys/fs/cgroup/memory.current")
    cpu = Path("/sys/fs/cgroup/cpu.stat")
    if memory.exists():
        CGROUP_MEMORY.set(int(memory.read_text().strip()))
    elif Path("/sys/fs/cgroup/memory/memory.usage_in_bytes").exists():
        CGROUP_MEMORY.set(int(Path("/sys/fs/cgroup/memory/memory.usage_in_bytes").read_text().strip()))
    if cpu.exists():
        for line in cpu.read_text().splitlines():
            if line.startswith("usage_usec "):
                CGROUP_CPU.set(int(line.split()[1]) / 1e6)
                break
    elif Path("/sys/fs/cgroup/cpuacct/cpuacct.usage").exists():
        CGROUP_CPU.set(int(Path("/sys/fs/cgroup/cpuacct/cpuacct.usage").read_text().strip()) / 1e9)
