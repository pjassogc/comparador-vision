from __future__ import annotations

import argparse
import os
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


try:
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import VlmConvertOptions, VlmPipelineOptions
    from docling.datamodel.vlm_engine_options import ApiVlmEngineOptions, VlmEngineType
    from docling.document_converter import DocumentConverter, PdfFormatOption
    from docling.pipeline.vlm_pipeline import VlmPipeline
except ImportError as exc:
    raise SystemExit(
        "No se pudo importar Docling. Instala dependencias con `pip install -r requirements.txt`."
    ) from exc


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Convierte documentos a Markdown con Docling + VLM remoto.")
    parser.add_argument("--input-dir", default=os.getenv("INPUT_DIR", "documents"))
    parser.add_argument("--output-dir", default=os.getenv("OUTPUT_DIR", "outputs"))
    parser.add_argument(
        "--vlm-provider",
        choices=["groq", "ollama"],
        default=os.getenv("DOCLING_VLM_PROVIDER", "groq"),
        help="Proveedor remoto del VLM para Docling.",
    )
    parser.add_argument(
        "--vlm-preset",
        default=os.getenv("DOCLING_VLM_PRESET", "qwen"),
        help="Preset de Docling para prompt y formato de salida.",
    )
    parser.add_argument("--ollama-model", default=os.getenv("OLLAMA_MODEL", "qwen3-vl:2b"))
    parser.add_argument("--ollama-base-url", default=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"))
    parser.add_argument(
        "--groq-model",
        default=os.getenv("GROQ_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct"),
    )
    parser.add_argument(
        "--groq-api-key",
        default=os.getenv("GROQ_API_KEY", ""),
    )
    parser.add_argument(
        "--groq-base-url",
        default=os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1/chat/completions"),
    )
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument(
        "--strategy",
        choices=["hybrid", "vlm_only", "standard_only"],
        default="hybrid",
        help="Estrategia de parseo de PDF: híbrida (recomendada), solo VLM o solo estándar.",
    )
    parser.add_argument(
        "--min-words-fallback",
        type=int,
        default=40,
        help="Si VLM devuelve menos palabras que este umbral, se reintenta con pipeline estándar.",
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


def build_converter(
    provider: str,
    preset: str,
    timeout: int,
    ollama_model: str,
    ollama_base_url: str,
    groq_model: str,
    groq_api_key: str,
    groq_base_url: str,
) -> DocumentConverter:
    if provider == "groq":
        if not groq_api_key:
            raise SystemExit("Falta GROQ_API_KEY para usar --vlm-provider groq")
        engine_options = ApiVlmEngineOptions(
            engine_type=VlmEngineType.API,
            url=groq_base_url,
            headers={"Authorization": f"Bearer {groq_api_key}"},
            params={"model": groq_model},
            timeout=timeout,
        )
    else:
        runtime_url = f"{ollama_base_url.rstrip('/')}/v1/chat/completions"
        engine_options = ApiVlmEngineOptions(
            engine_type=VlmEngineType.API_OLLAMA,
            url=runtime_url,
            params={"model": ollama_model},
            timeout=timeout,
        )

    vlm_options = VlmConvertOptions.from_preset(
        preset,
        engine_options=engine_options,
    )

    pipeline_options = VlmPipelineOptions(
        vlm_options=vlm_options,
        enable_remote_services=True,
    )

    return DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(
                pipeline_cls=VlmPipeline,
                pipeline_options=pipeline_options,
            )
        }
    )


def export_md(converter: DocumentConverter, source: Path) -> str:
    result = converter.convert(source=str(source))
    return result.document.export_to_markdown() or ""


def main() -> None:
    bootstrap_env()
    args = parse_args()

    input_dir = Path(args.input_dir)
    output_dir = Path(args.output_dir)
    vlm_converter = build_converter(
        provider=args.vlm_provider,
        preset=args.vlm_preset,
        timeout=args.timeout,
        ollama_model=args.ollama_model,
        ollama_base_url=args.ollama_base_url,
        groq_model=args.groq_model,
        groq_api_key=args.groq_api_key,
        groq_base_url=args.groq_base_url,
    )
    standard_converter = DocumentConverter()

    metrics_path = output_metrics_path(output_dir, "docling")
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
                    # Para imagenes mantenemos VLM como camino principal.
                    markdown = export_md(vlm_converter, source)
                    chosen = "vlm"
                else:
                    if args.strategy == "vlm_only":
                        markdown = export_md(vlm_converter, source)
                        chosen = "vlm_only"
                    elif args.strategy == "standard_only":
                        markdown = export_md(standard_converter, source)
                        chosen = "standard_only"
                    else:
                        md_vlm = export_md(vlm_converter, source)
                        words_vlm = len(md_vlm.split())
                        if words_vlm < args.min_words_fallback:
                            md_std = export_md(standard_converter, source)
                            words_std = len(md_std.split())
                            if words_std > words_vlm:
                                markdown = md_std
                                chosen = "standard_fallback"
                            else:
                                markdown = md_vlm
                                chosen = "vlm"
                        else:
                            markdown = md_vlm
                            chosen = "vlm"

            out_path = output_markdown_path(output_dir, "docling", input_file)
            write_markdown(out_path, markdown or "(sin contenido)", input_file, "docling")

            elapsed = time.perf_counter() - start
            metric = RunMetric(
                tool="docling",
                input_file=input_file.name,
                elapsed_seconds=elapsed,
                pages=count_pages(input_file),
                credits_estimated=0.0,
            )
            append_metrics(metrics_path, metric)
            print(f"[docling] OK {input_file.name} -> {out_path} (mode={chosen})")
        except Exception as exc:
            print(f"[docling] ERROR {input_file.name}: {exc}")
            if args.fail_fast:
                raise


if __name__ == "__main__":
    main()