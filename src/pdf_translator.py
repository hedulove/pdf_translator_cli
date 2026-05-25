from __future__ import annotations

import os
from collections import namedtuple
from typing import Callable, Iterable, List, Optional, Tuple

import fitz
from langdetect import DetectorFactory, detect

from src.llm_client import ApiTranslator
from src.settings import USE_OPENAI

DetectorFactory.seed = 0

Region = namedtuple(
    "Region",
    ["box", "content", "point_size", "emphasis", "h_align", "page_w"],
)

LANG_LABELS = {
    "en": "English",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "it": "Italian",
    "pt": "Portuguese",
    "nl": "Dutch",
    "ru": "Russian",
    "ja": "Japanese",
    "ko": "Korean",
    "zh-cn": "Chinese (Simplified)",
    "zh-tw": "Chinese (Traditional)",
    "ar": "Arabic",
    "tr": "Turkish",
    "pl": "Polish",
    "uk": "Ukrainian",
    "hi": "Hindi",
}

FONT_BY_SCRIPT = {
    "chinese": ["msyh.ttc", "simhei.ttf"],
    "japanese": ["msgothic.ttc", "meiryo.ttc"],
    "korean": ["malgun.ttf", "gulim.ttc"],
    "arabic": ["arial.ttf", "tahoma.ttf"],
    "hindi": ["mangal.ttf", "Nirmala.ttf"],
}
UNIVERSAL_FONTS = ["arial.ttf", "segoeui.ttf"]


def active_provider_label() -> str:
    return "OpenAI" if USE_OPENAI else "DeepSeek"


def code_to_label(iso: str) -> str:
    return LANG_LABELS.get(iso.lower(), iso)


def _gather_page_snippets(doc: fitz.Document, max_pages: int) -> str:
    chunks: List[str] = []
    limit = min(len(doc), max_pages)
    for idx in range(limit):
        fragment = doc[idx].get_text("text").strip()
        if fragment:
            chunks.append(fragment)
    return "\n".join(chunks)[:7000]


def infer_document_language(pdf_path: str, pages_to_scan: int = 3) -> Tuple[str, str]:
    document = fitz.open(pdf_path)
    try:
        corpus = _gather_page_snippets(document, pages_to_scan)
        if not corpus:
            return "unknown", "Unknown"
        iso = detect(corpus)
        return iso, code_to_label(iso)
    except Exception:
        return "unknown", "Unknown"
    finally:
        document.close()


def _horizontal_alignment(page_w: float, left_edge: float, block_w: float) -> int:
    midpoint = page_w / 2
    center = left_edge + block_w / 2
    if abs(center - midpoint) < page_w * 0.08:
        return 1
    if left_edge > page_w * 0.55:
        return 2
    return 0


def _span_metrics(spans: Iterable[dict]) -> Tuple[List[float], int, int]:
    sizes: List[float] = []
    bold_hits = 0
    count = 0
    for sp in spans:
        sizes.append(float(sp.get("size", 10.0)))
        if "bold" in str(sp.get("font", "")).lower():
            bold_hits += 1
        count += 1
    return sizes, bold_hits, count


def parse_page_regions(page: fitz.Page) -> List[Region]:
    layout = page.get_text("dict")
    width = page.rect.width
    found: List[Region] = []

    for raw in layout.get("blocks", []):
        if raw.get("type") != 0:
            continue

        line_parts: List[str] = []
        all_sizes: List[float] = []
        bold_total = 0
        span_total = 0
        x_coords: List[float] = []

        for ln in raw.get("lines", []):
            spans = ln.get("spans", [])
            sizes, bold_hits, n = _span_metrics(spans)
            all_sizes.extend(sizes)
            bold_total += bold_hits
            span_total += n

            merged = "".join(s.get("text", "") for s in spans)
            if merged.strip():
                line_parts.append(merged.rstrip())
            x_coords.append(float(ln["bbox"][0]))

        body = "\n".join(line_parts).strip()
        if not body:
            continue

        avg_size = sum(all_sizes) / len(all_sizes) if all_sizes else 10.0
        heavy = (bold_total / span_total) > 0.4 if span_total else False
        x_min = min(x_coords) if x_coords else raw["bbox"][0]
        bw = raw["bbox"][2] - raw["bbox"][0]

        found.append(
            Region(
                box=fitz.Rect(raw["bbox"]),
                content=body,
                point_size=avg_size,
                emphasis=heavy,
                h_align=_horizontal_alignment(width, x_min, bw),
                page_w=width,
            )
        )

    found.sort(key=lambda r: (round(r.box.y0, 1), round(r.box.x0, 1)))
    return found


def _windows_fonts_dir() -> str:
    return os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts")


def pick_typeface(destination_lang: str) -> Optional[str]:
    lang_key = destination_lang.lower()
    names: List[str] = []

    for script, files in FONT_BY_SCRIPT.items():
        if script in lang_key:
            names = files
            break

    if not names:
        names = list(UNIVERSAL_FONTS)

    base = _windows_fonts_dir()
    for fname in names + UNIVERSAL_FONTS:
        path = os.path.join(base, fname)
        if os.path.isfile(path):
            return path
    return None


def _render_into_rect(
    sheet: fitz.Page,
    area: fitz.Rect,
    wording: str,
    start_size: float,
    alignment: int,
    destination_lang: str,
) -> bool:
    size = max(7.5, start_size)
    ttf = pick_typeface(destination_lang)
    face = "helv" if not ttf else "F0"

    while size >= 6.0:
        code = sheet.insert_textbox(
            area, wording, fontname=face, fontfile=ttf,
            fontsize=size, align=alignment, color=(0, 0, 0),
        )
        if code >= 0:
            return True
        size -= 0.5

    if sheet.insert_textbox(
        area, wording, fontname=face, fontfile=ttf,
        fontsize=6.0, align=alignment, color=(0, 0, 0),
    ) >= 0:
        return True

    short = wording.replace("\n", " ").strip()
    if not short:
        return False
    if len(short) > 80:
        short = short[:77] + "..."
    sheet.insert_text(
        fitz.Point(area.x0, area.y0 + 6), short,
        fontname=face, fontfile=ttf, fontsize=6.0, color=(0, 0, 0),
    )
    return True


def process_pdf(
    source_path: str,
    dest_path: str,
    destination_lang: str,
    on_page_done: Optional[Callable[[int, int], None]] = None,
    use_openai: Optional[bool] = None,
) -> str:
    api = ApiTranslator(use_openai=use_openai)
    iso, label = infer_document_language(source_path)
    origin = label if label != "Unknown" else iso
    if origin in ("unknown", "", None):
        origin = "auto-detect"

    reader = fitz.open(source_path)
    writer = fitz.open()

    try:
        n_pages = len(reader)
        for n in range(n_pages):
            origin_page = reader[n]
            blank = writer.new_page(
                width=origin_page.rect.width,
                height=origin_page.rect.height,
            )
            blank.show_pdf_page(blank.rect, reader, n)

            for region in parse_page_regions(origin_page):
                translated = api.request_translation(
                    region.content, origin, destination_lang,
                )
                if not translated.strip():
                    translated = region.content

                blank.draw_rect(region.box, color=(1, 1, 1), fill=(1, 1, 1), width=0)
                ok = _render_into_rect(
                    blank, region.box, translated,
                    region.point_size, region.h_align, destination_lang,
                )
                if not ok:
                    _render_into_rect(
                        blank, region.box, region.content,
                        region.point_size, region.h_align, origin,
                    )

            if on_page_done:
                on_page_done(n + 1, n_pages)

        writer.save(dest_path, garbage=4, deflate=True)
    finally:
        reader.close()
        writer.close()

    return origin


detect_language_from_pdf = infer_document_language
translate_pdf = process_pdf
