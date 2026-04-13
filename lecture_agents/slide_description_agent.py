"""Multimodal slide description pass with prior-description chaining."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic_ai import Agent
from pydantic_ai.messages import BinaryContent

from lecture_agents.models import SingleSlideDescription, SlideDescriptionDocument, SlideDescriptionItem
from lecture_agents.prompts import SLIDE_DESCRIPTION_SYSTEM
from lecture_agents.settings import resolve_agent_model


def _save(path: Path, doc: SlideDescriptionDocument) -> None:
    path.write_text(json.dumps(doc.model_dump(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _load_existing_slides(path: Path, slide_count: int) -> list[SlideDescriptionItem]:
    if not path.is_file():
        return []
    prior = SlideDescriptionDocument.model_validate_json(path.read_text(encoding="utf-8"))
    if prior.slide_count != slide_count:
        raise ValueError(
            f"slide_description.json has slide_count={prior.slide_count} but PDF has {slide_count} slides. "
            "Delete slide_description.json to regenerate."
        )
    slides = sorted(prior.slides, key=lambda s: s.slide_index)
    for i, s in enumerate(slides, start=1):
        if s.slide_index != i:
            raise ValueError(
                "slide_description.json is not a strict 1..N sequence without gaps. "
                f"Expected slide_index {i}, found {s.slide_index}. Delete the file to restart."
            )
    return slides


def run_slide_descriptions(
    *,
    project_id: str,
    project_dir: Path,
    pdf_basename: str,
    slide_images_dir: Path,
    slide_count: int,
) -> SlideDescriptionDocument:
    out_path = project_dir / "slide_description.json"
    slides = _load_existing_slides(out_path, slide_count)
    if len(slides) == slide_count:
        return SlideDescriptionDocument(
            project_id=project_id,
            source_pdf=pdf_basename,
            slide_count=slide_count,
            slides=slides,
        )

    model = resolve_agent_model()
    agent = Agent(
        model,
        system_prompt=SLIDE_DESCRIPTION_SYSTEM,
        output_type=SingleSlideDescription,
        output_retries=3,
    )

    next_index = len(slides) + 1

    for idx in range(next_index, slide_count + 1):
        img_path = slide_images_dir / f"slide_{idx:03d}.png"
        if not img_path.is_file():
            raise FileNotFoundError(f"Missing raster slide: {img_path}")
        png_bytes = img_path.read_bytes()

        prior_payload = [s.model_dump() for s in slides]
        text_blob = (
            f"project_id: {project_id}\n"
            f"slide_index: {idx}\n"
            f"slide_count_total: {slide_count}\n"
            f"source_pdf: {pdf_basename}\n\n"
            "PRIOR_SLIDE_DESCRIPTIONS_JSON (all slides before this one; may be empty):\n"
            f"{json.dumps(prior_payload, indent=2, ensure_ascii=False)}\n\n"
            "Describe ONLY the current slide image attached as PNG."
        )

        parts: list[str | BinaryContent] = [text_blob, BinaryContent(data=png_bytes, media_type="image/png")]
        result = agent.run_sync(parts)
        desc = result.output.description.strip()
        slides.append(SlideDescriptionItem(slide_index=idx, description=desc))
        doc = SlideDescriptionDocument(
            project_id=project_id,
            source_pdf=pdf_basename,
            slide_count=slide_count,
            slides=list(slides),
        )
        _save(out_path, doc)

    return SlideDescriptionDocument.model_validate_json(out_path.read_text(encoding="utf-8"))
