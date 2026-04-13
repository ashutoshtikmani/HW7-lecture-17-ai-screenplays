"""Pydantic shapes for style.json, slide JSON, premise, arc, and narration outputs."""

from __future__ import annotations

from pydantic import BaseModel, Field


class StyleProfile(BaseModel):
    """Written to repo root as style.json."""

    instructor_display_name: str = Field(
        description="Name the narrator should use on the title slide (from transcript cues).",
    )
    tone: str
    pacing: str = Field(description="How fast/slow the instructor tends to move; pauses, lists.")
    fillers: list[str] = Field(
        default_factory=list,
        description="Recurring filler words or phrases observed in the transcript.",
    )
    framing_devices: list[str] = Field(
        default_factory=list,
        description="How they introduce ideas: contrasts, questions, roadmaps, callbacks.",
    )
    sentence_rhythm_notes: str
    emphasis_patterns: str = Field(
        description="What gets stressed: definitions, warnings, examples, numbers.",
    )
    synthesis_note: str = Field(
        description="One paragraph: how to sound like this instructor when narrating slides.",
    )


class SlideDescriptionItem(BaseModel):
    slide_index: int = Field(ge=1, description="1-based slide index matching slide_NNN assets.")
    description: str = Field(min_length=5)


class SlideDescriptionDocument(BaseModel):
    project_id: str
    source_pdf: str
    slide_count: int = Field(ge=1)
    slides: list[SlideDescriptionItem]


class LecturePremise(BaseModel):
    project_id: str
    thesis: str
    scope: str
    audience: str
    learning_objectives: list[str] = Field(min_length=1)
    prerequisites: list[str] = Field(default_factory=list)
    key_takeaways: list[str] = Field(min_length=1)


class LecturePhase(BaseModel):
    name: str
    intent: str
    slide_indices: list[int] = Field(
        min_length=1,
        description="Slides covered in this phase (indices match slide_description.json).",
    )


class LectureArc(BaseModel):
    project_id: str
    flow_summary: str
    phases: list[LecturePhase] = Field(min_length=1)
    bridging_notes: list[str] = Field(default_factory=list)


class SlideNarrationItem(BaseModel):
    slide_index: int = Field(ge=1)
    description: str
    narration: str = Field(min_length=5)


class SlideNarrationDocument(BaseModel):
    project_id: str
    source_pdf: str
    slide_count: int = Field(ge=1)
    slides: list[SlideNarrationItem]


class SingleSlideDescription(BaseModel):
    description: str = Field(min_length=5)


class SingleSlideNarration(BaseModel):
    narration: str = Field(min_length=5)
