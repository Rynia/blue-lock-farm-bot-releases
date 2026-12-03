"""Generate a crisp Blue Lock-inspired desktop app icon (.ico & .png)."""

from __future__ import annotations

import math
import os
from PIL import Image, ImageDraw


def build_icon(out_dir: str) -> tuple[str, str]:
    os.makedirs(out_dir, exist_ok=True)
    # Draw at 4x supersampling (1024x1024) for razor-sharp anti-aliasing
    size = 1024
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Rounded dark midnight background
    pad = 48
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=220,
        fill=(11, 15, 25, 255),
        outline=(0, 212, 255, 230),
        width=18,
    )

    cx, cy = size // 2, size // 2

    # Subtle radial glow ring
    for r, alpha in [(365, 30), (345, 55), (325, 90)]:
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(0, 212, 255, alpha), width=16)

    # Dark gray timing wheel ring
    ring_r = 310
    ring_w = 64
    bbox = [cx - ring_r, cy - ring_r, cx + ring_r, cy + ring_r]
    draw.arc(bbox, start=0, end=360, fill=(45, 56, 78, 255), width=ring_w)

    # Bright Yellow 'Good' arc at top (-135 to -45 degrees)
    draw.arc(bbox, start=225, end=315, fill=(250, 224, 24, 255), width=ring_w)

    # Neon Green 'Perfect' zone in the middle of yellow (260 to 280 degrees)
    draw.arc(bbox, start=258, end=282, fill=(34, 235, 85, 255), width=ring_w + 6)

    # White striker needle pointing straight into the green Perfect zone!
    angle_rad = math.radians(-87)
    nx1 = cx + math.cos(angle_rad) * (ring_r - 58)
    ny1 = cy + math.sin(angle_rad) * (ring_r - 58)
    nx2 = cx + math.cos(angle_rad) * (ring_r + 58)
    ny2 = cy + math.sin(angle_rad) * (ring_r + 58)
    draw.line([(nx1, ny1), (nx2, ny2)], fill=(10, 14, 22, 255), width=42)
    draw.line([(nx1, ny1), (nx2, ny2)], fill=(255, 255, 255, 255), width=24)

    # Center Blue Lock soccer emblem (electric cyan core + crisp pentagon)
    ball_r = 165
    draw.ellipse(
        [cx - ball_r, cy - ball_r, cx + ball_r, cy + ball_r],
        fill=(18, 30, 52, 255),
        outline=(0, 212, 255, 255),
        width=16,
    )

    pent_r = 84
    pent_pts = []
    for i in range(5):
        a = math.radians(-90 + i * 72)
        pent_pts.append((cx + math.cos(a) * pent_r, cy + math.sin(a) * pent_r))
    draw.polygon(pent_pts, fill=(0, 212, 255, 255), outline=(255, 255, 255, 255))

    # Connect pentagon vertices to ball rim
    for i in range(5):
        a = math.radians(-90 + i * 72)
        p1 = (cx + math.cos(a) * pent_r, cy + math.sin(a) * pent_r)
        p2 = (cx + math.cos(a) * (ball_r - 8), cy + math.sin(a) * (ball_r - 8))
        draw.line([p1, p2], fill=(0, 212, 255, 220), width=14)

    # Inner white highlight dot
    draw.ellipse([cx - 26, cy - 26, cx + 26, cy + 26], fill=(11, 15, 25, 255))

    png_path = os.path.join(out_dir, "app_icon.png")
    ico_path = os.path.join(out_dir, "app_icon.ico")
    img_256 = img.resize((256, 256), Image.Resampling.LANCZOS)
    img_256.save(png_path, format="PNG")
    img.save(
        ico_path,
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )
    return ico_path, png_path


if __name__ == "__main__":
    base = os.path.dirname(os.path.abspath(__file__))
    ico, png = build_icon(os.path.join(base, "assets"))
    print("Generated:", ico, png)
