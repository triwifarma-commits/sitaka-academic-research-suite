"""Tests for the ABDC and CORE/ICORE journal rank lookup."""

from __future__ import annotations

import asyncio
import io
import json
import zipfile
from pathlib import Path

import httpx
import pytest

from sitaka_research import journal_ranks, mcp_server
from sitaka_research.journal_ranks import lookup_journal_rank, normalize_issn, parse_abdc_xlsx, read_local_list

XLSX_URL = "https://abdc.edu.au/wp-content/uploads/2026/12/ABDC-JQL-2025-v4.xlsx"
JOURNALS_CSV = (
    "id,title,source,rank,has changed?,for1,for2,for3,ISSN1,ISSN2,ISSN3,ISSN4\n"
    "1,Shared Title,CORE2020,B,No,0806,,,1111-1111,,,\n"
    "2,Old Entry,ERA2010,A,No,0806,,,2222-2222,,,\n"
)
CONFERENCES_CSV = (
    '7," International Conference on Software Engineering",ICSE,ICORE2026,A*,Yes,4612,,\n'
    "8,Old Conference,OLD,CORE2018,A,Yes,4612,,\n"
)
FNEGE_PAGE = (
    "<table><tr><th>TITLE</th><th>pISSN</th><th>eISSN</th><th>FNEGE_2022</th><th>FNEGE_2025</th></tr>"
    "<tr><td>R&amp;D <b>Management</b></td><td>4444-4444</td><td></td><td>3</td><td>2</td></tr>"
    "<tr><td>Dropped</td><td>5555-5555</td><td></td><td>4</td><td></td></tr></table>"
)
SCOPUS_ENTRY = {
    "dc:title": "Academy of Management Journal",
    "prism:issn": "0001-4273",
    "subject-area": [{"@code": "1403", "$": "Business"}],
    "SJRList": {"SJR": [{"@year": "2025", "$": "10.781"}]},
    "citeScoreYearInfoList": {
        "citeScoreCurrentMetric": "19.8",
        "citeScoreCurrentMetricYear": "2025",
        "citeScoreYearInfo": [
            {"@year": year, "citeScoreInformationList": [{"citeScoreInfo": [{"citeScoreSubjectRank": ranks}]}]}
            for year, ranks in (
                ("2026", [{"subjectCode": "1403", "percentile": "10"}]),
                ("2025", [{"subjectCode": "1403", "percentile": "74"}, {"subjectCode": "9999", "percentile": "75"}]),
            )
        ],
    },
    "link": [{"@ref": "self", "@href": "https://x/?apiKey=secret-key"}, {"@ref": "scopus-source", "@href": "https://s/1"}],
}


@pytest.fixture(autouse=True)
def _isolated_sources(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SCOPUS_API_KEY", raising=False)
    monkeypatch.delenv("SCOPUS_INSTTOKEN", raising=False)
    monkeypatch.delenv("SITAKA_JOURNAL_RANK_CACHE", raising=False)
    monkeypatch.delenv("SITAKA_FNEGE_MIN_ENTRIES", raising=False)
    monkeypatch.setattr(journal_ranks, "LOCAL_LISTS_DIR", tmp_path / "lists")
    monkeypatch.setattr(journal_ranks, "BUNDLED_LISTS_DIR", tmp_path / "bundled")
    monkeypatch.setattr(journal_ranks, "FNEGE_MIN_ENTRIES", 1)


def _xlsx() -> bytes:
    main = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rel = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    strings = [
        "Journal Title", "ISSN", "ISSNOnline", "2025 rating",
        "Academy of Management Journal", "0001-4273\t", "1948-0989\t", "A* ", "Online Only &amp; Co", "3333-333x",
    ]  # fmt: skip

    def row(number: int, cells: dict[str, int]) -> str:
        return "<row>" + "".join(f'<c r="{c}{number}" t="s"><v>{i}</v></c>' for c, i in cells.items()) + "</row>"

    rows = (
        row(8, {"A": 0, "C": 1, "D": 2, "G": 3})
        + row(9, {"A": 4, "C": 5, "D": 6, "G": 7})
        + row(10, {"A": 8, "D": 9, "G": 7})
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as book:
        book.writestr(
            "xl/workbook.xml",
            f'<workbook {main} {rel}><sheets><sheet name="2022 JQL" r:id="r2"/><sheet name="2025 JQL" r:id="r1"/></sheets></workbook>',
        )
        book.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships><Relationship Id="r1" Target="worksheets/sheet1.xml"/></Relationships>',
        )
        book.writestr("xl/sharedStrings.xml", f"<sst {main}>" + "".join(f"<si><t>{s}</t></si>" for s in strings) + "</sst>")
        book.writestr("xl/worksheets/sheet1.xml", f"<worksheet {main}><sheetData>{rows}</sheetData></worksheet>")
    return buffer.getvalue()


def _client(calls: list[str], *, down: bool = False) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        calls.append(url)
        if down:
            return httpx.Response(500)
        if "api.elsevier.com" in url:
            assert request.headers["X-ELS-APIKey"] == "secret-key"
            if url.split("?")[0].endswith("/issn/0001-4273"):
                entries = [SCOPUS_ENTRY]
            elif request.url.params.get("title") == "Science":
                entries = [{"dc:title": f"Science {i}"} for i in range(25)]
            elif "title" in request.url.params:
                entries = [SCOPUS_ENTRY, {"dc:title": "Asian Academy of Management Journal"}]
            else:
                return httpx.Response(404)
            return httpx.Response(200, json={"serial-metadata-response": {"entry": entries}})
        if "fnege.org" in url:
            return httpx.Response(200, text=FNEGE_PAGE)
        if url == XLSX_URL:
            return httpx.Response(200, content=_xlsx())
        if "abdc.edu.au" in url:
            return httpx.Response(200, text=f'<a href="{XLSX_URL}">list</a>')
        return httpx.Response(200, text=JOURNALS_CSV if "jnl-ranks" in url else CONFERENCES_CSV)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _by_list(payload: dict) -> dict[str, dict]:
    return {result["list"]: result for result in payload["results"]}


def test_normalize_issn() -> None:
    assert normalize_issn(" 1234567x ") == "1234-567X"
    assert normalize_issn("1234-56789") is None


def test_parse_abdc_uses_newest_sheet_and_cell_references() -> None:
    edition, entries = parse_abdc_xlsx(_xlsx())
    assert edition == "ABDC JQL 2025"
    assert entries == [
        {"title": "Academy of Management Journal", "rank": "A*", "issns": ["0001-4273", "1948-0989"]},
        {"title": "Online Only & Co", "rank": "A*", "issns": ["3333-333X"]},
    ]


@pytest.mark.asyncio
async def test_lookup_by_issn_title_and_acronym_with_cache(tmp_path: Path) -> None:
    calls: list[str] = []
    async with _client(calls) as client:
        by_issn = await lookup_journal_rank(issn="19480989", client=client, cache_dir=tmp_path)
        assert _by_list(by_issn)["abdc"]["matches"][0]["rank"] == "A*"
        assert "core_conferences" not in _by_list(by_issn)

        by_acronym = _by_list(await lookup_journal_rank(name="icse", client=client, cache_dir=tmp_path))
        assert by_acronym["core_conferences"]["matches"][0]["matched_by"] == "acronym"
        assert by_acronym["abdc"]["status"] == "not_found"
        fetched = len(calls)

        by_title = _by_list(await lookup_journal_rank(name="online only and co", client=client, cache_dir=tmp_path))
        assert by_title["abdc"]["matches"][0]["matched_by"] == "title"
        old = _by_list(await lookup_journal_rank(name="Old Entry", client=client, cache_dir=tmp_path))
        assert old["core_journals"]["status"] == "not_found"
        assert len(calls) == fetched


@pytest.mark.asyncio
async def test_same_title_with_other_issn_is_not_matched(tmp_path: Path) -> None:
    async with _client([]) as client:
        payload = await lookup_journal_rank(name="Shared Title", issn="9999-9999", client=client, cache_dir=tmp_path)
    assert _by_list(payload)["core_journals"]["status"] == "not_found"


@pytest.mark.asyncio
async def test_source_failure_uses_old_copy_or_reports_unavailable(tmp_path: Path) -> None:
    async with _client([], down=True) as client:
        payload = await lookup_journal_rank(issn="0001-4273", client=client, cache_dir=tmp_path)
        assert payload["error"]
        assert {result["status"] for result in payload["results"]} == {"unavailable"}

        old = {
            "edition": "ABDC JQL 2022",
            "source_url": XLSX_URL,
            "fetched_at": 1.0,
            "entries": [{"title": "AMJ", "rank": "A*", "issns": ["0001-4273"]}],
        }
        (tmp_path / "journal_ranks_abdc.json").write_text(json.dumps(old), encoding="utf-8")
        payload = await lookup_journal_rank(issn="0001-4273", client=client, cache_dir=tmp_path)
    abdc = _by_list(payload)["abdc"]
    assert "error" not in payload
    assert abdc["status"] == "found" and "500" in abdc["stale_reason"]


@pytest.mark.asyncio
async def test_invalid_queries_do_not_fetch(tmp_path: Path) -> None:
    calls: list[str] = []
    async with _client(calls) as client:
        for kwargs in ({}, {"name": " - "}, {"issn": "abc", "name": "ICSE"}):
            assert "error" in await lookup_journal_rank(**kwargs, client=client, cache_dir=tmp_path)
    assert calls == []


@pytest.mark.asyncio
async def test_fnege_uses_newest_column(tmp_path: Path) -> None:
    async with _client([]) as client:
        found = _by_list(await lookup_journal_rank(name="R&D Management", client=client, cache_dir=tmp_path))["fnege"]
        dropped = _by_list(await lookup_journal_rank(issn="5555-5555", client=client, cache_dir=tmp_path))["fnege"]
    assert (found["edition"], found["matches"][0]["rank"]) == ("FNEGE 2025", "2")
    assert dropped["status"] == "not_found"


@pytest.mark.asyncio
async def test_fnege_rejects_too_few_entries_and_keeps_stale_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(journal_ranks, "FNEGE_MIN_ENTRIES", 500)
    async with _client([]) as client:
        missing = _by_list(await lookup_journal_rank(name="R&D Management", client=client, cache_dir=tmp_path))["fnege"]
        assert missing["status"] == "unavailable" and "minimum 500" in missing["message"]
        assert not (tmp_path / "journal_ranks_fnege.json").exists()

        stale = {
            "edition": "FNEGE 2025",
            "source_url": journal_ranks.FNEGE_PAGE_URL,
            "fetched_at": 1.0,
            "entries": [{"title": "R&D Management", "rank": "2", "issns": ["4444-4444"]}],
        }
        (tmp_path / "journal_ranks_fnege.json").write_text(json.dumps(stale), encoding="utf-8")
        recovered = _by_list(await lookup_journal_rank(name="R&D Management", client=client, cache_dir=tmp_path))[
            "fnege"
        ]
    assert recovered["status"] == "found" and "minimum 500" in recovered["stale_reason"]
    assert len(json.loads((tmp_path / "journal_ranks_fnege.json").read_text(encoding="utf-8"))["entries"]) == 1


@pytest.mark.asyncio
async def test_scopus_metrics(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    async with _client(calls) as client:

        async def scopus(**kwargs: str) -> dict:
            return _by_list(await lookup_journal_rank(**kwargs, client=client, cache_dir=tmp_path))["scopus"]

        assert (await scopus(issn="0001-4273"))["status"] == "unavailable"
        assert not any("elsevier" in url for url in calls)

        monkeypatch.setenv("SCOPUS_API_KEY", "secret-key")
        # Scopus does not know this online ISSN; the print ISSN comes from the ABDC row.
        found = await scopus(issn="1948-0989")
        assert "secret-key" not in json.dumps(found)
        match = found["matches"][0]
        assert (match["sjr"], match["citescore"], match["snip"], match["url"]) == ("10.781", "19.8", None, "https://s/1")
        assert match["sjr_quartile"] is None
        assert match["quartile_source"] == "CiteScore"
        assert match["subjects"] == [
            {
                "subject": "Business",
                "percentile": 74,
                "citescore_quartile": "Q2",
                "quartile_source": "CiteScore",
                "sjr_quartile": None,
            },
            {
                "subject": "9999",
                "percentile": 75,
                "citescore_quartile": "Q1",
                "quartile_source": "CiteScore",
                "sjr_quartile": None,
            },
        ]
        assert "fetched_on" in found
        scopus_calls = sum(1 for url in calls if "elsevier" in url)
        # Repeated lookup uses the 30-day per-ISSN cache without calling Elsevier again.
        cached_found = await scopus(issn="1948-0989")
        assert cached_found["status"] == "found" and "fetched_on" in cached_found
        assert sum(1 for url in calls if "elsevier" in url) == scopus_calls

        assert (await scopus(issn="9999-9999"))["status"] == "not_found"
        not_found_calls = sum(1 for url in calls if "elsevier" in url)
        assert (await scopus(issn="9999-9999"))["status"] == "not_found"
        assert sum(1 for url in calls if "elsevier" in url) == not_found_calls

        assert (await scopus(name="Science"))["status"] == "inconclusive"
        assert (await scopus(name="Management Journal"))["status"] == "not_found"

        # Without SCOPUS_API_KEY, still return unavailable even when cache file exists.
        monkeypatch.delenv("SCOPUS_API_KEY", raising=False)
        assert (await scopus(issn="0001-4273"))["status"] == "unavailable"


@pytest.mark.asyncio
async def test_scopus_failure_uses_stale_cache_or_reports_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SCOPUS_API_KEY", "secret-key")
    async with _client([], down=True) as client:
        missing = _by_list(await lookup_journal_rank(issn="0001-4273", client=client, cache_dir=tmp_path))["scopus"]
        assert missing["status"] == "unavailable"
        assert not (tmp_path / "journal_ranks_scopus.json").exists()

        stale = {
            "entries": {
                "0001-4273": {
                    "status": "found",
                    "fetched_at": 1.0,
                    "matches": [
                        {
                            "title": "AMJ",
                            "issns": ["0001-4273"],
                            "sjr": "10.781",
                            "sjr_year": "2025",
                            "sjr_quartile": None,
                            "quartile_source": "CiteScore",
                            "subjects": [],
                        }
                    ],
                }
            }
        }
        (tmp_path / "journal_ranks_scopus.json").write_text(json.dumps(stale), encoding="utf-8")
        recovered = _by_list(await lookup_journal_rank(issn="0001-4273", client=client, cache_dir=tmp_path))["scopus"]
    assert recovered["status"] == "found"
    assert "500" in recovered["stale_reason"]
    assert recovered["fetched_on"] == "1970-01-01"


@pytest.mark.asyncio
async def test_scopus_parallel_writes_title_cache_pruning_and_env_toggles(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SCOPUS_API_KEY", "secret-key")
    # Seed expired not_found (should be pruned) and expired found (should be kept for stale fallback).
    cache_path = tmp_path / "journal_ranks_scopus.json"
    cache_path.write_text(
        json.dumps(
            {
                "entries": {
                    "8888-8888": {"status": "not_found", "fetched_at": 1.0, "matches": []},
                    "7777-7777": {"status": "found", "fetched_at": 1.0, "matches": []},
                }
            }
        ),
        encoding="utf-8",
    )

    calls: list[str] = []
    async with _client(calls) as client:
        # Parallel lookups must merge into journal_ranks_scopus.json without losing keys.
        await asyncio.gather(
            lookup_journal_rank(issn="0001-4273", client=client, cache_dir=tmp_path),
            lookup_journal_rank(issn="9999-9999", client=client, cache_dir=tmp_path),
            lookup_journal_rank(name="Management Journal", client=client, cache_dir=tmp_path),
            lookup_journal_rank(name="Science", client=client, cache_dir=tmp_path),
        )
        entries = json.loads(cache_path.read_text(encoding="utf-8"))["entries"]
        assert "0001-4273" in entries and entries["0001-4273"]["status"] == "found"
        assert "9999-9999" in entries and entries["9999-9999"]["status"] == "not_found"
        assert "title:management journal" in entries and entries["title:management journal"]["status"] == "not_found"
        assert "title:science" not in entries  # inconclusive must never be cached
        assert "8888-8888" not in entries  # expired not_found pruned
        assert "7777-7777" in entries  # expired found preserved for stale fallback

        before_repeat = sum(1 for url in calls if "elsevier" in url)
        assert _by_list(await lookup_journal_rank(name="Management Journal", client=client, cache_dir=tmp_path))["scopus"]["status"] == "not_found"
        assert sum(1 for url in calls if "elsevier" in url) == before_repeat

        # SITAKA_JOURNAL_RANK_CACHE=0 forces live fetch for both official lists and Scopus.
        monkeypatch.setenv("SITAKA_JOURNAL_RANK_CACHE", "0")
        before_bypass = len(calls)
        fresh = _by_list(await lookup_journal_rank(issn="0001-4273", client=client, cache_dir=tmp_path))
        assert fresh["scopus"]["status"] == "found"
        assert len(calls) > before_bypass

    # SITAKA_FNEGE_MIN_ENTRIES=0 disables the 500-row minimum guard.
    monkeypatch.delenv("SITAKA_JOURNAL_RANK_CACHE", raising=False)
    monkeypatch.setattr(journal_ranks, "FNEGE_MIN_ENTRIES", 500)
    monkeypatch.setenv("SITAKA_FNEGE_MIN_ENTRIES", "0")
    async with _client([]) as client:
        fnege = _by_list(await lookup_journal_rank(name="R&D Management", client=client, cache_dir=tmp_path / "fnege0"))["fnege"]
    assert fnege["status"] == "found"


@pytest.mark.asyncio
async def test_scopus_title_hit_also_caches_returned_issns(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SCOPUS_API_KEY", "secret-key")
    # Use a title not present in ABDC/CORE/FNEGE mocks so Scopus runs the title-only branch.
    custom_entry = {**SCOPUS_ENTRY, "dc:title": "Unique Title Only Journal", "prism:issn": "2227-9091"}
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        calls.append(url)
        if "api.elsevier.com" in url:
            return httpx.Response(200, json={"serial-metadata-response": {"entry": [custom_entry]}})
        if "fnege.org" in url:
            return httpx.Response(200, text=FNEGE_PAGE)
        if url == XLSX_URL:
            return httpx.Response(200, content=_xlsx())
        if "abdc.edu.au" in url:
            return httpx.Response(200, text=f'<a href="{XLSX_URL}">list</a>')
        return httpx.Response(200, text=JOURNALS_CSV if "jnl-ranks" in url else CONFERENCES_CSV)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        by_title = _by_list(await lookup_journal_rank(name="Unique Title Only Journal", client=client, cache_dir=tmp_path))["scopus"]
        assert by_title["status"] == "found"
        scopus_calls = sum(1 for url in calls if "elsevier" in url)
        # Subsequent lookup by returned ISSN must hit cache without calling Elsevier again.
        by_issn = _by_list(await lookup_journal_rank(issn="2227-9091", client=client, cache_dir=tmp_path))["scopus"]
        assert by_issn["status"] == "found"
        assert sum(1 for url in calls if "elsevier" in url) == scopus_calls


@pytest.mark.asyncio
async def test_scopus_cache_keeps_same_title_journals_apart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SCOPUS_API_KEY", "secret-key")
    first = {**SCOPUS_ENTRY, "dc:title": "Twin Title", "prism:issn": "1111-1111", "prism:eIssn": "1111-2222"}
    second = {**SCOPUS_ENTRY, "dc:title": "Twin Title", "prism:issn": "2222-2222", "prism:eIssn": None}
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host != "api.elsevier.com":
            return httpx.Response(404)
        calls.append(request.url.path)
        found = [first] if "/issn/" in request.url.path else [first, second]
        return httpx.Response(200, json={"serial-metadata-response": {"entry": found}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:

        async def issns(cache: str, **kwargs: str) -> list[list[str]]:
            payload = await lookup_journal_rank(**kwargs, client=client, cache_dir=tmp_path / cache)
            return [match["issns"] for match in _by_list(payload)["scopus"]["matches"]]

        # A title hit caches each journal under its own ISSNs only.
        assert await issns("title", name="Twin Title") == [["1111-1111", "1111-2222"], ["2222-2222"]]
        assert await issns("title", issn="2222-2222") == [["2222-2222"]]
        assert await issns("title", issn="1111-2222") == [["1111-1111", "1111-2222"]]
        assert len(calls) == 1

        # An ISSN hit also caches the paired ISSN, but never the title, which could hide the other journal.
        assert await issns("issn", issn="1111-1111") == [["1111-1111", "1111-2222"]]
        assert await issns("issn", issn="1111-2222") == [["1111-1111", "1111-2222"]]
        assert len(calls) == 2
        assert len(await issns("issn", name="Twin Title")) == 2
        assert len(calls) == 3


@pytest.mark.asyncio
async def test_local_lists(tmp_path: Path) -> None:
    folder = tmp_path / "lists"
    folder.mkdir()
    (folder / "AJG.csv").write_text(
        "\ufeffTitle;ISSN;Rank;Edition\nLocal Journal;6666-6666, 7777-777X;4*;AJG 2024\n", encoding="utf-8"
    )
    (folder / "broken.csv").write_text("title,rank\nX,1\n", encoding="utf-8")
    async with _client([]) as client:
        lists = _by_list(await lookup_journal_rank(issn="7777777x", client=client, cache_dir=tmp_path))
    assert (lists["local_ajg"]["edition"], lists["local_ajg"]["matches"][0]["rank"]) == ("AJG 2024", "4*")
    assert lists["local_broken"]["status"] == "unavailable" and "edition, issn" in lists["local_broken"]["message"]


@pytest.mark.asyncio
async def test_user_list_replaces_bundled_list(tmp_path: Path) -> None:
    header = "title,issn,rank,edition,decree,valid_until\n"
    for folder, rank in (("bundled", "SINTA 3"), ("lists", "SINTA 2")):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "sinta.csv").write_text(f"{header}J,6666-6666,{rank},E,1/2026,2029\n", encoding="utf-8")
        async with _client([]) as client:
            result = _by_list(await lookup_journal_rank(issn="6666-6666", client=client, cache_dir=tmp_path))["local_sinta"]
        match = result["matches"][0]
        assert (match["rank"], match["decree"], match["valid_until"]) == (rank, "1/2026", "2029")
        assert ("note" in result) == (folder == "bundled")


def test_bundled_sinta_list_is_clean() -> None:
    path = Path(journal_ranks.__file__).parent / "data" / "sinta.csv"
    parsed = read_local_list(path)
    entries = parsed["entries"]
    assert "2021-2026" in parsed["edition"]
    issns = [issn for entry in entries for issn in entry["issns"]]
    assert len(entries) > 10_000 and len(issns) == len(set(issns)) == len(entries)
    assert {entry["rank"] for entry in entries} == {f"SINTA {n}" for n in range(1, 7)}
    assert all(entry["title"] and entry["decree"] and int(entry["valid_until"]) >= 2026 for entry in entries)
    for issn in issns:
        digits = issn.replace("-", "")
        total = sum((8 - i) * (10 if c == "X" else int(c)) for i, c in enumerate(digits))
        assert total % 11 == 0, issn


@pytest.mark.parametrize("row", ["Lost Zeros,14273,A,2024", "No Rank,1234-5678,,2024", ""])
def test_local_list_rejects_bad_rows(tmp_path: Path, row: str) -> None:
    path = tmp_path / "bad.csv"
    path.write_text(f"title,issn,rank,edition\n{row}\n", encoding="utf-8")
    with pytest.raises(ValueError):
        read_local_list(path)


@pytest.mark.asyncio
async def test_multi_issn_matches_online_eissn_without_relaxing_strict_guard(tmp_path: Path) -> None:
    header = "title,issn,rank,edition,decree,valid_until\n"
    (tmp_path / "bundled").mkdir()
    (tmp_path / "bundled" / "sinta.csv").write_text(
        f"{header}TARLIM,2621-847X,SINTA 4,SK Akreditasi 2021-2026,10/2025,2028\n",
        encoding="utf-8",
    )
    async with _client([]) as client:
        # Print ISSN alone must NOT match a different E-ISSN row by title (strict guard).
        miss = _by_list(
            await lookup_journal_rank(name="TARLIM", issn="2615-7225", client=client, cache_dir=tmp_path)
        )["local_sinta"]
        assert miss["status"] == "not_found"
        # Passing both Print ISSN and Online E-ISSN via `issns` matches cleanly by ISSN.
        hit = _by_list(
            await lookup_journal_rank(
                name="TARLIM", issns=["2615-7225", "2621-847X"], client=client, cache_dir=tmp_path
            )
        )["local_sinta"]
        assert hit["status"] == "found"
        assert hit["matches"][0]["rank"] == "SINTA 4"
        assert hit["matches"][0]["matched_by"] == "issn"


def test_mcp_tool_call(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_lookup(name=None, issn=None, issns=None):
        return {"query": {"name": name, "issn": issn, "issns": issns or []}, "results": []}

    monkeypatch.setattr(mcp_server, "lookup_journal_rank", fake_lookup)

    def call(arguments: dict) -> dict:
        params = {"name": "journal_rank_lookup", "arguments": arguments}
        response = mcp_server.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params})
        assert response is not None
        return response["result"]

    assert call({"issn": "0001-4273"})["structuredContent"]["query"]["issn"] == "0001-4273"
    assert call({"issns": ["2615-7225", "2621-847X"]})["structuredContent"]["query"]["issns"] == [
        "2615-7225",
        "2621-847X",
    ]
    assert call({"issn": 14273})["isError"] is True
    assert call({"issns": "2621-847X"})["isError"] is True
