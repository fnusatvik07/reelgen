#!/usr/bin/env python3
"""Generate a 9:16 cover image per reel, driven by clips.json.

Each clip may define:
  "cover_title"  : big text (use *word* for accent), defaults to "title"
  "cover_sub"    : small subtitle line
  "cover_prompt" : visual description for the AI background (no text)

Usage:
  python covers.py --clips clips.json --outdir reels [--quality medium] [--only ID]
"""
import os, sys, json, argparse, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))

BASE_STYLE = (", dark navy-to-black background, glowing cyan accents, cinematic "
              "volumetric lighting, premium 3D render, high detail, vertical "
              "composition, NO text, NO words, NO letters, keep the lower third "
              "darker and emptier for a text overlay")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clips", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--brand", default=None)
    ap.add_argument("--quality", default="medium", choices=["low","medium","high"])
    ap.add_argument("--only", type=int, default=None)
    args = ap.parse_args()

    clips = json.load(open(args.clips))
    covers_dir = os.path.join(args.outdir, "covers")
    os.makedirs(covers_dir, exist_ok=True)

    for c in clips:
        if args.only and c["id"] != args.only:
            continue
        title = c.get("cover_title", c.get("title", ""))
        sub = c.get("cover_sub", "")
        prompt = c.get("cover_prompt", "an abstract glowing AI concept") + BASE_STYLE
        out = os.path.join(covers_dir, f"cover_{c['id']:02d}.png")
        print(f"[cover {c['id']:02d}] {title}")
        cmd = [sys.executable, os.path.join(HERE, "thumbnail.py"),
               "--title", title, "--subtitle", sub, "--prompt", prompt,
               "--out", out, "--size", "9:16", "--quality", args.quality]
        if args.brand:
            cmd += ["--brand", args.brand]
        r = subprocess.run(cmd, capture_output=True, text=True)
        print("  ->", out if r.returncode == 0 else f"ERROR: {r.stderr[-300:]}")

if __name__ == "__main__":
    main()
