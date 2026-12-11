"""Visual regression against the previous run's screenshot.

Visual differences are observations, not defects. A page that differs between two shots taken
seconds apart is marked "unstable" instead of "changed".
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Literal

from PIL import Image, ImageChops
from playwright.sync_api import Browser
from playwright.sync_api import Error as PlaywrightError

from ..models import VisualResult
from ..util import digest
from .browser import guard, load

VIEWPORTS: dict[Literal["desktop", "mobile"], tuple[int, int]] = {
    "desktop": (1280, 800),
    "mobile": (390, 844),
}
MAX_HEIGHT = 2400


def compare(before: Image.Image, after: Image.Image, tolerance: int = 24) -> tuple[float, Image.Image]:
    """Return (share of differing pixels, highlighted diff image). Size changes count as difference."""
    width, height = max(before.width, after.width), max(before.height, after.height)
    canvases = []
    for image, fill in ((before, (255, 0, 255)), (after, (0, 255, 0))):
        canvas = Image.new("RGB", (width, height), fill)
        canvas.paste(image.convert("RGB"), (0, 0))
        canvases.append(canvas)
    delta = ImageChops.difference(canvases[0], canvases[1])
    red, green, blue = delta.split()
    peak = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    mask = peak.point([255 if v > tolerance else 0 for v in range(256)])
    ratio = mask.histogram()[255] / (width * height)
    faded = Image.blend(canvases[1], Image.new("RGB", (width, height), (10, 12, 20)), 0.65)
    faded.paste(Image.new("RGB", (width, height), (255, 70, 120)), (0, 0), mask)
    return ratio, faded


def screenshot(
    browser: Browser, url: str, size: tuple[int, int], masks: list[str], public_only: bool = False
) -> Image.Image:
    context = browser.new_context(
        viewport={"width": size[0], "height": size[1]}, reduced_motion="reduce", device_scale_factor=1
    )
    if public_only:
        guard(context)
    try:
        page = context.new_page()
        response, error = load(page, url)
        if response is None:
            raise PlaywrightError(error)
        page.evaluate("document.fonts.ready.then(() => true)")
        if masks:
            page.evaluate(
                """sels => sels.forEach(s => document.querySelectorAll(s)
                        .forEach(e => e.style.visibility = 'hidden'))""",
                masks,
            )
        shot = page.screenshot(full_page=True, animations="disabled", caret="hide")
    finally:
        context.close()
    image = Image.open(io.BytesIO(shot)).convert("RGB")
    return image.crop((0, 0, image.width, min(image.height, MAX_HEIGHT)))


def visual_check(
    browser: Browser, data_dir: Path, target: str, page: str, url: str, masks: list[str], threshold: float,
    public_only: bool = False,
) -> list[VisualResult]:
    results = []
    folder = data_dir / "visual" / target
    folder.mkdir(parents=True, exist_ok=True)
    for viewport, size in VIEWPORTS.items():
        stem = f"{digest(page)}-{viewport}"
        current, previous, diff = (folder / f"{stem}{s}.webp" for s in ("", "-previous", "-diff"))
        rel = f"visual/{target}/"
        try:
            image = screenshot(browser, url, size, masks, public_only)
            result = VisualResult(page=page, viewport=viewport, status="baseline", current=rel + current.name)
            if current.is_file():
                with Image.open(current) as stored:
                    before = stored.convert("RGB")
                ratio, highlighted = compare(before, image)
                result.diff_ratio = round(ratio, 5)
                result.status = "unchanged"
                if ratio > threshold:
                    again = screenshot(browser, url, size, masks, public_only)
                    if compare(image, again)[0] > threshold:
                        result.status = "unstable"
                        result.note = "Two shots taken seconds apart differ: dynamic content."
                    else:
                        result.status = "changed"
                    before.save(previous, "WEBP", quality=70)
                    highlighted.save(diff, "WEBP", quality=70)
                    result.previous, result.diff = rel + previous.name, rel + diff.name
                else:
                    previous.unlink(missing_ok=True)
                    diff.unlink(missing_ok=True)
            # Lossless, so the next comparison is not polluted by compression noise.
            image.save(current, "WEBP", lossless=True)
            results.append(result)
        except (PlaywrightError, OSError) as exc:
            results.append(VisualResult(page=page, viewport=viewport, status="error",
                                        note=str(exc).splitlines()[0][:200]))
    return results
