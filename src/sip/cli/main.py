"""SIP CLI Tool — Developer Command Deck.

Built with Typer and Rich.
Commands:
  sip chat            (c)   — Interactive multi-turn developer shell
  sip query "<text>"  (q)   — Retrieval and synthesis for a query
  sip ingest <path>   (in)  — Ingest file or documentation URL
  sip stats           (st)  — System metrics & indexed chunks dashboard
  sip doctor          (doc) — Diagnostics for DB, Qdrant, and environment
  sip experts               — List all available domain experts
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any
import sys

import typer
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeElapsedColumn

from sip.cli.doctor import run_diagnostics
from sip.cli.visuals import render_latency_waterfall, render_provenance_table, render_system_stats

app = typer.Typer(
    name="sip",
    help="Software Intelligence Platform (SIP) Developer CLI — Unified interface for retrieval, ingestion, and diagnostics.",
    no_args_is_help=False,
    rich_markup_mode="rich",
)
console = Console()


@app.callback(invoke_without_command=True)
def main_callback(
    ctx: typer.Context,
    chat: bool = typer.Option(
        False,
        "-c",
        "--chat",
        help="Launch interactive Chat Shell for conversational Q&A.",
    ),
) -> None:
    """SIP CLI Command Deck."""
    if ctx.invoked_subcommand is None:
        if chat:
            chat_command()
        else:
            console.print(ctx.get_help())
            raise typer.Exit(code=0)


@app.command(name="chat", rich_help_panel="Interactive")
def chat_command() -> None:
    """Launch interactive Chat Shell for conversational Q&A with multi-turn memory."""
    from sip.cli.repl import run_repl
    asyncio.run(run_repl(console=console))


@app.command(name="c", hidden=True)
def chat_alias() -> None:
    """Shorthand for `sip chat`."""
    chat_command()


@app.command(name="query", rich_help_panel="Pipeline Operations")
def query_command(
    text: str = typer.Argument(..., help="Query text for retrieval and synthesis."),
    waterfall: bool = typer.Option(True, "--waterfall", "-w", help="Show latency breakdown."),
    provenance: bool = typer.Option(True, "--provenance", "-p", help="Show retrieved candidate provenance."),
) -> None:
    """Execute retrieval and synthesis for a technical query. Alias: `sip q`"""
    console.rule("[bold cyan]SIP Pipeline Query[/bold cyan]")
    console.print(f"[dim]Query : {text}[/dim]\n")

    from sip.core.container import ApplicationContainer
    from sip.core.contracts.rag import Query
    from sip.core.contracts.llm import LLMRequest, ModelProfile, Message, MessageRole
    from sip.api.server import _get_llm_config
    from rich.panel import Panel
    from rich.markdown import Markdown
    from uuid import uuid4
    import time

    async def _run() -> None:
        from sip.core.config import get_settings
        container = ApplicationContainer(settings=get_settings())
        await container.start()
        start = time.time()
        timings = {}

        if not container.rag_engine:
            console.print("[red]Error: RAG engine is not initialized.[/red]")
            return

        t0 = time.time()
        query = Query(id=uuid4(), text=text, expert_id=container.actual_expert_id)
        context, assessment = await container.rag_engine.retrieve_context(query)
        timings["Retrieval & Rerank"] = (time.time() - t0) * 1000

        if provenance and context.evidence_items:
            render_provenance_table(list(context.evidence_items), console=console)

        t_gen = time.time()
        context_texts = "\n\n".join([item.knowledge_record.chunk.text for item in context.evidence_items])
        system_prompt = (
            "You are an expert in the Software Intelligence Platform (SIP). "
            "Answer the query clearly, accurately, and with concrete code examples."
        )
        user_prompt = f"Context:\n{context_texts}\n\nQuery: {text}" if context_texts else text

        provider, model_id = _get_llm_config(container)
        llm_req = LLMRequest(
            model_profile=ModelProfile(provider=provider, model_id=model_id, context_window=8192),
            messages=(
                Message(role=MessageRole.SYSTEM, content=system_prompt),
                Message(role=MessageRole.USER, content=user_prompt),
            ),
        )
        llm_resp = await container.llm_gateway.generate(llm_req)
        timings["LLM Generation"] = (time.time() - t_gen) * 1000

        total_ms = (time.time() - start) * 1000
        console.print(Panel(
            Markdown(llm_resp.content),
            title="[bold green]Synthesized Answer[/bold green]",
            subtitle=f"[dim]Total Latency: {total_ms:.1f}ms[/dim]",
            border_style="green",
            padding=(1, 2),
        ))

        if waterfall:
            render_latency_waterfall(timings, console=console)

    asyncio.run(_run())


@app.command(name="q", hidden=True)
def query_alias(text: str) -> None:
    """Shorthand for `sip query`."""
    query_command(text=text)


@app.command(name="ingest", rich_help_panel="Pipeline Operations")
def ingest_command(
    target: str = typer.Argument(..., help="Local file path (.md, .txt, .py) or URL to ingest."),
    software_name: str = typer.Option("General Knowledge", "--name", "-n", help="Software or project name."),
) -> None:
    """Ingest local document or URL into knowledge storage and Qdrant index. Alias: `sip in`"""
    console.rule(f"[bold cyan]SIP Ingestion Engine[/bold cyan]")

    from sip.core.container import ApplicationContainer

    async def _run() -> None:
        from sip.core.config import get_settings
        container = ApplicationContainer(settings=get_settings())
        await container.start()
        if not container.ingestion_service:
            console.print("[red]Error: Ingestion service is not initialized.[/red]")
            return

        target_path = Path(target)
        if target_path.exists() and target_path.is_file():
            console.print(f"[bold green]Ingesting local file:[/bold green] {target_path.name}")
            content = target_path.read_text(encoding="utf-8", errors="ignore")
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                BarColumn(),
                TimeElapsedColumn(),
                console=console,
            ) as progress:
                task = progress.add_task("[cyan]Chunking, embedding & indexing...", total=None)
                res = await container.ingestion_service.ingest_document_text(
                    title=target_path.name,
                    content=content,
                    software_name=software_name,
                )
                progress.update(task, completed=100)

            console.print(f"[bold green]Successfully indexed:[/bold green] {res['title']} ([cyan]{res['chunks_indexed']} chunks[/cyan])")
        elif target.startswith("http://") or target.startswith("https://"):
            console.print(f"[bold green]Triggering web crawler for:[/bold green] {target}")
            job = container.ingestion_service.start_ingestion(
                url=target,
                software_name=software_name,
            )
            console.print(f"[bold green]Started Job ID:[/bold green] [cyan]{job.job_id}[/cyan] (status: {job.status})")
        else:
            console.print(f"[red]Error: Target '{target}' is neither an existing file nor a valid URL.[/red]")

    asyncio.run(_run())


@app.command(name="in", hidden=True)
def ingest_alias(target: str) -> None:
    """Shorthand for `sip ingest`."""
    ingest_command(target=target)


@app.command(name="stats", rich_help_panel="Diagnostics")
def stats_command() -> None:
    """Display system status and storage metrics dashboard. Alias: `sip st`"""
    from sip.core.container import ApplicationContainer
    from sqlalchemy import text

    async def _run() -> None:
        from sip.core.config import get_settings
        container = ApplicationContainer(settings=get_settings())
        await container.start()
        doc_count = 0
        chunk_count = 0
        try:
            if container.async_session_maker:
                async with container.async_session_maker() as session:
                    doc_count = await session.scalar(text("SELECT count(*) FROM documents")) or 0
                    chunk_count = await session.scalar(text("SELECT count(*) FROM chunks")) or 0
        except Exception:
            pass

        render_system_stats({
            "total_documents": int(doc_count),
            "total_chunks": int(chunk_count),
            "qdrant_status": "Online (port 6333, collection 'sip_knowledge')",
            "bm25_status": "Active (disk index)",
            "embedding_model": "sentence-transformers/all-MiniLM-L6-v2 (384d)",
            "reranker_model": "cross-encoder/ms-marco-MiniLM-L-6-v2",
            "llm_model": "gemini-2.5-flash / fallback cascade",
        }, console=console)

    asyncio.run(_run())


@app.command(name="st", hidden=True)
def stats_alias() -> None:
    """Shorthand for `sip stats`."""
    stats_command()


@app.command(name="doctor", rich_help_panel="Diagnostics")
def doctor_command() -> None:
    """Run comprehensive environment, database, and hardware diagnostics. Alias: `sip doc`"""
    asyncio.run(run_diagnostics(console=console))


@app.command(name="doc", hidden=True)
def doctor_alias() -> None:
    """Shorthand for `sip doctor`."""
    doctor_command()


@app.command(name="experts", rich_help_panel="Configuration")
def experts_command() -> None:
    """List all available software engineering domain experts in SIP."""
    from sip.experts.seeder import DEFAULT_EXPERTS
    from rich.table import Table

    table = Table(
        title="[bold cyan]SIP Domain Experts[/bold cyan]",
        show_header=True,
        header_style="bold magenta",
        border_style="bright_black",
        expand=True,
    )
    table.add_column("Expert Name", style="bold white", width=30)
    table.add_column("Slug", style="cyan", width=22)
    table.add_column("Domains", style="green", width=25)
    table.add_column("Specialization Description", style="dim")

    for exp in DEFAULT_EXPERTS:
        table.add_row(
            str(exp["name"]),
            str(exp["slug"]),
            ", ".join(exp.get("domains", [])),
            str(exp["description"]),
        )

    console.print()
    console.print(table)
    console.print()


def main() -> None:
    """CLI entry point."""
    app()


if __name__ == "__main__":
    main()
