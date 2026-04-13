"""Build style.json from the instructor captions transcript (rubric: Lecture 11 Section 2)."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic_ai import Agent

from lecture_agents.models import StyleProfile
from lecture_agents.prompts import STYLE_SYSTEM
from lecture_agents.settings import resolve_agent_model


def write_style_json(transcript_path: Path, repo_root: Path) -> Path:
    transcript_path = transcript_path.resolve()
    text = transcript_path.read_text(encoding="utf-8", errors="replace").strip()
    if not text:
        raise ValueError(f"Transcript is empty: {transcript_path}")

    model = resolve_agent_model()
    agent = Agent(model, system_prompt=STYLE_SYSTEM, output_type=StyleProfile)
    blob = (
        f"TRANSCRIPT_FILE: {transcript_path.name}\n\n"
        "TRANSCRIPT:\n"
        f"{text}\n"
    )
    result = agent.run_sync(blob)
    profile = result.output

    out = repo_root.resolve() / "style.json"
    out.write_text(json.dumps(profile.model_dump(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out
