"""Premise.json from full slide_description.json."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic_ai import Agent

from lecture_agents.models import LecturePremise, SlideDescriptionDocument
from lecture_agents.prompts import PREMISE_SYSTEM
from lecture_agents.settings import resolve_agent_model


def write_premise_json(project_dir: Path, slide_doc: SlideDescriptionDocument) -> Path:
    model = resolve_agent_model()
    agent = Agent(model, system_prompt=PREMISE_SYSTEM, output_type=LecturePremise, output_retries=3)
    blob = (
        f"project_id (must copy exactly): {slide_doc.project_id}\n\n"
        "slide_description.json:\n"
        f"{json.dumps(slide_doc.model_dump(), indent=2, ensure_ascii=False)}\n"
    )
    result = agent.run_sync(blob)
    premise = result.output
    if premise.project_id != slide_doc.project_id:
        premise = premise.model_copy(update={"project_id": slide_doc.project_id})

    out = project_dir / "premise.json"
    out.write_text(json.dumps(premise.model_dump(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out
