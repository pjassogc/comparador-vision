# Solución paso a paso: práctica de parseo documental

Este documento deja una guía completa para reconstruir la rama `solucion` partiendo desde `main`.

## Objetivo

Comparar con los documentos ya incluidos en `documents/`:

- `EasyOCR`
- `Docling` (VLM remoto con Groq recomendado, u Ollama)
- `LlamaParse` (modo VLM/vLLM)

Todos generan salida Markdown en `outputs/`.

## Scripts que se mantienen

- `scripts/common.py`
- `scripts/run_easyocr.py`
- `scripts/run_docling.py`
- `scripts/run_llamaparse.py`

No se incluyen scripts de generación de documentos ni orquestadores.

## 1) Preparar entorno linux

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```
## Preparar entonrno Windows

# 1. Crear entorno virtual
py -m venv .venv

# 2. Activar entorno
.\.venv\Scripts\Activate.ps1

# 3. Instalar dependencias
pip install -r requirements.txt

# 4. Copiar .env
copy .env.example .env

## 2) Configurar variables

### Docling con Groq (recomendado)

```bash
DOCLING_VLM_PROVIDER=groq
DOCLING_VLM_PRESET=qwen
GROQ_BASE_URL=https://api.groq.com/openai/v1/chat/completions
GROQ_MODEL=meta-llama/llama-4-scout-17b-16e-instruct
GROQ_API_KEY=tu_clave_groq
```

### Docling con Ollama (alternativa local)

```bash
DOCLING_VLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen3-vl:2b
```

### LlamaParse

```bash
LLAMA_CLOUD_API_KEY=tu_clave_real
LLAMAPARSE_PARSE_MODE=parse_page_with_lvm
```

## 3) Ejecutar cada herramienta

```bash
python scripts/run_easyocr.py --input-dir documents --output-dir outputs
python scripts/run_docling.py --input-dir documents --output-dir outputs --vlm-provider groq --strategy hybrid
python scripts/run_llamaparse.py --input-dir documents --output-dir outputs
```

---

## Código completo (copia/pega)

### `.gitignore`

```gitignore
# Python
__pycache__/
*.py[cod]
*$py.class
*.so
.Python
build/
dist/
.eggs/
*.egg-info/

# Virtualenv
.venv/
venv/
env/

# Env files
.env

# IDE
.vscode/
.idea/
.DS_Store

# Runtime artifacts
outputs/
.tmp/
.cache/
```

### `requirements.txt`

```txt
python-dotenv
urllib3<2; python_version < "3.10"
reportlab
pillow
pymupdf
pypdf
easyocr
docling
llama-parse
```

### `.env.example`

```env
# Ollama (Docling VLM runtime)
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen3-vl:2b

# Docling provider (Groq recomendado)
DOCLING_VLM_PROVIDER=groq
DOCLING_VLM_PRESET=qwen
GROQ_BASE_URL=https://api.groq.com/openai/v1/chat/completions
GROQ_MODEL=meta-llama/llama-4-scout-17b-16e-instruct
GROQ_API_KEY=tu_clave_groq

# LlamaParse
LLAMA_CLOUD_API_KEY=tu_clave_aqui
LLAMAPARSE_PARSE_MODE=parse_page_with_lvm

# Paths
INPUT_DIR=documents
OUTPUT_DIR=outputs
```

### `scripts/common.py`

```python
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv
from pypdf import PdfReader

SUPPORTED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}


@dataclass
class RunMetric:
    tool: str
    input_file: str
    elapsed_seconds: float
    pages: int
    credits_estimated: float

    def as_dict(self) -> dict:
        return {
            "tool": self.tool,
            "input_file": self.input_file,
            "elapsed_seconds": round(self.elapsed_seconds, 3),
            "pages": self.pages,
            "credits_estimated": round(self.credits_estimated, 3),
        }


def bootstrap_env() -> None:
    # Carga explícita del .env en la raíz del repo para evitar fallos
    # cuando el script se ejecuta desde otro directorio/contexto.
    repo_env = Path(__file__).resolve().parents[1] / ".env"
    if repo_env.exists():
        load_dotenv(dotenv_path=repo_env, override=False)
    else:
        load_dotenv(override=False)


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def list_input_files(input_dir: Path) -> list[Path]:
    files = [
        p for p in sorted(input_dir.glob("*")) if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
    ]
    if not files:
        raise FileNotFoundError(
            f"No se encontraron archivos de entrada en {input_dir} con extensiones {sorted(SUPPORTED_EXTENSIONS)}"
        )
    return files


def output_markdown_path(output_dir: Path, tool: str, input_file: Path) -> Path:
    safe_name = input_file.name.replace(".", "_")
    return ensure_dir(output_dir / tool) / f"{safe_name}.md"


def output_metrics_path(output_dir: Path, tool: str) -> Path:
    return ensure_dir(output_dir / tool) / "metrics.jsonl"


def write_markdown(path: Path, content: str, source_file: Path, tool: str) -> None:
    header = (
        f"<!-- source={source_file.name} -->\n"
        f"<!-- tool={tool} -->\n\n"
        f"# {source_file.name}\n\n"
    )
    path.write_text(header + content.strip() + "\n", encoding="utf-8")


def append_metrics(path: Path, metric: RunMetric) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(metric.as_dict(), ensure_ascii=False) + "\n")


def count_pages(file_path: Path) -> int:
    if file_path.suffix.lower() == ".pdf":
        return len(PdfReader(str(file_path)).pages)
    return 1
```

### `scripts/run_easyocr.py`

```python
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
```

### `scripts/run_docling.py`

```python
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
```

### `scripts/run_llamaparse.py`

```python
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
```

## Validación mínima

```bash
python3 -m py_compile scripts/common.py scripts/run_easyocr.py scripts/run_docling.py scripts/run_llamaparse.py
```

### windows
python -m py_compile Scripts/common.py Scripts/run_easyocr.py Scripts/run_docling.py Scripts/run_llamaparse.py