# Solución paso a paso: práctica de parseo documental

Este documento deja una guía completa para que el alumnado pueda reconstruir la rama `solucion` partiendo desde la rama `main`.

## Objetivo

Comparar en el mismo dataset:

- `EasyOCR` (baseline OCR local)
- `Docling` con VLM remoto (recomendado `Groq`) y fallback híbrido
- `LlamaParse` en modo VLM/vLLM (estimación docente de 10 créditos/página)

Todos los resultados se convierten a Markdown y se resumen en un informe comparativo.

## 1) Preparar entorno

Recomendado: `Python 3.10+`.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

## 2) Configurar servicios y claves

### Docling (Groq recomendado)

Editar `.env`:

```bash
DOCLING_VLM_PROVIDER=groq
DOCLING_VLM_PRESET=qwen
GROQ_BASE_URL=https://api.groq.com/openai/v1/chat/completions
GROQ_MODEL=meta-llama/llama-4-scout-17b-16e-instruct
GROQ_API_KEY=tu_clave_groq
```

### Alternativa Docling local (Ollama)

```bash
ollama serve
ollama pull qwen3-vl:2b
```

Y en `.env`:

```bash
DOCLING_VLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen3-vl:2b
```

### LlamaParse

Editar `.env`:

```bash
LLAMA_CLOUD_API_KEY=tu_clave_real
LLAMAPARSE_PARSE_MODE=parse_page_with_lvm
```

## 3) Generar documentos de prueba

```bash
python scripts/generate_documents.py
```

Genera:

- `documents/01_informe_tecnico.pdf`
- `documents/02_factura_compleja.pdf`
- `documents/03_documento_escaneado.pdf`
- `documents/03_documento_escaneado.png`
- `documents/04_boe_simulado.pdf`

## 4) Ejecutar extractores

```bash
python scripts/run_easyocr.py --input-dir documents --output-dir outputs
python scripts/run_docling.py --input-dir documents --output-dir outputs --vlm-provider groq --strategy hybrid
python scripts/run_llamaparse.py --input-dir documents --output-dir outputs
```

## 5) Generar informe comparativo

```bash
python scripts/run_compare.py --input-dir documents --output-dir outputs
```

## 6) Pipeline completo

```bash
python scripts/run_all.py --input-dir documents --output-dir outputs --continue-on-error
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
requests
urllib3<2; python_version < "3.10"
reportlab
matplotlib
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
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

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


def timer() -> tuple[float, callable]:
    start = time.perf_counter()

    def _elapsed() -> float:
        return time.perf_counter() - start

    return start, _elapsed


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        rows.append(json.loads(line))
    return rows


def markdown_stats(md_text: str) -> dict:
    lines = md_text.splitlines()
    words = sum(len(line.split()) for line in lines)
    headings = sum(1 for line in lines if line.lstrip().startswith("#"))
    table_like = sum(1 for line in lines if "|" in line)
    return {
        "chars": len(md_text),
        "lines": len(lines),
        "words": words,
        "headings": headings,
        "table_like_lines": table_like,
    }


def slugify_metric_rows(rows: Iterable[dict]) -> dict[str, dict]:
    return {row["input_file"]: row for row in rows}
```

### `scripts/generate_documents.py`

```python
from __future__ import annotations

from datetime import date
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image as RLImage
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.pdfgen import canvas

BASE_DIR = Path(__file__).resolve().parents[1]
DOCUMENTS_DIR = BASE_DIR / "documents"
ASSETS_DIR = DOCUMENTS_DIR / "_assets"


def ensure_dirs() -> None:
    DOCUMENTS_DIR.mkdir(parents=True, exist_ok=True)
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)


def build_chart(path: Path) -> None:
    months = ["Ene", "Feb", "Mar", "Abr", "May", "Jun"]
    accuracy = [0.72, 0.74, 0.79, 0.83, 0.86, 0.91]
    latency = [1.8, 1.7, 1.5, 1.4, 1.35, 1.2]

    fig, ax1 = plt.subplots(figsize=(7.5, 3.2), dpi=160)
    ax1.plot(months, accuracy, color="#0072B2", marker="o", linewidth=2, label="Exactitud")
    ax1.set_ylabel("Exactitud", color="#0072B2")
    ax1.set_ylim(0.65, 0.95)
    ax1.grid(alpha=0.25)

    ax2 = ax1.twinx()
    ax2.bar(months, latency, color="#D55E00", alpha=0.25, label="Latencia")
    ax2.set_ylabel("Latencia (s)", color="#D55E00")
    ax2.set_ylim(0.8, 2.0)

    plt.title("KPI trimestrales del piloto OCR")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def create_report_pdf(path: Path, chart_path: Path) -> None:
    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(path), pagesize=A4, topMargin=1.8 * cm, bottomMargin=1.4 * cm)

    story = []
    story.append(Paragraph("Informe Técnico: Migración de OCR a parsing multimodal", styles["Title"]))
    story.append(Paragraph("Área de analítica documental - Sprint 14", styles["Heading2"]))
    story.append(Spacer(1, 0.35 * cm))

    intro = (
        "Este informe resume la evaluación interna de tres enfoques de extracción documental. "
        "Se evaluaron contratos, facturas y escaneos con degradación, midiendo exactitud, "
        "latencia y estabilidad estructural de tablas en salida markdown."
    )
    story.append(Paragraph(intro, styles["BodyText"]))
    story.append(Spacer(1, 0.3 * cm))

    bullets = (
        "<b>Hallazgos rápidos:</b><br/>"
        "- EasyOCR mantiene buen rendimiento en texto plano.<br/>"
        "- Docling mejora jerarquía de títulos y tablas complejas.<br/>"
        "- LlamaParse ofrece mayor robustez en layouts irregulares, con coste por página."
    )
    story.append(Paragraph(bullets, styles["BodyText"]))
    story.append(Spacer(1, 0.35 * cm))

    chart = RLImage(str(chart_path), width=16.2 * cm, height=6.2 * cm)
    story.append(chart)
    story.append(Spacer(1, 0.35 * cm))

    table_data = [
        ["Dataset", "Páginas", "Tablas", "OCR Ruido", "F1 estructura"],
        ["Facturas 2024", "128", "46", "Medio", "0.88"],
        ["Contratos legales", "74", "11", "Bajo", "0.91"],
        ["Escaneos campo", "52", "19", "Alto", "0.79"],
        ["Informes I+D", "39", "22", "Medio", "0.86"],
    ]

    table = Table(table_data, colWidths=[4.8 * cm, 2.3 * cm, 2.3 * cm, 3.0 * cm, 3.2 * cm])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B4F6C")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.whitesmoke, colors.lightgrey]),
                ("ALIGN", (1, 1), (-1, -1), "CENTER"),
            ]
        )
    )
    story.append(table)
    story.append(Spacer(1, 0.35 * cm))

    closing = (
        "Recomendación: mantener EasyOCR como baseline de bajo coste, usar Docling con VLM local "
        "para documentos recurrentes y reservar LlamaParse (vLLM) para casos críticos con alta "
        "variabilidad de layout."
    )
    story.append(Paragraph(closing, styles["BodyText"]))

    doc.build(story)


def create_invoice_pdf(path: Path) -> None:
    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(path), pagesize=A4, topMargin=1.5 * cm, bottomMargin=1.2 * cm)

    story = []
    story.append(Paragraph("FACTURA", styles["Title"]))
    story.append(Spacer(1, 0.1 * cm))

    meta_data = [
        ["Proveedor", "NeuralDocs S.L.", "Factura #", "INV-2026-0315"],
        ["NIF", "B-12345678", "Fecha", str(date(2026, 3, 15))],
        ["Cliente", "Imagina Formación", "Vencimiento", str(date(2026, 4, 14))],
        ["Dirección", "C/ Innovación 22, Madrid", "Proyecto", "Laboratorio OCR Local"],
    ]
    meta = Table(meta_data, colWidths=[2.8 * cm, 5.7 * cm, 2.5 * cm, 5.2 * cm])
    meta.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#E9F2F9")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#E9F2F9")),
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    story.append(meta)
    story.append(Spacer(1, 0.45 * cm))

    lines = [
        ["Descripción", "Horas", "Tarifa", "IVA", "Importe"],
        ["Configuración inicial de pipeline OCR", "12", "65.00", "21%", "780.00"],
        ["Entrenamiento equipo docente (2 sesiones)", "6", "70.00", "21%", "420.00"],
        ["Desarrollo comparador markdown", "14", "72.00", "21%", "1008.00"],
        ["Soporte integración LlamaParse", "5", "85.00", "21%", "425.00"],
        ["Ajustes QA y documentación", "7", "60.00", "21%", "420.00"],
    ]
    line_table = Table(lines, colWidths=[8.0 * cm, 1.8 * cm, 2.2 * cm, 1.7 * cm, 2.5 * cm])
    line_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#003049")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("ALIGN", (1, 1), (-1, -1), "CENTER"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.whitesmoke, colors.HexColor("#F7FAFC")]),
            ]
        )
    )
    story.append(line_table)
    story.append(Spacer(1, 0.35 * cm))

    totals = [
        ["Subtotal", "3053.00 €"],
        ["IVA 21%", "641.13 €"],
        ["Retención IRPF 15%", "-457.95 €"],
        ["TOTAL", "3236.18 €"],
    ]
    totals_table = Table(totals, colWidths=[4.5 * cm, 3.4 * cm], hAlign="RIGHT")
    totals_table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("BACKGROUND", (0, 3), (-1, 3), colors.HexColor("#FFD166")),
                ("FONTNAME", (0, 3), (-1, 3), "Helvetica-Bold"),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
            ]
        )
    )
    story.append(totals_table)
    story.append(Spacer(1, 0.35 * cm))

    note = (
        "Observaciones: Pago por transferencia a 30 días. Referencia obligatoria: INV-2026-0315. "
        "En caso de incidencia, contactar con facturacion@neuraldocs.example"
    )
    story.append(Paragraph(note, styles["BodyText"]))

    doc.build(story)


def create_boe_pdf(path: Path) -> None:
    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(path), pagesize=A4, topMargin=1.8 * cm, bottomMargin=1.5 * cm)

    story = []
    story.append(Paragraph("BOLETÍN OFICIAL DEL ESTADO", styles["Title"]))
    story.append(Paragraph("Núm. 79 - Lunes 23 de marzo de 2026", styles["Heading3"]))
    story.append(Spacer(1, 0.3 * cm))
    story.append(
        Paragraph(
            "Sección I. Disposiciones Generales",
            styles["Heading2"],
        )
    )
    story.append(
        Paragraph(
            "MINISTERIO DE TRANSFORMACIÓN DIGITAL Y FUNCIÓN PÚBLICA",
            styles["Heading3"],
        )
    )
    story.append(Spacer(1, 0.2 * cm))
    story.append(
        Paragraph(
            "<b>Real Decreto 214/2026</b>, de 22 de marzo, por el que se establecen medidas para la "
            "normalización de expedientes electrónicos y su trazabilidad documental.",
            styles["BodyText"],
        )
    )
    story.append(Spacer(1, 0.35 * cm))
    story.append(
        Paragraph(
            "EXPOSICIÓN DE MOTIVOS",
            styles["Heading3"],
        )
    )
    story.append(
        Paragraph(
            "I. El incremento de tramitaciones digitales exige un marco común para la captura, validación y "
            "conservación de documentos administrativos. II. Esta norma define principios mínimos de "
            "interoperabilidad entre organismos y proveedores tecnológicos. III. Se incorporan reglas de "
            "accesibilidad, seguridad y auditoría para expedientes con información estructurada y no estructurada.",
            styles["BodyText"],
        )
    )
    story.append(PageBreak())

    story.append(Paragraph("ÍNDICE", styles["Title"]))
    story.append(Spacer(1, 0.25 * cm))
    index_rows = [
        ["Apartado", "Página"],
        ["Preámbulo", "1"],
        ["Capítulo I. Disposiciones generales", "2"],
        ["Artículo 1. Objeto y ámbito de aplicación", "2"],
        ["Artículo 2. Definiciones", "2"],
        ["Capítulo II. Requisitos técnicos", "3"],
        ["Artículo 3. Metadatos mínimos obligatorios", "3"],
        ["Artículo 4. Formatos de intercambio", "3"],
        ["Capítulo III. Régimen de cumplimiento", "4"],
        ["Disposición adicional única", "4"],
        ["Disposición final primera", "4"],
        ["Anexo I. Lista de verificación", "5"],
    ]
    index_table = Table(index_rows, colWidths=[13.8 * cm, 2.2 * cm])
    index_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1D3557")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("ALIGN", (1, 1), (1, -1), "RIGHT"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.whitesmoke, colors.HexColor("#F8F9FB")]),
            ]
        )
    )
    story.append(index_table)
    story.append(PageBreak())

    story.append(Paragraph("CAPÍTULO I - Disposiciones generales", styles["Heading2"]))
    story.append(Spacer(1, 0.1 * cm))
    story.append(Paragraph("Artículo 1. Objeto y ámbito de aplicación.", styles["Heading3"]))
    story.append(
        Paragraph(
            "1. Este real decreto tiene por objeto establecer los requisitos mínimos de gestión documental "
            "electrónica para las entidades del sector público estatal.",
            styles["BodyText"],
        )
    )
    story.append(
        Paragraph(
            "2. Será de aplicación a expedientes administrativos con documentos PDF, imagen, ofimática y "
            "formatos estructurados interoperables.",
            styles["BodyText"],
        )
    )
    story.append(Paragraph("Artículo 2. Definiciones.", styles["Heading3"]))
    story.append(
        Paragraph(
            "A efectos de esta norma se entenderá por:",
            styles["BodyText"],
        )
    )
    story.append(Paragraph("a) Documento fuente: fichero original aportado o generado.", styles["BodyText"]))
    story.append(
        Paragraph("b) Evidencia de captura: conjunto de metadatos que describen origen, fecha y proceso.", styles["BodyText"])
    )
    story.append(Paragraph("c) Registro de auditoría: traza cronológica de operaciones sobre el expediente.", styles["BodyText"]))
    story.append(Spacer(1, 0.2 * cm))

    story.append(Paragraph("CAPÍTULO II - Requisitos técnicos", styles["Heading2"]))
    story.append(Paragraph("Artículo 3. Metadatos mínimos obligatorios.", styles["Heading3"]))
    story.append(
        Paragraph(
            "Toda unidad documental deberá incluir, al menos, los metadatos siguientes:",
            styles["BodyText"],
        )
    )
    story.append(Paragraph("1. Identificador único del expediente.", styles["BodyText"]))
    story.append(Paragraph("2. Fecha y hora de incorporación.", styles["BodyText"]))
    story.append(Paragraph("3. Organismo responsable y unidad tramitadora.", styles["BodyText"]))
    story.append(Paragraph("4. Nivel de clasificación y política de conservación.", styles["BodyText"]))
    story.append(Paragraph("5. Huella digital del contenido y algoritmo empleado.", styles["BodyText"]))

    story.append(Paragraph("Artículo 4. Formatos de intercambio.", styles["Heading3"]))
    story.append(
        Paragraph(
            "Los sistemas deberán aceptar, como mínimo, los siguientes formatos y reglas de validación:",
            styles["BodyText"],
        )
    )
    format_rows = [
        ["Formato", "Uso principal", "Validación mínima"],
        ["PDF/A", "Documentación administrativa", "Firma y metadatos XMP"],
        ["PNG/JPEG", "Evidencia visual", "Resolución >= 300 ppp"],
        ["XML/JSON", "Intercambio estructurado", "Esquema versionado"],
        ["CSV", "Listados tabulares", "Codificación UTF-8"],
    ]
    format_table = Table(format_rows, colWidths=[3.0 * cm, 7.0 * cm, 6.0 * cm])
    format_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#264653")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.whitesmoke, colors.HexColor("#F6FAFB")]),
            ]
        )
    )
    story.append(format_table)
    story.append(PageBreak())

    story.append(Paragraph("CAPÍTULO III - Régimen de cumplimiento", styles["Heading2"]))
    story.append(Paragraph("Artículo 5. Control interno y auditoría.", styles["Heading3"]))
    story.append(
        Paragraph(
            "1. Los órganos competentes realizarán auditorías semestrales sobre una muestra representativa de expedientes.",
            styles["BodyText"],
        )
    )
    story.append(
        Paragraph(
            "2. Los incumplimientos se clasificarán en leves, graves y muy graves según el impacto en trazabilidad y acceso.",
            styles["BodyText"],
        )
    )
    story.append(Paragraph("3. El plan de remediación incluirá responsables, plazo y evidencia de cierre.", styles["BodyText"]))

    story.append(Paragraph("Disposición adicional única. Capacitación.", styles["Heading3"]))
    story.append(
        Paragraph(
            "Las unidades de gestión documental promoverán formación anual obligatoria en materias de archivo electrónico, "
            "protección de datos y calidad de captura OCR.",
            styles["BodyText"],
        )
    )

    story.append(Paragraph("Disposición final primera. Entrada en vigor.", styles["Heading3"]))
    story.append(
        Paragraph(
            "El presente real decreto entrará en vigor el día 1 de junio de 2026.",
            styles["BodyText"],
        )
    )
    story.append(Spacer(1, 0.3 * cm))
    story.append(Paragraph("ANEXO I - Lista de verificación de expediente digital", styles["Heading2"]))
    story.append(Paragraph("Checklist operativo:", styles["BodyText"]))
    story.append(Paragraph("- Verificar presencia de índice documental.", styles["BodyText"]))
    story.append(Paragraph("- Confirmar firma o sello electrónico cuando proceda.", styles["BodyText"]))
    story.append(Paragraph("- Validar legibilidad de tablas y anexos escaneados.", styles["BodyText"]))
    story.append(Paragraph("- Comprobar coherencia de fechas y numeración de páginas.", styles["BodyText"]))
    story.append(Paragraph("- Registrar incidencia y acción correctiva en auditoría.", styles["BodyText"]))

    doc.build(story)


def create_scanned_image(path: Path) -> None:
    width, height = 1800, 2550
    img = Image.new("RGB", (width, height), "#F9F8F4")
    draw = ImageDraw.Draw(img)

    try:
        font_title = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 54)
        font_body = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 34)
    except OSError:
        font_title = ImageFont.load_default()
        font_body = ImageFont.load_default()

    draw.rectangle((90, 90, width - 90, height - 90), outline="#2A2A2A", width=4)
    draw.text((130, 150), "ACTA DE INSPECCION", fill="#111111", font=font_title)

    paragraphs = [
        "Fecha: 14/03/2026   Centro: Almacen Sur 4",
        "Inspector: Laura Perez   Turno: Noche",
        "Se revisaron 12 lotes con etiquetado OCR parcial.",
        "Incidencias detectadas: 3 etiquetas borrosas, 1 codigo de barras incompleto.",
        "Accion inmediata: reprocesar lotes 44B, 44C y 45A antes de expedicion.",
    ]

    y = 280
    for line in paragraphs:
        draw.text((130, y), line, fill="#171717", font=font_body)
        y += 78

    draw.text((130, y + 40), "CHECKLIST", fill="#111111", font=font_title)
    y += 130

    cols = [130, 950, 1250, 1600]
    rows = [y + i * 95 for i in range(6)]

    for x in cols:
        draw.line((x, rows[0], x, rows[-1]), fill="#222222", width=3)
    for r in rows:
        draw.line((cols[0], r, cols[-1], r), fill="#222222", width=3)

    table_rows = [
        ("Item", "Estado", "Foto", "Obs"),
        ("Precinto", "OK", "SI", "-"),
        ("Palet", "OK", "SI", "-"),
        ("Etiqueta", "NOK", "SI", "Borroso"),
        ("QR", "NOK", "NO", "No legible"),
    ]

    for idx, row in enumerate(table_rows):
        y_txt = rows[idx] + 28
        draw.text((cols[0] + 20, y_txt), row[0], fill="#111111", font=font_body)
        draw.text((cols[1] + 30, y_txt), row[1], fill="#111111", font=font_body)
        draw.text((cols[2] + 30, y_txt), row[2], fill="#111111", font=font_body)
        draw.text((cols[3] + 20, y_txt), row[3], fill="#111111", font=font_body)

    draw.text((130, height - 330), "Firma inspector: ___________________", fill="#111111", font=font_body)
    draw.text((130, height - 240), "Firma responsable: _________________", fill="#111111", font=font_body)

    arr = np.array(img).astype(np.int16)
    noise = np.random.normal(loc=0.0, scale=6.0, size=arr.shape)
    noisy = np.clip(arr + noise, 0, 255).astype(np.uint8)
    img = Image.fromarray(noisy)

    img = img.filter(ImageFilter.GaussianBlur(radius=0.6)).rotate(1.25, expand=True, fillcolor="#F9F8F4")
    img.save(path)


def image_to_pdf(image_path: Path, pdf_path: Path) -> None:
    c = canvas.Canvas(str(pdf_path), pagesize=A4)
    page_width, page_height = A4

    img = Image.open(image_path)
    iw, ih = img.size
    scale = min((page_width - 3 * cm) / iw, (page_height - 3 * cm) / ih)
    draw_w = iw * scale
    draw_h = ih * scale
    x = (page_width - draw_w) / 2
    y = (page_height - draw_h) / 2

    c.drawImage(str(image_path), x, y, width=draw_w, height=draw_h, preserveAspectRatio=True, anchor="c")
    c.showPage()
    c.save()


def main() -> None:
    np.random.seed(42)
    ensure_dirs()

    chart_path = ASSETS_DIR / "kpi_chart.png"
    report_pdf = DOCUMENTS_DIR / "01_informe_tecnico.pdf"
    invoice_pdf = DOCUMENTS_DIR / "02_factura_compleja.pdf"
    scanned_png = DOCUMENTS_DIR / "03_documento_escaneado.png"
    scanned_pdf = DOCUMENTS_DIR / "03_documento_escaneado.pdf"
    boe_pdf = DOCUMENTS_DIR / "04_boe_simulado.pdf"

    build_chart(chart_path)
    create_report_pdf(report_pdf, chart_path)
    create_invoice_pdf(invoice_pdf)
    create_boe_pdf(boe_pdf)
    create_scanned_image(scanned_png)
    image_to_pdf(scanned_png, scanned_pdf)

    print("Documentos generados:")
    print(f"- {report_pdf}")
    print(f"- {invoice_pdf}")
    print(f"- {scanned_png}")
    print(f"- {scanned_pdf}")
    print(f"- {boe_pdf}")


if __name__ == "__main__":
    main()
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

### `scripts/run_compare.py`

```python
from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

from common import count_pages, list_input_files, markdown_stats, output_markdown_path, read_jsonl

TOOLS = ["easyocr", "docling", "llamaparse"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Genera informe comparativo de resultados Markdown.")
    parser.add_argument("--input-dir", default="documents")
    parser.add_argument("--output-dir", default="outputs")
    parser.add_argument("--report", default="outputs/report.md")
    return parser.parse_args()


def load_metrics(output_dir: Path) -> dict[str, dict[str, dict]]:
    metrics_by_tool: dict[str, dict[str, dict]] = {}
    for tool in TOOLS:
        rows = read_jsonl(output_dir / tool / "metrics.jsonl")
        metrics_by_tool[tool] = {row["input_file"]: row for row in rows}
    return metrics_by_tool


def load_markdown_stats(output_dir: Path, input_file: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for tool in TOOLS:
        md_path = output_markdown_path(output_dir, tool, input_file)
        if not md_path.exists():
            out[tool] = {"chars": 0, "lines": 0, "words": 0, "headings": 0, "table_like_lines": 0}
            continue
        out[tool] = markdown_stats(md_path.read_text(encoding="utf-8"))
    return out


def quality_score(stats: dict) -> float:
    # Heurística simple para el taller: estructura + densidad textual.
    return round(stats["headings"] * 2.0 + stats["table_like_lines"] * 0.2 + stats["words"] / 120.0, 2)


def main() -> None:
    args = parse_args()

    input_dir = Path(args.input_dir)
    output_dir = Path(args.output_dir)
    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)

    files = list_input_files(input_dir)
    metrics = load_metrics(output_dir)

    lines: list[str] = []
    lines.append("# Informe comparativo de parseo documental")
    lines.append("")
    lines.append(f"Generado: {datetime.now().isoformat(timespec='seconds')}")
    lines.append("")
    lines.append("## Resumen de entrada")
    lines.append("")
    lines.append("| Archivo | Páginas estimadas |")
    lines.append("|---|---:|")
    for file in files:
        lines.append(f"| {file.name} | {count_pages(file)} |")

    lines.append("")
    lines.append("## Métricas por herramienta")
    lines.append("")
    lines.append(
        "| Archivo | Herramienta | Tiempo (s) | Créditos est. | Palabras | Títulos | Líneas de tabla | Score calidad* |"
    )
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|")

    for file in files:
        stats_by_tool = load_markdown_stats(output_dir, file)
        for tool in TOOLS:
            row_metrics = metrics.get(tool, {}).get(file.name, {})
            row_stats = stats_by_tool[tool]
            lines.append(
                "| {file} | {tool} | {time:.2f} | {credits:.1f} | {words} | {headings} | {tables} | {score:.2f} |".format(
                    file=file.name,
                    tool=tool,
                    time=float(row_metrics.get("elapsed_seconds", 0.0)),
                    credits=float(row_metrics.get("credits_estimated", 0.0)),
                    words=row_stats["words"],
                    headings=row_stats["headings"],
                    tables=row_stats["table_like_lines"],
                    score=quality_score(row_stats),
                )
            )

    lines.append("")
    lines.append("\* `Score calidad` es una heurística docente, no un benchmark científico.")
    lines.append("")
    lines.append("## Lectura rápida")
    lines.append("")
    lines.append("- `EasyOCR`: baseline robusta para texto plano y bajo coste local.")
    lines.append("- `Docling+VLM`: suele mejorar estructura semántica en tablas/layout complejo.")
    lines.append("- `LlamaParse vLLM`: mejor tolerancia a layouts difíciles con coste por página.")

    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Informe generado en {report_path}")


if __name__ == "__main__":
    main()
```

### `scripts/run_all.py`

```python
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


SCRIPTS = [
    "run_easyocr.py",
    "run_docling.py",
    "run_llamaparse.py",
    "run_compare.py",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ejecuta todo el pipeline de comparación.")
    parser.add_argument("--input-dir", default="documents")
    parser.add_argument("--output-dir", default="outputs")
    parser.add_argument("--continue-on-error", action="store_true")
    return parser.parse_args()


def run_command(script_name: str, input_dir: str, output_dir: str) -> int:
    cmd = [
        sys.executable,
        str(Path(__file__).resolve().parent / script_name),
        "--input-dir",
        input_dir,
        "--output-dir",
        output_dir,
    ]
    print(f"\n>>> Ejecutando: {' '.join(cmd)}")
    return subprocess.call(cmd)


def main() -> None:
    args = parse_args()

    for script in SCRIPTS:
        code = run_command(script, args.input_dir, args.output_dir)
        if code != 0:
            print(f"ERROR en {script} (exit code {code})")
            if not args.continue_on_error:
                raise SystemExit(code)

    print("\nPipeline finalizado.")


if __name__ == "__main__":
    main()
```

## Validación mínima

```bash
python3 -m py_compile scripts/common.py scripts/generate_documents.py scripts/run_easyocr.py scripts/run_docling.py scripts/run_llamaparse.py scripts/run_compare.py scripts/run_all.py
```
