from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas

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

MIN_PYTHON = (3, 10)

if sys.version_info < MIN_PYTHON:
    required = ".".join(str(v) for v in MIN_PYTHON)
    found = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    raise SystemExit(
        "LlamaParse requiere Python >= "
        f"{required}. Versión detectada: {found}. "
        "Recrea el entorno con Python 3.11 (recomendado)."
    )


try:
    from llama_parse import LlamaParse
except ImportError as exc:
    raise SystemExit(
        "No se pudo importar llama-parse. Instala dependencias con `pip install -r requirements.txt`."
    ) from exc


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Convierte documentos a Markdown con LlamaParse.")
    parser.add_argument("--input-dir", default=os.getenv("INPUT_DIR", "documents"))
    parser.add_argument("--output-dir", default=os.getenv("OUTPUT_DIR", "outputs"))
    parser.add_argument("--api-key", default=os.getenv("LLAMA_CLOUD_API_KEY", ""))
    parser.add_argument(
        "--parse-mode",
        default=os.getenv("LLAMAPARSE_PARSE_MODE", "parse_page_with_lvm"),
        help="Modo de parseo (por defecto vLLM/LVM)",
    )
    parser.add_argument(
        "--model",
        default="openai-gpt4o",
        help="Modelo para parse_mode multimodal (según soporte de la cuenta)",
    )
    parser.add_argument(
        "--credits-per-page",
        type=float,
        default=10.0,
        help="Coste estimado por página para el modo vLLM del ejercicio",
    )
    parser.add_argument("--fail-fast", action="store_true")
    return parser.parse_args()


def image_to_pdf(image_path: Path, pdf_path: Path) -> None:
    img = Image.open(image_path)
    iw, ih = img.size
    page_w, page_h = A4

    scale = min((page_w - 2 * cm) / iw, (page_h - 2 * cm) / ih)
    w = iw * scale
    h = ih * scale
    x = (page_w - w) / 2
    y = (page_h - h) / 2

    c = canvas.Canvas(str(pdf_path), pagesize=A4)
    c.drawImage(str(image_path), x, y, width=w, height=h, preserveAspectRatio=True, anchor="c")
    c.showPage()
    c.save()


def docs_to_markdown(docs: list) -> str:
    parts = []
    for idx, doc in enumerate(docs, start=1):
        content = getattr(doc, "text", "") or str(doc)
        parts.append(f"## Bloque {idx}\n\n{content.strip()}")
    return "\n\n".join(parts)


def main() -> None:
    bootstrap_env()
    args = parse_args()

    if not args.api_key or args.api_key == "tu_clave_aqui":
        raise SystemExit("Falta LLAMA_CLOUD_API_KEY en entorno o parámetro --api-key")

    parser = LlamaParse(
        api_key=args.api_key,
        result_type="markdown",
        parse_mode=args.parse_mode,
        model=args.model,
        language="es",
        split_by_page=True,
        output_tables_as_HTML=True,
    )

    input_dir = Path(args.input_dir)
    output_dir = Path(args.output_dir)

    metrics_path = output_metrics_path(output_dir, "llamaparse")
    if metrics_path.exists():
        metrics_path.unlink()

    for input_file in list_input_files(input_dir):
        start = time.perf_counter()
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                source = input_file
                if input_file.suffix.lower() != ".pdf":
                    source = Path(tmpdir) / f"{input_file.stem}.pdf"
                    image_to_pdf(input_file, source)

                docs = parser.load_data(str(source))
                markdown = docs_to_markdown(docs)

            out_path = output_markdown_path(output_dir, "llamaparse", input_file)
            write_markdown(out_path, markdown or "(sin contenido)", input_file, "llamaparse")

            elapsed = time.perf_counter() - start
            pages = count_pages(input_file)
            credits = pages * args.credits_per_page
            metric = RunMetric(
                tool="llamaparse",
                input_file=input_file.name,
                elapsed_seconds=elapsed,
                pages=pages,
                credits_estimated=credits,
            )
            append_metrics(metrics_path, metric)
            print(f"[llamaparse] OK {input_file.name} -> {out_path} | créditos est.: {credits:.1f}")
        except Exception as exc:
            print(f"[llamaparse] ERROR {input_file.name}: {exc}")
            if args.fail_fast:
                raise


if __name__ == "__main__":
    main()