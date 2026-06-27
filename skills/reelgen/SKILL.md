---
name: reelgen
description: Turn a long video (conference talk, webinar, course lesson, screen-share, podcast) into short branded vertical reels or YouTube Shorts. Use when the user wants to clip a long video into Shorts/Reels, make short-form clips from a talk, add karaoke captions, remove pauses, or generate covers and thumbnails for clips. Triggers on "make reels", "shorts from this video", "clip this talk", "turn this video into shorts".
---

# reelgen

Turn one long video into several complete, branded vertical clips. Built for slide and
screen-share content (talks, webinars, courses, demos), where face-tracking tools fail.

Scripts are in `${CLAUDE_PLUGIN_ROOT}/scripts`. Style lives in `scripts/brand.json`
(logo, accent color, layout, silence and end-card settings). Run inside the folder that
holds the video so outputs land beside it. One folder per long video keeps things clean.

## Pipeline

1. Transcribe to word level:
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/transcribe.py" VIDEO`
   Produces `<base>.words.srt` (karaoke + pause-aware cuts) and `<base>.transcript.txt`.

2. Rank moments. Read the transcript and pick the best 40-55s segments. Rules:
   - Each clip is a complete thought: clean start, finished ending.
   - Fluent only; skip stumbles and cross-talk.
   - Set `start`/`end` on exact word boundaries from `words.srt` so nothing is cut mid-word.

3. Write `clips.json` (list of objects):
   `id, start, end, score, title, ig_caption, hashtags, cover_title, cover_sub, cover_prompt`.
   `title` and `cover_title` use `*word*` to color a word in the brand accent.
   Show the user a table and get approval before rendering.

4. Covers + thumbnail (needs `OPENAI_API_KEY` in env or a `.env` in the working dir):
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/covers.py" --clips clips.json --outdir reels --quality medium`
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/thumbnail.py" --title "..." --subtitle "..." --prompt "..." --out thumbnail.png --size 16:9 --quality high`

5. Render:
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/reelgen.py" --video VIDEO --words <base>.words.srt --clips clips.json --outdir reels`

## What each reel contains
- 9:16, 1080x1920, H.264.
- Slide centered, blurred fill behind it (no black bars).
- Top hook title, word-by-word karaoke captions, logo + handle.
- Silent pauses removed (jump-cut on `silencedetect`), so the speech is tight.
- The clip's own cover as a 3s end card with a "Watch full video on YouTube" bar.

## Output
`reels/reel_NN.mp4`, `reels/covers/cover_NN.png`, `reels/manifest.json`
(timecodes, captions, hashtags), and `thumbnail.png`.

## Prerequisites
`ffmpeg`, `whisper-cli` (whisper.cpp) with a ggml model, `python3` + Pillow,
and `OPENAI_API_KEY` for covers/thumbnail. See the plugin README for setup.

## Tuning (scripts/brand.json)
- `silence_db` / `min_silence`: how aggressively pauses are cut.
- `outro_sec`: end-card length.
- `layout`: slide position, caption size, title size.
- `accent`, `logo`, `handle`: brand.
