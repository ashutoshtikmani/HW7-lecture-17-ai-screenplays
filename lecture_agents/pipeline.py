"""Orchestrates the full lecture PDF → narrated MP4 pipeline."""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from tqdm import tqdm

from lecture_agents.arc_agent import write_arc_json
from lecture_agents.models import LectureArc, LecturePremise, StyleProfile
from lecture_agents.narration_agent import run_narrations
from lecture_agents.pdf_rasterize import rasterize_pdf_to_pngs
from lecture_agents.premise_agent import write_premise_json
from lecture_agents.slide_description_agent import run_slide_descriptions
from lecture_agents.style_agent import write_style_json
from lecture_agents.tts import synthesize_narration_to_mp3
from lecture_agents.video_assembly import build_slide_segment, concat_segments


def _require_ffmpeg_path() -> None:
    """Fail fast before long LLM steps; TTS and video both need ffmpeg."""
    if not shutil.which("ffmpeg"):
        raise RuntimeError(
            "ffmpeg is not on PATH. Install it and ensure this shell can find it "
            "(required for MP3 encoding and video). On macOS with Homebrew:\n"
            "  brew install ffmpeg\n"
            "  eval \"$(/opt/homebrew/bin/brew shellenv)\"\n"
            "Then open a new terminal tab or re-run from the same shell."
        )


@dataclass
class PipelineConfig:
    repo_root: Path
    pdf_path: Path
    transcript_path: Path
    project_dir: Path | None = None
    skip_style: bool = False


def _ensure_project_dirs(project_dir: Path) -> tuple[Path, Path]:
    slides = project_dir / "slide_images"
    audio = project_dir / "audio"
    slides.mkdir(parents=True, exist_ok=True)
    audio.mkdir(parents=True, exist_ok=True)
    (slides / ".gitkeep").touch(exist_ok=True)
    (audio / ".gitkeep").touch(exist_ok=True)
    return slides, audio


def _load_style(repo_root: Path) -> StyleProfile:
    path = repo_root / "style.json"
    if not path.is_file():
        raise FileNotFoundError(f"Missing style.json at {path} (run style step first).")
    return StyleProfile.model_validate_json(path.read_text(encoding="utf-8"))


def run_pipeline(cfg: PipelineConfig) -> Path:
    repo_root = cfg.repo_root.resolve()
    pdf_path = cfg.pdf_path.resolve()
    if not pdf_path.is_file():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    _require_ffmpeg_path()

    transcript_path = cfg.transcript_path.resolve()
    if not cfg.skip_style:
        if not transcript_path.is_file():
            raise FileNotFoundError(f"Transcript not found: {transcript_path}")
        print(f"[style] Reading transcript → style.json ({transcript_path.name})")
        style_path = write_style_json(transcript_path, repo_root)
        print(f"[style] Wrote {style_path}")
    style = _load_style(repo_root)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    project_dir = (cfg.project_dir or (repo_root / "projects" / f"project_{stamp}")).resolve()
    project_dir.mkdir(parents=True, exist_ok=True)
    project_id = project_dir.name
    pdf_basename = pdf_path.name

    slide_images, audio_dir = _ensure_project_dirs(project_dir)
    meta = {
        "project_id": project_id,
        "source_pdf": pdf_basename,
        "pdf_path": pdf_path.as_posix(),
    }
    (project_dir / "pipeline_meta.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    print(f"[raster] {pdf_path.name} → {slide_images} (PyMuPDF)")
    slide_count = rasterize_pdf_to_pngs(pdf_path, slide_images)
    print(f"[raster] {slide_count} slide PNGs")

    print("[slides] Describing slides (multimodal, prior-description chaining)")
    slide_doc = run_slide_descriptions(
        project_id=project_id,
        project_dir=project_dir,
        pdf_basename=pdf_basename,
        slide_images_dir=slide_images,
        slide_count=slide_count,
    )
    print(f"[slides] Wrote {project_dir / 'slide_description.json'}")

    premise_path = project_dir / "premise.json"
    if premise_path.is_file():
        print("[premise] premise.json already present — skipping regeneration")
        premise = LecturePremise.model_validate_json(premise_path.read_text(encoding="utf-8"))
    else:
        print("[premise] premise.json")
        write_premise_json(project_dir, slide_doc)
        premise = LecturePremise.model_validate_json(premise_path.read_text(encoding="utf-8"))

    arc_path = project_dir / "arc.json"
    if arc_path.is_file():
        print("[arc] arc.json already present — skipping regeneration")
        arc = LectureArc.model_validate_json(arc_path.read_text(encoding="utf-8"))
    else:
        print("[arc] arc.json")
        write_arc_json(project_dir, premise, slide_doc)
        arc = LectureArc.model_validate_json(arc_path.read_text(encoding="utf-8"))

    print("[narration] slide_description_narration.json")
    narr_doc = run_narrations(
        project_dir=project_dir,
        project_id=project_id,
        pdf_basename=pdf_basename,
        style=style,
        premise=premise,
        arc=arc,
        slide_doc=slide_doc,
        slide_images_dir=slide_images,
    )
    print(f"[narration] Wrote {project_dir / 'slide_description_narration.json'}")

    print("[audio] Gemini TTS → audio/slide_NNN.mp3 (several minutes for a full deck)")
    ordered_slides = sorted(narr_doc.slides, key=lambda s: s.slide_index)
    for item in tqdm(ordered_slides, desc="TTS", unit="slide"):
        out_mp3 = audio_dir / f"slide_{item.slide_index:03d}.mp3"
        if out_mp3.is_file() and out_mp3.stat().st_size > 0:
            continue
        synthesize_narration_to_mp3(item.narration, out_mp3, style=style)

    print("[video] Building per-slide segments + final concat")
    ffmpeg_segments_dir = project_dir / "segments"
    ffmpeg_segments_dir.mkdir(parents=True, exist_ok=True)
    for stale in ffmpeg_segments_dir.glob("seg_*.mp4"):
        stale.unlink(missing_ok=True)
    segment_paths: list[Path] = []
    for item in tqdm(ordered_slides, desc="Video", unit="slide"):
        png = slide_images / f"slide_{item.slide_index:03d}.png"
        mp3 = audio_dir / f"slide_{item.slide_index:03d}.mp3"
        seg = ffmpeg_segments_dir / f"seg_{item.slide_index:03d}.mp4"
        if not png.is_file() or not mp3.is_file():
            raise FileNotFoundError(f"Missing assets for slide {item.slide_index}: {png}, {mp3}")
        build_slide_segment(png_path=png, mp3_path=mp3, out_mp4=seg)
        segment_paths.append(seg)

    final_name = pdf_path.with_suffix(".mp4").name
    final_out = pdf_path.parent / final_name
    concat_segments(segment_paths, final_out)
    if not final_out.is_file():
        raise RuntimeError(f"Expected final video at {final_out} but file is missing after concat.")
    size = final_out.stat().st_size
    if size < 2048:
        raise RuntimeError(
            f"Final video at {final_out} is suspiciously small ({size} bytes); concat may have failed."
        )
    print(f"[video] Wrote {final_out} ({size / (1024 * 1024):.2f} MiB)")
    print(
        "Pipeline finished successfully: style + project JSON + (if not skipped) raster + "
        "TTS MP3s + final MP4."
    )
    return final_out
