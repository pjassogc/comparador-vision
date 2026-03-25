from __future__ import annotations

import argparse
import time
from pathlib import Path

import easyocr
import fitz
import numpy as np
from PIL import Image

from common import (
    RunMetric,
    append_metrics,
    bootstrap_env,
    count_pages,
    list_input_files,
    output_markdown_path,
    output_metrics_path,
    write_markdown,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Extrae texto con EasyOCR y genera Markdown.")
    parser.add_argument("--input-dir", default="documents", help="Directorio de entrada")
    parser.add_argument("--output-dir", default="outputs", help="Directorio de salida")
    parser.add_argument("--languages", default="es,en", help="Idiomas separados por coma")
    parser.add_argument("--gpu", action="store_true", help="Usar GPU si está disponible")
    return parser.parse_args()


def pixmap_to_array(pix: fitz.Pixmap) -> np.ndarray:
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    if pix.n == 4:
        arr = arr[:, :, :3]
    return arr


def extract_from_image(reader: easyocr.Reader, image_path: Path) -> str:
    image = np.array(Image.open(image_path).convert("RGB"))
    parts = reader.readtext(image, detail=0, paragraph=True)
    return "\n\n".join(parts)


def extract_from_pdf(reader: easyocr.Reader, pdf_path: Path) -> str:
    markdown_parts = []
    doc = fitz.open(str(pdf_path))
    try:
        for page_idx, page in enumerate(doc, start=1):
            pix = page.get_pixmap(matrix=fitz.Matrix(2.0, 2.0))
            image = pixmap_to_array(pix)
            lines = reader.readtext(image, detail=0, paragraph=True)
            markdown_parts.append(f"## Página {page_idx}\n\n" + "\n\n".join(lines))
    finally:
        doc.close()
    return "\n\n".join(markdown_parts)


def main() -> None:
    args = parse_args()
    bootstrap_env()

    input_dir = Path(args.input_dir)
    output_dir = Path(args.output_dir)
    languages = [lang.strip() for lang in args.languages.split(",") if lang.strip()]

    reader = easyocr.Reader(languages, gpu=args.gpu)

    metrics_path = output_metrics_path(output_dir, "easyocr")
    if metrics_path.exists():
        metrics_path.unlink()

    for input_file in list_input_files(input_dir):
        start = time.perf_counter()
        if input_file.suffix.lower() == ".pdf":
            markdown = extract_from_pdf(reader, input_file)
        else:
            markdown = extract_from_image(reader, input_file)

        out_path = output_markdown_path(output_dir, "easyocr", input_file)
        write_markdown(out_path, markdown or "(sin texto detectado)", input_file, "easyocr")

        elapsed = time.perf_counter() - start
        metric = RunMetric(
            tool="easyocr",
            input_file=input_file.name,
            elapsed_seconds=elapsed,
            pages=count_pages(input_file),
            credits_estimated=0.0,
        )
        append_metrics(metrics_path, metric)
        print(f"[easyocr] OK {input_file.name} -> {out_path}")


if __name__ == "__main__":
    main()