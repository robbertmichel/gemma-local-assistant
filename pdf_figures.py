"""Find captioned PDF figures and describe them with local Gemma vision."""

import hashlib
import json
import re
from pathlib import Path

import pymupdf

import local_gemma as ollama
from model_profiles import active_profile
from model_runtime import CONTEXT_TOKENS


ROOT = Path(__file__).resolve().parent
FIGURE_CACHE = ROOT / "reviews"
SCAN_VERSION = 2
CAPTION = re.compile(r"^Figure\s+\d+[A-Za-z]?\s+[A-Za-z]", re.IGNORECASE)


def _cache_path(pdf: str) -> Path:
    digest = hashlib.sha256()
    with Path(pdf).open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return FIGURE_CACHE / (digest.hexdigest() + "-figures.json")


def _graphics(page) -> list[pymupdf.Rect]:
    boxes = [pymupdf.Rect(drawing["rect"]) for drawing in page.get_drawings()]
    for image in page.get_images(full=True):
        boxes.extend(page.get_image_rects(image[0]))
    return [box for box in boxes if box.width > 1 and box.height > 1
            and box.get_area() < page.rect.get_area() * 0.75]


def _figure_rect(page, caption: pymupdf.Rect,
                 graphics: list[pymupdf.Rect]) -> pymupdf.Rect | None:
    sides = []
    for box in graphics:
        if 0 <= caption.y0 - box.y1 <= 65:
            sides.append((caption.y0 - box.y1, "above", box))
        if 0 <= box.y0 - caption.y1 <= 65:
            sides.append((box.y0 - caption.y1, "below", box))
    if not sides:
        return None
    _, side, region = min(sides, key=lambda item: item[0])
    region = pymupdf.Rect(region)
    for _ in range(10):
        old = pymupdf.Rect(region)
        for box in graphics:
            if side == "above" and box.y1 > caption.y0 + 2:
                continue
            if side == "below" and box.y0 < caption.y1 - 2:
                continue
            vertical_gap = max(0, region.y0 - box.y1, box.y0 - region.y1)
            horizontal_gap = max(0, region.x0 - box.x1, box.x0 - region.x1)
            if vertical_gap <= 75 and horizontal_gap <= 85:
                region |= box
        if region == old:
            break
    if region.width < 40 or region.height < 30:
        return None
    return (region + (-8, -8, 8, 8)) & page.rect


def scan_figures(pdf: str) -> tuple[Path, dict]:
    """Find captioned figures once and cache their crop coordinates."""
    cache = _cache_path(pdf)
    if cache.exists():
        saved = json.loads(cache.read_text())
        if saved.get("scan_version") == SCAN_VERSION:
            return cache, saved
    figures = []
    with pymupdf.open(pdf) as document:
        for page_number, page in enumerate(document, 1):
            graphics = _graphics(page)
            if not graphics:
                continue
            for block in page.get_text("blocks"):
                caption = " ".join(block[4].split())
                if block[3] - block[1] > 28 or not CAPTION.match(caption):
                    continue
                rectangle = _figure_rect(page, pymupdf.Rect(block[:4]), graphics)
                if rectangle is None:
                    continue
                figures.append({"id": f"{page_number}-{len(figures)}", "page": page_number,
                                "caption": caption, "rect": list(rectangle),
                                "description": ""})
    result = {"source": str(Path(pdf).resolve()), "scan_version": SCAN_VERSION,
              "figures": figures}
    FIGURE_CACHE.mkdir(exist_ok=True)
    cache.write_text(json.dumps(result, indent=2) + "\n")
    return cache, result


class FigureDescriptions:
    """Describe figures only when their PDF page is read, and cache the result."""

    def __init__(self, pdf: str, model: str | None = None) -> None:
        self.pdf = pdf
        self.model = model or active_profile().target.stem
        self.cache, self.data = scan_figures(pdf)
        self.by_page: dict[int, list[dict]] = {}
        for figure in self.data["figures"]:
            self.by_page.setdefault(figure["page"], []).append(figure)

    def render(self, figure: dict) -> bytes:
        with pymupdf.open(self.pdf) as document:
            page = document[figure["page"] - 1]
            rect = pymupdf.Rect(figure["rect"])
            scale = min(3.0, 1400 / max(rect.width, rect.height))
            return page.get_pixmap(matrix=pymupdf.Matrix(scale, scale),
                                   clip=rect, alpha=False).tobytes("png")

    def describe(self, figure: dict) -> str:
        if figure["description"]:
            return figure["description"]
        response = ollama.chat(
            model=self.model,
            messages=[
                {"role": "system", "content": "Describe a PDF figure for a listener in 2 to 4 clear sentences. State visible labels, spatial relationships, and arrow directions. Distinguish solid and dashed arrows. Do not invent missing details; say if labels are illegible."},
                {"role": "user", "content": f"Caption: {figure['caption']}\nDescribe this figure's meaning and sequence.",
                 "images": [self.render(figure)]},
            ],
            think=False,
            options={"num_ctx": CONTEXT_TOKENS, "num_predict": 260, "temperature": 0},
        )
        description = response["message"]["content"].strip()
        if not description:
            raise RuntimeError(f"Gemma could not describe {figure['caption']} on page {figure['page']}")
        figure["description"] = description
        self.cache.write_text(json.dumps(self.data, indent=2) + "\n")
        return description

    def for_page(self, page: int) -> list[tuple[str, str]]:
        return [(figure["caption"], self.describe(figure))
                for figure in self.by_page.get(page, [])]

    def describe_uncaptioned_page(self, page_number: int) -> str:
        """Handle a direct page request when the caption detector found nothing."""
        saved = self.data.setdefault("page_descriptions", {})
        if str(page_number) in saved:
            return saved[str(page_number)]
        with pymupdf.open(self.pdf) as document:
            if not 1 <= page_number <= len(document):
                raise ValueError(f"PDF has {len(document)} pages")
            image = document[page_number - 1].get_pixmap(
                matrix=pymupdf.Matrix(1.7, 1.7), alpha=False).tobytes("png")
        response = ollama.chat(
            model=self.model,
            messages=[
                {"role": "system", "content": "Describe any diagram, chart, photo, or other visual on this PDF page for a listener. Focus on visible labels, arrows, and spatial relationships rather than reading the prose. If there is no distinct visual, say so. Do not invent details."},
                {"role": "user", "content": f"Describe visual content on PDF page {page_number}.",
                 "images": [image]},
            ],
            think=False,
            options={"num_ctx": CONTEXT_TOKENS, "num_predict": 260, "temperature": 0},
        )
        description = response["message"]["content"].strip()
        if not description:
            raise RuntimeError(f"Gemma could not describe PDF page {page_number}")
        saved[str(page_number)] = description
        self.cache.write_text(json.dumps(self.data, indent=2) + "\n")
        return description
