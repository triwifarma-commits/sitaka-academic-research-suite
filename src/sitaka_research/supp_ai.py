"""Hybrid SUPP.AI supplement-drug interaction client (live REST API + optional local SQLite index)."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from pathlib import Path
from typing import Any, Optional

import httpx

from .config import get_env
from .models import PaperRecord

SUPP_AI_API_BASE = "https://supp.ai/api"
_CUI_RE = re.compile(r"^C\d{7}$", re.IGNORECASE)
_REQUIRED_LOCAL_FILES = (
    "cui_metadata.json",
    "interaction_id_dict.json",
    "paper_metadata.json",
    "sentence_dict.json",
)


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


def ensure_local_index(data_dir: Path) -> Path:
    """Build or reuse a one-time SQLite index for a local SUPP.AI dataset folder."""
    db_path = _sqlite_cache_path(data_dir)
    fingerprint = _dataset_fingerprint(data_dir)

    if db_path.is_file():
        try:
            with sqlite3.connect(db_path) as conn:
                row = conn.execute(
                    "SELECT value FROM meta WHERE key = 'fingerprint'"
                ).fetchone()
                if row and row[0] == fingerprint:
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

    conn = sqlite3.connect(tmp_path)
    try:
        conn.executescript(
            """
            PRAGMA journal_mode = OFF;
            PRAGMA synchronous = OFF;
            CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE agents (
                cui TEXT PRIMARY KEY,
                preferred_name TEXT,
                ent_type TEXT,
                definition TEXT,
                synonyms_json TEXT,
                interacts_with_count INTEGER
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

        agent_rows = [
            (
                cui,
                str(info.get("preferred_name") or cui),
                str(info.get("ent_type") or ""),
                str(info.get("definition") or ""),
                json.dumps(info.get("synonyms") or [], ensure_ascii=False),
                len(iid_dict.get(cui, [])),
            )
            for cui, info in cui_data.items()
        ]
        conn.executemany(
            "INSERT INTO agents VALUES (?, ?, ?, ?, ?, ?)", agent_rows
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
            CREATE INDEX idx_agents_name ON agents(preferred_name);
            CREATE INDEX idx_ai_cui ON agent_interactions(cui);
            CREATE INDEX idx_sent_iid ON sentences(interaction_id);
            """
        )
        conn.execute("INSERT INTO meta VALUES ('fingerprint', ?)", (fingerprint,))
        conn.commit()
    finally:
        conn.close()

    tmp_path.replace(db_path)
    return db_path


def _row_to_agent(row: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "cui": row[0],
        "preferred_name": row[1],
        "ent_type": row[2],
        "definition": row[3],
        "synonyms": json.loads(row[4]) if row[4] else [],
        "interacts_with_count": row[5],
    }


def _local_search_agents(db_path: Path, query: str, limit: int) -> list[dict[str, Any]]:
    q = query.strip()
    if _CUI_RE.match(q):
        agent = _local_get_agent(db_path, q.upper())
        return [agent] if agent else []
    q_low = q.lower()
    like_pat = f"%{q_low}%"
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT cui, preferred_name, ent_type, definition, synonyms_json, interacts_with_count
            FROM agents
            WHERE LOWER(preferred_name) LIKE ? OR LOWER(synonyms_json) LIKE ?
            ORDER BY
                CASE
                    WHEN LOWER(preferred_name) = ? THEN 0
                    WHEN LOWER(preferred_name) LIKE ? THEN 1
                    WHEN LOWER(preferred_name) LIKE ? THEN 2
                    ELSE 3
                END,
                interacts_with_count DESC
            LIMIT ?
            """,
            (like_pat, like_pat, q_low, f"{q_low}%", like_pat, limit),
        ).fetchall()
    return [_row_to_agent(r) for r in rows]


def _local_get_agent(db_path: Path, cui: str) -> Optional[dict[str, Any]]:
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            """
            SELECT cui, preferred_name, ent_type, definition, synonyms_json, interacts_with_count
            FROM agents WHERE cui = ?
            """,
            (cui.upper(),),
        ).fetchone()
    return _row_to_agent(row) if row else None


def _local_get_interactions(
    db_path: Path, cui: str, limit: int
) -> tuple[int, list[dict[str, Any]]]:
    with sqlite3.connect(db_path) as conn:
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
    with sqlite3.connect(db_path) as conn:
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
        "synonyms": raw.get("synonyms") or [],
        "interacts_with_count": int(raw.get("interacts_with_count") or 0),
    }


def _reconstruct_sentence(sent_obj: dict[str, Any]) -> str:
    if isinstance(sent_obj.get("sentence"), str):
        return sent_obj["sentence"].strip()
    spans = sent_obj.get("spans") or []
    return "".join(str(s.get("text") or "") for s in spans if isinstance(s, dict)).strip()


async def _live_search_agents(
    client: httpx.AsyncClient, query: str, limit: int
) -> list[dict[str, Any]]:
    q = query.strip()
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
        return {"mode": mode, "agent": None, "matches": [], "error": f"Agent not found: {agent}"}
    primary = matches[0]
    if with_agent is None:
        total, interactions = await interactions_fn(primary["cui"], limit)
        return {
            "mode": mode,
            "agent": primary,
            "matches": matches[:5],
            "interactions_total": total,
            "interactions": interactions,
        }
    partner_matches = await search_fn(with_agent, 5)
    if not partner_matches:
        return {
            "mode": mode,
            "agent_a": primary,
            "agent_b": None,
            "interaction_id": None,
            "evidence": [],
            "error": f"Partner agent not found: {with_agent}",
        }
    partner = partner_matches[0]
    iid, evidence = await evidence_fn(primary["cui"], partner["cui"], limit)
    return {
        "mode": mode,
        "agent_a": primary,
        "agent_b": partner,
        "interaction_id": iid,
        "evidence": evidence,
    }


async def query_supp_ai(
    agent: str,
    with_agent: Optional[str] = None,
    limit: int = 10,
    data_dir: Optional[Path] = None,
    force_online: bool = False,
) -> dict[str, Any]:
    """Query SUPP.AI for a supplement/drug or a pair's interaction evidence."""
    resolved_dir = resolve_data_dir(data_dir=data_dir, force_online=force_online)
    if resolved_dir is not None:
        db_path = ensure_local_index(resolved_dir)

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
        url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else (f"https://www.semanticscholar.org/paper/{pid}" if pid else None)
        records.append(
            PaperRecord(
                title=str(paper.get("title") or "Untitled"),
                provider="supp_ai",
                authors=[str(a) for a in (paper.get("authors") or [])],
                year=paper.get("year"),
                doi=doi,
                venue=paper.get("venue"),
                abstract=" | ".join(item.get("sentences") or []) or None,
                url=url,
            )
        )
    return records
