"""Arc.json from premise + slide descriptions."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic_ai import Agent

from lecture_agents.models import LectureArc, LecturePremise, SlideDescriptionDocument
from lecture_agents.prompts import ARC_SYSTEM
from lecture_agents.settings import resolve_agent_model


def write_arc_json(
    project_dir: Path,
    premise: LecturePremise,
    slide_doc: SlideDescriptionDocument,
) -> Path:
    model = resolve_agent_model()
    agent = Agent(model, system_prompt=ARC_SYSTEM, output_type=LectureArc, output_retries=3)
    blob = (
        f"project_id (must copy exactly): {premise.project_id}\n\n"
        "premise.json:\n"
        f"{json.dumps(premise.model_dump(), indent=2, ensure_ascii=False)}\n\n"
        "slide_description.json:\n"
        f"{json.dumps(slide_doc.model_dump(), indent=2, ensure_ascii=False)}\n"
    )
    result = agent.run_sync(blob)
    arc = result.output
    if arc.project_id != premise.project_id:
        arc = arc.model_copy(update={"project_id": premise.project_id})

    out = project_dir / "arc.json"
    out.write_text(json.dumps(arc.model_dump(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out
