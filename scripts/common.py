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