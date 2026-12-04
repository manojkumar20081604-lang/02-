from __future__ import annotations

import math
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent / "assets" / "avatar"
OUT.mkdir(parents=True, exist_ok=True)

SIZE = 256
CX = SIZE // 2
CY = SIZE // 2

# Palette: pink, red, black, white
WHITE = (255, 255, 255, 255)
BLACK = (18, 18, 18, 255)
DARK_RED = (120, 10, 20, 255)
RED = (200, 20, 40, 255)
HOT_PINK = (255, 20, 110, 255)
LIGHT_PINK = (255, 192, 203, 255)
FACE = (255, 232, 238, 255)  # soft pink-white face
BLUSH = (255, 150, 170, 160)
EYE_WHITE = (245, 245, 250, 255)
IRIS_PINK = (255, 80, 140, 255)
IRIS_RED = (190, 20, 60, 255)
PUPIL = (30, 10, 15, 255)
HIGHLIGHT = (255, 255, 255, 255)
MOUTH_DARK = (150, 20, 40, 255)
MOUTH_LIP = (220, 60, 90, 255)
HAIR_BLACK = (20, 15, 20, 255)
HAIR_RED = (90, 10, 25, 255)


def new_canvas():
    return Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))


def draw_hair(d: ImageDraw.ImageDraw, side: str = "left"):
    """Anime-ish side-swept hair with a bow."""
    # Back mass
    d.ellipse(
        [CX - SIZE * 0.5, CY - SIZE * 0.42, CX + SIZE * 0.52, CY + SIZE * 0.55],
        fill=HAIR_BLACK,
    )
    # Bangs sweep across forehead
    d.pieslice(
        [CX - SIZE * 0.55, CY - SIZE * 0.55, CX + SIZE * 0.55, CY - SIZE * 0.05],
        180,
        360,
        fill=HAIR_BLACK,
    )
    # Side strand
    if side == "left":
        d.polygon(
            [
                (CX - SIZE * 0.18, CY - SIZE * 0.22),
                (CX - SIZE * 0.42, CY - SIZE * 0.05),
                (CX - SIZE * 0.30, CY + SIZE * 0.12),
                (CX - SIZE * 0.10, CY - SIZE * 0.05),
            ],
            fill=HAIR_RED,
        )
    else:
        d.polygon(
            [
                (CX + SIZE * 0.18, CY - SIZE * 0.22),
                (CX + SIZE * 0.42, CY - SIZE * 0.05),
                (CX + SIZE * 0.30, CY + SIZE * 0.12),
                (CX + SIZE * 0.10, CY - SIZE * 0.05),
            ],
            fill=HAIR_RED,
        )
    # Bow on left side
    bow_cx = CX - SIZE * 0.30
    bow_cy = CY - SIZE * 0.28
    d.ellipse(
        [bow_cx - SIZE * 0.08, bow_cy - SIZE * 0.09, bow_cx + SIZE * 0.08, bow_cy + SIZE * 0.09],
        fill=RED,
    )
    d.ellipse(
        [bow_cx - SIZE * 0.06, bow_cy - SIZE * 0.13, bow_cx + SIZE * 0.06, bow_cy + SIZE * 0.05],
        fill=HOT_PINK,
    )
    d.ellipse(
        [bow_cx, bow_cy - SIZE * 0.04, bow_cx + SIZE * 0.05, bow_cy + SIZE * 0.04],
        fill=WHITE,
    )


def draw_face(d: ImageDraw.ImageDraw):
    r = SIZE * 0.42
    d.ellipse([CX - r, CY - r * 0.9, CX + r, CY + r * 0.9], fill=FACE)
    # Jaw/chin softening
    d.ellipse([CX - r * 0.75, CY + r * 0.25, CX + r * 0.75, CY + r * 1.05], fill=FACE)


def draw_blush(d: ImageDraw.ImageDraw):
    d.ellipse([CX - SIZE * 0.28, CY + SIZE * 0.02, CX - SIZE * 0.14, CY + SIZE * 0.14], fill=BLUSH)
    d.ellipse([CX + SIZE * 0.14, CY + SIZE * 0.02, CX + SIZE * 0.28, CY + SIZE * 0.14], fill=BLUSH)


def draw_eyes(d: ImageDraw.ImageDraw, mood: str = "neutral", blink: float = 1.0):
    ex = CX - SIZE * 0.14
    ey = CY - SIZE * 0.06
    er = SIZE * 0.075
    # Whites
    for sx in (-1, 1):
        ox = CX + sx * SIZE * 0.14
        d.ellipse([ox - er, ey - er, ox + er, ey + er], fill=EYE_WHITE, outline=BLACK, width=2)
        # Iris
        ir = er * 0.62
        iris_color = IRIS_PINK if mood != "sleeping" else IRIS_RED
        d.ellipse([ox - ir, ey - ir, ox + ir, ey + ir], fill=iris_color, outline=BLACK, width=1)
        # Pupil
        pr = ir * 0.45
        d.ellipse([ox - pr, ey - pr, ox + pr, ey + pr], fill=PUPIL)
        # Highlight
        hr = ir * 0.25
        d.ellipse([ox - ir + hr * 0.5, ey - ir + hr * 0.5, ox - ir + hr * 1.5, ey - ir + hr * 1.5], fill=HIGHLIGHT)
    # Eyelids / blink
    if blink < 1.0:
        lid_h = er * 2 * (1.0 - blink)
        for sx in (-1, 1):
            ox = CX + sx * SIZE * 0.14
            d.arc([ox - er, ey - er - lid_h * 0.5, ox + er, ey + er], 180, 360, fill=BLACK, width=max(2, int(lid_h)))


def draw_mouth(d: ImageDraw.ImageDraw, state: str):
    mx = CX
    my = CY + SIZE * 0.14
    if state == "speaking":
        d.arc([mx - SIZE * 0.055, my - SIZE * 0.03, mx + SIZE * 0.055, my + SIZE * 0.035], 0, 180, fill=MOUTH_DARK, width=4)
        d.chord([mx - SIZE * 0.045, my - SIZE * 0.025, mx + SIZE * 0.045, my + SIZE * 0.03], 0, 180, fill=MOUTH_LIP)
    elif state == "success":
        d.arc([mx - SIZE * 0.07, my - SIZE * 0.02, mx + SIZE * 0.07, my + SIZE * 0.04], 20, 160, fill=MOUTH_LIP, width=5)
    elif state == "error":
        d.arc([mx - SIZE * 0.05, my + SIZE * 0.005, mx + SIZE * 0.05, my + SIZE * 0.045], 200, 340, fill=MOUTH_DARK, width=4)
    elif state == "confirming":
        d.arc([mx - SIZE * 0.04, my - SIZE * 0.015, mx + SIZE * 0.04, my + SIZE * 0.035], 10, 170, fill=MOUTH_LIP, width=3)
    elif state == "sleeping":
        d.line([mx - SIZE * 0.045, my, mx + SIZE * 0.045, my], fill=MOUTH_DARK, width=3)
    else:  # idle
        d.arc([mx - SIZE * 0.045, my - SIZE * 0.01, mx + SIZE * 0.045, my + SIZE * 0.035], 30, 150, fill=MOUTH_DARK, width=3)


def save(img: Image.Image, name: str):
    img.save(OUT / name, "PNG")
    print("wrote", OUT / name)


def make(state: str, extra=None):
    img = new_canvas()
    d = ImageDraw.Draw(img)
    draw_hair(d)
    draw_face(d)
    draw_blush(d)

    mood = "neutral"
    blink = 1.0
    if state == "sleeping":
        blink = 0.0
        mood = "sleeping"
    elif state == "offline":
        blink = 0.5
        mood = "offline"
    draw_eyes(d, mood=mood, blink=blink)
    draw_mouth(d, state)

    # Soft vignette
    vignette = Image.new("L", (SIZE, SIZE), 0)
    vd = ImageDraw.Draw(vignette)
    vd.ellipse([-SIZE * 0.1, -SIZE * 0.1, SIZE * 1.1, SIZE * 1.1], fill=255)
    vignette = vignette.resize((SIZE, SIZE))
    # Apply slight darkening at edges
    img = Image.composite(img, Image.new("RGBA", (SIZE, SIZE), (10, 5, 10, 60)), vignette.point(lambda p: int(p * 0.15)))

    save(img, f"{state}.png")


for state in [
    "idle", "listening", "thinking", "speaking", "working",
    "confirming", "success", "error", "cancelled", "sleeping", "offline",
]:
    make(state)

print("done")
