#!/usr/bin/env python3
"""reelgen — render branded vertical reels from a long video + word-level SRT.

Usage:
  python reelgen.py --video <path.mov> --words <words.srt> --clips clips.json [--only N] [--outdir reels]

clips.json format:
  [{"id":1, "start": 1146.0, "end": 1190.0, "title": "A great *harness* beats a great *model*",
    "ig_caption": "...", "hashtags": "#ai #..."}, ...]
"""
import os, sys, json, argparse
import lib

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--words", required=True)
    ap.add_argument("--clips", required=True)
    ap.add_argument("--brand", default=None)
    ap.add_argument("--outdir", default=os.path.join(lib.HERE,"reels"))
    ap.add_argument("--only", type=int, default=None, help="render only clip with this id")
    args = ap.parse_args()

    brand = lib.load_brand(args.brand)
    words = lib.parse_words(args.words)
    with open(args.clips) as f:
        clips = json.load(f)
    os.makedirs(args.outdir, exist_ok=True)

    manifest = []
    for c in clips:
        if args.only is not None and c["id"] != args.only:
            continue
        out = os.path.join(args.outdir, f"reel_{c['id']:02d}.mp4")
        s, e = lib.snap_bounds(words, c["start"], c["end"])
        dur = e - s
        print(f"[{c['id']:02d}] {dur:4.1f}s  {c.get('title','')[:50]}")
        cover = os.path.join(args.outdir, "covers", f"cover_{c['id']:02d}.png")
        lib.render_clip(brand, args.video, s, e, c.get("title",""), words, out,
                        outro_image=cover if os.path.exists(cover) else None)
        try:
            import subprocess
            actual = float(subprocess.run(["ffprobe","-v","error","-show_entries",
                "format=duration","-of","default=noprint_wrappers=1:nokey=1", out],
                capture_output=True, text=True).stdout.strip())
        except Exception:
            actual = round(dur,2)
        print(f"     -> {out}  ({actual:.1f}s final)")
        manifest.append({**c, "file": out, "snapped_start": round(s,2),
                         "snapped_end": round(e,2), "duration": round(actual,2)})
    with open(os.path.join(args.outdir,"manifest.json"),"w") as f:
        json.dump(manifest, f, indent=2)
    print(f"\nDone. {len(manifest)} reel(s) in {args.outdir}")

if __name__ == "__main__":
    main()
