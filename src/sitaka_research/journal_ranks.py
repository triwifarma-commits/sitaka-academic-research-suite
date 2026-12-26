"""Journal and conference rank lookup: ABDC, CORE/ICORE, FNEGE, Scopus metrics, and local CSV lists."""

from __future__ import annotations

import asyncio
import csv
import io
import re
import threading
import time
import unicodedata
import zipfile
from collections.abc import Callable
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Optional
from xml.etree import ElementTree

import httpx

from .config import get_env
from .providers.http import DEFAULT_USER_AGENT, request_with_retry
from .update_check import _read_cache, _write_cache

ABDC_PAGE_URL = "https://abdc.edu.au/abdc-journal-quality-list/"
FNEGE_PAGE_URL = "https://fnege.org/classement-des-revues-scientifiques-en-sciences-de-gestion/"
FNEGE_MIN_ENTRIES = 500
SCOPUS_SERIAL_URL = "https://api.elsevier.com/content/serial/title"
SCOPUS_TITLE_PAGE_SIZE = 25
BUNDLED_LISTS_DIR = Path(__file__).parent / "data"
_BUNDLED_NOTE = (
    "Compiled from SINTA accreditation decrees, not from the SINTA portal. The list has online ISSNs and ranks valid in "
    "2026 or later, so not_found can also mean a print ISSN or an expired rank. The portal is authoritative."
)
LOCAL_LISTS_DIR = Path.home() / ".config" / "sitaka-research" / "journal_ranks"
# shortcut: CORE editions are pinned, update both names when CORE publishes a new round.
CORE_JOURNAL_EDITION = "CORE2020"
CORE_CONFERENCE_EDITION = "ICORE2026"
_CORE_EXPORT_URL = "https://portal.core.edu.au/{kind}/?search=&by=all&source={edition}&sort=atitle&page=1&do=Export"

CACHE_TTL_SECONDS = 30 * 86400
SCOPUS_NOT_FOUND_TTL_SECONDS = 7 * 86400
_CACHE_OFF_VALUES = frozenset({"0", "false", "no", "off"})
_SCOPUS_CACHE_LOCK = threading.Lock()
REQUEST_TIMEOUT_SECONDS = 30.0
MAX_XLSX_PART_BYTES = 30_000_000

_ISSN_RE = re.compile(r"(?<![0-9])([0-9]{4})-?([0-9]{3}[0-9Xx])(?![0-9])")
_ABDC_XLSX_RE = re.compile(r"https://abdc\.edu\.au/wp-content/uploads/[^\"'\s<>]*JQL[^\"'\s<>]*\.xlsx")
_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
_REL_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"

_LOAD_ERRORS = (httpx.HTTPError, ValueError, KeyError, zipfile.BadZipFile, ElementTree.ParseError)


def normalize_issn(value: str) -> Optional[str]:
    """Return the ISSN as NNNN-NNNX, or None when the whole value is not an ISSN."""
    match = _ISSN_RE.fullmatch(value.strip())
    return f"{match.group(1)}-{match.group(2).upper()}" if match else None


def _find_issns(*cells: str) -> list[str]:
    found = (f"{a}-{b.upper()}" for cell in cells for a, b in _ISSN_RE.findall(cell))
    return list(dict.fromkeys(found))


def _name_key(name: str) -> str:
    text = unicodedata.normalize("NFKC", name).casefold().replace("&", " and ")
    return re.sub(r"[\W_]+", " ", text).strip().removeprefix("the ")


def _sheet_rows(book: zipfile.ZipFile, part: str, strings: list[str]) -> list[dict[str, str]]:
    """Return each row as {column letter: text}; XLSX omits empty cells, so position alone is unreliable."""
    rows = []
    for row in _read_xml(book, part).iterfind(".//m:row", _NS):
        cells = {}
        for cell in row.iterfind("m:c", _NS):
            value = cell.findtext("m:v", "", _NS)
            if cell.get("t") == "s" and value:
                value = strings[int(value)]
            cells[(cell.get("r") or "").rstrip("0123456789")] = value.strip()
        rows.append(cells)
    return rows


def _read_xml(book: zipfile.ZipFile, part: str) -> ElementTree.Element:
    if book.getinfo(part).file_size > MAX_XLSX_PART_BYTES:
        raise ValueError(f"ABDC workbook part {part} is unexpectedly large.")
    return ElementTree.fromstring(book.read(part))


def parse_abdc_xlsx(content: bytes) -> tuple[str, list[dict[str, Any]]]:
    """Return (edition, entries) from the newest '<year> JQL' sheet of the ABDC workbook."""
    with zipfile.ZipFile(io.BytesIO(content)) as book:
        sheets = {
            int(match.group(1)): sheet.get(_REL_ID)
            for sheet in _read_xml(book, "xl/workbook.xml").iterfind(".//m:sheet", _NS)
            if (match := re.match(r"(\d{4}) JQL", sheet.get("name") or ""))
        }
        if not sheets:
            raise ValueError("ABDC workbook has no '<year> JQL' sheet.")
        year = max(sheets)
        targets = {rel.get("Id"): rel.get("Target") or "" for rel in _read_xml(book, "xl/_rels/workbook.xml.rels")}
        strings = [
            "".join(node.text or "" for node in item.iterfind(".//m:t", _NS))
            for item in _read_xml(book, "xl/sharedStrings.xml").iterfind("m:si", _NS)
        ]
        rows = _sheet_rows(book, f"xl/{targets[sheets[year]]}", strings)

    columns: dict[str, str] = {}
    entries = []
    for row in rows:
        if not columns:
            if "Journal Title" in row.values():
                columns = {label.lower(): col for col, label in row.items()}
                title_col = columns["journal title"]
                rank_col = columns[f"{year} rating"]
                issn_cols = [col for label, col in columns.items() if label.startswith("issn")]
            continue
        title, rank = row.get(title_col, ""), row.get(rank_col, "")
        if title and rank:
            issns = _find_issns(*(row.get(col, "") for col in issn_cols))
            entries.append({"title": title, "rank": rank, "issns": issns})
    return f"ABDC JQL {year}", entries


def parse_core_journals(text: str) -> list[dict[str, Any]]:
    """Parse the CORE journal export: id,title,source,rank,changed,for1-3,ISSN1-4 (with a header)."""
    return [
        {"title": row[1].strip(), "rank": row[3].strip(), "issns": _find_issns(*row[8:])}
        for row in csv.reader(io.StringIO(text))
        if len(row) > 8 and row[2].strip() == CORE_JOURNAL_EDITION
    ]


def parse_core_conferences(text: str) -> list[dict[str, Any]]:
    """Parse the ICORE conference export: id,title,acronym,source,rank,... (without a header)."""
    return [
        {"title": row[1].strip(), "acronym": row[2].strip(), "rank": row[4].strip(), "issns": []}
        for row in csv.reader(io.StringIO(text))
        if len(row) > 4 and row[3].strip() == CORE_CONFERENCE_EDITION
    ]


class _TableRows(HTMLParser):
    """Collect the cell texts of every table row on a page."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self._in_cell = False

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th") and self.rows:
            self.rows[-1].append("")
            self._in_cell = True

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th"):
            self._in_cell = False

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self.rows[-1][-1] += data


def parse_fnege_page(page: str) -> tuple[str, list[dict[str, Any]]]:
    """Return (edition, entries) from the newest FNEGE_<year> column of the official ranking table."""
    parser = _TableRows()
    parser.feed(page)
    rows = [[cell.strip() for cell in row] for row in parser.rows]
    header = next((row for row in rows if "TITLE" in row and "pISSN" in row), None)
    if header is None:
        raise ValueError("No ranking table found on the FNEGE page.")
    edition = max(label for label in header if label.startswith("FNEGE_"))
    title_col, rank_col = header.index("TITLE"), header.index(edition)
    issn_cols = [header.index("pISSN"), header.index("eISSN")]
    entries = [
        {"title": row[title_col], "rank": row[rank_col], "issns": _find_issns(*(row[col] for col in issn_cols))}
        for row in rows
        if len(row) == len(header) and row != header and row[title_col] and row[rank_col]
    ]
    return edition.replace("_", " "), entries


def read_local_list(path: Path) -> dict[str, Any]:
    """Read a CSV with the columns title, issn, rank, edition (comma or semicolon separated).

    The optional columns decree and valid_until name the source and expiry of each row.
    """
    text = path.read_text(encoding="utf-8-sig")
    header = text.partition("\n")[0]
    reader = csv.DictReader(io.StringIO(text), delimiter=";" if ";" in header else ",")
    columns = [(name or "").strip().lower() for name in reader.fieldnames or []]
    if missing := {"title", "issn", "rank", "edition"} - set(columns):
        raise ValueError(f"Missing column(s): {', '.join(sorted(missing))}.")
    reader.fieldnames = columns
    entries = []
    edition = ""
    for row in reader:
        title, issn, rank = ((row[key] or "").strip() for key in ("title", "issn", "rank"))
        if not title and not issn:
            continue
        issns = _find_issns(issn)
        # Spreadsheets drop the leading zeros of an unhyphenated ISSN, which would hide the journal.
        if not rank or (issn and not issns):
            raise ValueError(f"Line {reader.line_num}: missing rank or invalid ISSN '{issn}'.")
        edition = edition or (row["edition"] or "").strip()
        extra = {key: value for key in ("decree", "valid_until") if (value := (row.get(key) or "").strip())}
        entries.append({"title": title, "rank": rank, "issns": issns, **extra})
    if not entries:
        raise ValueError("The file has no entries.")
    return {"edition": edition, "source_file": str(path), "entries": entries}


def _load_local_lists() -> dict[str, dict[str, Any]]:
    lists = {}
    # A user's own file replaces the bundled list of the same name.
    for path in [*sorted(BUNDLED_LISTS_DIR.glob("*.csv")), *sorted(LOCAL_LISTS_DIR.glob("*.csv"))]:
        try:
            data = read_local_list(path)
        except (OSError, ValueError, csv.Error) as exc:
            data = {"error": f"{path.name}: {exc}"}
        if path.parent == BUNDLED_LISTS_DIR and "error" not in data:
            data["note"] = _BUNDLED_NOTE
        lists[f"local_{path.stem.lower()}"] = data
    return lists


async def _get(client: httpx.AsyncClient, url: str) -> httpx.Response:
    return await request_with_retry(client, url, headers={"User-Agent": DEFAULT_USER_AGENT})


async def _fetch_abdc(client: httpx.AsyncClient) -> dict[str, Any]:
    # The workbook URL changes with every ABDC revision, so read it from the official page.
    page = await _get(client, ABDC_PAGE_URL)
    link = _ABDC_XLSX_RE.search(page.text)
    if link is None:
        raise ValueError("No JQL workbook link found on the ABDC page.")
    edition, entries = parse_abdc_xlsx((await _get(client, link.group(0))).content)
    return {"edition": edition, "source_url": link.group(0), "entries": entries}


async def _fetch_core_journals(client: httpx.AsyncClient) -> dict[str, Any]:
    url = _CORE_EXPORT_URL.format(kind="jnl-ranks", edition=CORE_JOURNAL_EDITION)
    entries = parse_core_journals((await _get(client, url)).text)
    return {"edition": CORE_JOURNAL_EDITION, "source_url": url, "entries": entries}


async def _fetch_core_conferences(client: httpx.AsyncClient) -> dict[str, Any]:
    url = _CORE_EXPORT_URL.format(kind="conf-ranks", edition=CORE_CONFERENCE_EDITION)
    entries = parse_core_conferences((await _get(client, url)).text)
    return {"edition": CORE_CONFERENCE_EDITION, "source_url": url, "entries": entries}


def _cache_enabled() -> bool:
    return get_env("SITAKA_JOURNAL_RANK_CACHE").lower() not in _CACHE_OFF_VALUES


def _fnege_min_entries() -> int:
    raw = get_env("SITAKA_FNEGE_MIN_ENTRIES")
    if not raw:
        return FNEGE_MIN_ENTRIES
    try:
        return max(0, int(raw))
    except ValueError:
        return FNEGE_MIN_ENTRIES


async def _fetch_fnege(client: httpx.AsyncClient) -> dict[str, Any]:
    edition, entries = parse_fnege_page((await _get(client, FNEGE_PAGE_URL)).text)
    min_entries = _fnege_min_entries()
    if len(entries) < min_entries:
        raise ValueError(f"FNEGE returned only {len(entries)} ranked entries (minimum {min_entries}).")
    return {"edition": edition, "source_url": FNEGE_PAGE_URL, "entries": entries}


_FETCHERS: dict[str, Callable[[httpx.AsyncClient], Any]] = {
    "abdc": _fetch_abdc,
    "core_journals": _fetch_core_journals,
    "core_conferences": _fetch_core_conferences,
    "fnege": _fetch_fnege,
}
_NOTES = {"core_journals": "CORE stopped updating journal ranks; 2020 is the final edition."}


async def _load_list(list_id: str, client: httpx.AsyncClient, cache_dir: Path) -> dict[str, Any]:
    """Return a ranking list from the 30-day cache or the official source; use an old copy if the source fails."""
    use_cache = _cache_enabled()
    path = cache_dir / f"journal_ranks_{list_id}.json"
    cached = _read_cache(path) if use_cache else None
    now = time.time()
    if cached and 0 <= now - cached["fetched_at"] < CACHE_TTL_SECONDS:
        return cached
    try:
        data = await _FETCHERS[list_id](client)
        if not data["entries"]:
            raise ValueError("The official source returned no ranked entries.")
    except _LOAD_ERRORS as exc:
        reason = f"{type(exc).__name__}: {exc}"
        return {**cached, "stale_reason": reason} if cached else {"error": reason}
    data["fetched_at"] = now
    if use_cache:
        _write_cache(path, data)
    return data


def _match(entries: list[dict[str, Any]], issns: list[str], name_key: str) -> list[dict[str, Any]]:
    if issns:
        by_issn = [{**entry, "matched_by": "issn"} for entry in entries if any(i in entry["issns"] for i in issns)]
        if by_issn:
            return by_issn
    if not name_key:
        return []
    matches = []
    for entry in entries:
        # A row that lists other ISSNs is a different journal, even when the title is the same.
        if issns and entry["issns"]:
            continue
        if _name_key(entry["title"]) == name_key:
            matches.append({**entry, "matched_by": "title"})
        elif _name_key(entry.get("acronym", "")) == name_key:
            matches.append({**entry, "matched_by": "acronym"})
    return matches


def _scopus_match(entry: dict[str, Any], matched_by: str) -> dict[str, Any]:
    """Reduce a Serial Title entry to its latest complete metrics. The raw entry can echo the API key."""
    names = {area["@code"]: area["$"] for area in entry.get("subject-area") or []}
    sjr = ((entry.get("SJRList") or {}).get("SJR") or [{}])[0]
    snip = ((entry.get("SNIPList") or {}).get("SNIP") or [{}])[0]
    score = entry.get("citeScoreYearInfoList") or {}
    year = score.get("citeScoreCurrentMetricYear")
    subjects = []
    for info in score.get("citeScoreYearInfo") or []:
        if info.get("@year") != year:
            continue
        for ranks in info["citeScoreInformationList"][0]["citeScoreInfo"][0].get("citeScoreSubjectRank") or []:
            percentile = int(ranks["percentile"])
            quartile = "Q1" if percentile >= 75 else "Q2" if percentile >= 50 else "Q3" if percentile >= 25 else "Q4"
            subject = names.get(ranks["subjectCode"], ranks["subjectCode"])
            subjects.append(
                {
                    "subject": subject,
                    "percentile": percentile,
                    "citescore_quartile": quartile,
                    "quartile_source": "CiteScore",
                    "sjr_quartile": None,
                }
            )
    return {
        "title": entry.get("dc:title"),
        "issns": _find_issns(entry.get("prism:issn") or "", entry.get("prism:eIssn") or ""),
        "sjr": sjr.get("$"),
        "sjr_year": sjr.get("@year"),
        "sjr_quartile": None,
        "snip": snip.get("$"),
        "snip_year": snip.get("@year"),
        "citescore": score.get("citeScoreCurrentMetric"),
        "citescore_year": year,
        "quartile_source": "CiteScore" if subjects else None,
        "subjects": subjects,
        "url": next((link["@href"] for link in entry.get("link") or [] if link.get("@ref") == "scopus-source"), None),
        "matched_by": matched_by,
    }


async def _scopus_entries(client: httpx.AsyncClient, path: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    headers = {"X-ELS-APIKey": get_env("SCOPUS_API_KEY"), "Accept": "application/json"}
    if insttoken := get_env("SCOPUS_INSTTOKEN"):
        headers["X-ELS-Insttoken"] = insttoken
    response = await request_with_retry(
        client, SCOPUS_SERIAL_URL + path, params={**params, "view": "CITESCORE"}, headers=headers, allow_statuses=(404,)
    )
    if response.status_code == 404:
        return []
    return response.json()["serial-metadata-response"].get("entry") or []


def _scopus_cache_fresh(cached: Optional[dict[str, Any]], now: float) -> bool:
    if not cached or "fetched_at" not in cached:
        return False
    ttl = CACHE_TTL_SECONDS if cached.get("status") == "found" else SCOPUS_NOT_FOUND_TTL_SECONDS
    return 0 <= now - cached["fetched_at"] < ttl


def _with_scopus_meta(result: dict[str, Any], matches: list[dict[str, Any]], matched_by: str, fetched_at: float) -> dict[str, Any]:
    return {
        **result,
        "status": "found",
        "matches": [{**match, "matched_by": matched_by} for match in matches],
        "fetched_on": time.strftime("%Y-%m-%d", time.gmtime(fetched_at)),
        "note": "Quartiles are CiteScore quartiles from Scopus percentiles, not SCImago SJR quartiles.",
    }


def _update_scopus_cache(cache_path: Path, updates: dict[str, dict[str, Any]], now: float) -> None:
    if not updates:
        return
    with _SCOPUS_CACHE_LOCK:
        current = dict((_read_cache(cache_path) or {}).get("entries") or {})
        current.update(updates)
        # Prune expired not_found entries; keep expired found entries for stale fallback.
        pruned = {
            key: entry
            for key, entry in current.items()
            if entry.get("status") == "found" or _scopus_cache_fresh(entry, now)
        }
        _write_cache(cache_path, {"entries": pruned})


def _scopus_issn_updates(matches: list[dict[str, Any]], now: float) -> dict[str, dict[str, Any]]:
    """Index each match under its own ISSNs only, so journals that share a title never mix."""
    return {
        issn: {"status": "found", "fetched_at": now, "matches": [m for m in matches if issn in m["issns"]]}
        for match in matches
        for issn in match["issns"]
    }


async def _lookup_scopus(
    client: httpx.AsyncClient, name: str, issns: list[str], listed_issns: list[str], cache_dir: Path
) -> dict[str, Any]:
    """Return Scopus metrics by ISSN (cached per ISSN), or by exact title when no ISSN is known."""
    result: dict[str, Any] = {"list": "scopus", "status": "not_found", "matches": []}
    if not get_env("SCOPUS_API_KEY"):
        return {**result, "status": "unavailable", "message": "SCOPUS_API_KEY is not configured."}
    matched_by = "issn" if issns else "title"
    # Scopus often knows only one ISSN of a journal, so also try those from the ranking lists.
    candidates = list(dict.fromkeys([*issns, *listed_issns]))
    use_cache = _cache_enabled()
    cache_path = cache_dir / "journal_ranks_scopus.json"
    cache_entries: dict[str, dict[str, Any]] = dict((_read_cache(cache_path) or {}).get("entries") or {}) if use_cache else {}
    pending_updates: dict[str, dict[str, Any]] = {}
    stale_found: Optional[dict[str, Any]] = None
    now = time.time()
    try:
        for candidate in candidates:
            cached = cache_entries.get(candidate)
            if cached and cached.get("status") == "found" and stale_found is None:
                stale_found = cached
            if _scopus_cache_fresh(cached, now):
                if cached and cached.get("status") == "found":
                    return _with_scopus_meta(result, cached["matches"], matched_by, cached["fetched_at"])
                continue
            entries = await _scopus_entries(client, f"/issn/{candidate}", {})
            if entries:
                matches = [_scopus_match(entry, matched_by) for entry in entries]
                if use_cache:
                    pending_updates.update(_scopus_issn_updates(matches, now))
                    pending_updates[candidate] = {"status": "found", "fetched_at": now, "matches": matches}
                    _update_scopus_cache(cache_path, pending_updates, now)
                return _with_scopus_meta(result, matches, matched_by, now)
            if use_cache:
                pending_updates[candidate] = {"status": "not_found", "fetched_at": now, "matches": []}
        if use_cache and pending_updates:
            _update_scopus_cache(cache_path, pending_updates, now)
        if not candidates:
            title_key = f"title:{_name_key(name)}"
            cached = cache_entries.get(title_key)
            if cached and cached.get("status") == "found":
                stale_found = cached
            if _scopus_cache_fresh(cached, now):
                if cached and cached.get("status") == "found":
                    return _with_scopus_meta(result, cached["matches"], matched_by, cached["fetched_at"])
                return result
            entries = await _scopus_entries(client, "", {"title": name, "count": SCOPUS_TITLE_PAGE_SIZE})
            matches = [
                _scopus_match(entry, matched_by)
                for entry in entries
                if _name_key(entry.get("dc:title") or "") == _name_key(name)
            ]
            if not matches and len(entries) == SCOPUS_TITLE_PAGE_SIZE:
                return {**result, "status": "inconclusive", "message": "Too many similar titles; retry with the ISSN."}
            if matches:
                if use_cache:
                    updates = _scopus_issn_updates(matches, now)
                    updates[title_key] = {"status": "found", "fetched_at": now, "matches": matches}
                    _update_scopus_cache(cache_path, updates, now)
                return _with_scopus_meta(result, matches, matched_by, now)
            if use_cache:
                _update_scopus_cache(cache_path, {title_key: {"status": "not_found", "fetched_at": now, "matches": []}}, now)
    except (*_LOAD_ERRORS, TypeError, IndexError) as exc:
        if use_cache and pending_updates:
            _update_scopus_cache(cache_path, pending_updates, now)
        reason = f"{type(exc).__name__}: {exc}"
        if stale_found is not None:
            return {
                **_with_scopus_meta(result, stale_found["matches"], matched_by, stale_found["fetched_at"]),
                "stale_reason": reason,
            }
        return {**result, "status": "unavailable", "message": reason, "matches": []}
    return result


async def _load_and_query(
    client: httpx.AsyncClient, list_ids: list[str], cache_dir: Path, name: str, issns: list[str]
) -> list[dict[str, Any]]:
    loaded = dict(zip(list_ids, await asyncio.gather(*(_load_list(i, client, cache_dir) for i in list_ids))))
    loaded.update(_load_local_lists())
    results = [_list_result(list_id, data, issns, _name_key(name)) for list_id, data in loaded.items()]
    listed_issns = [i for result in results for match in result["matches"] for i in match["issns"]]
    return [*results, await _lookup_scopus(client, name, issns, listed_issns, cache_dir)]


def _list_result(list_id: str, data: dict[str, Any], issns: list[str], name_key: str) -> dict[str, Any]:
    if "error" in data:
        return {"list": list_id, "status": "unavailable", "message": data["error"], "matches": []}
    matches = _match(data["entries"], issns, name_key)
    result = {"list": list_id, "status": "found" if matches else "not_found", "matches": matches}
    result.update({key: data[key] for key in ("edition", "source_url", "source_file", "stale_reason", "note") if key in data})
    if "fetched_at" in data:
        result["fetched_on"] = time.strftime("%Y-%m-%d", time.gmtime(data["fetched_at"]))
    if list_id in _NOTES:
        result["note"] = _NOTES[list_id]
    return result


async def lookup_journal_rank(
    name: Optional[str] = None,
    issn: Optional[str] = None,
    *,
    issns: Optional[list[str]] = None,
    client: Optional[httpx.AsyncClient] = None,
    cache_dir: Optional[Path] = None,
) -> dict[str, Any]:
    """Look up a venue by ISSN(s) and/or exact title or acronym. Never guesses: no exact match means 'not_found'."""
    name_key = _name_key(name or "")
    raw_issns: list[str] = []
    if issn:
        raw_issns.append(issn)
    if issns:
        raw_issns.extend(issns)
    clean_issns: list[str] = []
    for raw in raw_issns:
        cleaned = normalize_issn(raw)
        if cleaned is None:
            return {"error": f"Invalid ISSN '{raw}'. Expected format: 1234-567X."}
        if cleaned not in clean_issns:
            clean_issns.append(cleaned)
    if not name_key and not clean_issns:
        return {"error": "Provide 'issn', 'issns', or 'name'."}

    # Conference rows carry no ISSN, so an ISSN-only query cannot match them.
    list_ids = [list_id for list_id in _FETCHERS if name_key or list_id != "core_conferences"]
    directory = cache_dir or Path.home() / ".cache" / "sitaka-research"
    if client is not None:
        results = await _load_and_query(client, list_ids, directory, name or "", clean_issns)
    else:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS, follow_redirects=True) as own_client:
            results = await _load_and_query(own_client, list_ids, directory, name or "", clean_issns)

    payload: dict[str, Any] = {
        "query": {"name": name, "issn": clean_issns[0] if clean_issns else None, "issns": clean_issns},
        "results": results,
    }
    if all(result["status"] == "unavailable" for result in results):
        payload["error"] = "No ranking source could be loaded."
    return payload
