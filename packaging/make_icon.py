"""Generate a crisp multi-size Windows .ico icon for VoiceType."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw

OUT_PATH = Path(__file__).resolve().parent / "icon.ico"


def render_icon(size: int) -> Image.Image:
    s = size * 4
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    pad = int(s * 0.05)
    d.ellipse([pad, pad, s - pad, s - pad], fill=(79, 70, 229, 255), outline=(129, 140, 248, 255), width=max(2, s // 32))

    cx = s // 2
    mic_w = int(s * 0.22)
    mic_h = int(s * 0.34)
    mic_top = int(s * 0.20)
    d.rounded_rectangle(
        [cx - mic_w // 2, mic_top, cx + mic_w // 2, mic_top + mic_h],
        radius=mic_w // 2,
        fill=(255, 255, 255, 255),
    )

    stroke = max(3, int(s * 0.06))
    arc_r = int(s * 0.20)
    arc_cy = int(s * 0.44)
    d.arc(
        [cx - arc_r, arc_cy - arc_r, cx + arc_r, arc_cy + arc_r],
        start=0,
        end=180,
        fill=(255, 255, 255, 255),
        width=stroke,
    )

    stem_top = arc_cy + arc_r - stroke // 2
    stem_bot = int(s * 0.77)
    d.line([cx, stem_top, cx, stem_bot], fill=(255, 255, 255, 255), width=stroke)
    base_half = int(s * 0.13)
    d.line([cx - base_half, stem_bot, cx + base_half, stem_bot], fill=(255, 255, 255, 255), width=stroke)

    return img.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    sizes = [16, 24, 32, 48, 64, 128, 256]
    imgs = [render_icon(sz) for sz in sizes]
    imgs[-1].save(OUT_PATH, format="ICO", sizes=[(sz, sz) for sz in sizes], append_images=imgs[:-1])
    print(f"Saved icon: {OUT_PATH}")


if __name__ == "__main__":
    main()
