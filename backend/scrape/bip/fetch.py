"""HTTP fetcher dla portali BIP — polskie nagłówki przeglądarki, śledzenie przekierowań."""
from __future__ import annotations

import re
from typing import Optional
from urllib.parse import urljoin, urlparse

import httpx

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
_HEADERS = {
    "User-Agent": _UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pl-PL,pl;q=0.9,en;q=0.7",
    "Accept-Encoding": "gzip, deflate, br",
    "DNT": "1",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
}
_MAX_BYTES = 5_000_000
_BIP_DOMAINS_RE = re.compile(
    r"^(www\.)?bip\.",
    re.IGNORECASE,
)

BIP_GOV_URL = "https://www.bip.gov.pl"


def _validate_bip_url(url: str) -> None:
    p = urlparse(url.strip())
    if p.scheme.lower() not in ("https", "http"):
        raise ValueError(f"Oczekiwano URL http(s)://: {url!r}")
    host = (p.hostname or "").lower()
    if not host:
        raise ValueError("Brak hosta w URL.")
    if host == "www.bip.gov.pl" or host == "bip.gov.pl":
        return
    if _BIP_DOMAINS_RE.match(host):
        return
    if ".bip." in host or host.endswith(".bip.pl") or "bip" in host:
        return
    raise ValueError(
        f"Host '{host}' nie wyglada jak portal BIP. "
        "Dozwolone sa domeny z 'bip' w nazwie lub bip.gov.pl."
    )


def fetch_bip(url: str, timeout: float = 30.0, validate: bool = True) -> tuple[str, str]:
    """Pobiera stronę BIP. Zwraca (html, final_url)."""
    if validate:
        _validate_bip_url(url)
    with httpx.Client(follow_redirects=True, timeout=timeout, verify=False) as client:
        r = client.get(url.strip(), headers=_HEADERS)
        r.raise_for_status()
        final_url = str(r.url)
        raw = r.content
        if len(raw) > _MAX_BYTES:
            raise ValueError(f"Strona przekracza limit {_MAX_BYTES} bajtów ({url}).")
        enc = r.encoding or _guess_encoding(r.content) or "utf-8"
        html = raw.decode(enc, errors="replace")
        return html, final_url


def _guess_encoding(content: bytes) -> Optional[str]:
    snip = content[:4096].lower()
    m = re.search(rb'charset=["\']?([a-z0-9_-]+)', snip)
    if m:
        return m.group(1).decode("ascii", errors="replace")
    if b"windows-1250" in snip or b"iso-8859-2" in snip:
        return "windows-1250"
    return None


def absolute_url(base: str, href: str) -> str:
    return urljoin(base, href)
