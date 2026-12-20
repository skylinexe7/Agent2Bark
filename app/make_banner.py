#!/usr/bin/env python3
"""Build the Agent2Bark promotional banner.

Two variants are produced:
  banner-agent2bark.png       current app icon (white tile + robot + SMS)
  banner-agent2bark-line.png  white line-art version on the dark background

Run with the bundled DSH Python (Pillow).
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parent
ICON = ROOT / "icon" / "AppIcon-1024.png"
OUT = ROOT.parent / "assets"
FONT_PATH = "/System/Library/Fonts/HelveticaNeue.ttc"
BG = (26, 28, 33)
WHITE = (255, 255, 255, 255)
TEXT = "Agent2Bark"
WIDTH, HEIGHT = 1280, 184


def font(size: int) -> ImageFont.FreeTypeFont:
    # index 0 is Helvetica Neue Regular.
    return ImageFont.truetype(FONT_PATH, size, index=0)


def put_text(img: Image.Image, text: str) -> None:
    draw = ImageDraw.Draw(img)
    f = font(72)
    bbox = draw.textbbox((0, 0), text, font=f)
    text_height = bbox[3] - bbox[1]
    x = 208
    y = (HEIGHT - text_height) / 2 - bbox[1]
    draw.text((x, y), text, font=f, fill=WHITE)


def make_tile_banner() -> Image.Image:
    canvas = Image.new("RGBA", (WIDTH, HEIGHT), BG + (255,))
    icon = Image.open(ICON).convert("RGBA")
    icon = icon.resize((120, 120), Image.Resampling.LANCZOS)
    canvas.alpha_composite(icon, (56, (HEIGHT - 120) // 2))
    put_text(canvas, TEXT)
    return canvas.convert("RGB")


def white_line_icon() -> Image.Image:
    icon = Image.open(ICON).convert("RGBA")
    gray = icon.convert("L")
    alpha = icon.getchannel("A")
    darkness = ImageOps.invert(gray)
    mask = ImageChops.multiply(darkness, alpha)
    # Drop the faint outer shadow and the light tile; keep the black artwork.
    mask = mask.point(lambda value: 0 if value < 96 else value)
    bbox = mask.getbbox()
    if bbox:
        mask = mask.crop(bbox)
    line = Image.new("RGBA", mask.size, WHITE)
    line.putalpha(mask)
    return line


def make_line_banner() -> Image.Image:
    canvas = Image.new("RGBA", (WIDTH, HEIGHT), BG + (255,))
    line = white_line_icon()
    # Fit the line art into the same 120x120 logo box.
    scale = min(120 / line.width, 120 / line.height)
    size = (max(1, round(line.width * scale)), max(1, round(line.height * scale)))
    line = line.resize(size, Image.Resampling.LANCZOS)
    x = 56 + (120 - size[0]) // 2
    y = (HEIGHT - size[1]) // 2
    canvas.alpha_composite(line, (x, y))
    put_text(canvas, TEXT)
    return canvas.convert("RGB")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    tile = make_tile_banner()
    line = make_line_banner()
    tile.save(OUT / "banner-agent2bark.png")
    line.save(OUT / "banner-agent2bark-line.png")
    tile.resize((640, 92), Image.Resampling.LANCZOS).save(OUT / "banner-agent2bark-640.png")
    line.resize((640, 92), Image.Resampling.LANCZOS).save(OUT / "banner-agent2bark-line-640.png")
    print("banner written:", OUT)


if __name__ == "__main__":
    main()
