"""SIP Rich Visual Renderers for Terminal Dashboards."""

from __future__ import annotations

from typing import Any
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text


def render_latency_waterfall(
    stage_timings: dict[str, float],
    console: Console | None = None,
) -> None:
    """Renders a Unicode bar chart showing execution time breakdown across pipeline stages."""
    target = console if console is not None else Console()
    total_ms = sum(stage_timings.values())

    max_label = max(len(name) for name in stage_timings) if stage_timings else 20
    bar_width = 24

    target.print()
    target.rule("[bold cyan]Pipeline Latency Breakdown[/bold cyan]")

    for stage_name, elapsed_ms in stage_timings.items():
        pct = (elapsed_ms / total_ms * 100.0) if total_ms > 0 else 0.0
        filled = int(pct / 100.0 * bar_width)
        bar = "█" * filled + " " * (bar_width - filled)

        label = f"{stage_name:<{max_label}}"
        target.print(f"  {label} : [[cyan]{bar}[/cyan]] {elapsed_ms:>7.1f} ms ([dim]{pct:>5.1f}%[/dim])")

    target.print(f"  {'Total Pipeline Latency':<{max_label}} : [bold green]{total_ms:,.1f} ms[/bold green]")
    target.print()


def render_provenance_table(
    evidence_items: list[Any],
    console: Console | None = None,
) -> None:
    """Renders a multi-column table showing retrieved chunks, scores, and source URLs."""
    target = console if console is not None else Console()

    table = Table(
        title="[bold cyan]Retrieved Evidence Candidates[/bold cyan]",
        show_header=True,
        header_style="bold magenta",
        border_style="bright_black",
        expand=True,
    )
    table.add_column("Rank", justify="center", style="bold cyan", width=6)
    table.add_column("Source / Document", justify="left", width=28)
    table.add_column("Authority", justify="center", width=12)
    table.add_column("Chunk Preview", justify="left")

    for idx, item in enumerate(evidence_items, start=1):
        source_name = getattr(item.knowledge_record.source, "name", "Document")
        url = getattr(item.knowledge_record.source, "url", "")
        auth = str(getattr(item.knowledge_record.source, "authority_level", "OFFICIAL"))
        if hasattr(auth, "value"):
            auth = auth.value
        chunk_text = item.knowledge_record.chunk.text.replace("\n", " ")
        if len(chunk_text) > 85:
            chunk_text = chunk_text[:82] + "..."

        source_display = f"{source_name}\n[dim]{url[:26]}...[/dim]" if len(url) > 26 else f"{source_name}\n[dim]{url}[/dim]"
        table.add_row(f"#{idx}", source_display, f"[green]{auth}[/green]", chunk_text)

    target.print(table)


def render_system_stats(
    stats: dict[str, Any],
    console: Console | None = None,
) -> None:
    """Renders a multi-panel system status dashboard for SIP."""
    target = console if console is not None else Console()

    table = Table(
        title="[bold cyan]Software Intelligence Platform — Core Metrics[/bold cyan]",
        show_header=True,
        header_style="bold cyan",
        border_style="bright_black",
        expand=True,
    )
    table.add_column("Subsystem", style="bold white", width=22)
    table.add_column("Metric", style="cyan", width=26)
    table.add_column("Status / Value", style="green")

    table.add_row("Relational Storage", "PostgreSQL Documents", str(stats.get("total_documents", 0)))
    table.add_row("Relational Storage", "PostgreSQL Chunks", str(stats.get("total_chunks", 0)))
    table.add_row("Vector Search Engine", "Qdrant Vector DB", str(stats.get("qdrant_status", "Online (port 6333)")))
    table.add_row("Lexical Engine", "BM25S Sparse Index", str(stats.get("bm25_status", "Active")))
    table.add_row("Embedding Model", "sentence-transformers", str(stats.get("embedding_model", "all-MiniLM-L6-v2 (384d)")))
    table.add_row("Neural Reranker", "Cross-Encoder", str(stats.get("reranker_model", "ms-marco-MiniLM-L-6-v2")))
    table.add_row("LLM Provider Gateway", "Primary Model", str(stats.get("llm_model", "gemini-2.5-flash / ollama")))

    target.print()
    target.print(table)
    target.print()
