#!/usr/bin/env python3
"""
Skrypt CLI do scrapowania uchwał i zarządzeń z portali BIP.

Użycie:
    python scripts/bip_scrape.py https://bip.krakow.pl/
    python scripts/bip_scrape.py https://www.bip.gov.pl/subjects/   --subjects
    python scripts/bip_scrape.py https://bip.um.wroc.pl/ --limit 20 --delay 1.0
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.scrape.bip.docs import scrape_bip
from backend.scrape.bip.subjects import fetch_subjects


def main() -> None:
    parser = argparse.ArgumentParser(description="BIP scraper — uchwały i zarządzenia")
    parser.add_argument("url", help="URL strony BIP lub bip.gov.pl/subjects/")
    parser.add_argument("--subjects", action="store_true", help="Pobierz listę podmiotów z bip.gov.pl")
    parser.add_argument("--page", type=int, default=1, help="Numer strony (dla --subjects)")
    parser.add_argument("--limit", type=int, default=50, help="Max dokumentów na sekcję")
    parser.add_argument("--delay", type=float, default=0.5, help="Opóźnienie między żądaniami (s)")
    parser.add_argument("--out", help="Plik wyjściowy JSON (domyślnie: stdout)")
    args = parser.parse_args()

    if args.subjects:
        print(f"Pobieranie listy podmiotów ze spisu BIP (strona {args.page})...", file=sys.stderr)
        data = fetch_subjects(page=args.page)
        result = {"type": "subjects", "page": args.page, "count": len(data), "items": data}
    else:
        print(f"Scrapuję BIP: {args.url}", file=sys.stderr)
        result = scrape_bip(args.url, limit_per_section=args.limit, delay_sec=args.delay)
        print(
            f"Platforma: {result['platform']} | Sekcje: {len(result['sections'])} | Dokumenty: {result['total_docs']}",
            file=sys.stderr,
        )
        for sec in result["sections"]:
            n = len(sec["docs"])
            print(f"  [{sec['type']}] {sec['label']} → {n} dok.", file=sys.stderr)

    out_json = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(out_json, encoding="utf-8")
        print(f"Zapisano do: {args.out}", file=sys.stderr)
    else:
        print(out_json)


if __name__ == "__main__":
    main()
