"""Mux still PNG + MP3 per slide, then concat segments with ffmpeg (-shortest per segment)."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path


def _require_ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("ffmpeg not found on PATH; install ffmpeg to assemble video.")
    return exe


def build_slide_segment(
    *,
    png_path: Path,
    mp3_path: Path,
    out_mp4: Path,
    ffmpeg: str | None = None,
) -> None:
    ffmpeg = ffmpeg or _require_ffmpeg()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    # -shortest: duration tracks audio; still image loops until audio ends (no long silent tail).
    try:
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-loop",
                "1",
                "-i",
                png_path.as_posix(),
                "-i",
                mp3_path.as_posix(),
                "-c:v",
                "libx264",
                "-tune",
                "stillimage",
                "-c:a",
                "aac",
                "-pix_fmt",
                "yuv420p",
                "-shortest",
                out_mp4.as_posix(),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"ffmpeg segment failed: {e.stderr}") from e


@contextmanager
def _concat_list_file(segment_paths: list[Path]):
    tmp = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8")
    path = Path(tmp.name)
    try:
        for p in segment_paths:
            tmp.write(f"file '{p.resolve().as_posix()}'\n")
        tmp.close()
        yield path
    finally:
        path.unlink(missing_ok=True)


def concat_segments(segment_paths: list[Path], out_mp4: Path, *, ffmpeg: str | None = None) -> None:
    ffmpeg = ffmpeg or _require_ffmpeg()
    if not segment_paths:
        raise ValueError("No segments to concatenate.")
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    with _concat_list_file(segment_paths) as list_file:
        try:
            subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    list_file.as_posix(),
                    "-c",
                    "copy",
                    out_mp4.as_posix(),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
        except subprocess.CalledProcessError as e:
            raise RuntimeError(f"ffmpeg final concat failed: {e.stderr}") from e
