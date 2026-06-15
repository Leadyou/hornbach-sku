"""Scraper uchwał i zarządzeń z portali BIP.

Obsługuje wzorce:
- MegaBIP (mbip.*, index.php?id=...)
- eSesja (esesja.pl)
- Dowolny BIP z linkami zawierającymi słowa kluczowe
"""
from __future__ import annotations

import re
import time
from datetime import date
from typing import Optional
from urllib.parse import urljoin, urlparse

from backend.scrape.bip.fetch import absolute_url, fetch_bip

# --- słowa kluczowe ---

_DOC_KEYWORDS = re.compile(
    r"\b(uchwa(?:ł|l)[ay]?|zarz[aą]dzeni[ae]|zarz[aą]dzenia|akt(?:y)?\s+prawa|stanowiska?)\b",
    re.IGNORECASE,
)

_STRIP_TAGS = re.compile(r"<[^>]+>")
_WHITESPACE = re.compile(r"\s+")


def _strip(html: str) -> str:
    return _WHITESPACE.sub(" ", _STRIP_TAGS.sub("", html)).strip()


# --- wykrywanie platformy ---

_MEGABIP_RE = re.compile(r"(megabip|mbip\.)", re.IGNORECASE)
_ESESJA_RE = re.compile(r"esesja\.pl", re.IGNORECASE)


def detect_platform(html: str, url: str) -> str:
    if _MEGABIP_RE.search(html) or _MEGABIP_RE.search(url):
        return "megabip"
    if _ESESJA_RE.search(html) or _ESESJA_RE.search(url):
        return "esesja"
    return "generic"


# --- wyszukiwanie sekcji dokumentów ---

_NAV_LINK_RE = re.compile(
    r'<a\s[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
    re.DOTALL | re.IGNORECASE,
)
_DOC_SECTION_PATTERNS = re.compile(
    r"uchwa[łl]|zarz[aą]dzeni|stanowisk|akt[ay]\s+praw|uchwal",
    re.IGNORECASE,
)


def find_doc_sections(html: str, base_url: str) -> list[dict]:
    """Szuka linków nawigacyjnych prowadzących do uchwał / zarządzeń."""
    found: list[dict] = []
    seen: set[str] = set()
    for m in _NAV_LINK_RE.finditer(html):
        href = m.group(1).strip()
        label = _strip(m.group(2))
        if not _DOC_SECTION_PATTERNS.search(label):
            continue
        abs_url = absolute_url(base_url, href)
        if abs_url in seen:
            continue
        seen.add(abs_url)
        doc_type = "uchwała" if re.search(r"uchwa", label, re.IGNORECASE) else "zarządzenie"
        found.append({"url": abs_url, "label": label, "type": doc_type})
    return found


# --- parsowanie listy dokumentów ---

_TABLE_ROW_RE = re.compile(r"<tr[^>]*>(.*?)</tr>", re.DOTALL | re.IGNORECASE)
_TD_RE = re.compile(r"<t[dh][^>]*>(.*?)</t[dh]>", re.DOTALL | re.IGNORECASE)
_DOC_LINK_RE = re.compile(
    r'<a\s[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
    re.DOTALL | re.IGNORECASE,
)
_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2}|\d{2}\.\d{2}\.\d{4})\b")
_NUMBER_RE = re.compile(r"\b(Nr\.?\s*\S+|\d+/\d{4}|[IVXLC]+/\d+/\d{4})\b")


def _parse_date(text: str) -> Optional[str]:
    m = _DATE_RE.search(text)
    if not m:
        return None
    raw = m.group(1)
    if "." in raw:
        parts = raw.split(".")
        if len(parts) == 3:
            return f"{parts[2]}-{parts[1]}-{parts[0]}"
    return raw


def _parse_table_rows(html: str, section_url: str, doc_type: str) -> list[dict]:
    docs: list[dict] = []
    for row_m in _TABLE_ROW_RE.finditer(html):
        row_html = row_m.group(1)
        cells = [_strip(c.group(1)) for c in _TD_RE.finditer(row_html)]
        if len(cells) < 2:
            continue
        full_text = " | ".join(cells)
        if not _DOC_SECTION_PATTERNS.search(full_text) and not any(
            re.search(r"\d", c) for c in cells
        ):
            continue
        link_m = _DOC_LINK_RE.search(row_html)
        link_url: Optional[str] = None
        link_label: Optional[str] = None
        if link_m:
            link_url = absolute_url(section_url, link_m.group(1))
            link_label = _strip(link_m.group(2))

        date_val = _parse_date(full_text)
        num_m = _NUMBER_RE.search(full_text)
        number = num_m.group(0) if num_m else None

        title = link_label or cells[0] if cells else None

        if title and len(title) > 3:
            docs.append(
                {
                    "type": doc_type,
                    "title": title,
                    "number": number,
                    "date": date_val,
                    "doc_url": link_url,
                    "source_url": section_url,
                }
            )
    return docs


def _parse_list_items(html: str, section_url: str, doc_type: str) -> list[dict]:
    """Fallback: parsuj linki w listach <ul>/<ol> gdy brak tabeli."""
    docs: list[dict] = []
    seen: set[str] = set()
    for m in _DOC_LINK_RE.finditer(html):
        href = m.group(1).strip()
        label = _strip(m.group(2))
        if len(label) < 5:
            continue
        if not _DOC_SECTION_PATTERNS.search(label) and not _DATE_RE.search(label):
            continue
        abs_url = absolute_url(section_url, href)
        if abs_url in seen:
            continue
        seen.add(abs_url)
        date_val = _parse_date(label)
        num_m = _NUMBER_RE.search(label)
        docs.append(
            {
                "type": doc_type,
                "title": label,
                "number": num_m.group(0) if num_m else None,
                "date": date_val,
                "doc_url": abs_url,
                "source_url": section_url,
            }
        )
    return docs


def fetch_docs_from_section(
    section_url: str,
    doc_type: str = "dokument",
    limit: int = 100,
) -> list[dict]:
    """Pobiera listę dokumentów z podanej sekcji BIP."""
    html, final_url = fetch_bip(section_url)
    docs = _parse_table_rows(html, final_url, doc_type)
    if not docs:
        docs = _parse_list_items(html, final_url, doc_type)
    return docs[:limit]


def scrape_bip(
    bip_url: str,
    limit_per_section: int = 50,
    delay_sec: float = 0.5,
) -> dict:
    """
    Główna funkcja: wchodzi na stronę BIP, szuka sekcji uchwał/zarządzeń,
    pobiera listę dokumentów z każdej sekcji.

    Zwraca:
    {
        "bip_url": str,
        "platform": str,
        "sections": [{"url", "label", "type", "docs": [...]}],
        "total_docs": int,
    }
    """
    html, final_url = fetch_bip(bip_url)
    platform = detect_platform(html, final_url)
    sections = find_doc_sections(html, final_url)

    result_sections: list[dict] = []
    for section in sections:
        if delay_sec > 0:
            time.sleep(delay_sec)
        try:
            docs = fetch_docs_from_section(
                section["url"],
                doc_type=section["type"],
                limit=limit_per_section,
            )
        except Exception as exc:
            docs = []
            section["error"] = str(exc)
        result_sections.append({**section, "docs": docs})

    total = sum(len(s["docs"]) for s in result_sections)
    return {
        "bip_url": final_url,
        "platform": platform,
        "sections": result_sections,
        "total_docs": total,
    }
