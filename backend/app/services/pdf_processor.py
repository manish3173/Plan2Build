from __future__ import annotations

from pathlib import Path

import pymupdf

from ..config import MAX_PDF_PAGES, PDF_TARGET_LONG_EDGE


def page_count(path: Path) -> int:
    with pymupdf.open(path) as doc:
        if doc.needs_pass:
            raise ValueError("PDF is password protected")
        return doc.page_count


def render_pages(path: Path, out_dir: Path, max_pages: int = MAX_PDF_PAGES) -> list[dict]:
    """Render pages to PNG at a resolution suitable for line detection."""
    rendered: list[dict] = []
    out_dir.mkdir(parents=True, exist_ok=True)
    with pymupdf.open(path) as doc:
        if doc.needs_pass:
            raise ValueError("PDF is password protected")
        if doc.page_count == 0:
            raise ValueError("PDF has no pages")
        for index in range(min(doc.page_count, max_pages)):
            page = doc[index]
            rect = page.rect
            longest = max(rect.width, rect.height) or 1
            zoom = min(4.0, PDF_TARGET_LONG_EDGE / longest)
            pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
            out_path = out_dir / f"page-{index}.png"
            pix.save(str(out_path))
            rendered.append({
                "index": index,
                "width": pix.width,
                "height": pix.height,
                "path": out_path,
            })
    return rendered
