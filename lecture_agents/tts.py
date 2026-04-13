"""Gemini preview TTS → per-slide MP3 (chunk + merge when text is long)."""

from __future__ import annotations

import base64
import os
import re
import subprocess
import tempfile
import time
import wave
from pathlib import Path

from google import genai
from google.genai import types

from lecture_agents.models import StyleProfile
from lecture_agents.settings import require_gemini_api_key, resolve_tts_model


def _require_ffmpeg() -> str:
    import shutil

    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("ffmpeg not found on PATH; install ffmpeg to build MP3s and video.")
    return exe


def _split_for_tts(text: str, max_chars: int = 3200) -> list[str]:
    t = text.strip()
    if len(t) <= max_chars:
        return [t]
    parts: list[str] = []
    buf: list[str] = []
    size = 0
    for para in re.split(r"\n\s*\n+", t):
        p = para.strip()
        if not p:
            continue
        if size + len(p) + 2 > max_chars and buf:
            parts.append("\n\n".join(buf))
            buf = [p]
            size = len(p)
        else:
            buf.append(p)
            size += len(p) + 2
    if buf:
        parts.append("\n\n".join(buf))
    return parts


def _pcm_to_wav_bytes(pcm: bytes, *, rate: int = 24000, channels: int = 1, sample_width: int = 2) -> bytes:
    import io

    bio = io.BytesIO()
    with wave.open(bio, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sample_width)
        wf.setframerate(rate)
        wf.writeframes(pcm)
    return bio.getvalue()


def _extract_pcm_chunks(response: object) -> list[bytes]:
    if not getattr(response, "candidates", None):
        raise RuntimeError("TTS returned no candidates (check model id, billing, and API access).")
    cand = response.candidates[0]
    content = cand.content
    chunks: list[bytes] = []
    for part in content.parts:
        inline = getattr(part, "inline_data", None)
        if inline is None:
            continue
        data = inline.data
        if isinstance(data, str):
            data = base64.b64decode(data)
        if data:
            chunks.append(data)
    if not chunks:
        raise RuntimeError("TTS response contained no inline audio data.")
    return chunks


def _tts_once(
    client: genai.Client,
    *,
    model: str,
    prompt: str,
    voice_name: str,
) -> bytes:
    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name),
                ),
            ),
        ),
    )
    parts = _extract_pcm_chunks(response)
    return b"".join(parts)


def _tts_once_with_retries(
    client: genai.Client,
    *,
    model: str,
    prompt: str,
    voice_name: str,
    max_attempts: int = 4,
) -> bytes:
    """Retry TTS on transient API / network errors so a full deck does not die mid-run."""
    last: Exception | None = None
    for attempt in range(max_attempts):
        try:
            return _tts_once(client, model=model, prompt=prompt, voice_name=voice_name)
        except Exception as e:
            last = e
            if attempt == max_attempts - 1:
                break
            delay = 2.0 * (2**attempt)
            time.sleep(min(delay, 30.0))
    raise RuntimeError(f"TTS failed after {max_attempts} attempts: {last}") from last


def synthesize_narration_to_mp3(
    narration: str,
    out_mp3: Path,
    *,
    style: StyleProfile,
    voice_name: str | None = None,
) -> None:
    """
    Merge chunked Gemini TTS responses into one MP3 per slide.
    """
    voice = (voice_name or os.environ.get("LECTURE_TTS_VOICE", "Kore")).strip() or "Kore"
    model = resolve_tts_model()
    client = genai.Client(api_key=require_gemini_api_key())
    ffmpeg = _require_ffmpeg()

    style_header = (
        "You are generating single-speaker lecture audio.\n"
        "Match the delivery described below, then read the narration faithfully.\n\n"
        "STYLE BRIEF (from instructor transcript analysis):\n"
        f"{style.synthesis_note}\n\n"
        "TONE / PACING NOTES:\n"
        f"- Tone: {style.tone}\n"
        f"- Pacing: {style.pacing}\n"
        f"- Sentence rhythm: {style.sentence_rhythm_notes}\n\n"
        "NARRATION (read aloud as one coherent slide voice-over):\n"
    )

    chunks = _split_for_tts(narration)
    wav_paths: list[Path] = []
    with tempfile.TemporaryDirectory(prefix="lecture_tts_") as td:
        td_path = Path(td)
        for i, chunk in enumerate(chunks, start=1):
            prompt = style_header + chunk
            pcm = _tts_once_with_retries(client, model=model, prompt=prompt, voice_name=voice)
            wav_bytes = _pcm_to_wav_bytes(pcm)
            wav_path = td_path / f"chunk_{i:03d}.wav"
            wav_path.write_bytes(wav_bytes)
            wav_paths.append(wav_path)

        if len(wav_paths) == 1:
            src_wav = wav_paths[0]
        else:
            list_path = td_path / "wav_list.txt"
            list_path.write_text(
                "\n".join(f"file '{p.as_posix()}'" for p in wav_paths) + "\n",
                encoding="utf-8",
            )
            merged = td_path / "merged.wav"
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
                        list_path.as_posix(),
                        "-c",
                        "copy",
                        merged.as_posix(),
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                )
            except subprocess.CalledProcessError as e:
                raise RuntimeError(f"ffmpeg wav concat failed: {e.stderr}") from e
            src_wav = merged

        out_mp3.parent.mkdir(parents=True, exist_ok=True)
        try:
            subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-i",
                    src_wav.as_posix(),
                    "-codec:a",
                    "libmp3lame",
                    "-q:a",
                    "2",
                    out_mp3.as_posix(),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
        except subprocess.CalledProcessError as e:
            raise RuntimeError(f"ffmpeg mp3 encode failed: {e.stderr}") from e
