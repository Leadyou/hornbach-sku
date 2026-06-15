"""Pobiera listę podmiotów (instytucji) ze spisu bip.gov.pl/subjects/."""
from __future__ import annotations

import re
import time
from typing import Optional

from backend.scrape.bip.fetch import BIP_GOV_URL, absolute_url, fetch_bip

# --- parsowanie HTML bip.gov.pl ---

_CATEGORY_RE = re.compile(
    r'<h[2-4][^>]*class=["\'][^"\']*category[^"\']*["\'][^>]*>(.*?)</h[2-4]>',
    re.DOTALL | re.IGNORECASE,
)
_LINK_RE = re.compile(
    r'<a\s[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
    re.DOTALL | re.IGNORECASE,
)
_SUBJECT_SECTION_RE = re.compile(
    r'<li[^>]*>\s*<a\s[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
    re.DOTALL | re.IGNORECASE,
)
_STRIP_TAGS_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")
_NEXT_PAGE_RE = re.compile(
    r'<a[^>]*href=["\']([^"\']*(?:page|strona|offset)[^"\']*)["\'][^>]*>[^<]*(?:następna|dalej|next|\d+)[^<]*</a>',
    re.IGNORECASE | re.DOTALL,
)
_SUBJECT_URL_RE = re.compile(
    r'href=["\']([^"\']*(?:/subject/|/podmiot/|/unit/)\d+[^"\']*)["\']',
    re.IGNORECASE,
)
_BIP_LINK_RE = re.compile(
    r'href=["\'](https?://[^"\']+bip[^"\']+)["\']',
    re.IGNORECASE,
)


def _strip(html: str) -> str:
    return _WHITESPACE_RE.sub(" ", _STRIP_TAGS_RE.sub("", html)).strip()


def _parse_subjects_from_html(html: str, base_url: str) -> list[dict]:
    """Wyciąga listę podmiotów z HTML strony bip.gov.pl/subjects/."""
    results: list[dict] = []
    seen: set[str] = set()

    # próba 1: linki /subject/ID
    for m in _SUBJECT_URL_RE.finditer(html):
        href = m.group(1)
        url = absolute_url(base_url, href)
        if url in seen:
            continue
        seen.add(url)
        results.append({"url": url, "name": None, "bip_url": None, "category": None})

    # próba 2: linki do bip.* z HTML
    for m in _BIP_LINK_RE.finditer(html):
        url = m.group(1)
        if url in seen:
            continue
        seen.add(url)
        results.append({"url": None, "name": None, "bip_url": url, "category": None})

    # wyciągnij nazwy dla linków typu /subject/
    for m in _LINK_RE.finditer(html):
        href = m.group(1)
        text = _strip(m.group(2))
        if not text:
            continue
        abs_href = absolute_url(base_url, href)
        for r in results:
            if r["url"] == abs_href and not r["name"]:
                r["name"] = text

    return [r for r in results if r.get("url") or r.get("bip_url")]


def fetch_subjects(
    page: int = 1,
    category: Optional[str] = None,
    delay_sec: float = 0.5,
) -> list[dict]:
    """
    Pobiera listę instytucji z bip.gov.pl/subjects/ (z opcjonalnym filtrem kategorii).
    Zwraca listę słowników: {url, name, bip_url, category}.
    """
    base = f"{BIP_GOV_URL}/subjects/"
    params = []
    if page > 1:
        params.append(f"page={page}")
    if category:
        params.append(f"category={category}")
    url = base + ("?" + "&".join(params) if params else "")
    html, final_url = fetch_bip(url, validate=False)
    return _parse_subjects_from_html(html, final_url)


def fetch_subject_bip_url(subject_page_url: str, delay_sec: float = 0.5) -> Optional[str]:
    """
    Wchodzi na stronę podmiotu (np. bip.gov.pl/subject/42) i zwraca URL jego BIP-u.
    """
    html, final_url = fetch_bip(subject_page_url, validate=False)
    # szukaj linku "Przejdź do BIP" lub zewnętrznego bip.*
    m = re.search(
        r'href=["\'](https?://[^"\']+)["\'][^>]*>[^<]*(?:Przejdź|BIP|biuletyn)[^<]*',
        html,
        re.IGNORECASE | re.DOTALL,
    )
    if m:
        return m.group(1)
    m2 = _BIP_LINK_RE.search(html)
    if m2:
        return m2.group(1)
    return None
