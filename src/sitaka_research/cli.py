"""CLI entry point for Sitaka Academic Research Suite."""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import subprocess
import sys
from pathlib import Path

from rich.console import Console
from rich.markup import escape
from rich.table import Table

from .config import get_env, get_tier_mode, load_env
from .providers.registry import list_provider_statuses, search_all
from .supp_ai import query_supp_ai

console = Console()


def cmd_list_providers() -> int:
    load_env()
    rows = list_provider_statuses()
    table = Table(title=f"Sitaka Academic Research Suite — {len(rows)} Providers")
    table.add_column("#", justify="right")
    table.add_column("ID", style="cyan")
    table.add_column("Name")
    table.add_column("Access Model")
    table.add_column("MCP")
    table.add_column("Status")
    table.add_column("Env Variable(s)")
    table.add_column("Get API Key")

    access_labels = {
        "free_no_key": "Free (No Key)",
        "free_personal_key": "Free Key",
        "freemium_key": "Freemium",
        "institutional_email_key": "Inst. Email",
        "paid_only": "Paid Only",
    }

    for idx, r in enumerate(rows, start=1):
        status = r["status"]
        color = "green" if status == "READY" else ("yellow" if status == "NEEDS_EMAIL" else "red")
        env_str = ", ".join(r["env_vars"]) if r["env_vars"] else "-"
        access_str = access_labels.get(r["access_model"], r["access_model"])
        if r["requires_institutional_email"] and r["access_model"] != "institutional_email_key":
            access_str += " (Key: Inst.)"
        mcp_str = "YES" if r["mcp_template"] else "-"
        table.add_row(
            str(idx),
            r["id"],
            r["name"],
            access_str,
            mcp_str,
            f"[{color}]{status}[/{color}]",
            env_str,
            r["signup_url"],
        )
    console.print(table)
    return 0


def cmd_doctor() -> int:
    env_path = load_env()
    rows = list_provider_statuses()
    ready = [r for r in rows if r["status"] == "READY"]
    needs_email = [r for r in rows if r["status"] == "NEEDS_EMAIL"]
    needs_key = [r for r in rows if r["status"] == "NEEDS_API_KEY"]

    tier_mode = get_tier_mode()
    crossref_mode = get_env("CROSSREF_MODE", "auto")
    s2_mode = get_env("SEMANTIC_SCHOLAR_MODE", "auto")
    springer_mode = get_env("SPRINGER_API_MODE", "meta")
    core_endpoint = get_env("CORE_API_ENDPOINT", "works")
    uv_ok = shutil.which("uv") is not None
    uvx_ok = shutil.which("uvx") is not None
    git_ok = shutil.which("git") is not None

    console.print(f"[bold]Loaded .env:[/bold] {env_path or 'Not found (run sitaka-research setup)'}")
    console.print(
        f"[green]READY:[/green] {len(ready)}/{len(rows)}  |  "
        f"[yellow]NEEDS EMAIL:[/yellow] {len(needs_email)}  |  "
        f"[red]NEEDS API KEY:[/red] {len(needs_key)}"
    )
    console.print(
        f"[bold]Tier & Branch Modes:[/bold] SITAKA_TIER_MODE={tier_mode} | "
        f"CROSSREF_MODE={crossref_mode} | SEMANTIC_SCHOLAR_MODE={s2_mode} | "
        f"SPRINGER_API_MODE={springer_mode} | CORE_API_ENDPOINT={core_endpoint}"
    )
    console.print(
        f"[bold]Tools (MCP/CLI):[/bold] "
        f"uv={'OK' if uv_ok else 'MISSING'} | "
        f"uvx={'OK' if uvx_ok else 'MISSING'} | "
        f"git={'OK' if git_ok else 'MISSING'}"
    )
    if needs_email:
        console.print("\n[bold]Providers recommending email (polite pool / compliance):[/bold]")
        for r in needs_email:
            console.print(f"  - {r['name']} ({', '.join(r['env_vars'])})")
    if needs_key:
        console.print("\n[bold]Providers waiting for API Key:[/bold]")
        for r in needs_key:
            console.print(f"  - {r['name']} ({', '.join(r['env_vars'])}) -> {r['signup_url']}")
    return 0


def cmd_setup(
    check: bool = False,
    reconfigure: bool = False,
    env_file: Path | None = None,
    platforms: list[str] | None = None,
) -> int:
    wizard_path = Path(__file__).resolve().parents[2] / "scripts" / "setup_wizard.py"
    if not wizard_path.is_file():
        console.print(f"[red]Setup wizard not found at {wizard_path}[/red]")
        return 1
    cmd = [sys.executable, str(wizard_path)]
    if check:
        cmd.append("--check")
    if reconfigure:
        cmd.append("--reconfigure")
    if env_file is not None:
        cmd.extend(["--env", str(env_file)])
    if platforms:
        cmd.append("--platforms")
        cmd.extend(platforms)
    return subprocess.run(cmd, check=False).returncode


def cmd_search(
    query: str,
    limit: int,
    providers: list[str] | None,
    as_json: bool,
    tier: str | None = None,
) -> int:
    load_env()
    papers, results = asyncio.run(
        search_all(query=query, limit_per_provider=limit, provider_ids=providers, tier_mode=tier)
    )
    if as_json:
        payload = {
            "query": query,
            "total_unique": len(papers),
            "papers": [p.to_dict() for p in papers],
            "provider_summary": [
                {"provider": r.provider_id, "status": r.status, "count": len(r.papers), "message": r.message}
                for r in results
            ],
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    console.print(f"[bold]Query:[/bold] {query} | [bold]Unique papers:[/bold] {len(papers)}")
    for idx, p in enumerate(papers, start=1):
        doi_str = f" | DOI: {p.normalized_doi()}" if p.normalized_doi() else ""
        console.print(f"{idx}. [{p.provider}] ({p.year or 'n.d.'}) {p.title}{doi_str}", markup=False)
    blocked = [r for r in results if r.status == "blocked"]
    if blocked:
        for b in blocked:
            console.print(f"[yellow][BLOCKED][/yellow] {b.provider_id}: {b.message}")
    skipped = [r for r in results if r.status == "skipped_missing_key"]
    if skipped:
        console.print(f"\n[yellow]{len(skipped)} provider skipped (missing API key or free tier mode). Run 'sitaka-research doctor' for signup links.[/yellow]")
    return 0


def cmd_supp_ai(
    agent: str,
    with_agent: str | None,
    limit: int,
    data_dir: Path | None,
    force_online: bool,
    as_json: bool,
) -> int:
    load_env()
    try:
        payload = asyncio.run(
            query_supp_ai(
                agent=agent,
                with_agent=with_agent,
                limit=limit,
                data_dir=data_dir,
                force_online=force_online,
            )
        )
    except Exception as exc:
        if as_json:
            print(json.dumps({"error": str(exc)}, indent=2, ensure_ascii=False))
        else:
            console.print(f"[red]SUPP.AI error:[/red] {exc}", markup=False)
        return 1

    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0 if not payload.get("error") else 1

    if payload.get("error"):
        console.print(f"[yellow]{payload['error']}[/yellow]", markup=False)
        return 1

    mode = payload.get("mode", "live_api")
    if with_agent is None:
        ag = payload["agent"]
        console.print(
            f"[bold]{escape(str(ag['preferred_name']))}[/bold] ({escape(str(ag['cui']))}, "
            f"{escape(str(ag['ent_type']))}) | "
            f"Interactions: {payload.get('interactions_total', 0)} | Mode: {mode}"
        )
        for idx, item in enumerate(payload.get("interactions") or [], start=1):
            console.print(
                f"{idx}. {item['preferred_name']} ({item['partner_cui']}, {item['ent_type']}) "
                f"[{item['interaction_id']}]",
                markup=False,
            )
        return 0

    a = payload["agent_a"]
    b = payload["agent_b"]
    iid = payload.get("interaction_id") or "-"
    evidence = payload.get("evidence") or []
    console.print(
        f"[bold]{escape(str(a['preferred_name']))} ({escape(str(a['cui']))}) <-> "
        f"{escape(str(b['preferred_name']))} ({escape(str(b['cui']))})[/bold] | "
        f"ID: {escape(str(iid))} | Papers: {len(evidence)} | Mode: {mode}"
    )
    if not evidence:
        console.print("[yellow]No documented interaction evidence found for this pair.[/yellow]")
        return 0
    for idx, entry in enumerate(evidence, start=1):
        paper = entry.get("paper") or {}
        flags = [
            lbl
            for key, lbl in (
                ("human_study", "human"),
                ("clinical_study", "clinical"),
                ("animal_study", "animal"),
                ("retraction", "RETRACTED"),
            )
            if paper.get(key)
        ]
        flag_str = f" [{' '.join(flags)}]" if flags else ""
        doi_str = f" | DOI: {paper['doi']}" if paper.get("doi") else ""
        pmid_str = f" | PMID: {paper['pmid']}" if paper.get("pmid") else ""
        console.print(
            f"{idx}. ({paper.get('year') or 'n.d.'}) {paper.get('title') or 'Untitled'}"
            f"{pmid_str}{doi_str}{flag_str}",
            markup=False,
        )
        for s in (entry.get("sentences") or [])[:2]:
            console.print(f"   - {s}", markup=False)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sitaka-research", description="Sitaka 25-Provider Academic Research CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list-providers", help="Show all 25 academic providers and their status")
    sub.add_parser("doctor", help="Check .env configuration, tools, and missing API keys")

    p_setup = sub.add_parser("setup", help="Launch the 4-stage interactive setup wizard")
    p_setup.add_argument("--check", action="store_true", help="Show provider status without prompting")
    p_setup.add_argument("--reconfigure", action="store_true", help="Allow updating already-configured keys")
    p_setup.add_argument("--env", type=Path, default=None, help="Target .env path")
    p_setup.add_argument("--platforms", nargs="*", default=[], help="Default MCP hosts (antigravity, hermes, claude, codex)")

    p_search = sub.add_parser("search", help="Search across configured academic providers")
    p_search.add_argument("query", help="Search query string")
    p_search.add_argument("--limit", type=int, default=5, help="Max results per provider")
    p_search.add_argument("--providers", nargs="*", help="Optional list of provider IDs")
    p_search.add_argument("--tier", choices=["free", "balanced", "full"], default=None, help="Override SITAKA_TIER_MODE")
    p_search.add_argument("--json", action="store_true", help="Output raw JSON")

    p_supp = sub.add_parser("supp-ai", help="Search SUPP.AI supplement-drug interactions (live API or SUPP_AI_DATA_DIR)")
    p_supp.add_argument("agent", help="Supplement or drug name (or UMLS CUI like C3531686)")
    p_supp.add_argument("--with", dest="with_agent", default=None, help="Optional partner drug/supplement for pair evidence")
    p_supp.add_argument("--limit", type=int, default=10, help="Max interactions or evidence papers")
    p_supp.add_argument("--data-dir", type=Path, default=None, help="Local SUPP.AI dataset folder (overrides SUPP_AI_DATA_DIR)")
    p_supp.add_argument("--online", action="store_true", help="Force live supp.ai REST API even if SUPP_AI_DATA_DIR is set")
    p_supp.add_argument("--json", action="store_true", help="Output raw JSON")

    args = parser.parse_args(argv)
    if args.command == "list-providers":
        return cmd_list_providers()
    if args.command == "doctor":
        return cmd_doctor()
    if args.command == "setup":
        return cmd_setup(
            check=args.check,
            reconfigure=args.reconfigure,
            env_file=args.env,
            platforms=args.platforms,
        )
    if args.command == "search":
        return cmd_search(args.query, args.limit, args.providers, args.json, args.tier)
    if args.command == "supp-ai":
        return cmd_supp_ai(
            args.agent,
            args.with_agent,
            args.limit,
            args.data_dir,
            args.online,
            args.json,
        )
    return 1


if __name__ == "__main__":
    sys.exit(main())
