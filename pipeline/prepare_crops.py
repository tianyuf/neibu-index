#!/usr/bin/env python3
"""Crop two-column catalog pages into column images for Transcriber.

The crop images are numbered sequentially so Transcriber treats them as one
multi-page document. A manifest records which PDF page and column each image
came from. No text recognition happens here: gutters are found from the ink
projection of the scanned page.
"""
from __future__ import annotations

import argparse
import glob
import json
import re
from pathlib import Path

import numpy as np
from PIL import Image


def detect_gutters(gray: np.ndarray) -> list[float]:
    """Return the x-coordinate of the gutter on a two-column catalog page."""
    h, w = gray.shape
    y0, y1 = int(0.095 * h), int(0.945 * h)
    ink = (gray[y0:y1] < 175).mean(axis=0)
    win_width = max(41, int(round(w * 0.016)))
    kernel = np.ones(win_width) / win_width
    smooth = np.convolve(ink, kernel, mode="same")

    # Every catalog page uses two columns; the gutter sits near the middle.
    # Find the vertical strip with the least ink around the centre.
    lo, hi = int(0.40 * w), int(0.60 * w)
    x = int(np.argmin(smooth[lo:hi]) + lo)
    return [x]


def crop_page(path: Path, out_dir: Path, start_index: int, pdf_page: int) -> tuple[list[dict], int]:
    image = Image.open(path).convert("L")
    gray = np.array(image)
    h, w = gray.shape
    gutters = detect_gutters(gray)

    # Boundaries. Each gutter is kept as blank space on both sides; columns
    # begin and end just outside the printed area.
    margin_l, margin_r = int(0.05 * w), int(0.95 * w)
    bounds = [margin_l]
    for g in gutters:
        # Include a few pixels into the gutter on both sides so edge characters
        # are never clipped. The gutter itself is blank.
        overlap = max(6, int(0.003 * w))
        bounds.extend([g - overlap, g + overlap])
    bounds.append(margin_r)

    # Keep the full page height. Scans sit at slightly different heights, and
    # cropping to a fixed body band was clipping first/last entries on some
    # pages. Running headers and page numbers are removed by the parser.
    y0, y1 = 0, h
    manifest: list[dict] = []
    idx = start_index
    for col in range(0, len(bounds), 2):
        x0, x1 = bounds[col], bounds[col + 1]
        if x1 - x0 < 0.18 * w:
            continue
        crop = image.crop((x0, y0, x1, y1))
        out_path = out_dir / f"{idx:05d}.png"
        crop.save(out_path, optimize=True)
        manifest.append({
            "index": idx,
            "pdf_page": pdf_page,
            "printed_page": pdf_page - 18,
            "column": col // 2,
            "columns": len(bounds) // 2,
            "bbox": [x0, y0, x1, y1],
            "page_size": [w, h],
            "image": out_path.name,
        })
        idx += 1
    return manifest, idx


def _crop_job(args: tuple[str, str, int, int]) -> tuple[int, list[dict]]:
    render_path, out_dir, page, start_index = args
    entries, _ = crop_page(Path(render_path), Path(out_dir), start_index, page)
    return page, entries


def main() -> None:
    import concurrent.futures
    import os

    ap = argparse.ArgumentParser()
    ap.add_argument("--renders", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--first-page", type=int, default=19)
    ap.add_argument("--last-page", type=int, default=893)
    ap.add_argument("--workers", type=int, default=max(2, (os.cpu_count() or 4) - 1))
    args = ap.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = []
    for page in range(args.first_page, args.last_page + 1):
        path = Path(args.renders) / f"p-{page:04d}.png"
        if not path.exists():
            path = Path(args.renders) / f"p-{page:03d}.png"
        if not path.exists():
            raise FileNotFoundError(path)
        jobs.append((str(path), str(out_dir), page, (page - args.first_page) * 2 + 1))

    manifest: list[dict] = []
    pages = []
    with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as pool:
        for page, entries in pool.map(_crop_job, jobs):
            pages.append({"pdf_page": page, "columns": len(entries),
                          "indices": [e["index"] for e in entries]})
            manifest.extend(entries)
    pages.sort(key=lambda p: p["pdf_page"])
    manifest.sort(key=lambda e: e["index"])

    Path(args.manifest).write_text(json.dumps({
        "source_pdf": "neibu_index_1949-86.pdf",
        "pages": pages,
        "crops": manifest,
    }, ensure_ascii=False, indent=1), encoding="utf-8")

    from collections import Counter
    counts = Counter(p["columns"] for p in pages)
    print(f"{len(manifest)} crops from {len(pages)} pages; columns per page: {dict(counts)}")
    for p in pages:
        if p["columns"] != 2:
            print(f"  unusual: page {p['pdf_page']} -> {p['columns']} column(s)")


if __name__ == "__main__":
    main()
