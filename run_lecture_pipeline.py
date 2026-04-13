"""Entry point for the Lecture 17 agentic pipeline (PDF → JSON → TTS → MP4).

Run from the repository root::

    python run_lecture_pipeline.py --help
    python run_lecture_pipeline.py \\
        --pdf Lecture_17_AI_screenplays.pdf \\
        --transcript MGT575_Lecture_11_Section_2_Captions_English_US.txt

Environment:
    GEMINI_API_KEY (or GOOGLE_API_KEY) in ``.env`` at repo root.

Optional:
    LECTURE_AGENT_MODEL   pydantic-ai model id (default: google-gla:gemini-2.5-flash)
    LECTURE_TTS_MODEL     Gemini TTS model id (default: gemini-2.5-flash-preview-tts)
    LECTURE_TTS_VOICE     Prebuilt voice name (default: Kore)

System dependencies:
    ffmpeg (must be on PATH)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from lecture_agents.pipeline import PipelineConfig, run_pipeline


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Lecture pipeline: transcript→style.json; PDF→slides→premise→arc→narration→audio→mp4.",
    )
    parser.add_argument(
        "--pdf",
        type=Path,
        default=Path("Lecture_17_AI_screenplays.pdf"),
        help="Path to the slide deck PDF (default: ./Lecture_17_AI_screenplays.pdf).",
    )
    parser.add_argument(
        "--transcript",
        type=Path,
        default=Path("MGT575_Lecture_11_Section_2_Captions_English_US.txt"),
        help=(
            "Plain-text instructor captions for the **style agent only** (rubric: linked "
            "“Lecture 11 Section 2” English captions). This is separate from the Lecture 17 PDF; "
            "default file is the in-repo copy of that captions export."
        ),
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=Path.cwd(),
        help="Repository root (default: current working directory).",
    )
    parser.add_argument(
        "--project-dir",
        type=Path,
        default=None,
        help="Optional existing projects/project_* folder to resume incremental JSON/audio/video.",
    )
    parser.add_argument(
        "--skip-style",
        action="store_true",
        help="Skip transcript→style.json (expects style.json already at repo root).",
    )
    args = parser.parse_args(argv)

    cfg = PipelineConfig(
        repo_root=args.repo_root,
        pdf_path=args.pdf,
        transcript_path=args.transcript,
        project_dir=args.project_dir,
        skip_style=args.skip_style,
    )
    try:
        out = run_pipeline(cfg)
    except (FileNotFoundError, ValueError, RuntimeError) as e:
        print(f"error: {e}", file=sys.stderr)
        raise SystemExit(1) from e
    print(f"Done: {out}")


if __name__ == "__main__":
    main(sys.argv[1:])
