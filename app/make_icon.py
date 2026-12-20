#!/usr/bin/env python3
"""Generate the Agent2Bark app icon.

White rounded square + black simple-line robot + SMS bubble at the lower-right.
Run with a Python that has Pillow, for example the bundled DSH runtime:
  /Users/<you>/.dsh/dsh-runtimes/dsh-next-primary-runtime/dependencies/python/bin/python3 app/make_icon.py
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent
ICON_DIR = ROOT / "icon"
ICONSET = ICON_DIR / "AppIcon.iconset"
WHITE = (255, 255, 255, 255)
BLACK = (0, 0, 0, 255)
BORDER = (226, 230, 235, 255)
SIZE = 1024


def draw_base() -> Image.Image:
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))

    # Soft drop shadow so the white tile is visible on light backgrounds.
    shadow = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow)
    shadow_draw.rounded_rectangle((84, 96, 940, 952), radius=228, fill=(0, 0, 0, 70))
    shadow = shadow.filter(ImageFilter.GaussianBlur(34))
    img.alpha_composite(shadow)

    # White rounded rectangle.
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((72, 72, 952, 952), radius=224, fill=WHITE, outline=BORDER, width=4)
    return img


def round_line(draw: ImageDraw.ImageDraw, points: list[tuple[int, int]], width: int) -> None:
    """Draw a black line with rounded caps."""
    draw.line(points, fill=BLACK, width=width, joint="curve")
    radius = width / 2
    for x, y in points:
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=BLACK)


def draw_robot(img: Image.Image) -> None:
    """Draw a simple-line robot head inspired by the supplied reference."""
    draw = ImageDraw.Draw(img)

    # Rounded head.
    draw.rounded_rectangle((230, 300, 760, 660), radius=100, outline=BLACK, width=38)

    # Vertical rounded eyes.
    draw.rounded_rectangle((405, 430, 455, 555), radius=25, fill=BLACK)
    draw.rounded_rectangle((535, 430, 585, 555), radius=25, fill=BLACK)

    # Small side ears.
    round_line(draw, [(145, 480), (230, 480)], 38)
    round_line(draw, [(760, 480), (845, 480)], 38)

    # Flag-style antenna at the top center.
    round_line(draw, [(495, 300), (495, 170)], 38)
    round_line(draw, [(375, 170), (495, 170)], 38)
    round_line(draw, [(375, 170), (375, 220)], 38)


def draw_message_badge(img: Image.Image) -> None:
    """Draw a black-line SMS bubble at the lower-right of the robot.

    The white halo erases the robot's lines behind the bubble so there is no
    duplicated outline where the two shapes overlap. The bubble has no tail.
    """
    draw = ImageDraw.Draw(img)

    # White halo: cuts the robot head outline cleanly around the bubble.
    draw.rounded_rectangle((536, 566, 874, 824), radius=116, fill=WHITE)

    # White speech bubble with a black outline, no tail.
    draw.rounded_rectangle((560, 590, 850, 800), radius=96, fill=WHITE, outline=BLACK, width=20)

    # Three dots: the familiar SMS / typing indicator.
    dot_r = 17
    for cx in (645, 705, 765):
        cy = 692
        draw.ellipse((cx - dot_r, cy - dot_r, cx + dot_r, cy + dot_r), fill=BLACK)


def build_master() -> Image.Image:
    img = draw_base()
    draw_robot(img)
    draw_message_badge(img)
    return img


def main() -> None:
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    master = build_master()
    master.save(ICON_DIR / "AppIcon-1024.png")
    # The menu-bar mark is generated separately as a vector PDF by
    # app/make_menubar_pdf.swift; its PNG fallback is exported from that PDF.

    if ICONSET.exists():
        shutil.rmtree(ICONSET)
    ICONSET.mkdir(parents=True)

    specs = [
        ("icon_16x16.png", 16),
        ("icon_16x16@2x.png", 32),
        ("icon_32x32.png", 32),
        ("icon_32x32@2x.png", 64),
        ("icon_128x128.png", 128),
        ("icon_128x128@2x.png", 256),
        ("icon_256x256.png", 256),
        ("icon_256x256@2x.png", 512),
        ("icon_512x512.png", 512),
        ("icon_512x512@2x.png", 1024),
    ]
    for name, size in specs:
        master.resize((size, size), Image.Resampling.LANCZOS).save(ICONSET / name)

    icns_path = ICON_DIR / "AppIcon.icns"
    subprocess.run(["/usr/bin/iconutil", "-c", "icns", str(ICONSET), "-o", str(icns_path)], check=True)
    print("icon written:", ICON_DIR / "AppIcon-1024.png")
    print("icns written:", icns_path)


if __name__ == "__main__":
    main()
