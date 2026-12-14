"""Hybrid SUPP.AI supplement-drug interaction client (live REST API + optional local SQLite index)."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

import httpx

from .config import get_env
from .models import PaperRecord

SUPP_AI_API_BASE = "https://supp.ai/api"
SCHEMA_VERSION = "2"
_CUI_RE = re.compile(r"^C\d{7}$", re.IGNORECASE)
_FTS5_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_EXACT_MATCH_REASONS = frozenset(
    {"cui", "preferred_name_exact", "tradename_exact", "synonym_exact"}
)
_REQUIRED_LOCAL_FILES = (
    "cui_metadata.json",
    "interaction_id_dict.json",
    "paper_metadata.json",
    "sentence_dict.json",
)


@lru_cache(maxsize=1)
def _sqlite_supports_fts5() -> bool:
    """Return True if the active sqlite3 build supports FTS5 virtual tables."""
    try:
        with closing(sqlite3.connect(":memory:")) as conn:
            conn.execute("CREATE VIRTUAL TABLE _fts5_probe USING fts5(x)")
        return True
    except sqlite3.Error:
        return False


def _clean_str_list(raw: Any) -> list[str]:
    """Normalize a list-like value into clean, non-empty strings preserving order."""
    if not isinstance(raw, list):
        return []
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in raw:
        text = str(item or "").strip()
        if not text:
            continue
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(text)
    return cleaned


def _escape_like(value: str) -> str:
    """Escape SQLite LIKE wildcards using backslash as the escape character."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _build_fts5_query(query: str) -> str:
    """Convert raw user text into a safe FTS5 prefix-token query string."""
    tokens = _FTS5_TOKEN_RE.findall(query)
    if not tokens:
        return ""
    return " ".join(f'"{tok}"*' for tok in tokens)


def resolve_data_dir(
    data_dir: Optional[Path] = None, force_online: bool = False
) -> Optional[Path]:
    """Return validated local SUPP.AI dataset directory when offline mode should be used."""
    if force_online:
        return None
    candidate = data_dir
    if candidate is None:
        env_dir = get_env("SUPP_AI_DATA_DIR")
        if env_dir:
            candidate = Path(env_dir)
    if candidate is None:
        return None
    resolved = Path(candidate).expanduser()
    if not resolved.is_dir():
        raise FileNotFoundError(f"SUPP_AI_DATA_DIR not found: {resolved}")
    missing = [name for name in _REQUIRED_LOCAL_FILES if not (resolved / name).is_file()]
    if missing:
        raise FileNotFoundError(
            f"SUPP_AI_DATA_DIR missing required files {missing} in {resolved}"
        )
    return resolved


def _dataset_fingerprint(data_dir: Path) -> str:
    """Compute fast metadata fingerprint for local dataset files."""
    parts: list[str] = []
    meta_file = data_dir / "meta.json"
    if meta_file.is_file():
        parts.append(meta_file.read_text(encoding="utf-8", errors="ignore").strip())
    for name in _REQUIRED_LOCAL_FILES:
        st = (data_dir / name).stat()
        parts.append(f"{name}:{st.st_size}:{int(st.st_mtime)}")
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def _sqlite_cache_path(data_dir: Path) -> Path:
    """Choose writable SQLite cache path inside data_dir or user cache."""
    preferred = data_dir / ".sitaka_supp_ai.sqlite"
    try:
        test_file = data_dir / ".sitaka_write_test"
        test_file.write_text("", encoding="utf-8")
        test_file.unlink()
        return preferred
    except OSError:
        digest = hashlib.sha256(str(data_dir.resolve()).encode("utf-8")).hexdigest()[:12]
        cache_dir = Path.home() / ".cache" / "sitaka-research"
        cache_dir.mkdir(parents=True, exist_ok=True)
        return cache_dir / f"supp_ai_{digest}.sqlite"


def _partner_from_interaction_id(cui: str, iid: str) -> str:
    left, _, right = iid.partition("-")
    if left == cui:
        return right
    if right == cui:
        return left
    return right or left


def ensure_local_index(data_dir: Path, force_rebuild: bool = False) -> Path:
    """Build or reuse a versioned SQLite index for a local SUPP.AI dataset folder."""
    db_path = _sqlite_cache_path(data_dir)
    fingerprint = _dataset_fingerprint(data_dir)
    fts5_available = _sqlite_supports_fts5()
    want_fts5 = "1" if fts5_available else "0"

    if not force_rebuild and db_path.is_file():
        try:
            with closing(sqlite3.connect(db_path)) as conn:
                meta_rows = conn.execute(
                    "SELECT key, value FROM meta WHERE key IN ('fingerprint', 'schema_version', 'fts5_enabled')"
                ).fetchall()
            meta = dict(meta_rows)
            if (
                meta.get("fingerprint") == fingerprint
                and meta.get("schema_version") == SCHEMA_VERSION
                and meta.get("fts5_enabled") == want_fts5
            ):
                return db_path
        except sqlite3.Error:
            pass

    tmp_path = db_path.with_suffix(".sqlite.tmp")
    if tmp_path.exists():
        tmp_path.unlink()

    cui_data: dict[str, dict[str, Any]] = json.loads(
        (data_dir / "cui_metadata.json").read_text(encoding="utf-8")
    )
    iid_dict: dict[str, list[str]] = json.loads(
        (data_dir / "interaction_id_dict.json").read_text(encoding="utf-8")
    )
    paper_data: dict[str, dict[str, Any]] = json.loads(
        (data_dir / "paper_metadata.json").read_text(encoding="utf-8")
    )
    sentence_data: dict[str, list[dict[str, Any]]] = json.loads(
        (data_dir / "sentence_dict.json").read_text(encoding="utf-8")
    )

    with closing(sqlite3.connect(tmp_path)) as conn:
        conn.executescript(
            """
            PRAGMA journal_mode = OFF;
            PRAGMA synchronous = OFF;
            CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE agents (
                cui TEXT PRIMARY KEY,
                preferred_name TEXT NOT NULL,
                preferred_name_lower TEXT NOT NULL,
                ent_type TEXT,
                definition TEXT,
                synonyms_json TEXT,
                tradenames_json TEXT,
                interacts_with_count INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE agent_aliases (
                cui TEXT NOT NULL,
                alias TEXT NOT NULL,
                alias_lower TEXT NOT NULL,
                kind TEXT NOT NULL CHECK (kind IN ('synonym', 'tradename'))
            );
            CREATE TABLE agent_interactions (
                cui TEXT NOT NULL,
                partner_cui TEXT NOT NULL,
                interaction_id TEXT NOT NULL,
                PRIMARY KEY (cui, interaction_id)
            );
            CREATE TABLE papers (
                pid TEXT PRIMARY KEY,
                data_json TEXT NOT NULL
            );
            CREATE TABLE sentences (
                interaction_id TEXT NOT NULL,
                paper_id TEXT NOT NULL,
                sentence TEXT NOT NULL
            );
            """
        )

        agent_rows: list[tuple[Any, ...]] = []
        alias_rows: list[tuple[str, str, str, str]] = []
        fts_rows: list[tuple[str, str, str, str]] = []

        for cui, info in cui_data.items():
            pref_name = str(info.get("preferred_name") or cui).strip() or cui
            synonyms = _clean_str_list(info.get("synonyms"))
            tradenames = _clean_str_list(info.get("tradenames"))
            agent_rows.append(
                (
                    cui,
                    pref_name,
                    pref_name.lower(),
                    str(info.get("ent_type") or ""),
                    str(info.get("definition") or ""),
                    json.dumps(synonyms, ensure_ascii=False),
                    json.dumps(tradenames, ensure_ascii=False),
                    len(iid_dict.get(cui, [])),
                )
            )
            for syn in synonyms:
                alias_rows.append((cui, syn, syn.lower(), "synonym"))
            for trade in tradenames:
                alias_rows.append((cui, trade, trade.lower(), "tradename"))
            if fts5_available:
                fts_rows.append((cui, pref_name, " ".join(synonyms), " ".join(tradenames)))

        conn.executemany(
            "INSERT INTO agents VALUES (?, ?, ?, ?, ?, ?, ?, ?)", agent_rows
        )
        if alias_rows:
            conn.executemany(
                "INSERT INTO agent_aliases VALUES (?, ?, ?, ?)", alias_rows
            )

        if fts5_available:
            conn.execute(
                """
                CREATE VIRTUAL TABLE agents_fts USING fts5(
                    cui UNINDEXED,
                    preferred_name,
                    synonyms,
                    tradenames,
                    tokenize='unicode61 remove_diacritics 2'
                )
                """
            )
            conn.executemany(
                "INSERT INTO agents_fts(cui, preferred_name, synonyms, tradenames) VALUES (?, ?, ?, ?)",
                fts_rows,
            )

        inter_rows = [
            (cui, _partner_from_interaction_id(cui, iid), iid)
            for cui, iids in iid_dict.items()
            for iid in iids
        ]
        conn.executemany(
            "INSERT OR IGNORE INTO agent_interactions VALUES (?, ?, ?)", inter_rows
        )

        paper_rows = [
            (str(pid), json.dumps(info, ensure_ascii=False))
            for pid, info in paper_data.items()
        ]
        conn.executemany("INSERT INTO papers VALUES (?, ?)", paper_rows)

        sent_rows = [
            (
                iid,
                str(item.get("paper_id") or ""),
                str(item.get("sentence") or "").strip(),
            )
            for iid, items in sentence_data.items()
            for item in items
            if str(item.get("sentence") or "").strip()
        ]
        conn.executemany("INSERT INTO sentences VALUES (?, ?, ?)", sent_rows)

        conn.executescript(
            """
            CREATE INDEX idx_agents_name_lower ON agents(preferred_name_lower);
            CREATE INDEX idx_aliases_lower ON agent_aliases(alias_lower);
            CREATE INDEX idx_aliases_cui ON agent_aliases(cui);
            CREATE INDEX idx_ai_cui ON agent_interactions(cui);
            CREATE INDEX idx_sent_iid ON sentences(interaction_id);
            """
        )
        conn.executemany(
            "INSERT INTO meta VALUES (?, ?)",
            [
                ("fingerprint", fingerprint),
                ("schema_version", SCHEMA_VERSION),
                ("fts5_enabled", want_fts5),
            ],
        )
        conn.commit()

    tmp_path.replace(db_path)
    return db_path


def _row_to_agent(row: tuple[Any, ...], matched_via: Optional[str] = None) -> dict[str, Any]:
    agent: dict[str, Any] = {
        "cui": row[0],
        "preferred_name": row[1],
        "ent_type": row[2],
        "definition": row[3],
        "synonyms": json.loads(row[4]) if row[4] else [],
        "tradenames": json.loads(row[5]) if row[5] else [],
        "interacts_with_count": row[6],
    }
    if matched_via is not None:
        agent["matched_via"] = matched_via
    return agent


def _merge_candidate(
    best_by_cui: dict[str, tuple[int, float, str]],
    cui: str,
    tier: int,
    fts_rank: float,
    matched_via: str,
) -> None:
    existing = best_by_cui.get(cui)
    if existing is None:
        best_by_cui[cui] = (tier, fts_rank, matched_via)
        return
    prev_tier, prev_rank, prev_via = existing
    if (tier, fts_rank) < (prev_tier, prev_rank):
        best_by_cui[cui] = (tier, fts_rank, matched_via)
    elif tier == prev_tier and fts_rank == prev_rank:
        if prev_via.startswith("synonym_") and matched_via.startswith("tradename_"):
            best_by_cui[cui] = (tier, fts_rank, matched_via)


def _local_search_agents(db_path: Path, query: str, limit: int) -> list[dict[str, Any]]:
    q = query.strip()
    if not q or limit <= 0:
        return []
    if _CUI_RE.match(q):
        agent = _local_get_agent(db_path, q.upper())
        if agent is None:
            return []
        agent["matched_via"] = "cui"
        return [agent]

    q_low = q.lower()
    escaped_q = _escape_like(q_low)
    prefix_pat = f"{escaped_q}%"
    substring_pat = f"%{escaped_q}%"
    best_by_cui: dict[str, tuple[int, float, str]] = {}

    with closing(sqlite3.connect(db_path)) as conn:
        # Tier 0: Exact preferred_name
        for (cui,) in conn.execute(
            "SELECT cui FROM agents WHERE preferred_name_lower = ?", (q_low,)
        ).fetchall():
            _merge_candidate(best_by_cui, cui, 0, 0.0, "preferred_name_exact")

        # Tier 1: Exact tradename / synonym
        for cui, kind in conn.execute(
            "SELECT cui, kind FROM agent_aliases WHERE alias_lower = ?", (q_low,)
        ).fetchall():
            reason = "tradename_exact" if kind == "tradename" else "synonym_exact"
            _merge_candidate(best_by_cui, cui, 1, 0.0, reason)

        # Tier 2: Prefix preferred_name
        for (cui,) in conn.execute(
            r"SELECT cui FROM agents WHERE preferred_name_lower LIKE ? ESCAPE '\'",
            (prefix_pat,),
        ).fetchall():
            _merge_candidate(best_by_cui, cui, 2, 0.0, "preferred_name_prefix")

        # Tier 3: Prefix tradename / synonym
        for cui, kind in conn.execute(
            r"SELECT cui, kind FROM agent_aliases WHERE alias_lower LIKE ? ESCAPE '\'",
            (prefix_pat,),
        ).fetchall():
            reason = "tradename_prefix" if kind == "tradename" else "synonym_prefix"
            _merge_candidate(best_by_cui, cui, 3, 0.0, reason)

        # Tier 4: FTS5 BM25 token/prefix match
        fts_meta = conn.execute(
            "SELECT value FROM meta WHERE key = 'fts5_enabled'"
        ).fetchone()
        fts_enabled = bool(fts_meta and fts_meta[0] == "1")
        fts_query = _build_fts5_query(q)
        if fts_enabled and fts_query:
            fts_limit = max(limit * 4, 40)
            try:
                for cui, rank in conn.execute(
                    """
                    SELECT cui, bm25(agents_fts, 10.0, 5.0, 5.0) AS rank
                    FROM agents_fts
                    WHERE agents_fts MATCH ?
                    ORDER BY rank ASC
                    LIMIT ?
                    """,
                    (fts_query, fts_limit),
                ).fetchall():
                    _merge_candidate(best_by_cui, cui, 4, float(rank), "fts5")
            except sqlite3.OperationalError:
                fts_enabled = False

        # Tier 5: Substring LIKE fallback (when FTS5 disabled or fewer than limit hits)
        if not fts_enabled or len(best_by_cui) < limit:
            for (cui,) in conn.execute(
                r"SELECT cui FROM agents WHERE preferred_name_lower LIKE ? ESCAPE '\'",
                (substring_pat,),
            ).fetchall():
                _merge_candidate(best_by_cui, cui, 5, 0.0, "substring")

            for (cui,) in conn.execute(
                r"SELECT DISTINCT cui FROM agent_aliases WHERE alias_lower LIKE ? ESCAPE '\'",
                (substring_pat,),
            ).fetchall():
                _merge_candidate(best_by_cui, cui, 5, 0.0, "substring")

        if not best_by_cui:
            return []

        cui_list = list(best_by_cui.keys())
        placeholders = ",".join("?" for _ in cui_list)
        rows = conn.execute(
            f"""
            SELECT cui, preferred_name, ent_type, definition, synonyms_json, tradenames_json, interacts_with_count
            FROM agents
            WHERE cui IN ({placeholders})
            """,
            cui_list,
        ).fetchall()

    hydrated = [
        _row_to_agent(row, matched_via=best_by_cui[row[0]][2])
        for row in rows
    ]
    hydrated.sort(
        key=lambda item: (
            best_by_cui[item["cui"]][0],
            best_by_cui[item["cui"]][1],
            -int(item["interacts_with_count"]),
            str(item["preferred_name"]).lower(),
            str(item["cui"]),
        )
    )
    return hydrated[:limit]


def _local_get_agent(db_path: Path, cui: str) -> Optional[dict[str, Any]]:
    with closing(sqlite3.connect(db_path)) as conn:
        row = conn.execute(
            """
            SELECT cui, preferred_name, ent_type, definition, synonyms_json, tradenames_json, interacts_with_count
            FROM agents WHERE cui = ?
            """,
            (cui.upper(),),
        ).fetchone()
    return _row_to_agent(row) if row else None


def _local_get_interactions(
    db_path: Path, cui: str, limit: int
) -> tuple[int, list[dict[str, Any]]]:
    with closing(sqlite3.connect(db_path)) as conn:
        total_row = conn.execute(
            "SELECT COUNT(*) FROM agent_interactions WHERE cui = ?", (cui,)
        ).fetchone()
        total = int(total_row[0]) if total_row else 0
        rows = conn.execute(
            """
            SELECT ai.interaction_id, ai.partner_cui, a.preferred_name, a.ent_type
            FROM agent_interactions ai
            LEFT JOIN agents a ON a.cui = ai.partner_cui
            WHERE ai.cui = ?
            ORDER BY COALESCE(a.interacts_with_count, 0) DESC, a.preferred_name ASC
            LIMIT ?
            """,
            (cui, limit),
        ).fetchall()
    items = [
        {
            "interaction_id": r[0],
            "partner_cui": r[1],
            "preferred_name": r[2] or r[1],
            "ent_type": r[3] or "",
        }
        for r in rows
    ]
    return total, items


def _local_get_evidence(
    db_path: Path, cui_a: str, cui_b: str, limit: int
) -> tuple[Optional[str], list[dict[str, Any]]]:
    candidates = [f"{cui_a}-{cui_b}", f"{cui_b}-{cui_a}"]
    with closing(sqlite3.connect(db_path)) as conn:
        chosen_iid: Optional[str] = None
        sent_rows: list[tuple[str, str]] = []
        for iid in candidates:
            rows = conn.execute(
                "SELECT paper_id, sentence FROM sentences WHERE interaction_id = ?",
                (iid,),
            ).fetchall()
            if rows:
                chosen_iid = iid
                sent_rows = rows
                break
        if not chosen_iid:
            return None, []

        grouped: dict[str, list[str]] = {}
        for pid, sentence in sent_rows:
            grouped.setdefault(pid, []).append(sentence)

        evidence: list[dict[str, Any]] = []
        for pid, sents in list(grouped.items())[:limit]:
            prow = conn.execute(
                "SELECT data_json FROM papers WHERE pid = ?", (pid,)
            ).fetchone()
            pinfo = json.loads(prow[0]) if prow else {}
            pinfo.setdefault("pid", pid)
            evidence.append({"paper": pinfo, "sentences": sents})
    return chosen_iid, evidence


def _normalize_live_agent(raw: dict[str, Any]) -> dict[str, Any]:
    return {
        "cui": raw.get("cui", ""),
        "preferred_name": raw.get("preferred_name", ""),
        "ent_type": raw.get("ent_type", ""),
        "definition": raw.get("definition", ""),
        "synonyms": _clean_str_list(raw.get("synonyms")),
        "tradenames": _clean_str_list(raw.get("tradenames")),
        "interacts_with_count": int(raw.get("interacts_with_count") or 0),
    }


def _is_exact_match(query: str, agent: dict[str, Any]) -> bool:
    """Return True if an agent is an exact CUI, preferred_name, synonym, or tradename match."""
    matched_via = agent.get("matched_via")
    if isinstance(matched_via, str):
        return matched_via in _EXACT_MATCH_REASONS
    q_low = query.strip().lower()
    if not q_low:
        return False
    if str(agent.get("cui") or "").strip().lower() == q_low:
        return True
    if str(agent.get("preferred_name") or "").strip().lower() == q_low:
        return True
    for field in ("synonyms", "tradenames"):
        for val in agent.get(field) or []:
            if str(val).strip().lower() == q_low:
                return True
    return False


def _is_ambiguous(query: str, matches: list[dict[str, Any]]) -> bool:
    """Return True when >1 match exists without a unique exact match."""
    if len(matches) <= 1:
        return False
    if _is_exact_match(query, matches[0]) and not _is_exact_match(query, matches[1]):
        return False
    return True


def _reconstruct_sentence(sent_obj: dict[str, Any]) -> str:
    if isinstance(sent_obj.get("sentence"), str):
        return sent_obj["sentence"].strip()
    spans = sent_obj.get("spans") or []
    return "".join(str(s.get("text") or "") for s in spans if isinstance(s, dict)).strip()


async def _live_search_agents(
    client: httpx.AsyncClient, query: str, limit: int
) -> list[dict[str, Any]]:
    q = query.strip()
    if not q or limit <= 0:
        return []
    if _CUI_RE.match(q):
        r = await client.get(f"{SUPP_AI_API_BASE}/agent/{q.upper()}")
        if r.status_code == 404:
            return []
        r.raise_for_status()
        return [_normalize_live_agent(r.json())]

    r = await client.get(f"{SUPP_AI_API_BASE}/agent/search", params={"q": q, "p": 0})
    r.raise_for_status()
    results = r.json().get("results") or []
    return [_normalize_live_agent(item) for item in results[:limit]]


async def _live_get_interactions(
    client: httpx.AsyncClient, cui: str, limit: int
) -> tuple[int, list[dict[str, Any]]]:
    r = await client.get(f"{SUPP_AI_API_BASE}/agent/{cui}/interactions", params={"p": 1})
    r.raise_for_status()
    data = r.json()
    total = int(data.get("total") or 0)
    raw_items = data.get("interactions") or []
    items = []
    for item in raw_items[:limit]:
        partner = item.get("agent") or {}
        items.append(
            {
                "interaction_id": item.get("interaction_id", ""),
                "partner_cui": partner.get("cui", ""),
                "preferred_name": partner.get("preferred_name", ""),
                "ent_type": partner.get("ent_type", ""),
            }
        )
    return total, items


async def _live_get_evidence(
    client: httpx.AsyncClient, cui_a: str, cui_b: str, limit: int
) -> tuple[Optional[str], list[dict[str, Any]]]:
    pair_asc = f"{min(cui_a, cui_b)}-{max(cui_a, cui_b)}"
    pair_rev = f"{max(cui_a, cui_b)}-{min(cui_a, cui_b)}"
    candidates = [pair_asc] if pair_asc == pair_rev else [pair_asc, pair_rev]
    for iid in candidates:
        r = await client.get(f"{SUPP_AI_API_BASE}/interaction/{iid}")
        if r.status_code == 404:
            continue
        r.raise_for_status()
        payload = r.json()
        raw_ev = payload.get("evidence") or []
        if not raw_ev:
            continue
        evidence_out: list[dict[str, Any]] = []
        for entry in raw_ev[:limit]:
            paper = entry.get("paper") or {}
            sents = [
                text
                for s in (entry.get("sentences") or [])
                if (text := _reconstruct_sentence(s))
            ]
            evidence_out.append({"paper": paper, "sentences": sents})
        return payload.get("interaction_id") or iid, evidence_out
    return None, []


async def _run_supp_ai_flow(
    mode: str,
    agent: str,
    with_agent: Optional[str],
    limit: int,
    search_fn: Any,
    interactions_fn: Any,
    evidence_fn: Any,
) -> dict[str, Any]:
    matches = await search_fn(agent, max(limit, 5))
    if not matches:
        return {
            "mode": mode,
            "agent": None,
            "matches": [],
            "ambiguous": False,
            "error": f"Agent not found: {agent}",
        }
    primary = matches[0]
    ambiguous_a = _is_ambiguous(agent, matches)
    if with_agent is None:
        total, interactions = await interactions_fn(primary["cui"], limit)
        return {
            "mode": mode,
            "agent": primary,
            "matches": matches[:5],
            "ambiguous": ambiguous_a,
            "interactions_total": total,
            "interactions": interactions,
        }
    partner_matches = await search_fn(with_agent, 5)
    if not partner_matches:
        return {
            "mode": mode,
            "agent_a": primary,
            "agent_b": None,
            "agent_a_matches": matches[:5],
            "agent_b_matches": [],
            "ambiguous_a": ambiguous_a,
            "ambiguous_b": False,
            "ambiguous": ambiguous_a,
            "interaction_id": None,
            "evidence": [],
            "error": f"Partner agent not found: {with_agent}",
        }
    partner = partner_matches[0]
    ambiguous_b = _is_ambiguous(with_agent, partner_matches)
    iid, evidence = await evidence_fn(primary["cui"], partner["cui"], limit)
    return {
        "mode": mode,
        "agent_a": primary,
        "agent_b": partner,
        "agent_a_matches": matches[:5],
        "agent_b_matches": partner_matches[:5],
        "ambiguous_a": ambiguous_a,
        "ambiguous_b": ambiguous_b,
        "ambiguous": ambiguous_a or ambiguous_b,
        "interaction_id": iid,
        "evidence": evidence,
    }


async def search_supp_ai_agents(
    query: str,
    limit: int = 10,
    data_dir: Optional[Path] = None,
    force_online: bool = False,
    force_rebuild: bool = False,
) -> dict[str, Any]:
    """Search SUPP.AI for candidate supplements/drugs and CUIs without fetching interactions."""
    resolved_dir = resolve_data_dir(data_dir=data_dir, force_online=force_online)
    if resolved_dir is not None:
        db_path = ensure_local_index(resolved_dir, force_rebuild=force_rebuild)
        matches = _local_search_agents(db_path, query, limit)
        return {
            "mode": "local_sqlite",
            "query": query,
            "total": len(matches),
            "ambiguous": _is_ambiguous(query, matches),
            "matches": matches,
        }

    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        matches = await _live_search_agents(client, query, limit)
    return {
        "mode": "live_api",
        "query": query,
        "total": len(matches),
        "ambiguous": _is_ambiguous(query, matches),
        "matches": matches,
    }


async def query_supp_ai(
    agent: str,
    with_agent: Optional[str] = None,
    limit: int = 10,
    data_dir: Optional[Path] = None,
    force_online: bool = False,
    force_rebuild: bool = False,
) -> dict[str, Any]:
    """Query SUPP.AI for a supplement/drug or a pair's interaction evidence."""
    resolved_dir = resolve_data_dir(data_dir=data_dir, force_online=force_online)
    if resolved_dir is not None:
        db_path = ensure_local_index(resolved_dir, force_rebuild=force_rebuild)

        async def _s(q: str, lim: int) -> list[dict[str, Any]]:
            return _local_search_agents(db_path, q, lim)

        async def _i(cui: str, lim: int) -> tuple[int, list[dict[str, Any]]]:
            return _local_get_interactions(db_path, cui, lim)

        async def _e(ca: str, cb: str, lim: int) -> tuple[Optional[str], list[dict[str, Any]]]:
            return _local_get_evidence(db_path, ca, cb, lim)

        return await _run_supp_ai_flow("local_sqlite", agent, with_agent, limit, _s, _i, _e)

    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        return await _run_supp_ai_flow(
            "live_api",
            agent,
            with_agent,
            limit,
            lambda q, lim: _live_search_agents(client, q, lim),
            lambda cui, lim: _live_get_interactions(client, cui, lim),
            lambda ca, cb, lim: _live_get_evidence(client, ca, cb, lim),
        )


def evidence_to_paper_records(payload: dict[str, Any]) -> list[PaperRecord]:
    """Convert SUPP.AI pair-interaction evidence papers into normalized PaperRecord objects."""
    records: list[PaperRecord] = []
    for item in payload.get("evidence") or []:
        paper = item.get("paper") or {}
        pmid = paper.get("pmid")
        pid = paper.get("pid")
        doi = paper.get("doi")
        raw_retraction = paper.get("retraction")
        is_retracted = bool(raw_retraction) if isinstance(raw_retraction, bool) else None
        url = (
            f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
            if pmid
            else (f"https://www.semanticscholar.org/paper/{pid}" if pid else None)
        )
        records.append(
            PaperRecord(
                title=str(paper.get("title") or "Untitled"),
                provider="supp_ai",
                authors=[str(a) for a in (paper.get("authors") or [])],
                year=paper.get("year"),
                doi=doi,
                pmid=str(pmid) if pmid is not None else None,
                venue=paper.get("venue"),
                abstract=" | ".join(item.get("sentences") or []) or None,
                url=url,
                is_retracted=is_retracted,
            )
        )
    return records
