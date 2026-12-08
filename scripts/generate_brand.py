"""Generate the integration brand icons (custom_components/ripree/brand/icon*.png)."""

from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).parent.parent / "custom_components" / "ripree" / "brand"
SCALE = 4  # supersampling for smooth edges
GREEN_TOP = (34, 197, 94)
GREEN_BOTTOM = (13, 148, 72)
BOLT = [(0.57, 0.12), (0.26, 0.55), (0.46, 0.55), (0.40, 0.88), (0.74, 0.43), (0.53, 0.43)]


def render(size: int) -> Image.Image:
    big = size * SCALE
    gradient = Image.new("RGBA", (big, big))
    pixels = ImageDraw.Draw(gradient)
    for y in range(big):
        t = y / (big - 1)
        color = tuple(round(a + (b - a) * t) for a, b in zip(GREEN_TOP, GREEN_BOTTOM, strict=True))
        pixels.line([(0, y), (big, y)], fill=(*color, 255))
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, big - 1, big - 1), radius=big * 0.22, fill=255)
    icon = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    icon.paste(gradient, mask=mask)
    ImageDraw.Draw(icon).polygon([(x * big, y * big) for x, y in BOLT], fill=(255, 255, 255, 255))
    return icon.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    render(256).save(OUT / "icon.png", optimize=True)
    render(512).save(OUT / "icon@2x.png", optimize=True)
