"""reelgen core library: transcript parsing, karaoke captions, vertical render."""
import os, re, json, subprocess, tempfile, shutil
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))

def load_brand(path=None):
    path = path or os.path.join(HERE, "brand.json")
    with open(path) as f:
        b = json.load(f)
    if not os.path.isabs(b["logo"]):
        b["logo"] = os.path.join(HERE, b["logo"])
    return b

def hex2rgba(h, a=255):
    h = h.lstrip("#")
    return (int(h[0:2],16), int(h[2:4],16), int(h[4:6],16), a)

# ---------------- transcript ----------------
def _ts(s):
    h,m,rest = s.split(":")
    sec,ms = rest.split(",")
    return int(h)*3600 + int(m)*60 + int(sec) + int(ms)/1000.0

FILLERS = {"uh","um","mm","hmm","uhh","umm"}

def parse_words(srt_path):
    """Return list of dicts {start,end,text} word-level, punctuation merged, fillers dropped."""
    with open(srt_path) as f:
        blocks = re.split(r"\n\s*\n", f.read())
    raw = []
    for b in blocks:
        lines = [l for l in b.splitlines() if l.strip()!=""]
        if len(lines) < 2: continue
        tl = next((l for l in lines if "-->" in l), None)
        if not tl: continue
        a,bb = tl.split("-->")
        txt = " ".join(lines[lines.index(tl)+1:]).strip()
        if txt == "": continue
        raw.append({"start":_ts(a.strip()), "end":_ts(bb.strip()), "text":txt})
    words = []
    for r in raw:
        t = r["text"].strip()
        if re.fullmatch(r"[^\w]+", t):           # pure punctuation -> attach to prev
            if words:
                words[-1]["text"] += t
                words[-1]["end"] = r["end"]
            continue
        if t.lower().strip(".,!?") in FILLERS:    # drop fillers
            continue
        words.append({"start":r["start"], "end":r["end"], "text":t})
    return words

def snap_bounds(words, start, end, tol=0.16):
    """Snap start/end to the NEAREST word boundary within tol (cut in silence gaps),
    so a clip never starts or ends mid-word. Small breathing pad; never overshoots."""
    sc = [w["start"] for w in words if abs(w["start"]-start) <= tol]
    s = min(sc, key=lambda x: abs(x-start)) if sc else start
    ec = [w["end"] for w in words if abs(w["end"]-end) <= tol]
    e = min(ec, key=lambda x: abs(x-end)) if ec else end
    s -= 0.05; e += 0.05
    if e <= s + 1:
        return start, end
    return max(0.0, s), e

def words_in(words, cs, ce):
    """Words whose midpoint falls in [cs,ce], times made relative to cs."""
    out = []
    for w in words:
        mid = (w["start"]+w["end"])/2
        if cs <= mid < ce:
            out.append({"start":max(0,w["start"]-cs), "end":w["end"]-cs, "text":w["text"]})
    return out

# ---------------- caption phrasing ----------------
def group_phrases(words, max_words, max_chars):
    phrases, cur, clen = [], [], 0
    for w in words:
        wt = w["text"]
        add = len(wt) + (1 if cur else 0)
        ends_sentence = bool(re.search(r"[.!?]$", wt))
        if cur and (len(cur) >= max_words or clen+add > max_chars):
            phrases.append(cur); cur=[]; clen=0; add=len(wt)
        cur.append(w); clen += add
        if ends_sentence and len(cur) >= 2:
            phrases.append(cur); cur=[]; clen=0
    if cur: phrases.append(cur)
    return phrases

def caption_states(words, clip_dur, max_words, max_chars):
    """Contiguous (start,end, line_words[], active_idx) covering [0,clip_dur]."""
    phrases = group_phrases(words, max_words, max_chars)
    states = []
    for pi, ph in enumerate(phrases):
        line = [w["text"] for w in ph]
        phrase_show_end = phrases[pi+1][0]["start"] if pi+1 < len(phrases) else clip_dur
        for wi, w in enumerate(ph):
            st = w["start"]
            en = ph[wi+1]["start"] if wi+1 < len(ph) else phrase_show_end
            states.append([st, en, line, wi])
    # fill leading gap with transparent
    timeline = []
    cursor = 0.0
    for st,en,line,ai in states:
        if st > cursor + 0.04:
            timeline.append([cursor, st, None, 0])
        timeline.append([max(st,cursor), en, line, ai])
        cursor = en
    if cursor < clip_dur:
        if timeline and timeline[-1][2] is not None:
            timeline[-1][1] = clip_dur     # hold last phrase to end
        else:
            timeline.append([cursor, clip_dur, None, 0])
    return timeline

# ---------------- rendering ----------------
def _font(path, size):
    return ImageFont.truetype(path, size)

def _wrap(words_flags, fnt, maxw, draw):
    space = draw.textlength(" ", font=fnt)
    lines, cur, curw = [], [], 0
    for tok in words_flags:
        ww = draw.textlength(tok[0], font=fnt)
        add = ww if not cur else curw+space+ww
        if cur and add > maxw:
            lines.append(cur); cur=[tok]; curw=ww
        else:
            cur.append(tok); curw=add
    if cur: lines.append(cur)
    return lines, space

def render_text_block(text_tokens, fnt, cy, maxw, W, H, stroke=5, line_gap=12):
    """text_tokens: list of (word, color_rgba). Returns RGBA image WxH."""
    img = Image.new("RGBA",(W,H),(0,0,0,0))
    d = ImageDraw.Draw(img)
    lines, space = _wrap(text_tokens, fnt, maxw, d)
    asc,desc = fnt.getmetrics(); lh = asc+desc
    total = len(lines)*lh + (len(lines)-1)*line_gap
    y = cy - total//2
    for line in lines:
        widths = [d.textlength(w, font=fnt) for w,_ in line]
        lw = sum(widths)+space*(len(line)-1)
        x = (W-lw)//2
        for (word,col),ww in zip(line,widths):
            d.text((x,y), word, font=fnt, fill=col, stroke_width=stroke, stroke_fill=(0,0,0,255))
            x += ww+space
        y += lh+line_gap
    return img

def parse_title_markup(s, base_col, accent_col):
    toks=[]
    for w in s.split():
        if w.startswith("*") and w.endswith("*") and len(w)>2:
            toks.append((w[1:-1], accent_col))
        else:
            toks.append((w, base_col))
    return toks

def build_static_overlay(brand, title, out_png):
    """Title (top) + branding (bottom) baked into one transparent overlay."""
    L = brand["layout"]; W,H = L["W"], L["H"]
    img = Image.new("RGBA",(W,H),(0,0,0,0))
    white = hex2rgba(brand["spoken_color"])
    accent = hex2rgba(brand["accent"])
    # title
    if title:
        tf = _font(brand["font_bold"], L["title_size"])
        toks = parse_title_markup(title.upper(), white, accent)
        timg = render_text_block(toks, tf, L["title_cy"], L["title_max_w"], W, H, stroke=5, line_gap=8)
        img.alpha_composite(timg)
    # branding row: logo + name
    d = ImageDraw.Draw(img)
    bf = _font(brand["font_bold"], L["brand_size"])
    handle = brand["handle"]
    lpx = L["brand_logo_px"]
    logo = Image.open(brand["logo"]).convert("RGBA").resize((lpx,lpx), Image.LANCZOS)
    # rounded logo mask
    mask = Image.new("L",(lpx,lpx),0); ImageDraw.Draw(mask).rounded_rectangle([0,0,lpx-1,lpx-1], radius=int(lpx*0.22), fill=255)
    gap = 18
    tw = d.textlength(handle, font=bf)
    asc,desc = bf.getmetrics(); th = asc+desc
    group_w = lpx + gap + tw
    x0 = int((W-group_w)//2)
    cy = L["brand_cy"]
    img.paste(logo, (x0, int(cy-lpx//2)), mask)
    d.text((x0+lpx+gap, int(cy-th//2)), handle, font=bf, fill=white, stroke_width=4, stroke_fill=(0,0,0,255))
    img.save(out_png)
    return out_png

def build_scrim(brand, out_png):
    """Transparent overlay that darkens top (title) and bottom (caption+brand) bands."""
    L = brand["layout"]; W,H = L["W"], L["H"]
    img = Image.new("RGBA",(W,H),(0,0,0,0))
    px = img.load()
    top_to, top_a = 560, 130          # dark at y=0 -> clear at y=560 (behind title)
    bot_from, bot_a = 1330, 165       # clear at y=1330 -> dark at y=H (behind captions+brand)
    for y in range(H):
        a = 0
        if y < top_to:
            a = int(top_a * (1 - y/top_to))
        if y > bot_from:
            a = max(a, int(bot_a * (y-bot_from)/(H-bot_from)))
        if a:
            for x in range(W):
                px[x,y] = (0,0,0,a)
    img.save(out_png)
    return out_png

def build_caption_mov(brand, words_rel, clip_dur, workdir):
    """Render karaoke states to PNGs and encode an alpha qtrle .mov of length clip_dur."""
    L = brand["layout"]; W,H = L["W"], L["H"]
    cf = _font(brand["font_bold"], L["cap_size"])
    white = hex2rgba(brand["spoken_color"])
    accent = hex2rgba(brand["accent"])
    upcoming = hex2rgba(brand["upcoming_color"])
    states = caption_states(words_rel, clip_dur, L["cap_max_words"], L["cap_max_chars"])
    capdir = os.path.join(workdir,"caps"); os.makedirs(capdir, exist_ok=True)
    listing=[]
    blank = Image.new("RGBA",(W,H),(0,0,0,0))
    for i,(st,en,line,ai) in enumerate(states):
        dur = max(0.04, en-st)
        p = os.path.join(capdir, f"s{i:04d}.png")
        if line is None:
            blank.save(p)
        else:
            toks = []
            for wi,word in enumerate(line):
                col = accent if wi==ai else (white if wi<ai else upcoming)
                toks.append((word,col))
            render_text_block(toks, cf, L["cap_cy"], L["cap_max_w"], W, H, stroke=6, line_gap=10).save(p)
        listing.append((p,dur))
    concat = os.path.join(workdir,"caps.txt")
    with open(concat,"w") as f:
        for p,dur in listing:
            f.write(f"file '{p}'\nduration {dur:.3f}\n")
        f.write(f"file '{listing[-1][0]}'\n")
    mov = os.path.join(workdir,"caption.mov")
    subprocess.run(["ffmpeg","-y","-f","concat","-safe","0","-i",concat,
                    "-r","30","-pix_fmt","argb","-c:v","qtrle",mov],
                   check=True, capture_output=True)
    return mov

def detect_keep_ranges(src, start, end, noise="-30dB", min_sil=0.40, pad=0.12):
    """Use ffmpeg silencedetect on the actual audio to find real pauses, return
    the speech keep-ranges (absolute source seconds) with pauses cut out."""
    dur = end - start
    r = subprocess.run(["ffmpeg","-ss",f"{start:.3f}","-t",f"{dur:.3f}","-i",src,
                        "-af",f"silencedetect=noise={noise}:d={min_sil}","-f","null","-"],
                       capture_output=True, text=True)
    sils, cur = [], None
    for line in r.stderr.splitlines():
        if "silence_start:" in line:
            try: cur = float(line.split("silence_start:")[1].strip())
            except: cur = None
        elif "silence_end:" in line and cur is not None:
            try:
                se = float(line.split("silence_end:")[1].split("|")[0].strip())
                sils.append((cur, se))
            except: pass
            cur = None
    if cur is not None:
        sils.append((cur, dur))
    cuts = [(ss+pad, se-pad) for ss, se in sils if (se-pad)-(ss+pad) > 0.05]
    keep, pos = [], 0.0
    for cs, ce in cuts:
        if cs > pos: keep.append((pos, cs))
        pos = max(pos, ce)
    if pos < dur: keep.append((pos, dur))
    keep = [(start+a, start+b) for a, b in keep if b-a > 0.10]
    return keep or [(start, end)]

def compute_speech_ranges(words, start, end, gap_thresh=0.45, pad=0.10):
    """Speech spans within [start,end] with pauses longer than gap_thresh removed."""
    ws = [w for w in words if w["end"] > start and w["start"] < end]
    if not ws:
        return [(start, end)]
    ranges = []
    span_a = max(start, ws[0]["start"] - pad)
    prev_end = ws[0]["end"]
    for w in ws[1:]:
        if w["start"] - prev_end > gap_thresh:
            ranges.append((span_a, min(end, prev_end + pad)))
            span_a = max(start, w["start"] - pad)
        prev_end = w["end"]
    ranges.append((span_a, min(end, prev_end + pad)))
    merged = []
    for a, b in ranges:
        if merged and a <= merged[-1][1] + 0.02:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return [(a, b) for a, b in merged if b - a > 0.05]

def remap_words(words, ranges):
    """Map words into the compressed (pause-removed) timeline. Returns (words, total_dur)."""
    comp = []; off = 0.0
    for a, b in ranges:
        for w in words:
            if a - 0.001 <= w["start"] < b:
                ns = off + (max(a, w["start"]) - a)
                ne = off + (min(b, w["end"]) - a)
                comp.append({"start": ns, "end": max(ns + 0.05, ne), "text": w["text"]})
        off += (b - a)
    return comp, off

def build_outro(brand, out_png):
    """Designed end card: WATCH THE FULL VIDEO + logo + handle (opaque, brand-styled)."""
    L = brand["layout"]; W, H = L["W"], L["H"]
    bg = hex2rgba(brand.get("outro_bg", "#0A0F1A"))
    accent = hex2rgba(brand["accent"]); white = hex2rgba(brand["spoken_color"])
    img = Image.new("RGBA", (W, H), bg)
    d = ImageDraw.Draw(img)
    # subtle OPAQUE center glow (blend dark->accent so ffmpeg yuv420p stays correct)
    for yy in range(H):
        t = max(0.0, 1 - abs(yy - H/2) / (H/2))
        k = (t**2) * 0.10
        col = tuple(int(bg[c] + (accent[c]-bg[c]) * k) for c in range(3)) + (255,)
        d.line([(0, yy), (W, yy)], fill=col)
    # logo
    lpx = 230
    logo = Image.open(brand["logo"]).convert("RGBA").resize((lpx, lpx), Image.LANCZOS)
    mask = Image.new("L", (lpx, lpx), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, lpx-1, lpx-1], radius=int(lpx*0.24), fill=255)
    img.paste(logo, ((W-lpx)//2, 540), mask)
    # headline (FULL VIDEO accent)
    hf = _font(brand["font_bold"], 96)
    toks = [("WATCH", white), ("THE", white), ("FULL", accent), ("VIDEO", accent)]
    img.alpha_composite(render_text_block(toks, hf, 1010, 980, W, H, stroke=0, line_gap=6))
    # button pill with drawn play triangle
    pf = _font(brand["font_bold"], 46)
    label = "ON YOUTUBE"
    tw = d.textlength(label, font=pf); asc, desc = pf.getmetrics(); th = asc+desc
    tri_w, gap = 34, 26
    pad_x, pad_y = 56, 30
    pw, ph = int(tri_w + gap + tw + 2*pad_x), int(th + 2*pad_y)
    px0, py0 = (W-pw)//2, 1210
    d.rounded_rectangle([px0, py0, px0+pw, py0+ph], radius=ph//2, fill=accent)
    ink = (8, 12, 22, 255)
    tcx, tcy = px0+pad_x, py0+ph//2
    d.polygon([(tcx, tcy-19), (tcx, tcy+19), (tcx+tri_w, tcy)], fill=ink)
    d.text((px0+pad_x+tri_w+gap, py0+pad_y-2), label, font=pf, fill=ink)
    # handle + tagline
    cf = _font(brand["font_bold"], 54)
    img.alpha_composite(render_text_block([(brand["handle"], white)], cf, 1400, 1000, W, H, stroke=0))
    sf = _font(brand["font_bold"], 36)
    tag = [("New", white), ("AI", accent), ("engineering", white), ("videos", white), ("weekly", white)]
    img.alpha_composite(render_text_block(tag, sf, 1474, 1000, W, H, stroke=0))
    img.convert("RGB").save(out_png)
    return out_png

def build_cta_on_cover(brand, cover_path, out_png):
    """Use the reel's cover image as the end card, with a 'Watch full video' CTA bar."""
    L = brand["layout"]; W, H = L["W"], L["H"]
    accent = hex2rgba(brand["accent"])
    img = Image.open(cover_path).convert("RGBA").resize((W, H), Image.LANCZOS)
    scr = Image.new("RGBA", (W, H), (0,0,0,0)); px = scr.load()
    for y in range(1540, H):
        a = int(180 * (y-1540)/(H-1540))
        for x in range(W): px[x, y] = (4, 7, 13, a)
    img.alpha_composite(scr)
    d = ImageDraw.Draw(img)
    pf = _font(brand["font_bold"], 44)
    label = "WATCH FULL VIDEO ON YOUTUBE"
    tw = d.textlength(label, font=pf); asc, desc = pf.getmetrics(); th = asc+desc
    tri_w, gap, pad_x, pad_y = 32, 22, 50, 26
    pw, ph = int(tri_w+gap+tw+2*pad_x), int(th+2*pad_y)
    px0, py0 = (W-pw)//2, 1792
    d.rounded_rectangle([px0, py0, px0+pw, py0+ph], radius=ph//2, fill=accent)
    ink = (8, 12, 22, 255); tcx, tcy = px0+pad_x, py0+ph//2
    d.polygon([(tcx, tcy-18), (tcx, tcy+18), (tcx+tri_w, tcy)], fill=ink)
    d.text((px0+pad_x+tri_w+gap, py0+pad_y-2), label, font=pf, fill=ink)
    img.convert("RGB").save(out_png)
    return out_png

def render_clip(brand, src_video, start, end, title, words_all, out_mp4, workdir=None,
                outro_image=None):
    L = brand["layout"]; W,H = L["W"], L["H"]
    tmp = workdir or tempfile.mkdtemp(prefix="reel_")
    try:
        clip_words = [w for w in words_all if w["end"] > start and w["start"] < end]
        if brand.get("remove_pauses", True):
            ranges = detect_keep_ranges(src_video, start, end,
                                        noise=brand.get("silence_db", "-30dB"),
                                        min_sil=brand.get("min_silence", 0.40))
        else:
            ranges = [(start, end)]
        comp_words, clip_dur = remap_words(clip_words, ranges)
        clip_dur = round(clip_dur, 3)

        cap_mov = build_caption_mov(brand, comp_words, clip_dur, tmp)
        static_png = build_static_overlay(brand, title, os.path.join(tmp,"static.png"))
        scrim_png = build_scrim(brand, os.path.join(tmp,"scrim.png"))
        if outro_image and os.path.exists(outro_image):
            outro_png = build_cta_on_cover(brand, outro_image, os.path.join(tmp,"outro.png"))
        else:
            outro_png = build_outro(brand, os.path.join(tmp,"outro.png"))
        cx,cy,cw,ch = L["slide_crop"]; sy = L["slide_y"]
        outro_sec = brand.get("outro_sec", 2.6)
        seek0 = max(0.0, start - 2.0)

        p = []
        vlab, alab = [], []
        for i,(a,b) in enumerate(ranges):
            ra, rb = a-seek0, b-seek0
            p.append(f"[0:v]trim={ra:.3f}:{rb:.3f},setpts=PTS-STARTPTS[tv{i}]")
            p.append(f"[0:a]atrim={ra:.3f}:{rb:.3f},asetpts=PTS-STARTPTS[ta{i}]")
            vlab.append(f"[tv{i}]"); alab.append(f"[ta{i}]")
        p.append("".join(v+a for v,a in zip(vlab,alab)) +
                 f"concat=n={len(ranges)}:v=1:a=1[sv][sa0]")
        p.append("[sa0]aresample=44100,aformat=sample_rates=44100:channel_layouts=stereo[sa]")
        if brand.get("bg","blur") == "blur":
            p.append(f"[sv]split=2[bgs][fgs]")
            p.append(f"[bgs]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                     f"boxblur=22:2,eq=brightness=-0.32:saturation=1.12[bg]")
            p.append(f"[fgs]crop={cw}:{ch}:{cx}:{cy},scale={W}:-2[slide]")
            p.append(f"[bg][slide]overlay=0:{sy}[base]")
        else:
            p.append(f"[sv]crop={cw}:{ch}:{cx}:{cy},scale={W}:-2,pad={W}:{H}:0:{sy}:black[base]")
        p.append(f"[base][3:v]overlay=0:0[o1]")
        p.append(f"[o1][1:v]overlay=0:0:shortest=1[o2]")
        p.append(f"[o2][2:v]overlay=0:0,format=yuv420p,setsar=1,fps=30[mv]")
        p.append(f"[4:v]scale={W}:{H},setsar=1,fps=30,format=yuv420p,fade=t=in:st=0:d=0.35[ov]")
        p.append(f"[mv][sa][ov][5:a]concat=n=2:v=1:a=1[vf][af]")
        fc = ";".join(p)

        cmd = ["ffmpeg","-y",
               "-ss",f"{seek0:.3f}","-i",src_video,
               "-i",cap_mov,
               "-i",static_png,
               "-i",scrim_png,
               "-loop","1","-t",f"{outro_sec}","-i",outro_png,
               "-f","lavfi","-t",f"{outro_sec}","-i","anullsrc=r=44100:cl=stereo",
               "-filter_complex",fc,
               "-map","[vf]","-map","[af]",
               "-c:v","libx264","-preset","medium","-crf","19","-pix_fmt","yuv420p",
               "-c:a","aac","-b:a","160k","-movflags","+faststart", out_mp4]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(r.stderr[-2200:])
        return out_mp4
    finally:
        if workdir is None:
            shutil.rmtree(tmp, ignore_errors=True)
