"""Dizayn dvigateli (Pillow). Hamma funksiyalar sinxron: asyncio.to_thread orqali chaqiriladi."""
import io
import os
import re
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

Image.MAX_IMAGE_PIXELS = 40_000_000

SIZES = {
    "banner": (1280, 720),
    "post": (1080, 1080),
    "story": (1080, 1920),
    "card": (1050, 600),
    "avatar": (512, 512),
    "cover": (1500, 500),
}
LAYOUTS = ["center", "left", "bottom", "frame", "badge", "split"]
FONTS = ["sans", "serif", "mono"]

# nomi, rang1, rang2, matn rangi
THEMES = {
    "blue": ("🔵 Blue", (37, 99, 235), (124, 58, 237), (255, 255, 255)),
    "sunset": ("🟠 Sunset", (249, 115, 22), (236, 72, 153), (255, 255, 255)),
    "green": ("🟢 Green", (16, 185, 129), (4, 120, 87), (255, 255, 255)),
    "dark": ("⚫ Dark", (17, 24, 39), (75, 85, 99), (255, 255, 255)),
    "red": ("🔴 Red", (239, 68, 68), (127, 29, 29), (255, 255, 255)),
    "ocean": ("🌊 Ocean", (6, 182, 212), (30, 64, 175), (255, 255, 255)),
    "purple": ("🟣 Purple", (168, 85, 247), (76, 29, 149), (255, 255, 255)),
    "rose": ("🌸 Rose", (251, 113, 133), (190, 24, 93), (255, 255, 255)),
    "gold": ("🟡 Gold", (253, 224, 71), (245, 158, 11), (41, 37, 36)),
    "light": ("⚪ Light", (248, 250, 252), (203, 213, 225), (15, 23, 42)),
}

_FONT_FILES = {
    "sans": ("DejaVuSans-Bold.ttf", "DejaVuSans.ttf"),
    "serif": ("DejaVuSerif-Bold.ttf", "DejaVuSerif.ttf"),
    "mono": ("DejaVuSansMono-Bold.ttf", "DejaVuSansMono.ttf"),
}
_FONT_DIRS = [
    "/usr/share/fonts/truetype/dejavu/",
    "/usr/share/fonts/dejavu/",
    "/usr/share/fonts/TTF/",
    "C:/Windows/Fonts/",
    "/Library/Fonts/",
    "/System/Library/Fonts/Supplemental/",
]
_FALLBACK = ("arialbd.ttf", "arial.ttf", "Arial Bold.ttf", "Arial.ttf")

_EMOJI = re.compile("[\U0001F000-\U0001FFFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D\u20E3]")


def clean_text(s: str) -> str:
    """DejaVu emoji chizolmaydi, shuning uchun emojilarni olib tashlaymiz."""
    return re.sub(r"[ \t]+", " ", _EMOJI.sub("", s or "")).strip()


@lru_cache(maxsize=64)
def _font(key: str, bold: bool, size: int):
    name = _FONT_FILES.get(key, _FONT_FILES["sans"])[0 if bold else 1]
    names = [name, _FALLBACK[0 if bold else 1], _FALLBACK[2 if bold else 3]]
    for d in _FONT_DIRS:
        for n in names:
            try:
                return ImageFont.truetype(d + n, size)
            except OSError:
                continue
    try:
        return ImageFont.truetype(name, size)
    except OSError:
        return ImageFont.load_default(size=size)


# ---------------------------------------------------------------- fon
def _gradient(size, c1, c2):
    w, h = size
    lg = Image.linear_gradient("L")
    hor = lg.rotate(90).resize((w, h))
    ver = lg.resize((w, h))
    mask = ImageChops.add(hor, ver, scale=2)
    return Image.composite(Image.new("RGB", size, c2), Image.new("RGB", size, c1), mask)


def _background(size, c1, c2, bg_path):
    grad = _gradient(size, c1, c2)
    if bg_path and os.path.exists(bg_path):
        try:
            photo = ImageOps.fit(Image.open(bg_path).convert("RGB"), size, Image.LANCZOS)
            return Image.blend(photo, grad, 0.42).convert("RGBA"), True
        except Exception:
            pass
    return grad.convert("RGBA"), False


def _decor(img):
    w, h = img.size
    s = max(w, h)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse((-s * 0.12, -s * 0.2, s * 0.3, s * 0.22), fill=(255, 255, 255, 34))
    d.ellipse((w - s * 0.28, h - s * 0.3, w + s * 0.2, h + s * 0.18), fill=(255, 255, 255, 28))
    d.ellipse((w * 0.55, -s * 0.08, w * 0.55 + s * 0.14, s * 0.06), fill=(255, 255, 255, 22))
    return Image.alpha_composite(img, layer)


# ---------------------------------------------------------------- matn
def _wrap(draw, text, font, max_w):
    lines = []
    for para in text.split("\n"):
        line = ""
        for word in para.split():
            if draw.textlength(word, font=font) > max_w:  # juda uzun so'z: belgilab bo'lamiz
                if line:
                    lines.append(line)
                    line = ""
                chunk = ""
                for ch in word:
                    if draw.textlength(chunk + ch, font=font) > max_w and chunk:
                        lines.append(chunk)
                        chunk = ch
                    else:
                        chunk += ch
                line = chunk
                continue
            test = f"{line} {word}".strip()
            if draw.textlength(test, font=font) <= max_w:
                line = test
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return [ln for ln in lines if ln != ""] or [""]


def _measure(draw, title, sub, fk, box_w, box_h, tsize):
    while True:
        tf = _font(fk, True, tsize)
        ssize = max(12, int(tsize * 0.42))
        sf = _font(fk, False, ssize)
        tl = _wrap(draw, title, tf, box_w)
        sl = _wrap(draw, sub, sf, box_w) if sub else []
        tg, sg = int(tsize * 1.2), int(ssize * 1.45)
        pad = int(ssize * 0.9) if sl else 0
        total = len(tl) * tg + (pad + len(sl) * sg if sl else 0)
        if (total <= box_h and len(tl) <= 5) or tsize <= 16:
            break
        tsize = int(tsize * 0.92)
    width = max([draw.textlength(x, font=tf) for x in tl] + [draw.textlength(x, font=sf) for x in sl] + [1])
    return dict(tf=tf, sf=sf, tl=tl, sl=sl, tg=tg, sg=sg, pad=pad, total=total, width=width, ts=tsize)


def _draw_text(draw, t, x, y, align, tcolor, scolor, shadow=True):
    for ln in t["tl"]:
        w = draw.textlength(ln, font=t["tf"])
        px = x if align == "left" else x - w / 2
        if shadow:
            draw.text((px + 2, y + 3), ln, font=t["tf"], fill=(0, 0, 0, 70))
        draw.text((px, y), ln, font=t["tf"], fill=tcolor)
        y += t["tg"]
    if t["sl"]:
        y += t["pad"]
        for ln in t["sl"]:
            w = draw.textlength(ln, font=t["sf"])
            px = x if align == "left" else x - w / 2
            draw.text((px, y), ln, font=t["sf"], fill=scolor)
            y += t["sg"]


# ---------------------------------------------------------------- logo
def _load_logo(logo_path, max_w, max_h):
    if not (logo_path and os.path.exists(logo_path)):
        return None
    try:
        logo = Image.open(logo_path).convert("RGBA")
    except Exception:
        return None
    logo.thumbnail((int(max_w), int(max_h)), Image.LANCZOS)
    return logo


# ---------------------------------------------------------------- asosiy render
def render(kind, title, subtitle, layout="center", theme="blue", font="sans",
           bg_path=None, logo_path=None, fmt="PNG", watermark="") -> bytes:
    size = SIZES.get(kind, SIZES["banner"])
    W, H = size
    _, c1, c2, txt = THEMES.get(theme, THEMES["blue"])
    title, subtitle = clean_text(title), clean_text(subtitle)

    img, has_photo = _background(size, c1, c2, bg_path)
    if not has_photo:
        img = _decor(img)

    m = int(min(W, H) * 0.08)
    base = int(min(W, H * 1.6) * 0.10)
    tcol = txt
    scol = txt + (215,)
    logo_xy = (m, int(m * 0.85))
    draw = ImageDraw.Draw(img, "RGBA")

    logo = _load_logo(logo_path, W * 0.26, H * 0.15)
    # logo bo'lsa, matn uning ostidan boshlanadi (ustma-ust tushmasin)
    top = (logo_xy[1] + logo.height + m * 0.35) if logo else m
    avail = H - m - top

    if layout == "left":
        t = _measure(draw, title, subtitle, font, W * 0.72, avail, base)
        y = max((H - t["total"]) / 2, top)
        bar = max(6, int(min(W, H) * 0.012))
        draw.rounded_rectangle((m, y, m + bar, y + t["total"]), radius=bar // 2, fill=txt + (230,))
        _draw_text(draw, t, m + bar + int(m * 0.5), y, "left", tcol, scol)

    elif layout == "bottom":
        gh = int(H * 0.65)
        alpha = Image.linear_gradient("L").resize((W, gh)).point(lambda v: int(v * 0.82))
        shade = Image.new("RGBA", (W, gh), (0, 0, 0, 255))
        shade.putalpha(alpha)
        img.alpha_composite(shade, (0, H - gh))
        draw = ImageDraw.Draw(img, "RGBA")
        t = _measure(draw, title, subtitle, font, W - 2 * m, H * 0.5, int(base * 0.95))
        # pastki qism qora soya ustida: oq matn hamma temada o'qiladi
        _draw_text(draw, t, m, H - m - t["total"], "left", (255, 255, 255), (255, 255, 255, 215), shadow=False)

    elif layout == "frame":
        inset = int(min(W, H) * 0.05)
        bw = max(4, int(min(W, H) * 0.012))
        draw.rectangle((inset, inset, W - inset, H - inset), outline=txt + (235,), width=bw)
        logo_xy = (inset + m * 0.6, inset + m * 0.6)
        top = (logo_xy[1] + logo.height + m * 0.3) if logo else inset + m
        avail = H - inset - m - top
        t = _measure(draw, title, subtitle, font, W - 2 * (inset + m), avail, base)
        _draw_text(draw, t, W / 2, max((H - t["total"]) / 2, top), "center", tcol, scol)

    elif layout == "badge":
        pad = int(min(W, H) * 0.06)
        t = _measure(draw, title, subtitle, font, W * 0.74 - 2 * pad, min(H * 0.7, avail) - 2 * pad, int(base * 0.9))
        cw, ch = t["width"] + 2 * pad, t["total"] + 2 * pad
        x0, y0 = (W - cw) / 2, max((H - ch) / 2, top)
        draw.rounded_rectangle((x0 + 6, y0 + 10, x0 + cw + 6, y0 + ch + 10), radius=int(pad * 0.6), fill=(0, 0, 0, 55))
        draw.rounded_rectangle((x0, y0, x0 + cw, y0 + ch), radius=int(pad * 0.6), fill=(255, 255, 255, 242))
        draw.rounded_rectangle((x0, y0, x0 + cw, y0 + max(8, pad // 4)), radius=int(pad * 0.3), fill=c1 + (255,))
        _draw_text(draw, t, x0 + pad, y0 + pad, "left", (15, 23, 42), (71, 85, 105), shadow=False)

    elif layout == "split":
        pw = int(W * 0.62)
        light = txt != (255, 255, 255) and sum(txt) < 300  # och temalar: oq panel
        panel = (255, 255, 255, 238) if light or theme == "light" else tuple(int(c * 0.42) for c in c1) + (238,)
        draw.polygon([(0, 0), (pw + int(W * 0.07), 0), (pw, H), (0, H)], fill=panel)
        dark_text = panel[:3] == (255, 255, 255)
        t = _measure(draw, title, subtitle, font, pw - 2 * m, avail, int(base * 0.9))
        _draw_text(draw, t, m, max((H - t["total"]) / 2, top), "left",
                   (15, 23, 42) if dark_text else (255, 255, 255),
                   (71, 85, 105) if dark_text else (255, 255, 255, 215), shadow=not dark_text)

    else:  # center
        t = _measure(draw, title, subtitle, font, W - 2 * m, avail, base)
        _draw_text(draw, t, W / 2, max((H - t["total"]) / 2, top), "center", tcol, scol)

    if logo:
        img.paste(logo, (int(logo_xy[0]), int(logo_xy[1])), logo)

    if watermark:
        wsize = max(14, int(min(W, H) * 0.032))
        wf = _font(font, True, wsize)
        wdraw = ImageDraw.Draw(img, "RGBA")
        wtext = clean_text(watermark)
        tw = wdraw.textlength(wtext, font=wf)
        wx, wy = W - tw - wsize, H - wsize * 2
        wdraw.text((wx + 1, wy + 2), wtext, font=wf, fill=(0, 0, 0, 110))
        wdraw.text((wx, wy), wtext, font=wf, fill=(255, 255, 255, 205))

    out = io.BytesIO()
    rgb = img.convert("RGB")
    if fmt.upper() == "JPEG":
        rgb.save(out, "JPEG", quality=90)
    else:
        rgb.save(out, "PNG")
    return out.getvalue()


# ---------------------------------------------------------------- yordamchilar
def save_bg(data: bytes, path: str):
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    img.thumbnail((2000, 2000), Image.LANCZOS)
    img.save(path, "JPEG", quality=92)


def save_logo(data: bytes, path: str):
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGBA")
    img.thumbnail((1024, 1024), Image.LANCZOS)
    img.save(path, "PNG")


_session = None


def remove_bg(data: bytes) -> bytes:
    global _session
    from rembg import new_session, remove  # kech import: bot tez ishga tushadi

    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    img.thumbnail((1600, 1600), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    if _session is None:
        _session = new_session()
    return remove(buf.getvalue(), session=_session)
