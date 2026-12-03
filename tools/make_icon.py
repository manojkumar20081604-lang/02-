from __future__ import annotations

from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError as exc:
    raise SystemExit("Pillow is required to generate the icon: pip install pillow") from exc


ASSETS = Path("assets")
ICON = ASSETS / "02.ico"
ACCENT = (77, 163, 255)
DARK = (10, 18, 30)
WHITE = (255, 255, 255)


def _draw(size: int) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    margin = max(2, size // 16)
    draw.rounded_rectangle(
        [margin, margin, size - margin, size - margin],
        radius=size // 6,
        fill=ACCENT,
        outline=DARK,
        width=max(1, size // 32),
    )
    try:
        font = ImageFont.truetype("segoeui.ttf", size // 2)
    except OSError:
        font = ImageFont.load_default()
    text = "02"
    bbox = draw.textbbox((0, 0), text, font=font)
    draw.text(
        ((size - bbox[2]) / 2, (size - bbox[3]) / 2),
        text,
        font=font,
        fill=WHITE,
    )
    return image


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    sizes = [16, 32, 48, 64, 128, 256]
    images = [_draw(size) for size in sizes]
    images[0].save(
        ICON,
        format="ICO",
        sizes=[(image.width, image.height) for image in images],
    )
    print(f"Wrote {ICON}")


if __name__ == "__main__":
    main()
