"""Read versioned prompts and the committed, reproducible evaluation summary."""

import json
import os
import re
from pathlib import Path


PROMPTS = Path("backend/config/prompts")
REPORT = Path(os.getenv("EVALUATION_REPORT", "evaluation/dashboard.json"))


def dashboard():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    versions = sorted(path.name for path in PROMPTS.iterdir()
                      if path.is_dir() and re.fullmatch(r"v\d+", path.name))
    report["prompt_versions"] = versions
    report["active_prompt_version"] = os.getenv("PROMPT_VERSION", "v4")
    report["supervisor_prompt_version"] = os.getenv("SUPERVISOR_PROMPT_VERSION", "v1")
    return report


def prompt(version, name="answer.md"):
    if not re.fullmatch(r"v\d+", version) or name not in {"answer.md", "router.md", "eligibility.md", "degree_mapping.md", "notice_list.md", "supervisor.md"}:
        raise ValueError("Unknown prompt file")
    target = PROMPTS / ("supervisor" if name == "supervisor.md" else "") / version / name
    if not target.is_file():
        raise FileNotFoundError(target)
    return {"version": version, "name": name, "content": target.read_text(encoding="utf-8")}
