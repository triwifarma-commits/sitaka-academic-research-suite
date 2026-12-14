"""Unit tests for the hybrid SUPP.AI supplement-drug interaction module and CLI."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import httpx
from rich.console import Console

from sitaka_research import cli, supp_ai
from sitaka_research.supp_ai import (
    SCHEMA_VERSION,
    ensure_local_index,
    evidence_to_paper_records,
    query_supp_ai,
    search_supp_ai_agents,
)


def _create_sample_dataset(root: Path) -> Path:
    (root / "meta.json").write_text(
        json.dumps({"last_updated_on": "2021-10-20T16:45:43.975484Z"}),
        encoding="utf-8",
    )
    (root / "cui_metadata.json").write_text(
        json.dumps(
            {
                "C3531686": {
                    "preferred_name": "Ginkgo Biloba Whole",
                    "ent_type": "supplement",
                    "definition": "Herbal supplement.",
                    "synonyms": ["Ginkgo biloba", "ginkgo"],
                    "tradenames": [],
                },
                "C0043031": {
                    "preferred_name": "Warfarin",
                    "ent_type": "drug",
                    "definition": "Anticoagulant drug.",
                    "synonyms": ["Coumadin"],
                    "tradenames": ["Coumadin"],
                },
            }
        ),
        encoding="utf-8",
    )
    (root / "interaction_id_dict.json").write_text(
        json.dumps(
            {
                "C3531686": ["C0043031-C3531686"],
                "C0043031": ["C0043031-C3531686"],
            }
        ),
        encoding="utf-8",
    )
    (root / "paper_metadata.json").write_text(
        json.dumps(
            {
                "23624397": {
                    "title": "Effects of Ginkgo biloba extract on warfarin.",
                    "authors": ["Zhang A"],
                    "year": 2011,
                    "venue": "China Journal of Chinese Materia Medica",
                    "doi": "10.4268/CJCMM20111628",
                    "pmid": 22097347,
                    "human_study": True,
                    "clinical_study": False,
                    "animal_study": False,
                    "retraction": False,
                }
            }
        ),
        encoding="utf-8",
    )
    (root / "sentence_dict.json").write_text(
        json.dumps(
            {
                "C0043031-C3531686": [
                    {
                        "arg1": {"id": "C3531686", "span": [0, 3]},
                        "arg2": {"id": "C0043031", "span": [20, 28]},
                        "confidence": None,
                        "paper_id": "23624397",
                        "sentence": "GBE increased AUC of warfarin significantly (P < 0.05).",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    return root


def test_local_sqlite_supp_ai_single_and_pair(tmp_path: Path) -> None:
    ds_dir = tmp_path / "20211020_01"
    ds_dir.mkdir(parents=True, exist_ok=True)
    _create_sample_dataset(ds_dir)

    single = asyncio.run(query_supp_ai("ginkgo", data_dir=ds_dir))
    assert single["mode"] == "local_sqlite"
    assert single["agent"]["cui"] == "C3531686"
    assert single["interactions_total"] == 1
    assert single["interactions"][0]["partner_cui"] == "C0043031"

    pair = asyncio.run(query_supp_ai("ginkgo", with_agent="warfarin", data_dir=ds_dir))
    assert pair["interaction_id"] == "C0043031-C3531686"
    assert len(pair["evidence"]) == 1
    assert pair["evidence"][0]["paper"]["pmid"] == 22097347
    assert "warfarin" in pair["evidence"][0]["sentences"][0]

    records = evidence_to_paper_records(pair)
    assert len(records) == 1
    assert records[0].provider == "supp_ai"
    assert records[0].normalized_doi() == "10.4268/cjcmm20111628"
    assert records[0].normalized_pmid() == "22097347"
    assert records[0].is_retracted is False

    # Second index call reuses existing SQLite file
    db_path = ensure_local_index(ds_dir)
    mtime_before = db_path.stat().st_mtime_ns
    assert ensure_local_index(ds_dir).stat().st_mtime_ns == mtime_before


def test_live_api_supp_ai_with_mock_transport(monkeypatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/agent/search":
            q = request.url.params.get("q", "").lower()
            if "ginkgo" in q:
                return httpx.Response(
                    200,
                    json={
                        "results": [
                            {
                                "cui": "C3531686",
                                "preferred_name": "Ginkgo Biloba Whole",
                                "ent_type": "supplement",
                                "interacts_with_count": 69,
                            }
                        ]
                    },
                )
            if "warfarin" in q:
                return httpx.Response(
                    200,
                    json={
                        "results": [
                            {
                                "cui": "C0043031",
                                "preferred_name": "Warfarin",
                                "ent_type": "drug",
                                "interacts_with_count": 200,
                            }
                        ]
                    },
                )
        if path == "/api/interaction/C3531686-C0043031":
            return httpx.Response(200, json={"interaction_id": "C3531686-C0043031", "evidence": []})
        if path == "/api/interaction/C0043031-C3531686":
            return httpx.Response(
                200,
                json={
                    "interaction_id": "C0043031-C3531686",
                    "evidence": [
                        {
                            "paper": {
                                "pid": "23624397",
                                "title": "Ginkgo and warfarin",
                                "year": 2011,
                                "pmid": 22097347,
                                "doi": "10.4268/CJCMM20111628",
                            },
                            "sentences": [
                                {
                                    "spans": [
                                        {"text": "GBE", "cui": "C3531686"},
                                        {"text": " altered ", "cui": None},
                                        {"text": "warfarin", "cui": "C0043031"},
                                        {"text": " AUC.", "cui": None},
                                    ]
                                }
                            ],
                        }
                    ],
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    real_async_client = httpx.AsyncClient

    def patched_client(*args, **kwargs):
        kwargs["transport"] = transport
        return real_async_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", patched_client)
    payload = asyncio.run(
        query_supp_ai("ginkgo", with_agent="warfarin", force_online=True)
    )
    assert payload["mode"] == "live_api"
    assert payload["interaction_id"] == "C0043031-C3531686"
    assert payload["evidence"][0]["sentences"] == ["GBE altered warfarin AUC."]


def test_cli_supp_ai_json_and_missing_dir(tmp_path: Path, capsys) -> None:
    ds_dir = tmp_path / "ds"
    ds_dir.mkdir()
    _create_sample_dataset(ds_dir)

    rc = cli.main(["supp-ai", "ginkgo", "--with", "warfarin", "--data-dir", str(ds_dir), "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["interaction_id"] == "C0043031-C3531686"

    rc_bad = cli.main(["supp-ai", "ginkgo", "--data-dir", str(tmp_path / "missing"), "--json"])
    assert rc_bad == 1


def _create_rich_dataset(root: Path) -> Path:
    (root / "meta.json").write_text(
        json.dumps({"last_updated_on": "2021-10-20T16:45:43.975484Z"}),
        encoding="utf-8",
    )
    (root / "cui_metadata.json").write_text(
        json.dumps(
            {
                "C3531686": {
                    "preferred_name": "Ginkgo Biloba Whole",
                    "ent_type": "supplement",
                    "definition": "Whole ginkgo leaf supplement.",
                    "synonyms": ["Ginkgo leaf"],
                    "tradenames": ["Tebonin"],
                },
                "C1111111": {
                    "preferred_name": "Ginkgo Biloba Extract",
                    "ent_type": "supplement",
                    "definition": "Standardized ginkgo extract.",
                    "synonyms": ["EGb 761"],
                    "tradenames": ["Tanakan"],
                },
                "C0043031": {
                    "preferred_name": "Warfarin",
                    "ent_type": "drug",
                    "definition": "Anticoagulant drug.",
                    "synonyms": ["Warfarin sodium"],
                    "tradenames": ["Coumadin", "Jantoven"],
                },
                "C2222222": {
                    "preferred_name": "St. John's Wort",
                    "ent_type": "supplement",
                    "definition": "Herbal antidepressant.",
                    "synonyms": ["Hypericum perforatum"],
                    "tradenames": ["Kira"],
                },
            }
        ),
        encoding="utf-8",
    )
    (root / "interaction_id_dict.json").write_text(
        json.dumps(
            {
                "C3531686": ["C0043031-C3531686", "C2222222-C3531686"],
                "C1111111": ["C0043031-C1111111"],
                "C0043031": ["C0043031-C3531686", "C0043031-C1111111"],
                "C2222222": ["C2222222-C3531686"],
            }
        ),
        encoding="utf-8",
    )
    (root / "paper_metadata.json").write_text(
        json.dumps(
            {
                "23624397": {
                    "title": "Effects of Ginkgo biloba on warfarin.",
                    "authors": ["Zhang A"],
                    "year": 2011,
                    "venue": "Journal of Ethnopharmacology",
                    "doi": "10.1016/j.jep.2011.01.001",
                    "pmid": 22097347,
                    "human_study": True,
                }
            }
        ),
        encoding="utf-8",
    )
    (root / "sentence_dict.json").write_text(
        json.dumps(
            {
                "C0043031-C3531686": [
                    {
                        "paper_id": "23624397",
                        "sentence": "Ginkgo increased AUC of warfarin significantly.",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    return root


def test_tradenames_indexing_ranking_and_fts5_safety(tmp_path: Path) -> None:
    ds_dir = tmp_path / "rich"
    ds_dir.mkdir()
    _create_rich_dataset(ds_dir)

    # Exact tradename match (not present in synonyms or preferred_name)
    by_trade = asyncio.run(search_supp_ai_agents("Jantoven", data_dir=ds_dir))
    assert by_trade["mode"] == "local_sqlite"
    assert by_trade["total"] == 1
    assert by_trade["ambiguous"] is False
    assert by_trade["matches"][0]["cui"] == "C0043031"
    assert by_trade["matches"][0]["matched_via"] == "tradename_exact"
    assert by_trade["matches"][0]["tradenames"] == ["Coumadin", "Jantoven"]

    # Exact CUI lookup
    by_cui = asyncio.run(search_supp_ai_agents("c0043031", data_dir=ds_dir))
    assert by_cui["ambiguous"] is False
    assert by_cui["matches"][0]["matched_via"] == "cui"

    # Multi-word out-of-order FTS5 match
    by_fts = asyncio.run(search_supp_ai_agents("biloba ginkgo", data_dir=ds_dir))
    assert by_fts["total"] == 2
    assert by_fts["ambiguous"] is True
    assert {m["cui"] for m in by_fts["matches"]} == {"C3531686", "C1111111"}
    assert all(m["matched_via"] == "fts5" for m in by_fts["matches"])

    # Substring fallback when mid-word query misses FTS5 token prefix
    by_sub = asyncio.run(search_supp_ai_agents("farin", data_dir=ds_dir))
    assert by_sub["total"] == 1
    assert by_sub["matches"][0]["cui"] == "C0043031"
    assert by_sub["matches"][0]["matched_via"] == "substring"

    # Punctuation & FTS5 operator safety
    by_punct = asyncio.run(search_supp_ai_agents("St. John's wort", data_dir=ds_dir))
    assert by_punct["matches"][0]["cui"] == "C2222222"
    assert by_punct["matches"][0]["matched_via"] == "preferred_name_exact"

    by_ops = asyncio.run(search_supp_ai_agents('OR NOT ("warfarin": *)', data_dir=ds_dir))
    assert isinstance(by_ops["matches"], list)


def test_like_fallback_when_fts5_unavailable(tmp_path: Path, monkeypatch) -> None:
    ds_dir = tmp_path / "no_fts5"
    ds_dir.mkdir()
    _create_rich_dataset(ds_dir)

    monkeypatch.setattr(supp_ai, "_sqlite_supports_fts5", lambda: False)
    db_path = ensure_local_index(ds_dir)
    with closing(sqlite3.connect(db_path)) as conn:
        meta = dict(conn.execute("SELECT key, value FROM meta").fetchall())
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
    assert meta["schema_version"] == SCHEMA_VERSION
    assert meta["fts5_enabled"] == "0"
    assert "agents_fts" not in tables

    res_trade = asyncio.run(search_supp_ai_agents("Tanakan", data_dir=ds_dir))
    assert res_trade["matches"][0]["cui"] == "C1111111"
    assert res_trade["matches"][0]["matched_via"] == "tradename_exact"

    res_sub = asyncio.run(search_supp_ai_agents("farin", data_dir=ds_dir))
    assert res_sub["matches"][0]["cui"] == "C0043031"
    assert res_sub["matches"][0]["matched_via"] == "substring"


def test_schema_v1_auto_migration_and_force_rebuild(tmp_path: Path) -> None:
    ds_dir = tmp_path / "migrate"
    ds_dir.mkdir()
    _create_rich_dataset(ds_dir)

    # Simulate legacy v1 SQLite cache with matching fingerprint but no schema_version
    db_path = ds_dir / ".sitaka_supp_ai.sqlite"
    fp = supp_ai._dataset_fingerprint(ds_dir)
    with closing(sqlite3.connect(db_path)) as conn:
        conn.executescript(
            """
            CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE agents (
                cui TEXT PRIMARY KEY,
                preferred_name TEXT,
                ent_type TEXT,
                definition TEXT,
                synonyms_json TEXT,
                interacts_with_count INTEGER
            );
            """
        )
        conn.execute("INSERT INTO meta VALUES ('fingerprint', ?)", (fp,))
        conn.commit()

    upgraded_path = ensure_local_index(ds_dir)
    assert upgraded_path == db_path
    with closing(sqlite3.connect(db_path)) as conn:
        meta = dict(conn.execute("SELECT key, value FROM meta").fetchall())
        cols = {row[1] for row in conn.execute("PRAGMA table_info(agents)").fetchall()}
    assert meta["schema_version"] == SCHEMA_VERSION
    assert "tradenames_json" in cols

    # Insert canary row to prove normal call reuses index and force_rebuild recreates it
    with closing(sqlite3.connect(db_path)) as conn:
        conn.execute("INSERT INTO meta VALUES ('canary', 'keep')")
        conn.commit()

    ensure_local_index(ds_dir)
    with closing(sqlite3.connect(db_path)) as conn:
        assert conn.execute("SELECT value FROM meta WHERE key = 'canary'").fetchone() == ("keep",)

    ensure_local_index(ds_dir, force_rebuild=True)
    with closing(sqlite3.connect(db_path)) as conn:
        assert conn.execute("SELECT value FROM meta WHERE key = 'canary'").fetchone() is None


def test_ambiguity_pair_metadata_and_cli_search_only_and_hints(
    tmp_path: Path, capsys, monkeypatch
) -> None:
    monkeypatch.setattr(cli, "console", Console(width=200))
    ds_dir = tmp_path / "ambig"
    ds_dir.mkdir()
    _create_rich_dataset(ds_dir)

    # Ambiguous single query: "ginkgo" matches Whole (2 interactions) and Extract (1 interaction)
    single = asyncio.run(query_supp_ai("ginkgo", data_dir=ds_dir))
    assert single["ambiguous"] is True
    assert single["agent"]["cui"] == "C3531686"
    assert len(single["matches"]) == 2

    # Pair query: agent A ambiguous ("ginkgo"), agent B exact ("warfarin")
    pair = asyncio.run(query_supp_ai("ginkgo", with_agent="warfarin", data_dir=ds_dir))
    assert pair["ambiguous_a"] is True
    assert pair["ambiguous_b"] is False
    assert pair["ambiguous"] is True
    assert len(pair["agent_a_matches"]) == 2
    assert len(pair["agent_b_matches"]) == 1

    # CLI human output prints compact disambiguation hint
    rc_hint = cli.main(["supp-ai", "ginkgo", "--data-dir", str(ds_dir)])
    assert rc_hint == 0
    out_hint = capsys.readouterr().out
    assert "Other close matches (pass CUI to disambiguate):" in out_hint
    assert "C1111111" in out_hint

    # CLI pair human output prints hint only for ambiguous agent
    rc_pair = cli.main(["supp-ai", "ginkgo", "--with", "warfarin", "--data-dir", str(ds_dir)])
    assert rc_pair == 0
    out_pair = capsys.readouterr().out
    assert "Other close matches for 'ginkgo'" in out_pair
    assert "Other close matches for 'warfarin'" not in out_pair

    # CLI --search-only --json and --rebuild-index
    rc_so = cli.main(["supp-ai", "ginkgo", "--search-only", "--rebuild-index", "--data-dir", str(ds_dir), "--json"])
    assert rc_so == 0
    so_data = json.loads(capsys.readouterr().out)
    assert so_data["total"] == 2
    assert so_data["ambiguous"] is True

    # CLI --search-only human output
    rc_so_text = cli.main(["supp-ai", "Jantoven", "--search-only", "--data-dir", str(ds_dir)])
    assert rc_so_text == 0
    so_text = capsys.readouterr().out
    assert "Warfarin (C0043031, drug)" in so_text
    assert "tradename_exact" in so_text

    # Reject --search-only + --with
    rc_conflict = cli.main(
        ["supp-ai", "ginkgo", "--with", "warfarin", "--search-only", "--data-dir", str(ds_dir), "--json"]
    )
    assert rc_conflict == 1
    assert "error" in json.loads(capsys.readouterr().out)
