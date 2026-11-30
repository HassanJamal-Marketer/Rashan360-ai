# Rashan360 AI — Phase 5 Retailer Source Discovery & Feasibility Audit

> **Audit Date**: 2026-11-30  
> **Scope**: Pakistan grocery retailers (Lahore pilot priority). All probes used polite, bounded, read-only HTTP `GET` requests with explicit `User-Agent` identification and zero CAPTCHA/anti-bot evasion.

## Classification Rubric
- **Class A**: Authorized structured API.
- **Class B**: Authorized downloadable catalogue or feed.
- **Class C**: Permitted public product-page extraction (`robots.txt` allows, structured `schema.org/Product` JSON-LD).
- **Class D**: Authorized manual catalogue or offer import.
- **Class E**: Restricted or unsuitable for automated integration.

---

## Executive Summary & MVP Selection

| Retailer | Official URL | Classification | Verified Coverage | Recommended MVP Method |
| :--- | :--- | :---: | :--- | :--- |
| **Avenzo** | https://www.getavenzo.com | **Class C** | Lahore (`DELIVERY_AREA_VERIFIED`) | **Selected Primary Live Connector** (`sitemap.xml` + `schema.org/Product` JSON-LD, bounded polite fetch) |
| **METRO Pakistan** | https://www.metro.pk | **Class D** | Lahore physical branches verified (`Airport`, `Model Town`, `Thokar`, `Ravi`) | Directory verified + **Authorized Manual Catalogue Import** |
| **Al-Fatah** | https://alfatah.pk | **Class D / E** | Lahore physical branches & national online storefront | Respect `429` rate limit on collections; **Authorized Manual Catalogue Import** (future UCP/MCP evaluation) |
| **Carrefour Pakistan** | https://www.carrefour.pk | **Class D / E** | Major Pakistani cities (branch-scoped online) | Respect `robots.txt` restrictions (`GPTBot` disallowed, pagination disallowed); **Authorized Manual Catalogue Import** |

---

## Detailed Retailer Audits

### 1. Avenzo (`https://www.getavenzo.com`) — **SELECTED MVP CONNECTOR (Class C)**
- **Official URL**: `https://www.getavenzo.com/`
- **Verified Catalogue Discovery**: `https://www.getavenzo.com/sitemap.xml` (`200 OK`, 1,334 URLs including 1,056 `/products/*` pages and categories `/categories/grocery-staples`, `/categories/dairy-eggs-chilled`, `/categories/tea-coffee`).
- **Robots & Access Policy**: `https://www.getavenzo.com/robots.txt` (`200 OK`) explicitly specifies `Allow: /` for `*` as well as `OAI-SearchBot`, `GPTBot`, `Claude-SearchBot`, `ClaudeBot`, `Bingbot`, and `Google-Extended`. Disallows `/account`, `/cart`, `/checkout`, `/api/`, and query-parameter filter URLs. Rashan360 strictly honors all disallow rules and never touches `/api/`.
- **Actual Data Format**: Clean `application/ld+json` (`schema.org/Product` + `Offer`) embedded in public `/products/<slug>` HTML pages.
- **Verified Product & Price Fields**:
  - `sku` (e.g., `SKU-00103`), `name` (e.g., `Mezan Banaspti Ghee 1kg`), `brand.name` (`Mezan`), `category` (`Grocery & Staples`), `url`
  - `offers.price` (numeric PKR), `offers.priceCurrency` (`PKR`), `offers.availability` (`https://schema.org/InStock` / `OutOfStock`), `offers.areaServed` (`{"@type": "City", "name": "Lahore"}`)
- **Delivery & Location Scope**: Verified from `/about` and `/help/qa`: *"Avenzo delivers across Lahore. Delivery is free in DHA Phase 6, DHA Phase 8 and within 5 km of our store, on any order size. FREE delivery anywhere in Lahore on Rs. 3,000+."* Scoped strictly as **`DELIVERY_AREA_VERIFIED`** for **Lahore** (`lahore`). Never silently mapped to Sargodha or other cities.
- **Limitations**: Promotional regular-vs-sale pricing is not always split in JSON-LD (so regular price is left `null` unless explicitly published); delivery fee outside free zones is checkout-dependent and therefore stored as unknown rather than zero.
- **Integration Complexity**: Low — deterministic JSON-LD parser with conservative rate limit (≥1 req/sec), bounded batch size, and content-hash deduplication.

### 2. METRO Pakistan (`https://www.metro.pk`) — **Class D (Manual Import + Verified Directory)**
- **Official URL**: `https://www.metro.pk/`
- **Verified Store Directory**: `https://www.metro.pk/stores` (`200 OK`) publicly lists 4 Lahore physical branches: **Airport Store**, **Model Town Store**, **Thokar Store**, and **Ravi Store**.
- **Robots & Access Policy**: `https://www.metro.pk/robots.txt` (`200 OK`) allows `/` and `/stores`, disallowing search/no-results routes. However, `metro.pk` is primarily a corporate/store-locator portal (`sitemap.xml` lists 498 informational/store pages rather than an itemized public grocery price feed).
- **Recommended Method**: Store directory seeded with verified Lahore physical branches (`BRANCH_VERIFIED`); retail prices imported only via **Authorized Manual Catalogue Import** with dated documentary evidence.

### 3. Al-Fatah (`https://alfatah.pk`) — **Class D / E (Rate-Limited / Manual Import)**
- **Official URL**: `https://alfatah.pk/`
- **Robots & Access Policy**: `https://alfatah.pk/robots.txt` (`200 OK`) indicates a Shopify storefront with `/.well-known/ucp` (`https://alfatah-pk.myshopify.com/api/ucp/mcp`) and `/agents.md`. However, direct HTTP requests to `/collections/grocery` and `/collections/.../products.json` immediately returned **HTTP 429 (Too Many Requests)**.
- **Store Directory**: `https://alfatah.pk/pages/store-locator` (`200 OK`).
- **Recommended Method**: Strictly respect HTTP 429 rate limits (never evade or retry-hammer). Classify as **Class D** for MVP via **Authorized Manual Catalogue Import**; evaluate authenticated UCP integration only if formally authorized in a later phase.

### 4. Carrefour Pakistan (`https://www.carrefour.pk`) — **Class D / E (Restricted / Manual Import)**
- **Official URL**: `https://www.carrefour.pk/mafpak/en`
- **Robots & Access Policy**: `https://www.carrefour.pk/robots.txt` (`200 OK`) explicitly sets `User-agent: GPTBot / Disallow: /` and disallows pagination (`*?currentPage=*`), search URLs, and query filters. Category pages (`/mafpak/en/c/FPAK1700000`) do not expose clean `schema.org/Product` JSON-LD.
- **Recommended Method**: Do not perform automated crawling. Record as a candidate retailer and support only **Authorized Manual Catalogue Import** with verified branch/date provenance.

---

## Anti-Fabrication & Location-Scope Guarantee
- **Zero fabricated prices** for METRO, Al-Fatah, or Carrefour.
- **Zero cross-city leakage**: Avenzo Lahore prices carry `location_scope = DELIVERY_AREA_VERIFIED` and `city_id = lahore`, and are never shown as verified Sargodha prices.
- **Zero invented delivery fees**: Unknown delivery fees are displayed as unknown, never as PKR 0.
