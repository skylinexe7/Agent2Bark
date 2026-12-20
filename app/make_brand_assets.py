#!/usr/bin/env python3
"""Build the footer brand assets from the provided SVG logos and avatar.

Requires Pillow and macOS qlmanage (for SVG rasterisation). Run with the bundled
DSH Python:
  /Users/<you>/.dsh/dsh-runtimes/dsh-next-primary-runtime/dependencies/python/bin/python3 app/make_brand_assets.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
BLUE = (10, 132, 255)


def render_svg(svg_path: Path, out_path: Path, size: int = 512) -> None:
    with tempfile.TemporaryDirectory(prefix="agent-bark-svg-") as tmp:
        subprocess.run(
            ["/usr/bin/qlmanage", "-t", "-s", str(size), "-o", tmp, str(svg_path)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        rendered = Path(tmp) / (svg_path.name + ".png")
        image = Image.open(rendered).convert("RGBA")
        gray = image.convert("L")
        # qlmanage renders the monochrome SVG on a white background.  Use the
        # inverted luminance as alpha and paint the glyph in our brand blue.
        alpha = gray.point(lambda value: 255 - value)
        blue = Image.new("RGBA", image.size, BLUE + (255,))
        blue.putalpha(alpha)
        blue.resize((256, 256), Image.Resampling.LANCZOS).save(out_path)


def circular_avatar(src: Path, out_path: Path, size: int = 512) -> None:
    image = Image.open(src).convert("RGBA")
    side = min(image.size)
    left = (image.width - side) // 2
    top = (image.height - side) // 2
    image = image.crop((left, top, left + side, top + side)).resize((size, size), Image.Resampling.LANCZOS)

    # Draw the mask at 4x and downscale for a clean anti-aliased circle.
    mask = Image.new("L", (size * 4, size * 4), 0)
    draw = ImageDraw.Draw(mask)
    draw.ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
    mask = mask.resize((size, size), Image.Resampling.LANCZOS)
    image.putalpha(mask)
    image.save(out_path)


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    render_svg(ASSETS / "XLogo.svg", ASSETS / "XLogoBlue.png")
    render_svg(ASSETS / "GitHubLogo.svg", ASSETS / "GitHubLogoBlue.png")
    circular_avatar(ASSETS / "avatar.jpg", ASSETS / "AvatarCircle.png")
    print("brand assets written to", ASSETS)


if __name__ == "__main__":
    main()
