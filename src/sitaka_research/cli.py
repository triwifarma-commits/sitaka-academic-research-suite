"""CLI entry point for Sitaka Academic Research Suite."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from rich.console import Console
from rich.markup import escape
from rich.table import Table

from . import __version__
from .config import PROVIDER_SPECS_BY_ID, load_env, redact_secrets
from .mcp_server import run_mcp_stdio_server
from .openalex_bridge import (
    DEFAULT_LOGIN_TIMEOUT_SECONDS,
    OpenAlexBridgeError,
    clear_tokens,
    default_token_path,
    get_openalex_bridge_status,
    login_openalex_bridge,
    run_openalex_bridge_stdio,
)
from .providers.registry import PROVIDERS, collect_doctor_status, list_provider_statuses, search_all
from .resolver import VALID_ID_TYPES, resolve_identifier, verify_doi
from .shamela import VALID_DIFFICULTIES, open_shamela_page, search_shamela
from .supp_ai import query_supp_ai, search_supp_ai_agents
from .update_check import check_for_update

MIN_LIMIT = 1
MAX_LIMIT = 50

console = Console()
err_console = Console(stderr=True)


def _configure_utf8_streams() -> None:
    """Ensure stdout/stderr handle UTF-8 cleanly on Windows consoles."""
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                pass


def _emit_error(message: str, *, as_json: bool, prefix: str = "Error") -> int:
    safe_message = redact_secrets(message)
    if as_json:
        print(json.dumps({"error": safe_message}, indent=2, ensure_ascii=False))
    else:
        err_console.print(f"[red]{escape(prefix)}:[/red] {escape(safe_message)}")
    return 1


def _validate_limit(limit: int) -> str | None:
    if limit < MIN_LIMIT or limit > MAX_LIMIT:
        return f"--limit must be between {MIN_LIMIT} and {MAX_LIMIT} (got {limit})."
    return None


def _can_launch_desktop_gui() -> bool:
    """Return True when the current session has an interactive desktop display."""
    if os.environ.get("CI") or os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_TTY"):
        return False
    if os.name == "nt" or sys.platform == "darwin":
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def cmd_list_providers(as_json: bool = False) -> int:
    load_env()
    rows = list_provider_statuses()
    if as_json:
        print(json.dumps({"total": len(rows), "providers": rows}, indent=2, ensure_ascii=False))
        return 0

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
            escape(str(r["id"])),
            escape(str(r["name"])),
            escape(access_str),
            mcp_str,
            f"[{color}]{escape(str(status))}[/{color}]",
            escape(env_str),
            escape(str(r["signup_url"])),
        )
    console.print(table)
    return 0


def cmd_doctor(as_json: bool = False) -> int:
    payload = collect_doctor_status()
    update_info = check_for_update()
    if update_info is not None:
        payload["update"] = update_info
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    env_path = payload["env_path"]
    ready_count = payload["ready_count"]
    total_providers = payload["total_providers"]
    needs_email = payload["needs_email"]
    needs_key = payload["needs_api_key"]
    modes = payload["modes"]
    tools = payload["tools"]
    supp_ai = payload["supp_ai"]

    env_display = escape(env_path) if env_path else "Not found (run sitaka-research setup)"
    console.print(f"[bold]Loaded .env:[/bold] {env_display}")
    console.print(
        f"[green]READY:[/green] {ready_count}/{total_providers}  |  "
        f"[yellow]NEEDS EMAIL:[/yellow] {len(needs_email)}  |  "
        f"[red]NEEDS API KEY:[/red] {len(needs_key)}"
    )
    console.print(
        f"[bold]Tier & Branch Modes:[/bold] SITAKA_TIER_MODE={escape(modes['SITAKA_TIER_MODE'])} | "
        f"CROSSREF_MODE={escape(modes['CROSSREF_MODE'])} | "
        f"SEMANTIC_SCHOLAR_MODE={escape(modes['SEMANTIC_SCHOLAR_MODE'])} | "
        f"SPRINGER_API_MODE={escape(modes['SPRINGER_API_MODE'])} | "
        f"CORE_API_ENDPOINT={escape(modes['CORE_API_ENDPOINT'])} | "
        f"WOS_API_MODE={escape(modes['WOS_API_MODE'])}"
    )
    console.print(
        f"[bold]Tools (MCP/CLI):[/bold] "
        f"uv={'OK' if tools['uv'] else 'MISSING'} | "
        f"uvx={'OK' if tools['uvx'] else 'MISSING'} | "
        f"git={'OK' if tools['git'] else 'MISSING'} | "
        f"npx={'OK' if tools['npx'] else 'MISSING'}"
    )
    supp_mode = escape(str(supp_ai.get("mode", "live_api")))
    supp_detail = f" ({escape(str(supp_ai['data_dir']))})" if supp_ai.get("data_dir") else ""
    if supp_ai.get("error"):
        supp_detail += f" — {escape(str(supp_ai['error']))}"
    console.print(f"[bold]SUPP.AI:[/bold] {supp_mode}{supp_detail}")
    shamela_info = payload.get("shamela") or {}
    shamela_mode = escape(str(shamela_info.get("mode", "remote_mcp")))
    shamela_ep = escape(str(shamela_info.get("endpoint", "https://mcp.shamela.ws")))
    console.print(f"[bold]Shamela MCP:[/bold] {shamela_mode} ({shamela_ep})")

    if needs_email:
        console.print("\n[bold]Providers recommending email (polite pool / compliance):[/bold]")
        for r in needs_email:
            spec = PROVIDER_SPECS_BY_ID.get(r["id"])
            name = spec.name if spec else r["id"]
            console.print(f"  - {name} ({', '.join(r['env_vars'])})", markup=False)
    if needs_key:
        console.print("\n[bold]Providers waiting for API Key:[/bold]")
        for r in needs_key:
            spec = PROVIDER_SPECS_BY_ID.get(r["id"])
            name = spec.name if spec else r["id"]
            console.print(f"  - {name} ({', '.join(r['env_vars'])}) -> {r['signup_url']}", markup=False)
    if update_info and update_info.get("update_available"):
        console.print(
            f"\n[yellow]Update available:[/yellow] v{escape(str(update_info['current_version']))} "
            f"-> v{escape(str(update_info['latest_version']))}"
        )
        # soft_wrap keeps the URL and command on one logical line, so they copy intact.
        console.print(f"  Release notes: {update_info['release_url']}", markup=False, soft_wrap=True)
        console.print("  Close AI apps that use sitaka-mcp first; a running server can block the upgrade.", markup=False)
        console.print(f"  Upgrade:       {update_info['upgrade_command']}", markup=False, soft_wrap=True)
        console.print("  (Disable with SITAKA_NO_UPDATE_CHECK=1)", markup=False)
    return 0


def cmd_setup(
    check: bool = False,
    reconfigure: bool = False,
    sync_env: bool = False,
    env_file: Path | None = None,
    platforms: list[str] | None = None,
    stage: int | None = None,
    mcps: list[str] | None = None,
    dry_run: bool = False,
    gui: bool = False,
    cli_mode: bool = False,
    no_browser: bool = False,
    uninstall: bool = False,
    remove_venv: bool = False,
) -> int:
    if gui and cli_mode:
        return _emit_error(
            "Cannot combine --gui / --window with --cli.",
            as_json=False,
            prefix="Setup error",
        )
    if no_browser and cli_mode:
        return _emit_error(
            "--no-browser cannot be combined with --cli.",
            as_json=False,
            prefix="Setup error",
        )
    non_interactive = check or sync_env or dry_run or uninstall or remove_venv
    if gui and non_interactive:
        return _emit_error(
            "--gui / --window cannot be combined with --check, --sync-env, --dry-run, or --uninstall.",
            as_json=False,
            prefix="Setup error",
        )

    use_gui = gui or (not cli_mode and not non_interactive and _can_launch_desktop_gui())
    if no_browser and not use_gui:
        return _emit_error(
            "--no-browser requires GUI mode (--gui / --window on a desktop session).",
            as_json=False,
            prefix="Setup error",
        )
    if not use_gui and stage == 5:
        return _emit_error(
            "--stage 5 (Finish & Verify) is only available in GUI mode (--gui / --window).",
            as_json=False,
            prefix="Setup error",
        )

    if use_gui:
        from .setup_gui import run_standalone_wizard

        return run_standalone_wizard(
            env_path=env_file,
            stage=stage,
            platforms=platforms,
            mcps=mcps,
            open_browser=not no_browser,
        )

    from . import setup_cli

    cli_argv: list[str] = []
    if check:
        cli_argv.append("--check")
    if reconfigure:
        cli_argv.append("--reconfigure")
    if sync_env:
        cli_argv.append("--sync-env")
    if env_file is not None:
        cli_argv.extend(["--env", str(env_file)])
    if platforms:
        cli_argv.append("--platforms")
        cli_argv.extend(platforms)
    if stage is not None:
        cli_argv.extend(["--stage", str(stage)])
    if mcps is not None:
        cli_argv.append("--mcp")
        cli_argv.extend(mcps)
    if dry_run:
        cli_argv.append("--dry-run")
    if uninstall:
        cli_argv.append("--uninstall")
    if remove_venv:
        cli_argv.append("--remove-venv")
    return setup_cli.main(cli_argv)


def cmd_search(
    query: str,
    limit: int,
    providers: list[str] | None,
    as_json: bool,
    tier: str | None = None,
    compact: bool = False,
) -> int:
    cleaned_query = query.strip()
    if not cleaned_query:
        return _emit_error("Query must be a non-empty string.", as_json=as_json, prefix="Search error")

    if (limit_err := _validate_limit(limit)) is not None:
        return _emit_error(limit_err, as_json=as_json, prefix="Search error")

    normalized_providers: list[str] | None = None
    if providers is not None:
        cleaned_providers = [p.strip() for p in providers if p.strip()]
        if cleaned_providers:
            unknown = [p for p in cleaned_providers if p not in PROVIDERS]
            if unknown:
                return _emit_error(
                    f"Unknown provider ID(s): {', '.join(unknown)}. "
                    "Run 'sitaka-research list-providers' to see valid IDs.",
                    as_json=as_json,
                    prefix="Search error",
                )
            normalized_providers = cleaned_providers

    load_env()
    try:
        papers, results = asyncio.run(
            search_all(
                query=cleaned_query,
                limit_per_provider=limit,
                provider_ids=normalized_providers,
                tier_mode=tier,
            )
        )
    except Exception as exc:  # noqa: BLE001
        return _emit_error(str(exc), as_json=as_json, prefix="Search error")

    if as_json:
        payload = {
            "query": cleaned_query,
            "total_unique": len(papers),
            "papers": [p.to_dict(compact=compact) for p in papers],
            "provider_summary": [r.to_summary_dict() for r in results],
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    console.print(f"[bold]Query:[/bold] {escape(cleaned_query)} | [bold]Unique papers:[/bold] {len(papers)}")
    for idx, p in enumerate(papers, start=1):
        doi_str = f" | DOI: {p.normalized_doi()}" if p.normalized_doi() else ""
        sources_str = "+".join(p.sources) if p.sources else p.provider
        retracted_str = " [RETRACTED]" if p.is_retracted is True else ""
        console.print(
            f"{idx}. [{sources_str}] ({p.year or 'n.d.'}) {p.title}{doi_str}{retracted_str}",
            markup=False,
        )
    errors = [r for r in results if r.status == "error"]
    if errors:
        for e in errors:
            console.print(f"[red][ERROR][/red] {escape(str(e.provider_id))}: {escape(redact_secrets(str(e.message)))}")
    blocked = [r for r in results if r.status == "blocked"]
    if blocked:
        for b in blocked:
            console.print(f"[yellow][BLOCKED][/yellow] {escape(str(b.provider_id))}: {escape(str(b.message))}")
    skipped = [r for r in results if r.status == "skipped_missing_key"]
    if skipped:
        console.print(
            f"\n[yellow]{len(skipped)} provider(s) skipped (missing API key or free tier mode). "
            "Run 'sitaka-research doctor' for signup links.[/yellow]"
        )
    return 0


def _print_disambiguation_hint(
    selected_cui: str,
    matches: list[dict],
    label: str | None = None,
) -> None:
    alternatives = [m for m in matches if m.get("cui") != selected_cui][:4]
    if not alternatives:
        return
    summary = ", ".join(
        f"{m.get('preferred_name') or m.get('cui')} ({m.get('cui')}, {m.get('ent_type') or 'unknown'})"
        for m in alternatives
    )
    prefix = f"Other close matches for '{label}'" if label else "Other close matches"
    console.print(f"{prefix} (pass CUI to disambiguate): {summary}", markup=False)


def cmd_supp_ai(
    agent: str,
    with_agent: str | None,
    limit: int,
    data_dir: Path | None,
    force_online: bool,
    as_json: bool,
    search_only: bool = False,
    rebuild_index: bool = False,
) -> int:
    cleaned_agent = agent.strip()
    if not cleaned_agent:
        return _emit_error("Agent must be a non-empty string.", as_json=as_json, prefix="SUPP.AI error")

    cleaned_with: str | None = None
    if with_agent is not None:
        cleaned_with = with_agent.strip()
        if not cleaned_with:
            return _emit_error("--with must be a non-empty string.", as_json=as_json, prefix="SUPP.AI error")

    if (limit_err := _validate_limit(limit)) is not None:
        return _emit_error(limit_err, as_json=as_json, prefix="SUPP.AI error")

    if search_only and cleaned_with is not None:
        return _emit_error(
            "--search-only cannot be combined with --with.",
            as_json=as_json,
            prefix="SUPP.AI error",
        )

    load_env()
    try:
        if search_only:
            payload = asyncio.run(
                search_supp_ai_agents(
                    query=cleaned_agent,
                    limit=limit,
                    data_dir=data_dir,
                    force_online=force_online,
                    force_rebuild=rebuild_index,
                )
            )
        else:
            payload = asyncio.run(
                query_supp_ai(
                    agent=cleaned_agent,
                    with_agent=cleaned_with,
                    limit=limit,
                    data_dir=data_dir,
                    force_online=force_online,
                    force_rebuild=rebuild_index,
                )
            )
    except Exception as exc:  # noqa: BLE001
        return _emit_error(str(exc), as_json=as_json, prefix="SUPP.AI error")

    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0 if not payload.get("error") else 1

    if payload.get("error"):
        err_console.print(f"[yellow]{escape(str(payload['error']))}[/yellow]")
        return 1

    mode = escape(str(payload.get("mode", "live_api")))
    if search_only:
        matches = payload.get("matches") or []
        console.print(
            f"[bold]SUPP.AI Agent Search:[/bold] {escape(cleaned_agent)} | "
            f"Matches: {payload.get('total', len(matches))} | Mode: {mode}"
        )
        if not matches:
            console.print("[yellow]No matching agents found.[/yellow]")
            return 0
        for idx, item in enumerate(matches, start=1):
            via = f" [{item['matched_via']}]" if item.get("matched_via") else ""
            tradenames = item.get("tradenames") or []
            trade_str = f" | tradenames: {', '.join(tradenames[:3])}" if tradenames else ""
            console.print(
                f"{idx}. {item['preferred_name']} ({item['cui']}, {item['ent_type']}) | "
                f"interactions: {item.get('interacts_with_count', 0)}{trade_str}{via}",
                markup=False,
            )
        return 0

    if cleaned_with is None:
        ag = payload["agent"]
        console.print(
            f"[bold]{escape(str(ag['preferred_name']))}[/bold] ({escape(str(ag['cui']))}, "
            f"{escape(str(ag['ent_type']))}) | "
            f"Interactions: {payload.get('interactions_total', 0)} | Mode: {mode}"
        )
        if payload.get("ambiguous"):
            _print_disambiguation_hint(str(ag["cui"]), payload.get("matches") or [])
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
    if payload.get("ambiguous_a"):
        _print_disambiguation_hint(str(a["cui"]), payload.get("agent_a_matches") or [], label=cleaned_agent)
    if payload.get("ambiguous_b"):
        _print_disambiguation_hint(str(b["cui"]), payload.get("agent_b_matches") or [], label=cleaned_with)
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


def cmd_verify_doi(
    doi: str,
    expected_title: str | None = None,
    expected_author: str | None = None,
    expected_year: int | None = None,
    include_citations: bool = True,
    as_json: bool = False,
) -> int:
    cleaned_doi = doi.strip()
    if not cleaned_doi:
        return _emit_error("DOI must be a non-empty string.", as_json=as_json, prefix="DOI verification error")

    load_env()
    try:
        card = asyncio.run(
            verify_doi(
                cleaned_doi,
                expected_title=expected_title,
                expected_author=expected_author,
                expected_year=expected_year,
                include_citations=include_citations,
            )
        )
    except Exception as exc:  # noqa: BLE001
        return _emit_error(str(exc), as_json=as_json, prefix="DOI verification error")

    if as_json:
        print(json.dumps(card, indent=2, ensure_ascii=False))
        return 0 if card.get("status") != "UNVERIFIED" else 1

    status = str(card.get("status") or "UNVERIFIED")
    color = "green" if status == "VERIFIED" else ("red" if status in ("RETRACTED", "MISMATCH") else "yellow")
    canonical = card.get("canonical_doi") or cleaned_doi
    console.print(f"[{color}][{escape(status)}][/{color}] {escape(str(canonical))}")
    if card.get("error"):
        err_console.print(f"[yellow]{escape(str(card['error']))}[/yellow]")
        return 1

    paper = card.get("paper") or {}
    if paper:
        authors = ", ".join(paper.get("authors") or []) or "Unknown"
        console.print(f"Title: {paper.get('title') or 'Untitled'}", markup=False)
        console.print(f"Authors: {authors} ({paper.get('year') or 'n.d.'})", markup=False)
        if paper.get("venue"):
            console.print(f"Venue: {paper['venue']}", markup=False)
    integrity = card.get("integrity") or {}
    if integrity.get("oa_pdf_url"):
        console.print(f"OA PDF: {integrity['oa_pdf_url']}", markup=False)
    mismatch = card.get("mismatch_report") or {}
    for disc in mismatch.get("discrepancies") or []:
        console.print(f"[yellow]Mismatch:[/yellow] {escape(str(disc))}")
    citations = card.get("citations") or {}
    if citations.get("apa7"):
        console.print(f"APA 7th: {citations['apa7']}", markup=False)
    return 0 if status != "UNVERIFIED" else 1


def cmd_resolve(
    identifier: str,
    id_type: str = "auto",
    include_citations: bool = True,
    as_json: bool = False,
) -> int:
    cleaned_id = identifier.strip()
    if not cleaned_id:
        return _emit_error("Identifier must be a non-empty string.", as_json=as_json, prefix="Resolve error")

    load_env()
    try:
        payload = asyncio.run(
            resolve_identifier(
                cleaned_id,
                id_type=id_type,
                include_citations=include_citations,
            )
        )
    except Exception as exc:  # noqa: BLE001
        return _emit_error(str(exc), as_json=as_json, prefix="Resolve error")

    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0 if payload.get("found") else 1

    if not payload.get("found"):
        msg = payload.get("error") or f"Identifier not found: {cleaned_id}"
        err_console.print(f"[yellow]{escape(str(msg))}[/yellow]")
        return 1

    resolved_type = escape(str(payload.get("id_type") or id_type))
    canonical_id = escape(str(payload.get("canonical_id") or cleaned_id))
    console.print(f"[green][FOUND][/green] {resolved_type}: {canonical_id}")
    paper = payload.get("paper") or {}
    if paper:
        authors = ", ".join(paper.get("authors") or []) or "Unknown"
        console.print(f"Title: {paper.get('title') or 'Untitled'}", markup=False)
        console.print(f"Authors: {authors} ({paper.get('year') or 'n.d.'})", markup=False)
        if paper.get("doi"):
            console.print(f"DOI: {paper['doi']}", markup=False)
        if paper.get("pdf_url"):
            console.print(f"OA PDF: {paper['pdf_url']}", markup=False)
    citations = payload.get("citations") or {}
    if citations.get("apa7"):
        console.print(f"APA 7th: {citations['apa7']}", markup=False)
    return 0


def cmd_shamela(
    keywords: list[str] | None = None,
    *,
    difficulty: str = "medium",
    author_queries: list[str] | None = None,
    book_queries: list[str] | None = None,
    category_ids: list[int] | None = None,
    cursor: str | None = None,
    open_pair: list[int] | None = None,
    max_chars: int | None = None,
    as_json: bool = False,
) -> int:
    load_env()
    try:
        if open_pair is not None:
            book_id, page_id = open_pair
            payload = asyncio.run(
                open_shamela_page(book_id, page_id, max_chars=max_chars, cursor=cursor)
            )
            if as_json:
                print(json.dumps(payload, indent=2, ensure_ascii=False))
                return 0
            console.print(f"[green]Shamela Page:[/green] book={book_id} page={page_id}")
            console.print(f"URL: {payload['url']}", markup=False)
            page_data = payload.get("page")
            if isinstance(page_data, dict):
                text = page_data.get("text") or page_data.get("body") or json.dumps(page_data, ensure_ascii=False)
            else:
                text = str(page_data or "")
            console.print(text[:2000], markup=False)
            return 0

        cleaned_kw = [k.strip() for k in (keywords or []) if k and k.strip()]
        if not cleaned_kw:
            return _emit_error(
                "Provide one or more search keywords, or use --open BOOK_ID PAGE_ID.",
                as_json=as_json,
                prefix="Shamela error",
            )
        payload = asyncio.run(
            search_shamela(
                cleaned_kw,
                difficulty=difficulty,
                author_queries=author_queries,
                book_queries=book_queries,
                category_ids=category_ids,
                cursor=cursor,
            )
        )
    except Exception as exc:  # noqa: BLE001
        return _emit_error(str(exc), as_json=as_json, prefix="Shamela error")

    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    console.print(
        f"[bold]Shamela Search[/bold] ({escape(difficulty)}): " + escape(" | ".join(payload["keywords"]))
    )
    evidence = payload.get("evidence") or {}
    sources = evidence.get("sources") if isinstance(evidence, dict) else None
    if isinstance(sources, list) and sources:
        console.print(f"[green]Evidence sources returned:[/green] {len(sources)}")
        for idx, src in enumerate(sources[:5], start=1):
            if not isinstance(src, dict):
                continue
            title = src.get("book_title") or src.get("title") or f"Book {src.get('book_id', '?')}"
            citation = src.get("citation") or {}
            md_link = citation.get("markdown") if isinstance(citation, dict) else ""
            console.print(f"  {idx}. {title} {md_link}".strip(), markup=False)
    else:
        layers = payload.get("layers") or []
        console.print(f"Layers returned: {len(layers)} (use --json for full structured output)")
    if payload.get("next_cursor"):
        console.print(f"Next cursor: {payload['next_cursor']}", markup=False)
    return 0


def cmd_openalex_bridge(
    action: str = "serve",
    *,
    endpoint: str | None = None,
    token_file: Path | None = None,
    no_browser: bool = False,
    timeout: int = DEFAULT_LOGIN_TIMEOUT_SECONDS,
    as_json: bool = False,
) -> int:
    if action == "serve":
        try:
            return run_openalex_bridge_stdio(endpoint=endpoint, token_path=token_file)
        except (ValueError, OpenAlexBridgeError) as exc:
            return _emit_error(str(exc), as_json=False, prefix="OpenAlex bridge error")

    if action == "status":
        try:
            status = get_openalex_bridge_status(token_path=token_file, endpoint=endpoint)
        except ValueError as exc:
            return _emit_error(str(exc), as_json=as_json, prefix="OpenAlex bridge error")
        if as_json:
            print(json.dumps(status, indent=2, ensure_ascii=False))
            return 0 if status.get("authenticated") else 1
        state = "[green]AUTHENTICATED[/green]" if status.get("authenticated") else "[yellow]NOT SIGNED IN[/yellow]"
        console.print(f"[bold]OpenAlex MCP Bridge:[/bold] {state}")
        console.print(f"Endpoint:   {status['endpoint']}", markup=False)
        console.print(f"Token file: {status['token_path']}", markup=False)
        if status.get("expires_at_iso"):
            exp_note = " (expired; will auto-refresh)" if status.get("expired") and status.get("has_refresh_token") else (
                " (expired)" if status.get("expired") else ""
            )
            console.print(f"Expires at: {status['expires_at_iso']}{exp_note}", markup=False)
        if not status.get("authenticated"):
            console.print("Run 'sitaka-research openalex-bridge login' to sign in.", markup=False)
        return 0 if status.get("authenticated") else 1

    if action == "logout":
        try:
            removed = clear_tokens(token_path=token_file)
        except (OSError, OpenAlexBridgeError) as exc:
            return _emit_error(str(exc), as_json=as_json, prefix="OpenAlex bridge logout error")
        payload = {"removed": removed, "token_path": str(token_file or default_token_path())}
        if as_json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
            return 0
        if removed:
            console.print(f"[green]Removed saved OpenAlex OAuth tokens:[/green] {escape(payload['token_path'])}")
        else:
            console.print("[yellow]No saved OpenAlex OAuth tokens found.[/yellow]")
        return 0

    if action == "login":
        if timeout <= 0:
            return _emit_error("--timeout must be a positive integer.", as_json=as_json, prefix="OpenAlex bridge error")

        def _show_url(url: str) -> None:
            if as_json:
                print(f"OpenAlex OAuth authorization URL: {url}", file=sys.stderr, flush=True)
            else:
                console.print(
                    "[bold]OpenAlex OAuth sign-in:[/bold] Approve access in your browser "
                    "(if it did not open automatically, copy this URL):",
                )
                console.print(url, markup=False, soft_wrap=True)

        try:
            status = login_openalex_bridge(
                endpoint=endpoint,
                token_path=token_file,
                open_browser=not no_browser,
                timeout=timeout,
                on_authorize_url=_show_url,
            )
        except (ValueError, OSError, OpenAlexBridgeError) as exc:
            return _emit_error(str(exc), as_json=as_json, prefix="OpenAlex bridge login error")

        if as_json:
            print(json.dumps(status, indent=2, ensure_ascii=False))
            return 0
        console.print("[green]OpenAlex OAuth sign-in complete.[/green]")
        console.print(f"Token file: {status['token_path']}", markup=False)
        if status.get("expires_at_iso"):
            console.print(f"Access token expires at: {status['expires_at_iso']} (auto-refreshes)", markup=False)
        console.print("Next step: restart 'openalex-mcp' from the Plugins tab in Antigravity.", markup=False)
        return 0

    return _emit_error(f"Unknown action: {action}", as_json=as_json, prefix="OpenAlex bridge error")


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_streams()

    parser = argparse.ArgumentParser(prog="sitaka-research", description="Sitaka 25-Provider Academic Research CLI")
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list-providers", help="Show all 25 academic providers and their status")
    p_list.add_argument("--json", action="store_true", help="Output raw JSON (matches sitaka-mcp list_providers)")

    p_doctor = sub.add_parser("doctor", help="Check .env configuration, tools, and missing API keys")
    p_doctor.add_argument("--json", action="store_true", help="Output raw JSON (matches sitaka-mcp doctor)")

    p_setup = sub.add_parser("setup", help="Launch the Sitaka Setup Wizard (GUI window by default on desktop)")
    p_setup.add_argument("--check", action="store_true", help="Show provider status without prompting")
    p_setup.add_argument("--reconfigure", action="store_true", help="Allow updating already-configured keys")
    p_setup.add_argument("--sync-env", action="store_true", help="Create or sync .env from .env.example without prompting")
    p_setup.add_argument("--env", type=Path, default=None, help="Target .env path")
    p_setup.add_argument(
        "--platforms",
        nargs="*",
        default=[],
        help="Default MCP hosts (antigravity, hermes, claude, codex, cursor, windsurf, gemini, opencode, copilot)",
    )
    p_setup.add_argument(
        "--stage",
        type=int,
        choices=[1, 2, 3, 4, 5],
        default=None,
        help="Run or open a specific setup stage (1=Email, 2=Packages, 3=Branches, 4=Connect AI, 5=Finish [GUI])",
    )
    p_setup.add_argument(
        "--mcp",
        nargs="*",
        default=None,
        help="Pre-select MCP servers for Stage 4 (e.g., sitaka-mcp hal-mcp or 'all')",
    )
    p_setup.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview Stage 4 MCP host changes without modifying files or invoking external CLIs",
    )
    p_setup.add_argument(
        "--gui",
        "--window",
        dest="gui",
        action="store_true",
        help="Force opening the standalone desktop Setup Wizard window",
    )
    p_setup.add_argument(
        "--cli",
        dest="cli_mode",
        action="store_true",
        help="Force terminal interactive CLI wizard instead of the desktop window",
    )
    p_setup.add_argument(
        "--no-browser",
        action="store_true",
        help="In GUI mode, print the local wizard URL without auto-opening a browser window",
    )

    p_setup.add_argument(
        "--uninstall",
        action="store_true",
        help="Remove the --mcp servers from the --platforms hosts (backs up each config; keeps venvs and logins)",
    )
    p_setup.add_argument(
        "--remove-venv",
        action="store_true",
        help="With --uninstall, also delete the isolated pubmed-mcp / mendeley-mcp environment",
    )

    p_search = sub.add_parser("search", help="Search across configured academic providers")
    p_search.add_argument("query", help="Search query string")
    p_search.add_argument("--limit", type=int, default=5, help="Max results per provider (1-50)")
    p_search.add_argument("--providers", nargs="*", help="Optional list of provider IDs")
    p_search.add_argument("--tier", choices=["free", "balanced", "full"], default=None, help="Override SITAKA_TIER_MODE")
    p_search.add_argument("--json", action="store_true", help="Output raw JSON")
    p_search.add_argument("--compact", action="store_true", help="Omit null extended fields in --json output")

    p_supp = sub.add_parser("supp-ai", help="Search SUPP.AI supplement-drug interactions (live API or SUPP_AI_DATA_DIR)")
    p_supp.add_argument("agent", help="Supplement or drug name (or UMLS CUI like C3531686)")
    p_supp.add_argument("--with", dest="with_agent", default=None, help="Optional partner drug/supplement for pair evidence")
    p_supp.add_argument("--limit", type=int, default=10, help="Max interactions or evidence papers (1-50)")
    p_supp.add_argument("--data-dir", type=Path, default=None, help="Local SUPP.AI dataset folder (overrides SUPP_AI_DATA_DIR)")
    p_supp.add_argument("--online", action="store_true", help="Force live supp.ai REST API even if SUPP_AI_DATA_DIR is set")
    p_supp.add_argument("--search-only", action="store_true", help="List ranked candidate agents and CUIs without fetching interactions")
    p_supp.add_argument("--rebuild-index", action="store_true", help="Force-rebuild local SQLite index before querying")
    p_supp.add_argument("--json", action="store_true", help="Output raw JSON")

    p_verify = sub.add_parser("verify-doi", help="Verify a DOI across Crossref, OpenAlex, DataCite, Unpaywall & OpenCitations")
    p_verify.add_argument("doi", help="DOI or DOI URL (e.g., 10.1038/nature12373)")
    p_verify.add_argument("--expected-title", default=None, help="Optional expected title to cross-check")
    p_verify.add_argument("--expected-author", default=None, help="Optional expected author surname/name to cross-check")
    p_verify.add_argument("--expected-year", type=int, default=None, help="Optional expected publication year to cross-check")
    p_verify.add_argument("--no-citations", action="store_true", help="Omit pre-formatted citations from output")
    p_verify.add_argument("--json", action="store_true", help="Output raw JSON")

    p_resolve = sub.add_parser("resolve", help="Resolve a DOI, PMID, PMCID, or arXiv ID via exact endpoints")
    p_resolve.add_argument("identifier", help="Scholarly identifier (DOI, PMID, PMCID, or arXiv ID)")
    p_resolve.add_argument("--id-type", choices=list(VALID_ID_TYPES), default="auto", help="Identifier type (default: auto)")
    p_resolve.add_argument("--no-citations", action="store_true", help="Omit pre-formatted citations from output")
    p_resolve.add_argument("--json", action="store_true", help="Output raw JSON")

    p_shamela = sub.add_parser(
        "shamela",
        help="Search 8,000+ classical Arabic & Islamic texts via official Maktabah Shamela MCP",
    )
    p_shamela.add_argument("keywords", nargs="*", help="Arabic or classical text search phrase(s)")
    p_shamela.add_argument(
        "--difficulty",
        choices=list(VALID_DIFFICULTIES),
        default="medium",
        help="Search depth: easy, medium (default), or hard",
    )
    p_shamela.add_argument("--author", dest="author_queries", action="append", help="Filter/prioritize by author name")
    p_shamela.add_argument("--book", dest="book_queries", action="append", help="Filter/prioritize by book title")
    p_shamela.add_argument("--category", dest="category_ids", type=int, action="append", help="Shamela category ID")
    p_shamela.add_argument("--cursor", default=None, help="Pagination cursor from previous response")
    p_shamela.add_argument(
        "--open",
        dest="open_pair",
        nargs=2,
        type=int,
        metavar=("BOOK_ID", "PAGE_ID"),
        default=None,
        help="Open a specific Shamela book page instead of searching",
    )
    p_shamela.add_argument("--max-chars", type=int, default=None, help="Max characters when using --open")
    p_shamela.add_argument("--json", action="store_true", help="Output raw JSON")

    sub.add_parser("mcp", help="Run the unified zero-dependency Sitaka MCP stdio server (25 providers + SUPP.AI + Shamela)")

    p_oa = sub.add_parser(
        "openalex-bridge",
        help="POST-only stdio MCP bridge for official OpenAlex MCP (Antigravity workaround)",
    )
    p_oa.add_argument(
        "action",
        nargs="?",
        choices=["serve", "login", "status", "logout"],
        default="serve",
        help="Action: serve (default, stdio MCP bridge), login, status, or logout",
    )
    p_oa.add_argument("--endpoint", default=None, help="Override OpenAlex MCP endpoint URL (HTTPS only)")
    p_oa.add_argument("--token-file", type=Path, default=None, help="Override OAuth token storage path")
    p_oa.add_argument("--no-browser", action="store_true", help="For login: print auth URL without opening browser")
    p_oa.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_LOGIN_TIMEOUT_SECONDS,
        help=f"For login: callback timeout in seconds (default: {DEFAULT_LOGIN_TIMEOUT_SECONDS})",
    )
    p_oa.add_argument("--json", action="store_true", help="For login/status/logout: output raw JSON")

    args = parser.parse_args(argv)
    try:
        if args.command == "list-providers":
            return cmd_list_providers(as_json=args.json)
        if args.command == "doctor":
            return cmd_doctor(as_json=args.json)
        if args.command == "setup":
            return cmd_setup(
                check=args.check,
                reconfigure=args.reconfigure,
                sync_env=args.sync_env,
                env_file=args.env,
                platforms=args.platforms,
                stage=args.stage,
                mcps=args.mcp,
                dry_run=args.dry_run,
                gui=args.gui,
                cli_mode=args.cli_mode,
                no_browser=args.no_browser,
                uninstall=args.uninstall,
                remove_venv=args.remove_venv,
            )
        if args.command == "search":
            return cmd_search(args.query, args.limit, args.providers, args.json, args.tier, args.compact)
        if args.command == "supp-ai":
            return cmd_supp_ai(
                args.agent,
                args.with_agent,
                args.limit,
                args.data_dir,
                args.online,
                args.json,
                search_only=args.search_only,
                rebuild_index=args.rebuild_index,
            )
        if args.command == "verify-doi":
            return cmd_verify_doi(
                args.doi,
                expected_title=args.expected_title,
                expected_author=args.expected_author,
                expected_year=args.expected_year,
                include_citations=not args.no_citations,
                as_json=args.json,
            )
        if args.command == "resolve":
            return cmd_resolve(
                args.identifier,
                id_type=args.id_type,
                include_citations=not args.no_citations,
                as_json=args.json,
            )
        if args.command == "shamela":
            return cmd_shamela(
                args.keywords,
                difficulty=args.difficulty,
                author_queries=args.author_queries,
                book_queries=args.book_queries,
                category_ids=args.category_ids,
                cursor=args.cursor,
                open_pair=args.open_pair,
                max_chars=args.max_chars,
                as_json=args.json,
            )
        if args.command == "mcp":
            return run_mcp_stdio_server()
        if args.command == "openalex-bridge":
            return cmd_openalex_bridge(
                args.action,
                endpoint=args.endpoint,
                token_file=args.token_file,
                no_browser=args.no_browser,
                timeout=args.timeout,
                as_json=args.json,
            )
    except KeyboardInterrupt:
        return 130
    return 1


if __name__ == "__main__":
    sys.exit(main())
