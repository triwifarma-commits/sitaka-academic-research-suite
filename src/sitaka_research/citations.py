"""Deterministic, zero-hallucination citation formatters (APA 7th, Chicago 17th, BibTeX, RIS)."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from .models import PaperRecord

VALID_CITATION_STYLES = ("apa7", "chicago17", "bibtex", "ris")

_SUFFIXES = frozenset({"jr", "jr.", "sr", "sr.", "ii", "iii", "iv", "v", "phd", "md"})
_PARTICLES = frozenset(
    {"van", "von", "de", "del", "della", "der", "den", "da", "di", "du", "la", "le", "st", "st.", "ter", "ten"}
)
_ORG_KEYWORDS = frozenset(
    {
        "association",
        "center",
        "centre",
        "collaboration",
        "committee",
        "consortium",
        "council",
        "department",
        "foundation",
        "group",
        "institute",
        "ministry",
        "network",
        "organization",
        "organisation",
        "panel",
        "project",
        "society",
        "team",
        "university",
        "who",
        "ieee",
        "acm",
        "unesco",
        "unicef",
        "cdc",
        "nih",
        "fda",
    }
)
_TITLE_STOPWORDS = frozenset(
    {"a", "an", "the", "of", "in", "on", "for", "to", "and", "or", "with", "by", "from", "at", "as", "is", "are"}
)
_BIBTEX_ESCAPE_RE = re.compile(r"([&%$#_])")
_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_CHICAGO_MINOR = frozenset(
    {
        "a",
        "an",
        "the",
        "and",
        "but",
        "or",
        "for",
        "nor",
        "of",
        "in",
        "on",
        "at",
        "to",
        "by",
        "as",
        "with",
        "from",
        "through",
        "into",
        "onto",
        "over",
        "under",
    }
)


@dataclass(frozen=True)
class ParsedAuthor:
    """Normalized author representation for deterministic citation formatting."""

    raw: str
    family: str
    given: str = ""
    suffix: str = ""
    is_organization: bool = False

    def initials(self) -> str:
        """Return APA-style initials (e.g. 'J. K.' or 'J.-L.') from given names."""
        if not self.given:
            return ""
        parts: list[str] = []
        for token in self.given.split():
            if "-" in token:
                sub = [f"{seg[0].upper()}." for seg in token.split("-") if seg and seg[0].isalpha()]
                if sub:
                    parts.append("-".join(sub))
            else:
                cleaned = token.strip(".")
                if not cleaned:
                    continue
                if len(cleaned) <= 3 and cleaned.isupper() and token.endswith("."):
                    parts.append(token)
                elif len(cleaned) == 1 and cleaned.isalpha():
                    parts.append(f"{cleaned.upper()}.")
                elif len(cleaned) <= 3 and cleaned.isupper() and cleaned.isalpha():
                    parts.extend(f"{ch}." for ch in cleaned)
                elif cleaned[0].isalpha():
                    parts.append(f"{cleaned[0].upper()}.")
        return " ".join(parts)

    def apa_name(self) -> str:
        if self.is_organization or not self.given:
            return self.family
        inits = self.initials()
        if not inits:
            return self.family
        base = f"{self.family}, {inits}"
        return f"{base}, {self.suffix}" if self.suffix else base

    def chicago_name(self) -> str:
        if self.is_organization or not self.given:
            return self.family
        base = f"{self.given} {self.family}".strip()
        return f"{base} {self.suffix}".strip() if self.suffix else base

    def bibtex_name(self) -> str:
        if self.is_organization or not self.given:
            return "{" + self.family + "}"
        if self.suffix:
            return f"{self.family}, {self.suffix}, {self.given}"
        return f"{self.family}, {self.given}"

    def in_text_name(self) -> str:
        return self.family


def _looks_like_organization(raw: str) -> bool:
    tokens = [t.strip(".,;:()").lower() for t in raw.split() if t.strip(".,;:()")]
    if not tokens:
        return True
    if len(tokens) == 1:
        return True
    if any(tok in _ORG_KEYWORDS for tok in tokens):
        return True
    non_particle = [tok for tok in tokens if tok not in _PARTICLES]
    if len(non_particle) >= 5 and "," not in raw:
        return True
    return False


def parse_author_name(raw: str) -> ParsedAuthor:
    """Parse an author string into structured family/given/suffix components."""
    cleaned = " ".join(str(raw or "").strip().split())
    if not cleaned:
        return ParsedAuthor(raw="", family="Unknown", is_organization=True)

    if "," in cleaned:
        parts = [p.strip() for p in cleaned.split(",") if p.strip()]
        if len(parts) == 2:
            family, given = parts[0], parts[1]
            return ParsedAuthor(raw=cleaned, family=family, given=given, is_organization=False)
        if len(parts) >= 3:
            if parts[1].lower() in _SUFFIXES:
                return ParsedAuthor(raw=cleaned, family=parts[0], suffix=parts[1], given=parts[2], is_organization=False)
            return ParsedAuthor(raw=cleaned, family=parts[0], given=parts[1], suffix=parts[2], is_organization=False)

    if _looks_like_organization(cleaned):
        return ParsedAuthor(raw=cleaned, family=cleaned, is_organization=True)

    tokens = cleaned.split()
    suffix = ""
    if len(tokens) >= 3 and tokens[-1].rstrip(".").lower() in {s.rstrip(".") for s in _SUFFIXES}:
        suffix = tokens.pop()

    # Collect trailing surname plus any preceding noble/geographic particles (e.g., "van der Waals").
    family_tokens = [tokens.pop()]
    while len(tokens) >= 2 and tokens[-1].lower() in _PARTICLES:
        family_tokens.insert(0, tokens.pop())

    given = " ".join(tokens)
    family = " ".join(family_tokens)
    return ParsedAuthor(raw=cleaned, family=family, given=given, suffix=suffix, is_organization=False)


def _strip_terminal_punct(text: str) -> str:
    return text.rstrip().rstrip(".")


def _capitalize_after_colon(title: str) -> str:
    """Capitalize the first ASCII lowercase letter immediately following a colon (APA 7th)."""
    return re.sub(r"(:\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), title)


def _chicago_headline_case(title: str) -> str:
    """Apply conservative Chicago 17th headline capitalization, preserving existing caps."""
    parts = re.split(r"(:\s+|\s+)", title)
    word_indices = [i for i, p in enumerate(parts) if p.strip() and not p.startswith(":")]
    if not word_indices:
        return title
    first_idx, last_idx = word_indices[0], word_indices[-1]
    after_colon = False
    out: list[str] = []
    for i, tok in enumerate(parts):
        if ":" in tok:
            after_colon = True
            out.append(tok)
            continue
        if not tok.strip():
            out.append(tok)
            continue
        must_cap = (i == first_idx) or (i == last_idx) or after_colon
        if tok[0].islower() and tok[0].isascii() and (must_cap or tok.lower() not in _CHICAGO_MINOR):
            out.append(tok[0].upper() + tok[1:])
        else:
            out.append(tok)
        after_colon = False
    return "".join(out)


def _canonical_doi_url(record: PaperRecord) -> str | None:
    doi = record.normalized_doi()
    if doi:
        return f"https://doi.org/{doi}"
    return record.url or None


def _short_title(title: str, max_words: int = 4) -> str:
    cleaned = " ".join(title.split()).strip()
    if not cleaned:
        return "Untitled"
    colon_head = cleaned.split(":", 1)[0].strip()
    words = colon_head.split()
    if len(words) <= max_words:
        return colon_head
    return " ".join(words[:max_words])


def _ascii_slug(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text)
    ascii_only = norm.encode("ascii", "ignore").decode("ascii").lower()
    return _ALNUM_RE.sub("", ascii_only)


def _escape_bibtex(text: str) -> str:
    return _BIBTEX_ESCAPE_RE.sub(r"\\\1", text)


def _bibtex_entry_type(record: PaperRecord) -> str:
    ptype = (record.publication_type or "").strip().lower()
    if any(k in ptype for k in ("proceedings", "conference", "inproceedings")):
        return "inproceedings"
    if any(k in ptype for k in ("chapter", "book-section", "incollection")):
        return "incollection"
    if ptype in ("book", "monograph", "edited-book", "reference-book"):
        return "book"
    if any(k in ptype for k in ("dissertation", "thesis")):
        return "phdthesis"
    if any(k in ptype for k in ("preprint", "dataset", "software", "posted-content", "report")):
        return "misc"
    if any(k in ptype for k in ("article", "journal", "review")) or record.venue:
        return "article"
    return "misc"


def format_apa7(record: PaperRecord) -> dict[str, str]:
    """Generate zero-hallucination APA 7th reference and in-text citation strings."""
    parsed = [parse_author_name(a) for a in record.authors if str(a).strip()]
    year_str = str(record.year) if record.year is not None else "n.d."
    title = _capitalize_after_colon(_strip_terminal_punct(record.title) or "Untitled")

    if not parsed:
        author_ref = ""
        in_text = f'("{_short_title(title)}", {year_str})'
    elif len(parsed) == 1:
        author_ref = parsed[0].apa_name()
        in_text = f"({parsed[0].in_text_name()}, {year_str})"
    elif len(parsed) == 2:
        author_ref = f"{parsed[0].apa_name()}, & {parsed[1].apa_name()}"
        in_text = f"({parsed[0].in_text_name()} & {parsed[1].in_text_name()}, {year_str})"
    elif len(parsed) <= 20:
        head = ", ".join(a.apa_name() for a in parsed[:-1])
        author_ref = f"{head}, & {parsed[-1].apa_name()}"
        in_text = f"({parsed[0].in_text_name()} et al., {year_str})"
    else:
        head = ", ".join(a.apa_name() for a in parsed[:19])
        author_ref = f"{head}, ... {parsed[-1].apa_name()}"
        in_text = f"({parsed[0].in_text_name()} et al., {year_str})"

    parts: list[str] = []
    if author_ref:
        parts.append(f"{author_ref} ({year_str}).")
        parts.append(f"{title}.")
    else:
        parts.append(f"{title}. ({year_str}).")

    if record.venue:
        venue_seg = f"*{_strip_terminal_punct(record.venue)}*"
        vol_issue = ""
        if record.volume and record.issue:
            vol_issue = f"*{record.volume}*({record.issue})"
        elif record.volume:
            vol_issue = f"*{record.volume}*"
        elif record.issue:
            vol_issue = f"({record.issue})"

        detail_pieces = [venue_seg]
        if vol_issue:
            detail_pieces.append(vol_issue)
        if record.pages:
            detail_pieces.append(record.pages)
        parts.append(", ".join(detail_pieces) + ".")
    elif record.publisher:
        parts.append(f"{_strip_terminal_punct(record.publisher)}.")

    link = _canonical_doi_url(record)
    if link:
        parts.append(link)

    return {
        "reference": " ".join(parts),
        "in_text": in_text,
    }


def format_chicago17(record: PaperRecord) -> dict[str, str]:
    """Generate zero-hallucination Chicago 17th Notes-Bibliography full and short notes."""
    parsed = [parse_author_name(a) for a in record.authors if str(a).strip()]
    title = _chicago_headline_case(_strip_terminal_punct(record.title) or "Untitled")
    short_t = _short_title(title)

    if not parsed:
        author_full = ""
        author_short = ""
    elif len(parsed) == 1:
        author_full = parsed[0].chicago_name()
        author_short = parsed[0].in_text_name()
    elif len(parsed) == 2:
        author_full = f"{parsed[0].chicago_name()} and {parsed[1].chicago_name()}"
        author_short = f"{parsed[0].in_text_name()} and {parsed[1].in_text_name()}"
    elif len(parsed) == 3:
        author_full = f"{parsed[0].chicago_name()}, {parsed[1].chicago_name()}, and {parsed[2].chicago_name()}"
        author_short = f"{parsed[0].in_text_name()}, {parsed[1].in_text_name()}, and {parsed[2].in_text_name()}"
    else:
        author_full = f"{parsed[0].chicago_name()} et al."
        author_short = f"{parsed[0].in_text_name()} et al."

    segments: list[str] = []
    if author_full:
        segments.append(f'{author_full}, "{title},"')
    else:
        segments.append(f'"{title},"')

    pub_parts: list[str] = []
    if record.venue:
        venue_str = f"*{_strip_terminal_punct(record.venue)}*"
        if record.volume and record.issue:
            venue_str += f" {record.volume}, no. {record.issue}"
        elif record.volume:
            venue_str += f" {record.volume}"
        elif record.issue:
            venue_str += f" no. {record.issue}"
        pub_parts.append(venue_str)
    elif record.publisher:
        pub_parts.append(_strip_terminal_punct(record.publisher))

    if record.year is not None:
        pub_parts.append(f"({record.year})")

    pub_clause = " ".join(pub_parts)
    if pub_clause:
        if record.pages:
            pub_clause += f": {record.pages}"
        segments.append(pub_clause)
    elif record.pages:
        segments.append(record.pages)

    link = _canonical_doi_url(record)
    if link:
        full_note = " ".join(segments).rstrip(",") + f", {link}."
    else:
        full_note = " ".join(segments).rstrip(",") + "."

    short_note = f'{author_short}, "{short_t}."' if author_short else f'"{short_t}."'
    return {
        "full_note": full_note,
        "short_note": short_note,
    }


def format_bibtex(record: PaperRecord) -> str:
    """Generate a deterministic, zero-hallucination BibTeX entry."""
    parsed = [parse_author_name(a) for a in record.authors if str(a).strip()]
    entry_type = _bibtex_entry_type(record)

    surname = _ascii_slug(parsed[0].in_text_name()) if parsed else "anon"
    if not surname:
        surname = "anon"
    year_key = str(record.year) if record.year is not None else "nd"
    keyword = "work"
    for raw_word in re.findall(r"[A-Za-z0-9]+", record.title or ""):
        slug = _ascii_slug(raw_word)
        if slug and slug not in _TITLE_STOPWORDS:
            keyword = slug
            break
    citekey = f"{surname}{year_key}{keyword}"

    fields: list[tuple[str, str]] = []
    if parsed:
        fields.append(("author", " and ".join(_escape_bibtex(a.bibtex_name()) for a in parsed)))
    if record.title:
        fields.append(("title", "{" + _escape_bibtex(_strip_terminal_punct(record.title)) + "}"))
    if record.venue:
        venue_key = "booktitle" if entry_type in ("inproceedings", "incollection") else "journal"
        fields.append((venue_key, _escape_bibtex(_strip_terminal_punct(record.venue))))
    if record.year is not None:
        fields.append(("year", str(record.year)))
    if record.volume:
        fields.append(("volume", _escape_bibtex(record.volume)))
    if record.issue:
        fields.append(("number", _escape_bibtex(record.issue)))
    if record.pages:
        fields.append(("pages", _escape_bibtex(record.pages.replace("-", "--") if "--" not in record.pages else record.pages)))
    if record.publisher:
        fields.append(("publisher", _escape_bibtex(record.publisher)))
    if doi := record.normalized_doi():
        fields.append(("doi", doi))
    if arxiv_id := record.normalized_arxiv_id(strip_version=False):
        fields.append(("eprint", arxiv_id))
        fields.append(("archivePrefix", "arXiv"))
    if record.url:
        fields.append(("url", record.url))

    body = ",\n".join(f"  {k} = {{{v}}}" for k, v in fields)
    return f"@{entry_type}{{{citekey},\n{body}\n}}"


_RIS_TYPES = {
    "article": "JOUR",
    "inproceedings": "CPAPER",
    "incollection": "CHAP",
    "book": "BOOK",
    "phdthesis": "THES",
}


def format_ris(record: PaperRecord) -> str:
    """Generate a deterministic RIS record; fields absent upstream are omitted, never invented."""
    ptype = (record.publication_type or "").lower()
    ris_type = _RIS_TYPES.get(_bibtex_entry_type(record))
    if ris_type is None:
        ris_type = "DATA" if "dataset" in ptype else "RPRT" if "report" in ptype else "GEN"

    fields: list[tuple[str, object]] = [("TY", ris_type)]
    for author in record.authors:
        if str(author).strip():
            fields.append(("AU", parse_author_name(author).bibtex_name().strip("{}")))
    start_page, _, end_page = (record.pages or "").replace("\u2013", "-").replace("--", "-").partition("-")
    fields += [
        ("TI", record.title),
        ("T2", record.venue),
        ("PY", record.year),
        ("VL", record.volume),
        ("IS", record.issue),
        ("SP", start_page),
        ("EP", end_page),
        ("PB", record.publisher),
        ("DO", record.normalized_doi()),
        ("UR", record.url or _canonical_doi_url(record)),
    ]
    lines = [f"{tag}  - {' '.join(str(value).split())}" for tag, value in fields if value is not None and str(value).strip()]
    return "\n".join([*lines, "ER  - "])


def missing_bibliographic_fields(record: PaperRecord) -> list[str]:
    """List core bibliographic fields absent from upstream metadata (never fabricated)."""
    missing: list[str] = []
    if not record.authors:
        missing.append("authors")
    if record.year is None:
        missing.append("year")
    if not record.title:
        missing.append("title")
    if not record.venue:
        missing.append("venue")
    if not record.volume:
        missing.append("volume")
    if not record.issue:
        missing.append("issue")
    if not record.pages:
        missing.append("pages")
    if not record.normalized_doi():
        missing.append("doi")
    if not record.publisher:
        missing.append("publisher")
    return missing


def format_all_citations(
    record: PaperRecord, styles: Sequence[str] | None = None
) -> dict[str, Any]:
    """Format requested citation styles (default: apa7, chicago17, bibtex, ris) with missing-field audit."""
    chosen = list(VALID_CITATION_STYLES) if styles is None else [s.strip().lower() for s in styles if str(s).strip()]
    invalid = [s for s in chosen if s not in VALID_CITATION_STYLES]
    if invalid:
        raise ValueError(
            f"Unsupported citation style(s): {', '.join(invalid)}. Valid: {', '.join(VALID_CITATION_STYLES)}."
        )
    out: dict[str, Any] = {}
    if "apa7" in chosen:
        out["apa7"] = format_apa7(record)
    if "chicago17" in chosen:
        out["chicago17"] = format_chicago17(record)
    if "bibtex" in chosen:
        out["bibtex"] = format_bibtex(record)
    if "ris" in chosen:
        out["ris"] = format_ris(record)
    out["missing_fields"] = missing_bibliographic_fields(record)
    return out
