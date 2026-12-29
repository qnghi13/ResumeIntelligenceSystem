"""Make clean page images look scanned or photographed. Same seed, same result."""

import io

import numpy as np
from PIL import Image, ImageFilter


def _jpeg(image: Image.Image, quality: int) -> Image.Image:
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=quality)
    return Image.open(io.BytesIO(buffer.getvalue())).convert("RGB")


def _noise(pixels: np.ndarray, rng: np.random.Generator, strength: float) -> np.ndarray:
    return pixels + rng.normal(0, strength, pixels.shape[:2])[..., None]


def scan_page(image: Image.Image, seed: int) -> Image.Image:
    """Office scanner: grey, slightly skewed, faint noise, dark edge, low contrast."""
    rng = np.random.default_rng(seed)
    grey = image.convert("L").convert("RGB")
    angle = float(rng.uniform(0.6, 1.6) * rng.choice([-1, 1]))
    grey = grey.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor=(236, 236, 236))
    grey = grey.filter(ImageFilter.GaussianBlur(0.7))
    pixels = _noise(np.asarray(grey, dtype=float) * 0.86 + 26, rng, 7)
    pixels[:, :6] -= 70
    return _jpeg(Image.fromarray(pixels.clip(0, 255).astype("uint8")), 62)


def _perspective(corners: list[tuple[float, float]], size: tuple[int, int]) -> list[float]:
    """Coefficients mapping output pixels back to the page whose corners are given."""
    width, height = size
    rows, values = [], []
    for (x, y), (u, v) in zip(
        corners, [(0, 0), (width, 0), (width, height), (0, height)], strict=True
    ):
        rows += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        values += [u, v]
    return np.linalg.solve(np.array(rows, dtype=float), np.array(values, dtype=float)).tolist()


def photo_page(image: Image.Image, seed: int) -> Image.Image:
    """Phone photo: page on a desk, seen at an angle, uneven light, soft focus."""
    rng = np.random.default_rng(seed)
    width, height = image.size
    margin = int(width * 0.07)
    out = (width + 2 * margin, height + 2 * margin)
    jitter = rng.uniform(-0.55, 0.55, (4, 2)) * margin
    base = [
        (margin, margin),
        (margin + width, margin),
        (margin + width, margin + height),
        (margin, margin + height),
    ]
    corners = [(x + dx, y + dy) for (x, y), (dx, dy) in zip(base, jitter, strict=True)]
    warp = _perspective(corners, image.size)
    how = (Image.Transform.PERSPECTIVE, warp, Image.Resampling.BICUBIC)
    page = image.convert("RGB").transform(out, *how)
    mask = Image.new("L", image.size, 255).transform(out, *how)
    desk = Image.new("RGB", out, (112, 84, 62))
    desk.paste(page, mask=mask)
    desk = desk.filter(ImageFilter.GaussianBlur(1.0))
    x, y = np.meshgrid(np.linspace(0, 1, out[0]), np.linspace(0, 1, out[1]))
    light = 1.03 - 0.34 * (x * rng.uniform(0.4, 1) + y * rng.uniform(0.2, 0.7))
    pixels = np.asarray(desk, dtype=float) * light[..., None] * np.array([1.0, 0.97, 0.9])
    return _jpeg(Image.fromarray(_noise(pixels, rng, 5).clip(0, 255).astype("uint8")), 70)
