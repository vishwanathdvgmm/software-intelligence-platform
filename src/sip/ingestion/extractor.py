"""Universal Document Extractor for SIP Ingestion.

Supports high-fidelity text extraction across a wide variety of formats:
- PDF documents (.pdf) via pypdf
- Word documents (.docx) via python-docx
- Code files (.py, .ts, .js, .tsx, .jsx, .java, .go, .rs, .c, .cpp, .cs, .sql, .sh, .html, .xml, .css, Dockerfile, Makefile)
- Data formats (.json, .yaml, .yml, .toml)
- Tabular data (.csv, .tsv)
- Markdown & plain text (.md, .txt, .rst, .log)
"""

from __future__ import annotations

import base64
import csv
import io
import json
from pathlib import Path
from typing import Any
import structlog

logger = structlog.get_logger(__name__)

CODE_EXTENSIONS: dict[str, str] = {
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".js": "javascript",
    ".jsx": "jsx",
    ".java": "java",
    ".go": "go",
    ".rs": "rust",
    ".c": "c",
    ".cpp": "cpp",
    ".h": "c",
    ".hpp": "cpp",
    ".cs": "csharp",
    ".rb": "ruby",
    ".php": "php",
    ".sh": "bash",
    ".bash": "bash",
    ".sql": "sql",
    ".html": "html",
    ".xml": "xml",
    ".css": "css",
    ".scss": "scss",
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".toml": "toml",
}


def _decode_content_to_bytes(content: str | bytes) -> bytes:
    """Decode string (raw, base64, or data-URL) into raw binary bytes."""
    if isinstance(content, bytes):
        return content

    # Check for Data URL prefix (e.g. data:application/pdf;base64,...)
    if content.startswith("data:") and ";base64," in content:
        _, base64_str = content.split(";base64,", 1)
        return base64.b64decode(base64_str)

    # Check for raw PDF header or other binary signatures read with readAsText (latin-1 fallback)
    if content.startswith(("%PDF-", "PK\x03\x04")):
        try:
            return content.encode("latin-1")
        except Exception:
            pass

    # Try standard base64 decoding if string is base64
    try:
        if len(content) > 32 and not any(c in content[:100] for c in "\n\r\t ") and len(content) % 4 == 0:
            decoded = base64.b64decode(content, validate=True)
            if decoded.startswith(b"%PDF-") or decoded.startswith(b"PK\x03\x04"):
                return decoded
    except Exception:
        pass

    return content.encode("utf-8", errors="replace")


def extract_text_from_file(filename: str, content: str | bytes) -> tuple[str, str]:
    """Extract clean readable text and semantic document type from uploaded file data.

    Returns:
        (extracted_text, document_type_label)
    """
    file_path = Path(filename)
    ext = file_path.suffix.lower()
    base_name = file_path.name.lower()

    # 1. PDF Documents
    if ext == ".pdf":
        raw_bytes = _decode_content_to_bytes(content)
        try:
            import pypdf

            reader = pypdf.PdfReader(io.BytesIO(raw_bytes))
            pages_text: list[str] = []
            for i, page in enumerate(reader.pages):
                text = page.extract_text()
                if text and text.strip():
                    pages_text.append(f"## Page {i + 1}\n\n{text.strip()}")

            if pages_text:
                full_text = f"# Document: {file_path.name}\n\n" + "\n\n".join(pages_text)
                return full_text, "pdf"
            return f"# Document: {file_path.name}\n\n(No extractable text found in PDF)", "pdf"
        except Exception as e:
            logger.warning("pdf_extraction_failed", error=str(e), filename=filename)
            # Fallback if raw text was embedded
            raw_str = raw_bytes.decode("utf-8", errors="ignore")
            clean_str = "".join(c for c in raw_str if c.isprintable() or c in "\n\r\t")
            return f"# Document: {file_path.name}\n\n{clean_str[:4000]}", "pdf"

    # 2. Microsoft Word (.docx)
    if ext == ".docx":
        raw_bytes = _decode_content_to_bytes(content)
        try:
            import docx

            doc = docx.Document(io.BytesIO(raw_bytes))
            sections: list[str] = [f"# Document: {file_path.name}\n"]
            for p in doc.paragraphs:
                if p.text and p.text.strip():
                    sections.append(p.text.strip())

            for t in doc.tables:
                rows_text: list[str] = []
                for row in t.rows:
                    row_cells = [c.text.strip() for c in row.cells]
                    rows_text.append(" | ".join(row_cells))
                if rows_text:
                    sections.append("\n" + "\n".join(rows_text) + "\n")

            return "\n\n".join(sections), "docx"
        except Exception as e:
            logger.warning("docx_extraction_failed", error=str(e), filename=filename)

    # 3. Code files and configs
    if ext in CODE_EXTENSIONS or base_name in ("dockerfile", "makefile", "procfile", "gemfile"):
        raw_text = content if isinstance(content, str) else content.decode("utf-8", errors="replace")
        lang = CODE_EXTENSIONS.get(ext, "")
        if base_name == "dockerfile":
            lang = "dockerfile"
        elif base_name == "makefile":
            lang = "makefile"

        formatted_code = (
            f"# Source Code: {file_path.name}\n\n"
            f"```{lang}\n"
            f"{raw_text}\n"
            f"```"
        )
        return formatted_code, "code"

    # 4. Tabular Data (.csv, .tsv)
    if ext in (".csv", ".tsv"):
        raw_text = content if isinstance(content, str) else content.decode("utf-8", errors="replace")
        try:
            delimiter = "\t" if ext == ".tsv" else ","
            reader = csv.reader(io.StringIO(raw_text), delimiter=delimiter)
            rows = list(reader)
            if rows:
                header = rows[0]
                lines = [
                    f"# Table: {file_path.name}",
                    "",
                    "| " + " | ".join(header) + " |",
                    "| " + " | ".join(["---"] * len(header)) + " |",
                ]
                for row in rows[1:300]:  # Cap at 300 rows for token sanity
                    lines.append("| " + " | ".join(row) + " |")
                if len(rows) > 300:
                    lines.append(f"\n*(Truncated {len(rows) - 300} additional rows)*")
                return "\n".join(lines), "table"
        except Exception:
            pass

    # 5. JSON formats
    if ext == ".json":
        raw_text = content if isinstance(content, str) else content.decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw_text)
            pretty = json.dumps(parsed, indent=2)
            return f"# JSON Data: {file_path.name}\n\n```json\n{pretty}\n```", "data"
        except Exception:
            pass

    # 6. Default Plain Text / Markdown
    raw_text = content if isinstance(content, str) else content.decode("utf-8", errors="replace")
    doc_type = "markdown" if ext in (".md", ".markdown") else "text"
    return raw_text, doc_type
