"""Discover authentic PBS Weekly SPI and Punjab DOI price publication links."""

from __future__ import annotations

import re
import sys
from urllib.parse import urljoin

import httpx

ALLOWED_URLS = [
    "https://www.pbs.gov.pk/robots.txt",
    "https://www.pbs.gov.pk/price-statistics/",
    "https://www.pbs.gov.pk/content/weekly-sensitive-price-indicator-spi",
    "https://doi.punjab.gov.pk/robots.txt",
    "https://doi.punjab.gov.pk/prices",
]

HREF_RE = re.compile(r'href=["\']([^"\']+)["\']', re.IGNORECASE)
KEYWORDS = ("spi", "annex", "price", ".xlsx", ".xls", ".pdf", ".csv")


def main() -> None:
    headers = {
        "User-Agent": "Rashan360-AI/0.1 (Pakistan public open-data research; polite single-request audit)"
    }
    with httpx.Client(timeout=25.0, follow_redirects=True, headers=headers) as client:
        for url in ALLOWED_URLS:
            print(f"\n=== {url} ===")
            try:
                resp = client.get(url)
                print(
                    f"STATUS={resp.status_code} CT={resp.headers.get('content-type')} "
                    f"FINAL_URL={resp.url} LEN={len(resp.text)}"
                )
                if url.endswith("robots.txt"):
                    print(resp.text[:800])
                    continue
                matches: list[str] = []
                for raw_href in HREF_RE.findall(resp.text):
                    low = raw_href.lower()
                    if any(k in low for k in KEYWORDS):
                        full = urljoin(str(resp.url), raw_href)
                        if full not in matches:
                            matches.append(full)
                print(f"MATCHED LINKS ({len(matches)} total, showing first 30):")
                for link in matches[:30]:
                    print(f"  {link}")
            except Exception as exc:
                print(f"ERROR: {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
