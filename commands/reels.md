---
description: Create branded vertical reels from a long video (transcribe, rank moments, render).
argument-hint: <path/to/video.mov> [how-many]
---

You are running the reelgen pipeline on the video the user gave: `$1`
(If `$1` is empty, ask the user for the path to the video.)

How many reels to aim for: `$2` (default to 12 if not given).

Scripts live in `${CLAUDE_PLUGIN_ROOT}/scripts`. Brand/style config is
`${CLAUDE_PLUGIN_ROOT}/scripts/brand.json` (edit it to change colors, logo, layout,
silence and outro settings). Work inside the directory that contains the video so all
outputs land next to it.

Follow these steps. Stop and tell the user if a prerequisite is missing.

1. Check prerequisites: `ffmpeg`, `whisper-cli`, `python3` with Pillow, and an
   `OPENAI_API_KEY` (env var, or a `.env` next to the video). Covers and the thumbnail
   need the key; reels themselves do not.

2. Transcribe (word level). Run:
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/transcribe.py" "$1"`
   This writes `<base>.words.srt` and `<base>.transcript.txt` next to the video and is
   cached on reruns.

3. Read the transcript and pick the strongest self-contained moments. Each clip must be
   a COMPLETE thought: it starts a new idea and ends on a finished sentence, 40 to 55
   seconds, and is fluent (skip parts where the speaker stumbles or there is cross-talk).
   Use the word-level SRT to set `start`/`end` exactly on word boundaries so nothing is
   clipped mid-word. Verify each ending phrase against the words before committing.

4. Write `clips.json` next to the video. One object per clip:
   `id`, `start`, `end`, `score` (0-100), `title` (use `*word*` to accent in cyan),
   `ig_caption`, `hashtags`, `cover_title` (short, `*word*` accent), `cover_sub`
   (a few words), and `cover_prompt` (a visual scene for the AI cover, no text).
   Show the user a short table (id, score, hook, time, length) and let them confirm or
   edit before rendering.

5. Generate covers (one per clip) and a YouTube thumbnail:
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/covers.py" --clips clips.json --outdir reels --quality medium`
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/thumbnail.py" --title "<MAIN TITLE>" --subtitle "<sub>" --prompt "<visual, no text>" --out thumbnail.png --size 16:9 --quality high`

6. Render the reels:
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/reelgen.py" --video "$1" --words "<base>.words.srt" --clips clips.json --outdir reels`
   Each reel gets the slide centered, word-by-word karaoke captions, pauses removed, and
   the clip's own cover as the end card with a "Watch full video on YouTube" bar.

7. Report what was produced: `reels/reel_NN.mp4`, `reels/covers/`, `reels/manifest.json`
   (timecodes + captions + hashtags), and `thumbnail.png`. Tell the user the final
   duration of each clip.

Keep the user in the loop at step 4. Do not render all clips before they approve the list.
