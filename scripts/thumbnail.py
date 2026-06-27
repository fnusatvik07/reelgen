#!/usr/bin/env python3
"""Generate a YouTube thumbnail: OpenAI gpt-image background + crisp PIL text overlay.

Usage:
  python thumbnail.py --title "HARNESS *ENGINEERING*" --subtitle "The model is just ONE input" \
     --prompt "cinematic dark AI tech background..." --out thumb.png [--size 16:9|9:16]
"""
import os, sys, json, base64, argparse, urllib.request
from PIL import Image, ImageDraw, ImageFont
import lib  # reuse brand + helpers

OAI_URL = "https://api.openai.com/v1/images/generations"

def load_env(path):
    env = {}
    if os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env

def gen_background(prompt, size_px, api_key, out_path, quality="high"):
    body = json.dumps({"model": "gpt-image-1", "prompt": prompt,
                       "size": size_px, "n": 1, "quality": quality}).encode()
    req = urllib.request.Request(OAI_URL, data=body, headers={
        "Authorization": f"Bearer {api_key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        data = json.load(r)
    b64 = data["data"][0]["b64_json"]
    with open(out_path, "wb") as f:
        f.write(base64.b64decode(b64))
    return out_path

def cover(im, W, H):
    s = max(W/im.width, H/im.height)
    im = im.resize((int(im.width*s)+1, int(im.height*s)+1), Image.LANCZOS)
    x = (im.width-W)//2; y = (im.height-H)//2
    return im.crop((x, y, x+W, y+H))

def left_scrim(W, H, to_x=0.72, amax=205):
    img = Image.new("RGBA", (W, H), (0,0,0,0)); px = img.load()
    cut = int(W*to_x)
    for x in range(W):
        a = int(amax * max(0, 1 - x/cut)) if x < cut else 0
        if a:
            for y in range(H): px[x,y] = (5,9,16,a)
    return img

def draw_left(img, tokens, fnt, x, cy, maxw, line_gap=8, stroke=0):
    d = ImageDraw.Draw(img); space = d.textlength(" ", font=fnt)
    lines, cur, curw = [], [], 0
    for tok in tokens:
        ww = d.textlength(tok[0], font=fnt)
        add = ww if not cur else curw+space+ww
        if cur and add > maxw: lines.append(cur); cur=[tok]; curw=ww
        else: cur.append(tok); curw=add
    if cur: lines.append(cur)
    asc,desc = fnt.getmetrics(); lh = asc+desc
    total = len(lines)*lh + (len(lines)-1)*line_gap
    y = cy - total//2
    for line in lines:
        xx = x
        for word,col in line:
            d.text((xx,y), word, font=fnt, fill=col,
                   stroke_width=stroke, stroke_fill=(0,0,0,255))
            xx += d.textlength(word, font=fnt) + space
        y += lh+line_gap

import re
def tokens(s, base, accent):
    out=[]
    for part in re.split(r'(\*[^*]+\*)', s):
        if not part: continue
        if part.startswith("*") and part.endswith("*"):
            col, words = accent, part[1:-1].split()
        else:
            col, words = base, part.split()
        out += [(w, col) for w in words]
    return out

def fit_font(path, size, toks, maxw):
    d = ImageDraw.Draw(Image.new("RGB",(10,10)))
    while size > 44:
        f = ImageFont.truetype(path, size)
        if max(d.textlength(w, font=f) for w,_ in toks) <= maxw:
            return f
        size -= 4
    return ImageFont.truetype(path, size)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--title", required=True)
    ap.add_argument("--subtitle", default="")
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", default="16:9", choices=["16:9","9:16"])
    ap.add_argument("--quality", default="high", choices=["low","medium","high"])
    ap.add_argument("--brand", default=None)
    ap.add_argument("--bg", default=None, help="reuse an existing background image")
    args = ap.parse_args()

    brand = lib.load_brand(args.brand)
    # API key: env var first, then .env in cwd, then plugin dir
    key = os.environ.get("OPENAI_API_KEY")
    for p in (os.path.join(os.getcwd(), ".env"), os.path.join(lib.HERE, ".env")):
        if not key:
            key = load_env(p).get("OPENAI_API_KEY")
    W,H = (1280,720) if args.size=="16:9" else (1080,1920)
    gen_size = "1536x1024" if args.size=="16:9" else "1024x1536"

    bg_path = args.bg
    if not bg_path:
        if not key: sys.exit("No OPENAI_API_KEY found in .env")
        bg_path = args.out.replace(".png","_bg.png")
        print(f"Generating background via gpt-image-1 ({args.quality}) ...")
        gen_background(args.prompt, gen_size, key, bg_path, quality=args.quality)

    img = cover(Image.open(bg_path).convert("RGBA"), W, H)
    img.alpha_composite(left_scrim(W, H))
    accent = lib.hex2rgba(brand["accent"]); white = lib.hex2rgba(brand["spoken_color"])

    ttok = tokens(args.title, white, accent)
    if args.size=="16:9":
        tf = fit_font(brand["font_bold"], 120, ttok, int(W*0.66))
        draw_left(img, ttok, tf, 64, H//2-40, int(W*0.66), stroke=3)
        if args.subtitle:
            sf = ImageFont.truetype(brand["font_bold"], 46)
            draw_left(img, tokens(args.subtitle, accent, white), sf, 66, H-110, int(W*0.7), stroke=2)
    else:
        tf = fit_font(brand["font_bold"], 130, ttok, int(W*0.86))
        draw_left(img, ttok, tf, 70, H//2, int(W*0.86), stroke=4)
        if args.subtitle:
            sf = ImageFont.truetype(brand["font_bold"], 56)
            draw_left(img, tokens(args.subtitle, accent, white), sf, 72, H-220, int(W*0.86), stroke=3)

    # logo + handle, top-right
    lpx = 120 if args.size=="16:9" else 150
    logo = Image.open(brand["logo"]).convert("RGBA").resize((lpx,lpx), Image.LANCZOS)
    mask = Image.new("L",(lpx,lpx),0)
    ImageDraw.Draw(mask).rounded_rectangle([0,0,lpx-1,lpx-1], radius=int(lpx*0.24), fill=255)
    img.paste(logo, (W-lpx-40, 36), mask)

    img.convert("RGB").save(args.out, quality=95)
    print("Saved", args.out)

if __name__ == "__main__":
    main()
