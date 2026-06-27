---
description: Re-render reels from an existing clips.json (after you edit titles or timings).
argument-hint: <path/to/video.mov>
---

Re-render reels for `$1` using the `clips.json` already in the current directory.
(If `$1` is empty, ask for the video path. If `clips.json` is missing, tell the user to
run `/reels` first.)

Scripts: `${CLAUDE_PLUGIN_ROOT}/scripts`. Steps:

1. If covers are missing or the user changed `cover_*` fields, regenerate them:
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/covers.py" --clips clips.json --outdir reels --quality medium`
   (Add `--only N` to redo a single cover.)

2. Render:
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/reelgen.py" --video "$1" --words "<base>.words.srt" --clips clips.json --outdir reels`
   (Add `--only N` to render a single reel.)

3. Report the output files and final durations from `reels/manifest.json`.

Tip: tune `${CLAUDE_PLUGIN_ROOT}/scripts/brand.json` to change pause aggressiveness
(`silence_db`, `min_silence`), end-card length (`outro_sec`), layout, or colors.
