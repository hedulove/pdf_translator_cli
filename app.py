#!/usr/bin/env python3
"""Console PDF translator."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from tqdm import tqdm

from src.pdf_translator import (
    LANG_LABELS,
    active_provider_label,
    infer_document_language,
    process_pdf,
)

TARGET_OPTIONS = sorted(set(LANG_LABELS.values()))


def _ask_path() -> Path:
    while True:
        raw = input("PDF path: ").strip().strip('"')
        if not raw:
            print("  (required)")
            continue
        path = Path(raw)
        if path.is_file() and path.suffix.lower() == ".pdf":
            return path.resolve()
        print("  Invalid PDF file.")


def _ask_target() -> str:
    print("\nTarget languages:")
    for i, name in enumerate(TARGET_OPTIONS, 1):
        print(f"  {i:2}. {name}")
    while True:
        choice = input("\nNumber or language name [1=English]: ").strip()
        if not choice:
            return TARGET_OPTIONS[0]
        if choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(TARGET_OPTIONS):
                return TARGET_OPTIONS[idx]
        matches = [t for t in TARGET_OPTIONS if t.lower() == choice.lower()]
        if matches:
            return matches[0]
        partial = [t for t in TARGET_OPTIONS if choice.lower() in t.lower()]
        if len(partial) == 1:
            return partial[0]
        print("  Unrecognized option.")


def _default_output(src: Path) -> Path:
    out_dir = Path("output")
    out_dir.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return out_dir / f"{src.stem}_translated_{stamp}.pdf"


def run_interactive() -> int:
    provider = active_provider_label()
    print(f"=== PDF Translator (console) — {provider} ===\n")
    src = _ask_path()

    print("\nDetecting source language...")
    _, detected = infer_document_language(str(src))
    print(f"  Detected source: {detected}\n")

    target = _ask_target()
    out = _default_output(src)

    print(f"\nTarget: {target}")
    print(f"Output: {out}\n")

    bar = tqdm(total=1, desc="Pages", unit="page", bar_format="{l_bar}{bar}| {n_fmt}/{total_fmt}")

    def tick(done: int, total: int) -> None:
        if bar.total != total:
            bar.reset(total=total)
        bar.n = done
        bar.refresh()

    try:
        origin = process_pdf(str(src), str(out), target, on_page_done=tick)
    except Exception as err:
        bar.close()
        print(f"\nError: {err}", file=sys.stderr)
        return 1

    bar.close()
    print(f"\nDone. Source language: {origin}")
    print(f"Saved PDF: {out}")
    return 0


def run_cli(args: argparse.Namespace) -> int:
    src = Path(args.input).resolve()
    if not src.is_file():
        print(f"File not found: {src}", file=sys.stderr)
        return 1

    if args.detect_only:
        _, name = infer_document_language(str(src))
        print(name)
        return 0

    target = args.target
    if not target:
        print("Provide --target or run without arguments (interactive mode).", file=sys.stderr)
        return 1

    out = Path(args.output) if args.output else _default_output(src)

    if args.quiet:
        process_pdf(str(src), str(out), target)
    else:
        with tqdm(desc="Translating", unit="page") as bar:
            def tick(done: int, total: int) -> None:
                bar.total = total
                bar.n = done
                bar.refresh()

            process_pdf(str(src), str(out), target, on_page_done=tick)

    print(f"Saved: {out}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    provider = active_provider_label()
    parser = argparse.ArgumentParser(
        description=f"Translate PDFs while preserving page layout ({provider}).",
    )
    parser.add_argument("-i", "--input", help="Input PDF path")
    parser.add_argument("-t", "--target", help="Target language (e.g. Spanish, English)")
    parser.add_argument("-o", "--output", help="Output PDF path")
    parser.add_argument("-d", "--detect-only", action="store_true", help="Detect source language only")
    parser.add_argument("-q", "--quiet", action="store_true", help="Disable progress bar")
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if not args.input:
        sys.exit(run_interactive())

    sys.exit(run_cli(args))


if __name__ == "__main__":
    main()
