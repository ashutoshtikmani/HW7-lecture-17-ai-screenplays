"""Multimodal narration with style/premise/arc context and prior narration chaining."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic_ai import Agent
from pydantic_ai.messages import BinaryContent

from lecture_agents.models import (
    LectureArc,
    LecturePremise,
    SingleSlideNarration,
    SlideDescriptionDocument,
    SlideNarrationDocument,
    SlideNarrationItem,
    StyleProfile,
)
from lecture_agents.prompts import NARRATION_SYSTEM
from lecture_agents.settings import resolve_agent_model


def _save(path: Path, doc: SlideNarrationDocument) -> None:
    path.write_text(json.dumps(doc.model_dump(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _load_existing_items(path: Path, slide_count: int) -> list[SlideNarrationItem]:
    if not path.is_file():
        return []
    prior = SlideNarrationDocument.model_validate_json(path.read_text(encoding="utf-8"))
    if prior.slide_count != slide_count:
        raise ValueError(
            f"slide_description_narration.json has slide_count={prior.slide_count} but deck has {slide_count}. "
            "Delete the narration JSON to regenerate."
        )
    items = sorted(prior.slides, key=lambda s: s.slide_index)
    for i, s in enumerate(items, start=1):
        if s.slide_index != i:
            raise ValueError(
                "slide_description_narration.json is not a strict 1..N sequence without gaps. "
                f"Expected slide_index {i}, found {s.slide_index}. Delete the file to restart."
            )
    return items


def run_narrations(
    *,
    project_dir: Path,
    project_id: str,
    pdf_basename: str,
    style: StyleProfile,
    premise: LecturePremise,
    arc: LectureArc,
    slide_doc: SlideDescriptionDocument,
    slide_images_dir: Path,
) -> SlideNarrationDocument:
    out_path = project_dir / "slide_description_narration.json"
    slide_count = slide_doc.slide_count
    by_index = {s.slide_index: s.description for s in slide_doc.slides}
    if len(by_index) != slide_count:
        raise ValueError("slide_description.json must include every slide_index 1..N once.")

    items = _load_existing_items(out_path, slide_count)
    if len(items) == slide_count:
        return SlideNarrationDocument(
            project_id=project_id,
            source_pdf=pdf_basename,
            slide_count=slide_count,
            slides=items,
        )

    model = resolve_agent_model()
    agent = Agent(
        model,
        system_prompt=NARRATION_SYSTEM,
        output_type=SingleSlideNarration,
        output_retries=3,
    )

    next_index = len(items) + 1

    style_json = json.dumps(style.model_dump(), indent=2, ensure_ascii=False)
    premise_json = json.dumps(premise.model_dump(), indent=2, ensure_ascii=False)
    arc_json = json.dumps(arc.model_dump(), indent=2, ensure_ascii=False)
    slide_full_json = json.dumps(slide_doc.model_dump(), indent=2, ensure_ascii=False)

    for idx in range(next_index, slide_count + 1):
        desc = by_index[idx]
        img_path = slide_images_dir / f"slide_{idx:03d}.png"
        png_bytes = img_path.read_bytes()

        prior_narr = [
            {"slide_index": s.slide_index, "description": s.description, "narration": s.narration}
            for s in items
        ]

        text_blob = (
            f"project_id: {project_id}\n"
            f"slide_index: {idx}\n"
            f"slide_count_total: {slide_count}\n"
            f"source_pdf: {pdf_basename}\n"
            f"is_title_slide: {'true' if idx == 1 else 'false'}\n"
            f"instructor_display_name (from style.json): {style.instructor_display_name}\n\n"
            "style.json:\n"
            f"{style_json}\n\n"
            "premise.json:\n"
            f"{premise_json}\n\n"
            "arc.json:\n"
            f"{arc_json}\n\n"
            "slide_description.json (full deck for cross-slide consistency):\n"
            f"{slide_full_json}\n\n"
            "CURRENT_SLIDE_DESCRIPTION (this slide only):\n"
            f"{json.dumps({'slide_index': idx, 'description': desc}, ensure_ascii=False)}\n\n"
            "PRIOR_SLIDE_NARRATIONS_JSON (slides before this one; empty on slide 1):\n"
            f"{json.dumps(prior_narr, indent=2, ensure_ascii=False)}\n\n"
            "Return narration for THIS slide only. Attached: current slide PNG."
        )

        parts: list[str | BinaryContent] = [text_blob, BinaryContent(data=png_bytes, media_type="image/png")]
        result = agent.run_sync(parts)
        narration = result.output.narration.strip()
        items.append(SlideNarrationItem(slide_index=idx, description=desc, narration=narration))
        doc = SlideNarrationDocument(
            project_id=project_id,
            source_pdf=pdf_basename,
            slide_count=slide_count,
            slides=list(items),
        )
        _save(out_path, doc)

    return SlideNarrationDocument.model_validate_json(out_path.read_text(encoding="utf-8"))
