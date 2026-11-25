"""Report rendering. Stub until Task 13."""
from pathlib import Path

from reqaudit.models import AuditResult


def render_markdown(r: AuditResult) -> str:
    if r.diagnostic:
        return f"# Отчёт о проверке требований\n\n## Диагностика входного файла\n\n{r.diagnostic.message}\n"
    return f"# Отчёт о проверке требований\n\nДокумент: {r.meta.doc_name}\n"


def write(r: AuditResult, output_path: Path, fmt: str = "md") -> list[Path]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_markdown(r), encoding="utf-8")
    json_path = output_path.with_suffix(".json")
    json_path.write_text(r.model_dump_json(indent=2), encoding="utf-8")
    return [output_path, json_path]
