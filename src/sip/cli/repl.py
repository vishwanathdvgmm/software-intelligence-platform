"""SIP Interactive REPL Shell — Rich Conversational Terminal Client."""

from __future__ import annotations

import asyncio
import os
import sys
import time
from typing import Any
from uuid import UUID, uuid4

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table

from sip.cli.visuals import render_latency_waterfall, render_provenance_table
from sip.core.contracts.rag import Query


class ReplSession:
    """Stateful interactive terminal shell for conversational queries against SIP."""

    def __init__(self, console: Console | None = None) -> None:
        self.console = console if console is not None else Console()
        self.strategy: str = "hybrid"
        self.rerank_enabled: bool = True
        self.history: list[dict[str, str]] = []
        self.selected_expert: dict[str, str] = {
            "name": "FastAPI Expert",
            "slug": "fastapi-expert",
            "desc": "Specialized in FastAPI, Pydantic v2, Starlette, ASGI, and async Python.",
        }
        self.last_query: str | None = None
        self.last_sources: list[str] = []
        self.last_evidence_items: list[Any] = []
        self.last_timings: dict[str, float] = {}

    def print_banner(self) -> None:
        """Renders the Rich REPL welcome banner."""
        grid = Table.grid(padding=(0, 2))
        grid.add_column(style="bold cyan", width=16)
        grid.add_column(style="white")

        grid.add_row("Platform", "[bold white]Software Intelligence Platform (SIP)[/bold white]")
        grid.add_row("Current Expert", f"[bold green]{self.selected_expert['name']}[/bold green] ([dim]{self.selected_expert['desc']}[/dim])")
        grid.add_row("Strategy", f"[cyan]{self.strategy}[/cyan] | Reranking: [green]{'ON' if self.rerank_enabled else 'OFF'}[/green]")
        grid.add_row("Commands", "/experts | /expert <name> | /sources | /clear | /exit")

        panel = Panel(
            grid,
            title="[bold cyan]SIP Terminal Shell[/bold cyan]",
            subtitle="[dim]Ask any technical question or type /help for commands[/dim]",
            border_style="cyan",
            padding=(1, 2),
        )
        self.console.print(panel)

    def print_help(self) -> None:
        """Displays chat commands reference."""
        table = Table(
            title="SIP Terminal Chat Commands",
            show_header=True,
            header_style="bold magenta",
            border_style="bright_black",
        )
        table.add_column("Command", justify="left", width=25)
        table.add_column("Description", justify="left")

        table.add_row("/experts", "List available domain experts")
        table.add_row("/expert <name>", "Switch active domain expert (e.g. /expert docker)")
        table.add_row("/sources", "Inspect evidence sources retrieved for the last answer")
        table.add_row("/waterfall", "Display latency breakdown across pipeline stages")
        table.add_row("/strategy <type>", "Switch strategy: hybrid | dense | lexical")
        table.add_row("/clear", "Reset conversation turn history")
        table.add_row("/exit, :q, /quit", "Exit the interactive shell")

        self.console.print(table)
        self.console.print()

    def handle_slash_command(self, command: str) -> bool:
        """Process slash commands. Returns True if handled."""
        parts = command.strip().split()
        if not parts:
            return False
        cmd = parts[0].lower()

        if cmd in ("/exit", "/quit", ":q"):
            self.console.print("[dim]Exiting SIP Shell. Goodbye![/dim]")
            sys.exit(0)

        if cmd in ("/help", "?"):
            self.print_help()
            return True

        if cmd == "/clear":
            self.history.clear()
            self.console.print("[green]Conversation history cleared.[/green]\n")
            return True

        if cmd == "/sources":
            if not self.last_sources:
                self.console.print("[yellow]No sources recorded from previous query.[/yellow]\n")
            else:
                self.console.print("\n[bold cyan]Retrieved Evidence Sources:[/bold cyan]")
                for i, src in enumerate(self.last_sources, 1):
                    self.console.print(f"  [bold]Source {i:02d}:[/bold] [underline]{src}[/underline]")
                self.console.print()
            return True

        if cmd == "/waterfall":
            if not self.last_timings:
                self.console.print("[yellow]No latency timings available yet.[/yellow]\n")
            else:
                render_latency_waterfall(self.last_timings, self.console)
            return True

        if cmd == "/experts":
            from sip.experts.seeder import DEFAULT_EXPERTS
            table = Table(title="Available SIP Domain Experts", show_header=True, header_style="bold cyan")
            table.add_column("Name", style="bold white")
            table.add_column("Slug", style="cyan")
            table.add_column("Specialization", style="dim")

            for exp in DEFAULT_EXPERTS:
                is_active = exp["slug"] == self.selected_expert["slug"]
                name_str = f"[green]● {exp['name']}[/green]" if is_active else str(exp["name"])
                table.add_row(name_str, str(exp["slug"]), str(exp["description"]))
            self.console.print(table)
            self.console.print()
            return True

        if cmd == "/expert" and len(parts) > 1:
            target = parts[1].lower()
            from sip.experts.seeder import DEFAULT_EXPERTS
            found = next((e for e in DEFAULT_EXPERTS if target in str(e["slug"]) or target in str(e["name"]).lower()), None)
            if found:
                self.selected_expert = {
                    "name": str(found["name"]),
                    "slug": str(found["slug"]),
                    "desc": str(found["description"]),
                }
                self.history.clear()
                self.console.print(f"[bold green]Switched to {found['name']}![/bold green] (Chat history reset for new expert)\n")
            else:
                self.console.print(f"[red]Expert matching '{target}' not found. Run /experts to view list.[/red]\n")
            return True

        return False


async def run_repl(console: Console | None = None) -> None:
    """Launch interactive REPL session."""
    session = ReplSession(console=console)
    session.print_banner()

    from sip.core.config import get_settings
    from sip.core.container import ApplicationContainer
    from sip.core.contracts.llm import LLMRequest, ModelProfile, Message, MessageRole, LLMProvider
    from sip.api.server import _get_llm_config

    container = ApplicationContainer(settings=get_settings())
    try:
        await container.start()
    except Exception as e:
        session.console.print(f"[yellow]Note: Container startup note ({e!s}). Running in direct reasoning mode.[/yellow]")

    engine = container.rag_engine

    while True:
        try:
            prompt = session.console.input(f"[bold cyan]{session.selected_expert['name']}[/bold cyan] > ").strip()
        except (KeyboardInterrupt, EOFError):
            session.console.print("\n[dim]Session closed.[/dim]")
            break

        if not prompt:
            continue

        if prompt.startswith("/"):
            if session.handle_slash_command(prompt):
                continue

        # Execute Retrieval & Synthesis
        session.last_query = prompt
        start_time = time.time()
        timings = {}

        with session.console.status("[bold cyan]Retrieving context & synthesizing...[/bold cyan]", spinner="dots"):
            t0 = time.time()
            context_texts = ""
            sources: list[str] = []
            if engine is not None:
                try:
                    query = Query(id=uuid4(), text=prompt, expert_id=container.actual_expert_id)
                    context, assessment = await engine.retrieve_context(query)
                    timings["Retrieval & Rerank"] = (time.time() - t0) * 1000
                    session.last_evidence_items = list(context.evidence_items)
                    sources = list(set([item.knowledge_record.source.url for item in context.evidence_items]))
                    session.last_sources = sources
                    context_texts = "\n\n".join([item.knowledge_record.chunk.text for item in context.evidence_items])
                except Exception as e:
                    timings["Retrieval (Fallback)"] = (time.time() - t0) * 1000
                    session.last_sources = []
            else:
                session.last_sources = []

            # Domain Boundary System Prompt
            expert_name = session.selected_expert["name"]
            expert_desc = session.selected_expert["desc"]
            system_prompt = (
                f"You are {expert_name}, an expert assistant in the Software Intelligence Platform (SIP).\n"
                f"Specialization: {expert_desc}.\n\n"
                "STRICT DOMAIN EXPERTISE & BOUNDARY POLICY:\n"
                f"1. You must STRICTLY and ONLY answer questions relevant to your domain of expertise ({expert_name}: {expert_desc}).\n"
                "2. If the user asks a question outside your specific domain (for example, asking Docker/containerization questions when you are FastAPI Expert, or asking frontend/CSS/React questions when you are Docker Expert):\n"
                f"   - You MUST politely decline to answer the out-of-domain question.\n"
                f"   - State: 'As {expert_name}, I am strictly specialized in {expert_desc}. Your question is outside my domain. Please switch to the appropriate domain expert in the sidebar.'\n"
                "   - DO NOT provide the code or detailed solution for the out-of-domain topic.\n"
                "3. If the question IS within your domain, answer clearly, accurately, with deep technical rigor and concrete code examples.\n"
                "4. If documentation context is provided below, ground your answer in it."
            )

            user_prompt = f"Context:\n{context_texts}\n\nQuery: {prompt}" if context_texts else prompt

            t_gen = time.time()
            provider, model_id = _get_llm_config(container)
            llm_req = LLMRequest(
                model_profile=ModelProfile(provider=provider, model_id=model_id, context_window=8192),
                messages=(
                    Message(role=MessageRole.SYSTEM, content=system_prompt),
                    Message(role=MessageRole.USER, content=user_prompt),
                ),
            )

            try:
                llm_resp = await container.llm_gateway.generate(llm_req)
                answer = llm_resp.content
            except Exception as e:
                answer = f"Error generating answer: {e!s}"
            timings["LLM Generation"] = (time.time() - t_gen) * 1000

        total_ms = (time.time() - start_time) * 1000
        session.last_timings = timings

        # Render Response with Rich Markdown
        session.console.print()
        session.console.print(Panel(
            Markdown(answer),
            title=f"[bold green]{expert_name}[/bold green]",
            subtitle=f"[dim]Latency: {total_ms:.1f}ms | Sources: {len(sources)}[/dim]",
            border_style="green",
            padding=(1, 2),
        ))
        session.console.print()
