"""Help Hindi — logo and banner."""
import math
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ANTON = "/usr/share/fonts/truetype/google-fonts/ofl/anton/Anton-Regular.ttf"
HINDI_B = "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf"
OUT = "/home/claude/help-brand/"

NAVY = (10, 28, 54)
NAVY2 = (18, 52, 94)
RED = (232, 52, 38)
WHITE = (255, 255, 255)
YELLOW = (255, 198, 26)
BLACK = (18, 18, 18)


def radial_bg(w, h, c_in, c_out, cx=None, cy=None):
    cx = w / 2 if cx is None else cx
    cy = h / 2 if cy is None else cy
    small = Image.new("RGB", (w // 8, h // 8))
    px = small.load()
    maxd = math.hypot(max(cx, w - cx), max(cy, h - cy)) / 8
    for y in range(h // 8):
        for x in range(w // 8):
            t = min(1, math.hypot(x - cx / 8, y - cy / 8) / maxd)
            px[x, y] = tuple(int(c_in[i] + (c_out[i] - c_in[i]) * t) for i in range(3))
    return small.resize((w, h), Image.BICUBIC)


def lifebuoy(size, ring=0.30):
    """White/red rescue ring with rope, transparent background."""
    S = size * 4
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = S / 2
    R = S * 0.48
    r = R * (1 - ring * 1.6)
    # shadow
    sh = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([c - R, c - R + S * 0.02, c + R, c + R + S * 0.02], fill=(0, 0, 0, 120))
    sh = sh.filter(ImageFilter.GaussianBlur(S * 0.015))
    im.alpha_composite(sh)
    d.ellipse([c - R, c - R, c + R, c + R], fill=WHITE)
    for k in range(4):
        a0 = 45 * (2 * k) - 22.5 + 45
        d.pieslice([c - R, c - R, c + R, c + R], a0, a0 + 45, fill=RED)
    # hole
    d.ellipse([c - r, c - r, c + r, c + r], fill=(0, 0, 0, 0))
    # rope bands
    rope = (230, 220, 200)
    for k in range(4):
        ang = math.radians(45 * (2 * k) + 45 + 22.5 - 22.5)
        for off in (-0.06, 0.06):
            a = ang + off
            x1, y1 = c + math.cos(a) * (r + S * 0.006), c + math.sin(a) * (r + S * 0.006)
            x2, y2 = c + math.cos(a) * (R - S * 0.006), c + math.sin(a) * (R - S * 0.006)
            d.line([x1, y1, x2, y2], fill=rope, width=int(S * 0.012))
    # outline
    d.ellipse([c - R, c - R, c + R, c + R], outline=(0, 0, 0, 90), width=int(S * 0.006))
    d.ellipse([c - r, c - r, c + r, c + r], outline=(0, 0, 0, 90), width=int(S * 0.006))
    # glossy highlight
    return im.resize((size, size), Image.LANCZOS), r / S * size


def text_center(d, xy, txt, font, fill, stroke=0, stroke_fill=None, **kw):
    d.text(xy, txt, font=font, fill=fill, anchor="mm", stroke_width=stroke,
           stroke_fill=stroke_fill, **kw)


# ---------------- logo 800x800 ----------------
def make_logo():
    W = 800
    im = radial_bg(W, W, NAVY2, NAVY).convert("RGBA")
    buoy, hole = lifebuoy(int(W * 0.92))
    off = (W - buoy.width) // 2
    im.alpha_composite(buoy, (off, off))
    d = ImageDraw.Draw(im)
    # dark plate inside hole
    c = W / 2
    d.ellipse([c - hole, c - hole, c + hole, c + hole], fill=NAVY)
    f = ImageFont.truetype(ANTON, 205)
    text_center(d, (c, c + 4), "HELP", f, YELLOW, stroke=6, stroke_fill=BLACK)
    im.convert("RGB").save(OUT + "help-logo.png")


# ---------------- banner 2560x1440 ----------------
def hazard(w, h):
    im = Image.new("RGB", (w, h), YELLOW)
    d = ImageDraw.Draw(im)
    step = 90
    for x in range(-h, w + h, step * 2):
        d.polygon([(x, h), (x + step, h), (x + step + h, 0), (x + h, 0)], fill=BLACK)
    return im


def make_banner():
    W, H = 2560, 1440
    im = radial_bg(W, H, NAVY2, NAVY, cx=W / 2, cy=H / 2).convert("RGBA")
    d = ImageDraw.Draw(im)
    # hazard stripes top and bottom (outside safe area on most devices)
    sw = 70
    im.paste(hazard(W, sw), (0, 0))
    im.paste(hazard(W, sw), (0, H - sw))
    # safe area 1546x423 centred
    sx0, sy0 = (W - 1546) // 2, (H - 423) // 2
    f_big = ImageFont.truetype(ANTON, 160)
    f_hi = ImageFont.truetype(HINDI_B, 46)
    f_line = ImageFont.truetype(HINDI_B, 62)
    f_sub = ImageFont.truetype(HINDI_B, 42)
    f_p = ImageFont.truetype(HINDI_B, 36)
    ptxt = "हर दिन शाम 7 बजे नया वीडियो"
    def box(t, f):
        b = d.textbbox((0, 0), t, font=f, anchor="lt")
        return b[2] - b[0], b[3] - b[1], b
    hw, hh, hb = box("HELP", f_big)
    iw, ih, ib = box("हिंदी", f_hi)
    lw, lh, lb = box("मुसीबत में क्या करें?", f_line)
    uw, uh, ub = box("जान बचाने के आसान और सही तरीके", f_sub)
    pw0, ph0, pb = box(ptxt, f_p)
    pw, ph = pw0 + 64, 62
    g1, g2, g3 = 26, 14, 24
    block_h = hh + g1 + lh + g2 + uh + g3 + ph
    block_w = max(hw + 24 + iw, lw, uw, pw)
    B = 340
    gap = 60
    total_w = B + gap + block_w
    x0 = sx0 + (1546 - total_w) // 2
    cy = sy0 + 423 // 2
    buoy, _ = lifebuoy(B)
    im.alpha_composite(buoy, (x0, cy - B // 2))
    tx = x0 + B + gap
    y = cy - block_h // 2
    d.text((tx - hb[0], y - hb[1]), "HELP", font=f_big, fill=YELLOW, stroke_width=5, anchor="lt", stroke_fill=BLACK)
    d.text((tx + hw + 24 - ib[0], y + hh - ih - 6 - ib[1]), "हिंदी", font=f_hi, fill=WHITE, anchor="lt")
    y += hh + g1
    d.text((tx - lb[0], y - lb[1]), "मुसीबत में क्या करें?", font=f_line, fill=WHITE, anchor="lt")
    y += lh + g2
    d.text((tx - ub[0], y - ub[1]), "जान बचाने के आसान और सही तरीके", font=f_sub, fill=(200, 215, 235), anchor="lt")
    y += uh + g3
    d.rounded_rectangle([tx, y, tx + pw, y + ph], radius=31, fill=RED)
    d.text((tx + pw / 2, y + ph / 2), ptxt, font=f_p, fill=WHITE, anchor="mm")
    print("block", block_w, block_h, "safe ok:", y + ph <= sy0 + 423, cy - block_h // 2 >= sy0, x0 >= sx0, x0+total_w <= sx0+1546)

    im.convert("RGB").save(OUT + "help-banner.png", optimize=True)
    # preview with safe area box
    pv = im.convert("RGB").copy()
    ImageDraw.Draw(pv).rectangle([sx0, sy0, sx0 + 1546, sy0 + 423], outline=(0, 255, 0), width=4)
    pv.resize((1280, 720)).save(OUT + "preview-banner.jpg")


make_logo()
make_banner()
print("ok")
