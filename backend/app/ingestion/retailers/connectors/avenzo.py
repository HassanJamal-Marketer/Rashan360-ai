"""Authentic Class C connector for Avenzo (https://www.getavenzo.com) — Lahore delivery grocery catalogue."""

from __future__ import annotations

import ipaddress
import json
import re
import time
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlparse

import httpx

from app.ingestion.downloader import DownloadSecurityError
from app.ingestion.retailers.base import (
    RETAILER_APPROVED_DOMAINS,
    RawRetailRecord,
    RetailerConnector,
    RetailerCoverage,
)

AVENZO_SITEMAP_URL = "https://www.getavenzo.com/sitemap.xml"
AVENZO_MAX_RESPONSE_BYTES = 5 * 1024 * 1024  # 5 MB
LD_JSON_RE = re.compile(
    r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)

# Curated grocery staple keywords to target genuine household staples from Avenzo's sitemap
# without crawling personal care, foil, or non-food items
STAPLE_URL_KEYWORDS = (
    "dalda",
    "mezan",
    "sufi",
    "habib",
    "kashmir",
    "seasons",
    "eva-cooking",
    "cooking-oil",
    "banaspti",
    "banaspati",
    "ghee",
    "sugar",
    "atta",
    "aata",
    "flour",
    "basmati",
    "rice",
    "olper",
    "milk-pak",
    "milkpak",
    "nurpur-milk",
    "tapal",
    "lipton",
    "vital-tea",
    "brook-bond",
    "daal",
    "dal-",
    "masoor",
    "moong",
    "chana",
    "eggs",
    "egg-",
)

EXCLUDE_URL_KEYWORDS = (
    "shower",
    "shampoo",
    "conditioner",
    "lotion",
    "soap",
    "hair",
    "baby",
    "olive",
    "coconut",
    "almond",
    "massage",
    "face",
    "cream",
    "gel",
    "foil",
    "toilet",
    "tissue",
    "noodle",
    "pasta",
    "yogurt",
    "butter",
    "cheese",
    "condensed",
    "powder",
    "whitener",
    "nido",
    "everyday",
    "green-tea",
    "ice-tea",
    "jam",
    "masala",
    "biscuit",
    "cookie",
    "chocolate",
    "candy",
    "cake",
    "rusk",
)


def validate_retailer_url(url: str) -> str:
    """Enforce HTTPS, approved retailer domain allowlist, and block localhost/IP SSRF."""
    parsed = urlparse(url.strip())
    if parsed.scheme != "https":
        raise DownloadSecurityError(f"Only HTTPS URLs are permitted (got '{parsed.scheme}').")
    hostname = (parsed.hostname or "").lower()
    if not hostname or hostname in {"localhost", "127.0.0.1", "::1"}:
        raise DownloadSecurityError("Localhost destinations are forbidden.")
    try:
        ipaddress.ip_address(hostname)
        raise DownloadSecurityError("Direct IP address URLs are forbidden.")
    except ValueError:
        pass
    if hostname not in RETAILER_APPROVED_DOMAINS:
        raise DownloadSecurityError(
            f"Domain '{hostname}' is not in the approved retailer allowlist."
        )
    # Respect robots.txt disallow rules
    for disallowed in ("/account", "/cart", "/checkout", "/api/"):
        if parsed.path.lower().startswith(disallowed):
            raise DownloadSecurityError(f"Path '{parsed.path}' is disallowed by robots.txt.")
    return url.strip()


def parse_avenzo_product_html(
    html: str,
    page_url: str,
    *,
    observation_date: date | None = None,
) -> RawRetailRecord | None:
    """Deterministically extract a RawRetailRecord from Avenzo schema.org/Product JSON-LD."""
    obs_date = observation_date or date.today()
    for match in LD_JSON_RE.finditer(html):
        raw_json = match.group(1).strip()
        try:
            payload = json.loads(raw_json)
        except json.JSONDecodeError:
            continue
        nodes = payload if isinstance(payload, list) else [payload]
        for node in nodes:
            if not isinstance(node, dict) or node.get("@type") != "Product":
                continue
            name = str(node.get("name") or "").strip()
            sku = str(node.get("sku") or "").strip()
            if not name or not sku:
                continue

            offers = node.get("offers")
            if isinstance(offers, list):
                offers = offers[0] if offers else {}
            if not isinstance(offers, dict):
                continue

            price_raw = offers.get("price")
            if price_raw is None:
                continue
            try:
                price_pkr = Decimal(str(price_raw))
            except InvalidOperation:
                continue

            currency = str(offers.get("priceCurrency") or "PKR").upper()
            avail_raw = str(offers.get("availability") or "")
            if "InStock" in avail_raw:
                availability = "available"
            elif "OutOfStock" in avail_raw:
                availability = "unavailable"
            else:
                availability = "unknown"

            area = offers.get("areaServed")
            city_name = "Lahore"
            location_scope = "DELIVERY_AREA_VERIFIED"
            if isinstance(area, dict) and area.get("name"):
                city_name = str(area["name"]).strip()
            else:
                location_scope = "LOCATION_UNKNOWN"

            brand_obj = node.get("brand")
            brand_name: str | None = None
            if isinstance(brand_obj, dict) and brand_obj.get("name"):
                brand_name = str(brand_obj["name"]).strip()
            elif isinstance(brand_obj, str) and brand_obj.strip():
                brand_name = brand_obj.strip()

            category_hint = str(node.get("category") or "").strip() or None
            product_url = str(node.get("url") or page_url).strip()

            return RawRetailRecord(
                retailer_name="Avenzo",
                retailer_product_id=sku,
                original_product_name=name,
                city=city_name,
                location_scope=location_scope,
                advertised_price_pkr=price_pkr,
                observation_date=obs_date,
                currency=currency,
                store_name="Avenzo Lahore Delivery",
                brand=brand_name,
                category_hint=category_hint,
                availability=availability,
                product_url=product_url,
                source_document_reference=product_url,
                verification_status="retailer_advertised",
            )
    return None


class AvenzoConnector(RetailerConnector):
    """Class C connector for Avenzo Lahore online grocery storefront."""

    connector_id = "avenzo_lahore"
    retailer_id = "retailer_avenzo"
    retailer_name = "Avenzo"
    data_source_id = "retailer_avenzo"
    parser_version = "avenzo_jsonld_v1"
    access_class = "C"

    def __init__(
        self,
        *,
        timeout_seconds: float = 15.0,
        rate_limit_delay_seconds: float = 0.6,
        max_response_bytes: int = AVENZO_MAX_RESPONSE_BYTES,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self.rate_limit_delay_seconds = rate_limit_delay_seconds
        self.max_response_bytes = max_response_bytes
        self._transport = transport

    def get_coverage(self) -> RetailerCoverage:
        return RetailerCoverage(
            retailer_id=self.retailer_id,
            retailer_name=self.retailer_name,
            access_class=self.access_class,
            supported_cities=("lahore",),
            location_scope="DELIVERY_AREA_VERIFIED",
            supported_catalogue_types=("sitemap_jsonld_product_pages",),
            access_policy_summary=(
                "Public robots.txt explicitly allows '/'; polite bounded fetch of /sitemap.xml "
                "and public /products/* JSON-LD only; never touches /api/, /cart, /checkout."
            ),
        )

    def _safe_get(self, client: httpx.Client, url: str, expected_types: tuple[str, ...]) -> tuple[str, bytes]:
        current_url = validate_retailer_url(url)
        for _hop in range(4):
            resp = client.get(current_url)
            if resp.status_code in {301, 302, 303, 307, 308}:
                loc = resp.headers.get("location")
                if not loc:
                    raise DownloadSecurityError("Redirect without Location header.")
                current_url = validate_retailer_url(loc)
                continue
            break
        else:
            raise DownloadSecurityError("Too many redirects.")

        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code} fetching {current_url}")

        ct = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
        if ct and not any(ct.startswith(t) for t in expected_types):
            raise DownloadSecurityError(f"Unexpected content-type '{ct}' for {current_url}")

        raw = resp.content
        if len(raw) == 0:
            raise DownloadSecurityError(f"Empty response from {current_url}")
        if len(raw) > self.max_response_bytes:
            raise DownloadSecurityError(
                f"Response exceeded max allowed {self.max_response_bytes} bytes."
            )
        return current_url, raw

    def discover_catalogue(self, max_items: int = 35) -> list[str]:
        headers = {"User-Agent": "Rashan360-AI/0.1 (Pakistan consumer price research; polite client)"}
        with httpx.Client(
            timeout=self.timeout_seconds,
            follow_redirects=False,
            headers=headers,
            transport=self._transport,
        ) as client:
            _, raw = self._safe_get(
                client, AVENZO_SITEMAP_URL, ("application/xml", "text/xml", "text/plain")
            )
        xml = raw.decode("utf-8", errors="replace")
        locs = re.findall(r"<loc>(.*?)</loc>", xml)
        candidates: list[str] = []
        for u in locs:
            low = u.lower()
            if "/products/" not in low:
                continue
            if any(ex in low for ex in EXCLUDE_URL_KEYWORDS):
                continue
            if any(kw in low for kw in STAPLE_URL_KEYWORDS):
                candidates.append(u.strip())
            if len(candidates) >= max_items:
                break
        return candidates

    def fetch_and_parse(
        self,
        urls: list[str] | None = None,
        max_items: int = 35,
        *,
        observation_date: date | None = None,
    ) -> tuple[list[RawRetailRecord], str, bytes]:
        target_urls = urls if urls is not None else self.discover_catalogue(max_items=max_items)
        target_urls = target_urls[:max_items]
        headers = {"User-Agent": "Rashan360-AI/0.1 (Pakistan consumer price research; polite client)"}
        records: list[RawRetailRecord] = []
        snapshot_manifest: list[dict[str, Any]] = []

        with httpx.Client(
            timeout=self.timeout_seconds,
            follow_redirects=False,
            headers=headers,
            transport=self._transport,
        ) as client:
            for idx, url in enumerate(target_urls):
                if idx > 0 and self.rate_limit_delay_seconds > 0:
                    time.sleep(self.rate_limit_delay_seconds)
                try:
                    final_url, raw_bytes = self._safe_get(client, url, ("text/html",))
                except DownloadSecurityError:
                    raise
                except Exception:
                    continue
                html = raw_bytes.decode("utf-8", errors="replace")
                rec = parse_avenzo_product_html(html, final_url, observation_date=observation_date)
                if rec is not None:
                    records.append(rec)
                    snapshot_manifest.append(
                        {
                            "sku": rec.retailer_product_id,
                            "name": rec.original_product_name,
                            "price_pkr": str(rec.advertised_price_pkr),
                            "url": rec.product_url,
                        }
                    )

        manifest_bytes = json.dumps(
            {
                "connector": self.connector_id,
                "parser_version": self.parser_version,
                "observation_date": (observation_date or date.today()).isoformat(),
                "item_count": len(snapshot_manifest),
                "items": snapshot_manifest,
            },
            sort_keys=True,
            ensure_ascii=False,
        ).encode("utf-8")
        return records, AVENZO_SITEMAP_URL, manifest_bytes
