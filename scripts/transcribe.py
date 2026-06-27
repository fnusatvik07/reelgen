#!/usr/bin/env python3
"""Transcribe a video to word-level SRT (for karaoke + pause-aware cuts) and a
plain transcript (for ranking). Uses ffmpeg + whisper.cpp (whisper-cli).

Usage:
  python transcribe.py VIDEO [--model PATH] [--outdir DIR] [--threads N]

Outputs in OUTDIR (default: alongside the video):
  <base>.words.srt    word-level timestamps
  <base>.transcript.txt   readable transcript (joined words)
"""
import os, re, sys, argparse, subprocess, shutil

DEFAULT_MODEL = os.path.expanduser("~/.cache/hyperframes/whisper/models/ggml-small.en.bin")

def srt_to_text(srt_path):
    blocks = re.split(r"\n\s*\n", open(srt_path).read())
    words = []
    for b in blocks:
        lines = [l for l in b.splitlines() if l.strip()]
        if len(lines) < 2: continue
        tl = next((l for l in lines if "-->" in l), None)
        if not tl: continue
        txt = " ".join(lines[lines.index(tl)+1:]).strip()
        if txt and not re.fullmatch(r"[^\w]+", txt):
            words.append(txt)
    return " ".join(words)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--outdir", default=None)
    ap.add_argument("--threads", type=int, default=8)
    args = ap.parse_args()

    if not shutil.which("ffmpeg"): sys.exit("ffmpeg not found on PATH")
    if not shutil.which("whisper-cli"): sys.exit("whisper-cli (whisper.cpp) not found on PATH")
    if not os.path.exists(args.model):
        sys.exit(f"Whisper model not found: {args.model}\n"
                 f"Download a ggml model, e.g. ggml-small.en.bin, and pass --model.")

    video = os.path.abspath(args.video)
    base = os.path.splitext(os.path.basename(video))[0]
    outdir = os.path.abspath(args.outdir) if args.outdir else os.path.dirname(video)
    os.makedirs(outdir, exist_ok=True)
    words_srt = os.path.join(outdir, f"{base}.words.srt")
    txt_out = os.path.join(outdir, f"{base}.transcript.txt")

    if os.path.exists(words_srt) and os.path.getmtime(words_srt) >= os.path.getmtime(video):
        print(f"Cached: {words_srt}")
    else:
        wav = os.path.join(outdir, f"{base}.16k.wav")
        print("Extracting audio ...")
        subprocess.run(["ffmpeg","-y","-i",video,"-ar","16000","-ac","1",
                        "-c:a","pcm_s16le",wav], check=True, capture_output=True)
        print("Transcribing (word-level) ...")
        subprocess.run(["whisper-cli","-m",args.model,"-f",wav,"-ml","1","-osrt",
                        "-of",os.path.join(outdir,f"{base}.words"),"-t",str(args.threads)],
                       check=True)
        os.remove(wav)

    open(txt_out, "w").write(srt_to_text(words_srt))
    print(f"Words SRT:  {words_srt}")
    print(f"Transcript: {txt_out}")

if __name__ == "__main__":
    main()
