"""SIP System & Environment Diagnostics (doctor)."""

from __future__ import annotations

import os
import sys
from rich.console import Console
from rich.table import Table


async def run_diagnostics(console: Console | None = None) -> bool:
    """Run comprehensive diagnostics on SIP environment and services."""
    target = console if console is not None else Console()

    table = Table(
        title="[bold cyan]SIP Environment & Service Diagnostics[/bold cyan]",
        show_header=True,
        header_style="bold magenta",
        border_style="bright_black",
        expand=True,
    )
    table.add_column("Diagnostic Probe", style="bold white", width=25)
    table.add_column("Target / Value", style="cyan", width=32)
    table.add_column("Health Status", justify="center", width=14)
    table.add_column("Notes", style="dim")

    all_healthy = True

    # 1. Python Runtime
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    py_ok = sys.version_info >= (3, 12)
    table.add_row(
        "Python Version",
        py_ver,
        "[bold green]PASS[/bold green]" if py_ok else "[bold red]FAIL[/bold red]",
        "Python 3.12+ required",
    )
    if not py_ok:
        all_healthy = False

    # 2. Gemini API Key
    has_gemini = bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("SIP_GEMINI_API_KEY"))
    table.add_row(
        "Gemini API Key",
        "GEMINI_API_KEY" if has_gemini else "Not set (Ollama fallback)",
        "[bold green]CONFIGURED[/bold green]" if has_gemini else "[bold yellow]FALLBACK[/bold yellow]",
        "Required for cloud LLM reasoning",
    )

    # 3. PostgreSQL Database
    pg_host = os.environ.get("SIP_POSTGRES_HOST", "localhost")
    pg_port = os.environ.get("SIP_POSTGRES_PORT", "5432")
    try:
        from sip.core.config import get_settings
        from sip.core.container import ApplicationContainer
        settings = get_settings()
        container = ApplicationContainer(settings=settings)
        await container.start()
        if container.async_session_maker:
            async with container.async_session_maker() as session:
                from sqlalchemy import text
                await session.execute(text("SELECT 1"))
        table.add_row(
            "PostgreSQL Database",
            f"{pg_host}:{pg_port}",
            "[bold green]ONLINE[/bold green]",
            "Connection verified",
        )
    except Exception as e:
        table.add_row(
            "PostgreSQL Database",
            f"{pg_host}:{pg_port}",
            "[bold red]OFFLINE[/bold red]",
            f"Error: {e!s}"[:40],
        )
        all_healthy = False

    # 4. Qdrant Vector DB
    qdrant_host = os.environ.get("SIP_QDRANT_HOST", "localhost")
    qdrant_port = os.environ.get("SIP_QDRANT_PORT", "6333")
    try:
        from qdrant_client import AsyncQdrantClient
        client = AsyncQdrantClient(host=qdrant_host, port=int(qdrant_port), timeout=3)
        await client.get_collections()
        await client.close()
        table.add_row(
            "Qdrant Vector DB",
            f"{qdrant_host}:{qdrant_port}",
            "[bold green]ONLINE[/bold green]",
            "Vector search ready",
        )
    except Exception as e:
        table.add_row(
            "Qdrant Vector DB",
            f"{qdrant_host}:{qdrant_port}",
            "[bold red]OFFLINE[/bold red]",
            f"Error: {e!s}"[:40],
        )
        all_healthy = False

    # 5. Sentence-Transformers Embedder
    try:
        import sentence_transformers
        table.add_row(
            "Embedding Model",
            "all-MiniLM-L6-v2",
            "[bold green]INSTALLED[/bold green]",
            "384-dimensional dense vectors",
        )
    except Exception as e:
        table.add_row(
            "Embedding Model",
            "sentence-transformers",
            "[bold red]MISSING[/bold red]",
            str(e)[:40],
        )
        all_healthy = False

    target.print()
    target.print(table)
    target.print()
    return all_healthy
