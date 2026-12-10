"""Unit tests for the hybrid SUPP.AI supplement-drug interaction module and CLI."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx

from sitaka_research import cli
from sitaka_research.supp_ai import (
    ensure_local_index,
    evidence_to_paper_records,
    query_supp_ai,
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
