# reelgen

One long video in. Several branded vertical reels out.

reelgen is a Claude Code plugin that turns a long talk, webinar, course lesson, or
screen-share recording into short 9:16 clips for YouTube Shorts and Instagram Reels.
It transcribes the video, picks the strongest self-contained moments, removes dead
air, burns in word-by-word captions, builds an AI cover for each clip, and ends every
clip with a "watch the full video" card.

It is built for slide and screen-share content. Most clipping tools assume a talking
head and crop to a face, which breaks on slides. reelgen keeps the slide readable and
fills the rest of the frame with large captions.

## What it makes

A reel with the slide centered and word-by-word karaoke captions:

![Reel with karaoke captions](docs/reel_caption.png)

Every clip ends on its own cover with a call to action:

![End card](docs/endcard.png)

One AI cover per clip, matched to the topic:

![Covers](docs/covers.png)

A 16:9 YouTube thumbnail for the full video:

![Thumbnail](docs/thumbnail.png)

## How it works

1. Transcribe the video to word-level timestamps with whisper.cpp.
2. Read the transcript and pick the best 40 to 55 second moments. Each clip is a
   complete thought with a clean start and a finished ending.
3. Render each clip: slide centered with a blurred fill, top hook title, karaoke
   captions, logo and handle, pauses cut out, and the clip cover as the end card.
4. Generate one cover per clip and one thumbnail for the full video with gpt-image.

## Install

In Claude Code:

```
/plugin marketplace add YOUR_GITHUB_USERNAME/reelgen
/plugin install reelgen
```

Replace `YOUR_GITHUB_USERNAME` with the account this repo lives under.

## Use

Put the long video in its own folder, open Claude Code there, and run:

```
/reels path/to/video.mov
```

Or just ask in plain words, for example "make reels from talk.mov". The skill picks it
up. Claude shows you the shortlist of moments and waits for your approval before it
renders everything.

After you edit titles or timings in `clips.json`, re-render with:

```
/reels-render path/to/video.mov
```

## One folder per video

Keep each long video in its own folder. reelgen writes everything next to the video:

```
my-talk/
  talk.mov
  talk.words.srt
  talk.transcript.txt
  clips.json
  thumbnail.png
  reels/
    reel_01.mp4 ... reel_12.mp4
    covers/cover_01.png ...
    manifest.json
```

`manifest.json` has the timecodes, an Instagram and YouTube caption, and hashtags for
each clip.

## Requirements

- ffmpeg
- whisper-cli (whisper.cpp) and a ggml model, for example `ggml-small.en.bin`
- Python 3 with Pillow (`pip install pillow`)
- An OpenAI API key for covers and thumbnails. Set `OPENAI_API_KEY` in your shell, or
  put a `.env` file with `OPENAI_API_KEY=...` in the video folder. Reels render without
  a key. Only covers and the thumbnail need it.

## Configuration

Edit `scripts/brand.json` to change the look:

- `logo`, `handle`, `accent`: your branding.
- `silence_db`, `min_silence`: how aggressively pauses are removed.
- `outro_sec`: end-card length.
- `layout`: slide position, caption size, title size, crop.

Swap `scripts/assets/logo.jpeg` with your own logo.

## Cost

Transcription and rendering run locally and are free. The only paid part is image
generation for covers and the thumbnail. At medium quality a full video of 12 clips
plus a thumbnail costs about one dollar. At high quality it is about three dollars.
Set quality with `--quality` on `covers.py` and `thumbnail.py`.

## Commands

- `/reels <video> [count]`: full pipeline, transcribe to render.
- `/reels-render <video>`: re-render from an existing `clips.json`.

## License

MIT
