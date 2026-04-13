# Lecture 17 — AI screenplays pipeline (assignment)

This repository implements a **multi-stage, agentic pipeline** that turns a **PDF slide deck** into a **single narrated MP4**: one still image per slide, synchronized audio per slide, concatenated with `ffmpeg`.

> **Course submission note:** Do **not** commit generated `*.png`, `*.mp3`, or `*.mp4` files. They are listed in `.gitignore`. Place the deck **`Lecture_17_AI_screenplays.pdf`** in the repository root before you run the grader’s command (the PDF is part of the required layout, but it is not included in this template clone).

> **Before pushing to GitHub:** Never commit **`.env`** or any file containing **`GEMINI_API_KEY`**. If a key was ever pasted into a scratch file, **delete that file** and **rotate the key** in Google AI Studio, then put the new key only in local `.env`. Use `git status` and review `git diff --staged` before `git push`.

---

## What gets produced

| Stage | Output |
|------|--------|
| Style agent | `style.json` at repo root (from the **Lecture 11 Section 2** captions transcript—see below) |
| Rasterize | `projects/project_YYYYMMDD_HHMMSS/slide_images/slide_NNN.png` |
| Slide description agent | `slide_description.json` (multimodal; **prior descriptions chained**) |
| Premise agent | `premise.json` |
| Arc agent | `arc.json` |
| Narration agent | `slide_description_narration.json` (narration + paired descriptions; **slide 1** is a title-slide intro) |
| Audio (Gemini TTS) | `audio/slide_NNN.mp3` |
| Video assembly | `<pdf-basename>.mp4` next to the PDF (e.g. `Lecture_17_AI_screenplays.mp4`) |

Each run creates a fresh folder `projects/project_<local timestamp>/` unless you pass `--project-dir` to resume.

---

## Requirements

- **Python 3.11+** (3.12+ recommended; tested with the versions in `requirements.txt`)
- **Google Gemini API key** (`GEMINI_API_KEY` or `GOOGLE_API_KEY` in `.env`)
- **`ffmpeg`** on your `PATH` (for MP3 mux + final concat)

Install Python dependencies from the **repo root**:

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Copy `.env.example` → `.env` and paste your key.

---

## Transcript input (style agent) — rubric alignment

The grading rubric’s **Style file** row says the agent must take the instructor’s **caption/transcript file** specifically as the linked **“Lecture 11 Section 2”** captions. That is **not** the same artifact as the **Lecture 17** slide PDF: the PDF supplies slide visuals and downstream JSON; the **L11 Section 2 captions** supply **how the instructor actually talks**, which `style.json` is meant to capture for the narration/TTS step.

**In this repo (default):**

- File: `MGT575_Lecture_11_Section_2_Captions_English_US.txt`  
- Source (course-hosted plain text):  
  https://zlisto.github.io/genAI_social_media/slides_pdf/MGT%20575%2001-02%20(SP26)_%20%20Generative%20AI%20and%20Social%20Media%20Lecture%2011%20Section%202_Captions_English%20(United%20States).txt  

To refresh from that URL (overwrite the default file):

```bash
curl -L "https://zlisto.github.io/genAI_social_media/slides_pdf/MGT%20575%2001-02%20(SP26)_%20%20Generative%20AI%20and%20Social%20Media%20Lecture%2011%20Section%202_Captions_English%20(United%20States).txt" \
  -o "MGT575_Lecture_11_Section_2_Captions_English_US.txt"
```

Use `--transcript /path/to/other.txt` only if the grader or your instructor specifies a different captions file; the style agent always reads **whatever path you pass** as the sole basis for `style.json`.

---

## Run the pipeline

From the repo root (same folder as `requirements.txt`):

```bash
python run_lecture_pipeline.py \
  --pdf Lecture_17_AI_screenplays.pdf \
  --transcript MGT575_Lecture_11_Section_2_Captions_English_US.txt
```

Help:

```bash
python run_lecture_pipeline.py --help
```

### Resume / partial runs

Long decks call the API many times. The pipeline **writes JSON incrementally**:

- `slide_description.json` saves after **each** slide description.
- `slide_description_narration.json` saves after **each** narration.
- `audio/slide_NNN.mp3` skips a slide if the MP3 already exists and is non-empty.

To resume in the same folder:

```bash
python run_lecture_pipeline.py \
  --pdf Lecture_17_AI_screenplays.pdf \
  --transcript MGT575_Lecture_11_Section_2_Captions_English_US.txt \
  --project-dir projects/project_20260412_153000 \
  --skip-style
```

`--skip-style` expects `style.json` to already exist at the repo root.

### If the run “stops” after narration (no MP3 / no MP4)

The long steps are **TTS (~minutes)** then **video (~minutes)**. Common causes if those never appear:

- **Terminal closed or session ended** before TTS finished (incremental JSON is still saved; audio is not).
- **`ffmpeg` not on `PATH`** in that terminal. The pipeline now checks **`ffmpeg` immediately after validating the PDF**, so you get a clear error **before** spending time on slide agents. Fix with `eval "$(/opt/homebrew/bin/brew shellenv)"` or a new terminal tab, then re-run.

**Resume** in the same project folder (skip regenerating `style.json`):

```bash
python run_lecture_pipeline.py \
  --project-dir projects/project_YYYYMMDD_HHMMSS \
  --skip-style
```

Replace the folder name with your actual `projects/project_*` directory.

---

## Optional environment variables

| Variable | Purpose |
|----------|---------|
| `LECTURE_AGENT_MODEL` | pydantic-ai model id for text + vision agents (default `google-gla:gemini-2.5-flash`) |
| `LECTURE_TTS_MODEL` | Gemini TTS model id (default `gemini-2.5-flash-preview-tts`) |
| `LECTURE_TTS_VOICE` | Prebuilt Gemini TTS voice name (default `Kore`) |

---

## Implementation map

- `run_lecture_pipeline.py` — CLI entrypoint
- `lecture_agents/` — agents + PDF rasterize + TTS + ffmpeg assembly
- `lecture_agents/pipeline.py` — orchestrates stages in order

---

## License / course use

Built for a classroom assignment; adjust for your syllabus as needed.
