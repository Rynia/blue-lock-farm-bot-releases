"""High-DPI 4x supersampled vector icons, stacked ratio bars, and hourly charts rendered with Pillow."""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFont

# Cache CTkImages by key so icons are rendered once and reused with zero overhead
_ICON_CACHE: Dict[Tuple[str, str, int], ctk.CTkImage] = {}


def _hex_rgba(hex_color: str, alpha: int = 255) -> Tuple[int, int, int, int]:
    h = hex_color.lstrip("#")
    if len(h) == 6:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha
    return 255, 255, 255, alpha


def get_nav_icon(name: str, color: str = "#94A3B8", size: int = 18) -> ctk.CTkImage:
    """Render a crisp 4x supersampled Lucide-style vector icon as a CTkImage."""
    key = (name, color, size)
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]

    s = size * 4  # 4x supersampling for razor-sharp anti-aliasing
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = _hex_rgba(color, 255)
    soft = _hex_rgba(color, 55)
    w = max(5, int(s * 0.088))

    if name == "live":
        # Crisp lightning bolt
        pts = [
            (s * 0.56, s * 0.09),
            (s * 0.21, s * 0.55),
            (s * 0.49, s * 0.55),
            (s * 0.43, s * 0.91),
            (s * 0.79, s * 0.44),
            (s * 0.52, s * 0.44),
        ]
        d.polygon(pts, fill=soft, outline=c)
        d.line(pts + [pts[0]], fill=c, width=max(4, w - 1), joint="curve")

    elif name == "matches":
        # 3 ascending analytics bars
        bars = [
            (0.16, 0.54, 0.33, 0.86),
            (0.42, 0.30, 0.59, 0.86),
            (0.68, 0.14, 0.85, 0.86),
        ]
        for x0, y0, x1, y1 in bars:
            d.rounded_rectangle([s * x0, s * y0, s * x1, s * y1], radius=s * 0.06, fill=soft, outline=c, width=w)

    elif name == "rewards":
        # Trophy cup
        d.rounded_rectangle([s * 0.28, s * 0.14, s * 0.72, s * 0.54], radius=s * 0.12, fill=soft, outline=c, width=w)
        # Handles
        d.arc([s * 0.12, s * 0.20, s * 0.32, s * 0.44], start=90, end=270, fill=c, width=w)
        d.arc([s * 0.68, s * 0.20, s * 0.88, s * 0.44], start=270, end=90, fill=c, width=w)
        # Stem & base
        d.line([(s * 0.50, s * 0.54), (s * 0.50, s * 0.78)], fill=c, width=w)
        d.rounded_rectangle([s * 0.30, s * 0.77, s * 0.70, s * 0.88], radius=s * 0.05, fill=c)

    elif name == "daily":
        # Calendar with top rings & clock dot
        d.rounded_rectangle([s * 0.14, s * 0.22, s * 0.86, s * 0.86], radius=s * 0.12, fill=soft, outline=c, width=w)
        d.line([(s * 0.15, s * 0.42), (s * 0.85, s * 0.42)], fill=c, width=w)
        d.line([(s * 0.33, s * 0.12), (s * 0.33, s * 0.28)], fill=c, width=w)
        d.line([(s * 0.67, s * 0.12), (s * 0.67, s * 0.28)], fill=c, width=w)
        # Grid dots
        for gx in (0.32, 0.50, 0.68):
            for gy in (0.58, 0.72):
                r = s * 0.045
                d.ellipse([s * gx - r, s * gy - r, s * gx + r, s * gy + r], fill=c)

    elif name == "memory":
        # Radar / Smartphone & signal waves
        d.rounded_rectangle([s * 0.26, s * 0.12, s * 0.74, s * 0.88], radius=s * 0.11, fill=soft, outline=c, width=w)
        d.line([(s * 0.42, s * 0.76), (s * 0.58, s * 0.76)], fill=c, width=w)
        # Center node
        r = s * 0.09
        d.ellipse([s * 0.5 - r, s * 0.42 - r, s * 0.5 + r, s * 0.42 + r], fill=c)

    elif name == "settings":
        # Clean 3-slider control icon (much sharper than tiny gear)
        ys = (0.26, 0.50, 0.74)
        knobs = (0.36, 0.66, 0.44)
        for y, kx in zip(ys, knobs):
            d.line([(s * 0.14, s * y), (s * 0.86, s * y)], fill=c, width=w)
            r = s * 0.09
            d.ellipse([s * kx - r, s * y - r, s * kx + r, s * y + r], fill=(10, 16, 32, 255), outline=c, width=w)

    elif name == "guide":
        # Open book / info circle
        d.ellipse([s * 0.14, s * 0.14, s * 0.86, s * 0.86], fill=soft, outline=c, width=w)
        r = s * 0.055
        d.ellipse([s * 0.5 - r, s * 0.30 - r, s * 0.5 + r, s * 0.30 + r], fill=c)
        d.line([(s * 0.50, s * 0.45), (s * 0.50, s * 0.71)], fill=c, width=w)

    elif name == "play":
        pts = [(s * 0.26, s * 0.16), (s * 0.82, s * 0.50), (s * 0.26, s * 0.84)]
        d.polygon(pts, fill=c)

    elif name == "stop":
        d.rounded_rectangle([s * 0.22, s * 0.22, s * 0.78, s * 0.78], radius=s * 0.12, fill=c)

    elif name == "scan":
        # Target crosshair
        d.ellipse([s * 0.20, s * 0.20, s * 0.80, s * 0.80], outline=c, width=w)
        d.line([(s * 0.50, s * 0.08), (s * 0.50, s * 0.26)], fill=c, width=w)
        d.line([(s * 0.50, s * 0.74), (s * 0.50, s * 0.92)], fill=c, width=w)
        d.line([(s * 0.08, s * 0.50), (s * 0.26, s * 0.50)], fill=c, width=w)
        d.line([(s * 0.74, s * 0.50), (s * 0.92, s * 0.50)], fill=c, width=w)
        r = s * 0.08
        d.ellipse([s * 0.5 - r, s * 0.5 - r, s * 0.5 + r, s * 0.5 + r], fill=c)

    elif name == "wheel":
        # Target ring with green arc accent
        d.ellipse([s * 0.16, s * 0.16, s * 0.84, s * 0.84], outline=soft, width=w + 2)
        d.arc([s * 0.16, s * 0.16, s * 0.84, s * 0.84], start=210, end=330, fill=c, width=w + 2)
        r = s * 0.09
        d.ellipse([s * 0.5 - r, s * 0.5 - r, s * 0.5 + r, s * 0.5 + r], fill=c)

    elif name == "moves":
        # Ball / target action diamond
        pts = [(s * 0.50, s * 0.12), (s * 0.88, s * 0.50), (s * 0.50, s * 0.88), (s * 0.12, s * 0.50)]
        d.polygon(pts, fill=soft, outline=c)
        d.line(pts + [pts[0]], fill=c, width=max(4, w - 1))

    elif name == "folder":
        pts = [
            (s * 0.12, s * 0.24),
            (s * 0.42, s * 0.24),
            (s * 0.50, s * 0.34),
            (s * 0.88, s * 0.34),
            (s * 0.88, s * 0.82),
            (s * 0.12, s * 0.82),
        ]
        d.polygon(pts, fill=soft, outline=c)
        d.line(pts + [pts[0]], fill=c, width=max(4, w - 1))

    pil_final = img.resize((size, size), Image.Resampling.LANCZOS)
    ctk_img = ctk.CTkImage(light_image=pil_final, dark_image=pil_final, size=(size, size))
    _ICON_CACHE[key] = ctk_img
    return ctk_img


def render_stacked_bar_image(
    segments: List[Tuple[float, str]],
    width: int = 190,
    height: int = 7,
    bg_hex: str = "#162036",
) -> ctk.CTkImage:
    """Render a crisp anti-aliased multi-color rounded progress bar for KPI cards."""
    scale = 3
    W, H = width * scale, height * scale
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    rad = H // 2
    d.rounded_rectangle([0, 0, W - 1, H - 1], radius=rad, fill=_hex_rgba(bg_hex, 255))

    total = sum(max(0.0, v) for v, _ in segments)
    if total > 0:
        # Render segments onto mask so ends stay cleanly rounded
        bar_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        bd = ImageDraw.Draw(bar_layer)
        x = 0.0
        for val, col in segments:
            if val <= 0:
                continue
            seg_w = (val / total) * W
            x2 = min(W, x + seg_w)
            if x2 > x:
                bd.rectangle([int(round(x)), 0, int(round(x2)), H], fill=_hex_rgba(col, 255))
            x = x2
        mask = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, H - 1], radius=rad, fill=255)
        img.paste(bar_layer, (0, 0), mask)

    out = img.resize((width, height), Image.Resampling.LANCZOS)
    return ctk.CTkImage(light_image=out, dark_image=out, size=(width, height))


def render_hourly_chart_image(
    hourly_data: List[Tuple[str, int, int, int]],
    width: int = 780,
    height: int = 104,
) -> ctk.CTkImage:
    """
    Render a sleek 24-hour (00..23) stacked activity bar chart for the Daily Archive tab:
      Cyan = Shoot for goal, Gold = Keep ball, Violet = Pass to Player A.
    """
    scale = 2
    W, H = width * scale, height * scale
    img = Image.new("RGBA", (W, H), _hex_rgba("#060B15", 255))
    d = ImageDraw.Draw(img)

    # Map hour '00'..'23' -> (shoot, keep, pass_a)
    by_hr: Dict[int, Tuple[int, int, int]] = {h: (0, 0, 0) for h in range(24)}
    for hr_lbl, s_cnt, k_cnt, a_cnt in hourly_data:
        try:
            hh = int(hr_lbl.split(":")[0])
            if 0 <= hh <= 23:
                by_hr[hh] = (s_cnt, k_cnt, a_cnt)
        except Exception:
            pass

    max_tot = max((s + k + a for s, k, a in by_hr.values()), default=0)
    pad_l, pad_r, pad_t, pad_b = 18 * scale, 14 * scale, 14 * scale, 22 * scale
    plot_w = W - pad_l - pad_r
    plot_h = H - pad_t - pad_b

    # Subtle horizontal gridlines
    for frac in (0.0, 0.5, 1.0):
        gy = int(pad_t + plot_h * (1.0 - frac))
        d.line([(pad_l, gy), (W - pad_r, gy)], fill=_hex_rgba("#18243D", 255), width=scale)

    try:
        font = ImageFont.truetype("segoeui.ttf", 9 * scale)
        font_val = ImageFont.truetype("segoeuib.ttf", 8 * scale)
    except Exception:
        font = ImageFont.load_default()
        font_val = font

    slot_w = plot_w / 24.0
    bar_w = max(8 * scale, int(slot_w * 0.62))

    for h in range(24):
        s_cnt, k_cnt, a_cnt = by_hr[h]
        tot = s_cnt + k_cnt + a_cnt
        cx = pad_l + (h + 0.5) * slot_w
        x0 = int(cx - bar_w / 2)
        x1 = int(cx + bar_w / 2)
        base_y = pad_t + plot_h

        if tot > 0 and max_tot > 0:
            total_px = max(4 * scale, int((tot / float(max_tot)) * (plot_h - 4 * scale)))
            # Stacked bottom-to-top: Shoot (Cyan), Keep (Gold), Pass A (Violet)
            y_cur = base_y
            for cnt, col in ((s_cnt, "#00D9FF"), (k_cnt, "#FBBF24"), (a_cnt, "#A855F7")):
                if cnt <= 0:
                    continue
                seg_h = max(2 * scale, int(round((cnt / float(tot)) * total_px)))
                y_top = max(pad_t, y_cur - seg_h)
                d.rounded_rectangle([x0, y_top, x1, y_cur], radius=2 * scale, fill=_hex_rgba(col, 240))
                y_cur = y_top
            # Tiny count label on peak bars
            if tot == max_tot or tot >= max_tot * 0.65:
                txt = str(tot)
                d.text((cx - len(txt) * 2.5 * scale, max(2, y_cur - 12 * scale)), txt, fill=_hex_rgba("#E2E8F0", 230), font=font_val)
        else:
            # Inactive hour subtle tick
            d.rounded_rectangle([x0, base_y - 2 * scale, x1, base_y], radius=scale, fill=_hex_rgba("#18253E", 200))

        # X-axis hour labels every 2 hours
        if h % 2 == 0:
            lbl = f"{h:02d}"
            d.text((cx - 5.5 * scale, base_y + 4 * scale), lbl, fill=_hex_rgba("#64748B", 255), font=font)

    out = img.resize((width, height), Image.Resampling.LANCZOS)
    return ctk.CTkImage(light_image=out, dark_image=out, size=(width, height))
