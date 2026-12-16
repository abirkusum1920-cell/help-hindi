"""ভিডিও জোড়া: 3D ফ্রেম + তথ্য-কার্ড + সাবটাইটেল + শরীরের লেবেল + ✅/❌ চিহ্ন + কণ্ঠ + মিউজিক।

সব ফ্রেম PIL-এ আঁকা হয়ে সরাসরি ffmpeg-এ যায় (কাঁচা RGB), তাই মাঝখানে কোনো বড় ফাইল জমে না।
"""
import hashlib
import json
import math
import os
import random
import re
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent.parent
FONT_DIRS = [str(HERE / "assets/fonts"), "/usr/share/fonts/truetype/noto", "/usr/share/fonts/opentype/noto", "/usr/share/fonts/truetype/freefont"]
BOLD_CANDS = ["Poppins-Bold.ttf", "NotoSansDevanagari-Bold.ttf", "NotoSansDevanagari-ExtraBold.ttf", "FreeSansBold.ttf"]
REG_CANDS = ["Poppins-Medium.ttf", "NotoSansDevanagari-SemiBold.ttf", "NotoSansDevanagari-Medium.ttf", "NotoSansDevanagari-Regular.ttf",
             "FreeSansBold.ttf"]


def _find(cands):
    for c in cands:
        for d in FONT_DIRS:
            p = os.path.join(d, c)
            if os.path.exists(p):
                return p
    raise FileNotFoundError("Devanagari ফন্ট পাওয়া গেল না (fonts-noto-core বসান)")


from PIL import features as _feat  # noqa: E402

if not _feat.check("raqm"):
    raise RuntimeError("Pillow-এ raqm নেই — হিন্দি মাত্রা ভুল জায়গায় বসবে (libfribidi0 বসান)")
BOLD = _find(BOLD_CANDS)
REG = _find(REG_CANDS)
_fc = {}


def font(size, bold=True):
    k = (size, bold)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(BOLD if bold else REG, size)
    return _fc[k]


# প্রতি ভিডিওতে আলাদা রঙের জোড়া (নিজস্বতা — একই ছাঁচ নয়)
PALETTES = [
    {"bg1": (12, 28, 54), "bg2": (28, 62, 110), "accent": (255, 198, 26), "card": (20, 44, 82)},
    {"bg1": (40, 12, 16), "bg2": (110, 24, 30), "accent": (255, 214, 90), "card": (70, 18, 24)},
    {"bg1": (8, 40, 34), "bg2": (16, 92, 76), "accent": (255, 225, 120), "card": (12, 60, 50)},
    {"bg1": (30, 22, 60), "bg2": (72, 50, 140), "accent": (120, 230, 255), "card": (44, 32, 90)},
    {"bg1": (20, 20, 24), "bg2": (60, 60, 70), "accent": (255, 120, 40), "card": (36, 36, 44)},
]
GREEN, RED, YELLOW, WHITE, BLACK = (40, 200, 90), (235, 50, 45), (255, 214, 0), (255, 255, 255), (0, 0, 0)


def palette_for(seed):
    h = int(hashlib.md5(str(seed).encode()).hexdigest(), 16)
    return PALETTES[h % len(PALETTES)]


# ------------------------------------------------------------------ লেখা আঁকা
def text_size(d, txt, f):
    b = d.textbbox((0, 0), txt, font=f)
    return b[2] - b[0], b[3] - b[1]


def wrap(d, txt, f, maxw):
    words, lines, cur = txt.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if text_size(d, t, f)[0] <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def outlined(d, xy, txt, f, fill=WHITE, stroke=8, stroke_fill=BLACK, anchor="mm"):
    d.text(xy, txt, font=f, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill, anchor=anchor)


def icon(d, cx, cy, r, kind):
    """✅ / ❌ / ⚠ নিজে আঁকা (ইমোজি-ফন্টের ভরসায় নয়)"""
    if kind == "tip":
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=GREEN, outline=WHITE, width=max(3, r // 8))
        d.line([(cx - r * .45, cy + r * .02), (cx - r * .1, cy + r * .38), (cx + r * .5, cy - r * .35)],
               fill=WHITE, width=max(5, r // 4), joint="curve")
    elif kind == "myth":
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=RED, outline=WHITE, width=max(3, r // 8))
        k = r * .42
        d.line([(cx - k, cy - k), (cx + k, cy + k)], fill=WHITE, width=max(5, r // 4))
        d.line([(cx - k, cy + k), (cx + k, cy - k)], fill=WHITE, width=max(5, r // 4))
    elif kind == "warn":
        d.polygon([(cx, cy - r), (cx + r * 1.1, cy + r * .85), (cx - r * 1.1, cy + r * .85)], fill=YELLOW,
                  outline=BLACK)
        d.line([(cx, cy - r * .35), (cx, cy + r * .3)], fill=BLACK, width=max(4, r // 5))
        d.ellipse([cx - r * .1, cy + r * .48, cx + r * .1, cy + r * .68], fill=BLACK)


def headline(img, txt, mark, W, H, t, vertical):
    """ওপরের বড় লেখা (on_screen), পাশে ✅/❌ — প্রথম ০.২৫ সেকেন্ডে হালকা লাফিয়ে আসে"""
    if not txt:
        return
    d = ImageDraw.Draw(img)
    size = int((86 if vertical else 74) * min(1.0, 0.75 + t * 1.2))
    f = font(size)
    maxw = W * (0.78 if vertical else 0.62)
    lines = wrap(d, txt, f, maxw)[:2]
    y = H * (0.175 if vertical else 0.12)
    lh = size * 1.25
    widths = [text_size(d, ln, f)[0] for ln in lines]
    r = int(size * 0.55)
    ix = W / 2 - max(widths) / 2 - r - 22 if mark in ("tip", "myth", "warn") else None
    for i, ln in enumerate(lines):
        outlined(d, (W / 2 + (r if ix else 0) * 0.6, y + i * lh), ln, f, fill=(YELLOW if mark == "warn" else WHITE),
                 stroke=max(6, size // 11))
    if ix:
        icon(d, ix, y + (len(lines) - 1) * lh / 2, r, mark)


def subtitle(img, txt, W, H, vertical, low=False, y_frac=None):
    if not txt:
        return
    d = ImageDraw.Draw(img)
    size = (84 if low else 96) if vertical else 66
    f = font(size)
    lines = wrap(d, txt, f, W * 0.86)[:2]
    y0 = H * (y_frac or ((0.86 if low else 0.66) if vertical else (0.88 if low else 0.84)))
    if len(lines) > 1 and low:
        y0 -= size * 0.6
    for i, ln in enumerate(lines):
        has_num = bool(re.search(r"[0-9०-९]", ln))
        outlined(d, (W / 2, y0 + i * size * 1.2), ln, f, fill=(YELLOW if has_num else WHITE), stroke=max(7, size // 10))


def labels(img, track_pts, specs, W, H, vertical):
    """শরীরের অংশে তীর আর লেখা (যেমন 'कमर तक')"""
    d = ImageDraw.Draw(img)
    size = 66 if vertical else 50
    f = font(size)
    for lb in specs:
        p = track_pts.get(lb.get("bone"))
        if not p or p[2] <= 0 or not lb.get("text"):
            continue
        x, y = p[0] * W, p[1] * H
        if not (0.05 * W < x < 0.95 * W and 0.25 * H < y < 0.93 * H):
            continue
        side = 1 if x < W / 2 else -1
        tx, ty = x + side * W * 0.24, y - H * 0.05
        tx = min(max(tx, W * 0.2), W * 0.8)
        d.line([(x, y), (tx - side * 10, ty + size * 0.6)], fill=YELLOW, width=5)
        d.ellipse([x - 13, y - 13, x + 13, y + 13], fill=YELLOW, outline=BLACK, width=3)
        tw, th = text_size(d, lb["text"], f)
        d.rounded_rectangle([tx - tw / 2 - 22, ty - th / 2 - 16, tx + tw / 2 + 22, ty + th / 2 + 22], radius=18,
                            fill=(0, 0, 0), outline=YELLOW, width=4)
        d.text((tx, ty + 3), lb["text"], font=f, fill=YELLOW, anchor="mm")


def tag(img, txt, W, H):
    d = ImageDraw.Draw(img)
    f = font(30, bold=False)
    d.text((W * 0.04, H * 0.035), txt, font=f, fill=(255, 255, 255, 180), stroke_width=3, stroke_fill=BLACK)


# ------------------------------------------------------------------ তথ্য-কার্ড
def _wm():
    p = HERE / "assets/brand/help-logo.png"
    if not p.exists():
        return None
    im = Image.open(p).convert("RGBA")
    a = im.getchannel("A").point(lambda v: int(v * 0.07))
    im.putalpha(a)
    return im


WM = _wm()


def gradient(W, H, c1, c2):
    g = Image.new("RGB", (1, 256))
    for i in range(256):
        t = i / 255
        g.putpixel((0, i), tuple(int(c1[k] + (c2[k] - c1[k]) * t) for k in range(3)))
    return g.resize((W, H))


def card_frame(card, pal, W, H, t, dur, vertical, mark):
    """t = দৃশ্যের শুরু থেকে সেকেন্ড; জিনিসগুলো একে একে আসে"""
    img = gradient(W, H, pal["bg1"], pal["bg2"])
    d = ImageDraw.Draw(img)
    st = card.get("style", "big_number")
    title = card.get("title", "")
    ty = H * (0.2 if vertical else 0.14)
    if title:
        outlined(d, (W / 2, ty), title, font(80 if vertical else 66), fill=pal["accent"], stroke=6)
    appear = lambda k, n: t >= min(dur * 0.7, 0.35 + k * max(0.35, dur * 0.6 / max(1, n)))  # noqa: E731
    if st == "do_dont":
        dos = [str(x) for x in (card.get("do") or []) if str(x).strip()][:3]
        donts = [str(x) for x in (card.get("dont") or []) if str(x).strip()][:3]
        if vertical:
            boxes = [(GREEN, "करें", dos, "tip", H * 0.26), (RED, "न करें", donts, "myth", H * 0.52)]
            bw, hgt = W * 0.86, H * 0.235
        else:
            boxes = [(GREEN, "करें", dos, "tip", H * 0.27), (RED, "न करें", donts, "myth", H * 0.27)]
            bw, hgt = W * 0.42, H * 0.55
        n = len(dos) + len(donts)
        k = 0
        for bi, (col, head, items, kind, y) in enumerate(boxes):
            x0 = (W - bw) / 2 if vertical else (W * 0.06 if bi == 0 else W * 0.52)
            d.rounded_rectangle([x0, y, x0 + bw, y + hgt], radius=30, fill=pal["card"], outline=col, width=6)
            icon(d, x0 + 60, y + 60, 34, kind)
            d.text((x0 + 112, y + 60), head, font=font(56), fill=col, anchor="lm")
            # সব লেখা বাক্সে ধরাতে অক্ষরের মাপ ঠিক করা (লাইন একটার ওপর আরেকটা যাতে না পড়ে)
            room = hgt - 125
            for size in ((62, 56, 50, 44, 40) if vertical else (50, 46, 42, 38, 34)):
                fi = font(size, bold=True)
                wrapped = [wrap(d, "• " + it, fi, bw - 70)[:2] for it in items]
                need = sum(len(w) for w in wrapped) * size * 1.3 + max(0, len(items) - 1) * size * 0.35
                if need <= room:
                    break
            yy = y + 112
            for w in wrapped:
                if appear(k, n):
                    for ln in w:
                        d.text((x0 + 36, yy), ln, font=fi, fill=WHITE)
                        yy += size * 1.3
                else:
                    yy += len(w) * size * 1.3
                yy += size * 0.35
                k += 1
    elif st == "compare":
        cols = [(card.get("left", ""), card.get("left_label", ""), RED), (card.get("right", ""), card.get("right_label", ""), GREEN)]
        bw = W * 0.42
        bh = H * (0.3 if vertical else 0.52)
        cy = H * (0.48 if vertical else 0.52)
        f2 = font(50 if vertical else 42, bold=False)
        for i, (v, lbl, col) in enumerate(cols):
            if not appear(i, 2):
                continue
            cx = W * (0.265 + 0.47 * i)
            d.rounded_rectangle([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2], radius=30, fill=pal["card"],
                                outline=col, width=6)
            # মান: বাক্সে না ধরলে অক্ষর ছোট করে, দরকারে দুই লাইনে
            for size in (110, 96, 84, 72, 62, 54, 48):
                fv = font(size)
                lines = wrap(d, str(v), fv, bw - 60)
                if len(lines) <= 2 and all(text_size(d, ln, fv)[0] <= bw - 60 for ln in lines):
                    break
            lines = lines[:2]
            vy = cy - bh * 0.18 - (len(lines) - 1) * size * 0.55
            for j, ln in enumerate(lines):
                outlined(d, (cx, vy + j * size * 1.1), ln, fv, fill=col, stroke=5)
            for j, ln in enumerate(wrap(d, str(lbl), f2, bw - 50)[:3]):
                d.text((cx, cy + bh * 0.14 + j * (f2.size * 1.25)), ln, font=f2, fill=WHITE, anchor="mm")
        d.ellipse([W / 2 - 50, cy - 50, W / 2 + 50, cy + 50], fill=pal["accent"], outline=BLACK, width=4)
        d.text((W / 2, cy + 2), "VS", font=font(52), fill=BLACK, anchor="mm")
    elif st == "steps":
        steps = card.get("steps", [])[:5]
        f = font(66 if vertical else 54)
        y = H * (0.3 if vertical else 0.3)
        gap = (H * (0.46 if vertical else 0.5)) / max(1, len(steps))
        for i, s in enumerate(steps):
            if not appear(i, len(steps)):
                continue
            cx, cy = W * 0.13, y + i * gap
            d.ellipse([cx - 42, cy - 42, cx + 42, cy + 42], fill=pal["accent"])
            d.text((cx, cy), str(i + 1), font=font(56), fill=BLACK, anchor="mm")
            for j, ln in enumerate(wrap(d, s, f, W * 0.72)[:2]):
                d.text((W * 0.21, cy - 30 + j * 66), ln, font=f, fill=WHITE, anchor="lm")
    else:  # big_number
        num = card.get("number", "")
        s = min(1.0, t / 0.35)
        base = 300 if vertical else 260
        while base > 90 and text_size(d, num, font(base))[0] > W * 0.86:  # লম্বা সংখ্যা/লেখা পর্দায় ধরানো
            base -= 10
        f1 = font(int(base * (0.6 + 0.4 * s)))
        outlined(d, (W / 2, H * (0.42 if vertical else 0.44)), num, f1, fill=pal["accent"], stroke=10)
        f2 = font(64 if vertical else 54, bold=False)
        for j, ln in enumerate(wrap(d, card.get("line", ""), f2, W * 0.8)[:3]):
            d.text((W / 2, H * (0.58 if vertical else 0.64) + j * 76), ln, font=f2, fill=WHITE, anchor="mm")
    if mark in ("tip", "myth", "warn") and title:
        tw = text_size(d, title, font(80 if vertical else 66))[0]
        icon(d, W / 2 - tw / 2 - 60, ty, 38, mark)
    # হালকা লোগো-জলছাপ, যাতে কার্ড ফাঁকা না লাগে
    if WM is not None:
        k = int(min(W, H) * 0.5)
        wm = WM.resize((k, k))
        img.paste(wm, (int(W - k * 0.75), int(H - k * 0.75)), wm)
    return img


# ------------------------------------------------------------------ সাবটাইটেল টুকরো
def chunks(text, dur, maxw=4):
    words = text.split()
    groups, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= maxw or (len(cur) >= 2 and re.search(r"[,।!?…:;—]$", w)):
            groups.append(" ".join(cur))
            cur = []
    if cur:
        if groups and len(cur) == 1:
            groups[-1] += " " + cur[0]
        else:
            groups.append(" ".join(cur))
    total = sum(max(1, len(g)) for g in groups) or 1
    out, t = [], 0.0
    for g in groups:
        dt = dur * max(1, len(g)) / total
        out.append((t, t + dt, g.strip(" ,")))
        t += dt
    return out


# ------------------------------------------------------------------ ভিডিও জোড়া
def scene_frames(sc, frames_dir, track, W, H, fps, n, pal, vertical, tag_text):
    """একটা দৃশ্যের n-টা ফ্রেম (PIL Image) একে একে দেয়"""
    subs = chunks(sc.get("narration", ""), n / fps)
    shot = sc.get("shot") or {}
    lbls = shot.get("labels", [])
    files = sorted(Path(frames_dir).glob("f*.jpg")) if frames_dir else []
    for i in range(n):
        t = i / fps
        if sc.get("visual") in ("3d", "2d") and files:
            src = files[min(i, len(files) - 1)]
            img = Image.open(src).convert("RGB").resize((W, H), Image.LANCZOS)
            fno = int(src.stem[1:])
            if lbls and track:
                labels(img, track.get(str(fno), {}), lbls, W, H, vertical)
            if tag_text:
                tag(img, tag_text, W, H)
        else:
            img = card_frame(sc.get("card", {}), pal, W, H, t, n / fps, vertical, sc.get("mark", ""))
        if sc.get("visual") in ("3d", "2d"):
            headline(img, sc.get("on_screen", ""), sc.get("mark", ""), W, H, t, vertical)
        cur = next((g for a, b, g in subs if a <= t < b), "")
        if sc.get("visual") == "2d":  # আঁকা ছবিতে লেখা চরিত্রের বুকের ওপর নয়, একটু নিচে
            subtitle(img, cur, W, H, vertical, y_frac=sc.get("sub_y") or (0.775 if vertical else 0.86))
        else:
            subtitle(img, cur, W, H, vertical, low=sc.get("visual") != "3d")
        yield img


def build(script, scene_audio, scene_frames_dirs, out_path, kind, workdir, music_path=None, seed=0):
    """scene_audio: [(mp3, dur)], scene_frames_dirs: [dir or None]"""
    vertical = kind == "short"
    W, H = (1080, 1920) if vertical else (1920, 1080)
    fps = 24
    pal = palette_for(seed)
    workdir = Path(workdir)
    pad = 0.18
    # ১) কণ্ঠ জোড়া (প্রতিটা দৃশ্যের শেষে সামান্য বিরতি)
    durs, parts = [], []
    for i, (mp3, dur) in enumerate(scene_audio):
        dd = dur + pad
        durs.append(dd)
        parts.append(f"[{i}:a]apad=pad_dur={pad}[a{i}]")
    inputs = sum([["-i", str(m)] for m, _ in scene_audio], [])
    fc = ";".join(parts) + ";" + "".join(f"[a{i}]" for i in range(len(scene_audio))) + \
        f"concat=n={len(scene_audio)}:v=0:a=1[v]"
    voice = workdir / "voice_all.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", fc, "-map", "[v]",
                    "-ar", "44100", "-ac", "2", str(voice)], check=True)
    # ২) ফ্রেম আঁকা → ffmpeg
    silent = workdir / "silent.mp4"
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                          "-pix_fmt", "yuv420p", str(silent)], stdin=subprocess.PIPE)
    starts = []
    acc = 0.0
    total_frames = 0
    for i, sc in enumerate(script["scenes"]):
        starts.append(acc)
        n = max(1, round((acc + durs[i]) * fps) - total_frames)
        fdir = scene_frames_dirs[i]
        track = {}
        if fdir and Path(fdir).exists():
            for tj in Path(fdir).glob("track_*.json"):
                track.update(json.loads(tj.read_text()))
        tag_text = "3D चित्रण" if sc.get("visual") == "3d" else ""
        for img in scene_frames(sc, fdir, track, W, H, fps, n, pal, vertical, tag_text):
            p.stdin.write(img.tobytes())
        total_frames += n
        acc += durs[i]
    p.stdin.close()
    p.wait()
    total = acc
    # ৩) মিউজিক (কণ্ঠের নিচে চাপা) + দৃশ্য বদলে হালকা 'হুশ'
    a_in = ["-i", str(silent), "-i", str(voice)]
    has_music = bool(music_path and Path(music_path).exists())
    filt = "[1:a]volume=1.0,asplit=2[vo][vsc]" if has_music else "[1:a]volume=1.0[vo]"
    mix = "[vo]"
    n_in = 2
    if has_music:
        a_in += ["-stream_loop", "-1", "-i", str(music_path)]
        filt += (f";[{n_in}:a]atrim=0:{total + 1},volume=0.16,afade=t=in:d=1.5,afade=t=out:st={max(0, total - 2)}:d=2[mu]"
                 f";[mu][vsc]sidechaincompress=threshold=0.04:ratio=6:attack=20:release=300[mud]")
        mix = "[vo][mud]"
        n_in += 1
    if mix != "[vo]":
        filt += f";{mix}amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
    else:
        filt += ";[vo]loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *a_in, "-filter_complex", filt, "-map", "0:v", "-map", "[aout]",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(out_path)], check=True)
    return starts, total


def thumbnail(frame_path, text, out, kind, seed=0, mark="warn"):
    """থাম্বনেইল: সবচেয়ে নাটকীয় 3D ফ্রেম + বড় হিন্দি লেখা"""
    vertical = kind == "short"
    W, H = (1080, 1920) if vertical else (1280, 720)
    pal = palette_for(seed)
    try:
        img = Image.open(frame_path).convert("RGB")
        r = max(W / img.width, H / img.height)
        img = img.resize((int(img.width * r), int(img.height * r)), Image.LANCZOS)
        img = img.crop(((img.width - W) // 2, (img.height - H) // 2, (img.width - W) // 2 + W, (img.height - H) // 2 + H))
    except Exception:
        img = gradient(W, H, pal["bg1"], pal["bg2"])
    dark = Image.new("RGB", (W, H), (0, 0, 0))
    mask = Image.linear_gradient("L").resize((W, H)).point(lambda v: int(v * 0.55))
    img = Image.composite(dark, img, mask.transpose(Image.FLIP_TOP_BOTTOM) if not vertical else mask)
    d = ImageDraw.Draw(img)
    size = 150 if vertical else 112
    f = font(size)
    lines = wrap(d, text, f, W * 0.9)[:3]
    y = H * (0.18 if vertical else 0.2)
    for i, ln in enumerate(lines):
        outlined(d, (W / 2 if vertical else W * 0.05, y + i * size * 1.12), ln, f,
                 fill=(pal["accent"] if i == 0 else WHITE), stroke=12, anchor="mm" if vertical else "lm")
    icon(d, W - 120, H - 120, 70, mark)
    d.text((W * 0.04 if not vertical else W / 2, H - 70), "HELP Hindi", font=font(54), fill=WHITE,
           stroke_width=5, stroke_fill=BLACK, anchor="lm" if not vertical else "mm")
    img.save(out, quality=92)
    return out
