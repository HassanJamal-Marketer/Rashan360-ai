# Rashan360 AI — Feature Test Matrix (Phase 14.6)

| Test Group | Scope | Environment | Observed Result | Status |
| :--- | :--- | :--- | :--- | :--- |
| `DEP-001..015` | Public HTTPS, SSL, `/health/ready`, 8 routes, PWA assets, dev isolation | Public HTTPS (`cute-face-sealed-ended.trycloudflare.com`) | All 8 routes `200`, `ready`, `b1101_phase11_analytics`, `demo=True`, `5173`/`8001` unexposed | **PASS** |
| `ONB-001..015` | Fresh visitor experience, zero PII, sample household | Public HTTPS Playwright fresh context | `8,051 ms` to sample household, zero CNIC/phone/address requested, EN/UR persisted | **PASS** |
| `DASH-001..015` & `FIN-001..020` | Budget `25000/18500 -> 6500`, approve (0 deduct), buy `3590 -> 2910`, replay, adj `+2000 -> 4910`, isolation | Public HTTPS + Pytest (`73/73`) | Exact integer-paisa math; Session B `budget: null`, `0` purchases | **PASS** |
| `PBS-001..025` & `CITY-001..015` | 3 official PBS Annexures, 17 cities, 16 staples, clickable `pbs.gov.pk` links | Excel + DB + Public HTTPS | `2,880` PBS rows, `17` cities, `15/15` dropdown items, `4` live `pbs.gov.pk` links on `/prices` | **PASS** |
| `RET-001..020` | Avenzo Lahore 42 rows, live URLs, no fabricated malls | DB + Live `getavenzo.com` | `42` rows intact, `5/5` live URLs `200`, other malls honestly empty | **PASS** |
| `LAW-001..010` | Punjab DOI notified-price status & legal disclaimer | Public HTTPS + Pytest | Externally `BLOCKED` (disclosed); synthetic rule engine verified in Pytest; zero false legal claims | **PARTIAL** |
| `RES-001..025` | Rashan Rescue budget, reserve `500`, approval without deduction | Public HTTPS + Pytest | Plan confirmed with `0` deduction; Fixtures A–H verified | **PASS** |
| `HAQ-001..025` | HaqCheck 3-layer audit, live Gemini synthetic extraction, SHA-256 guard | Public HTTPS (`gemini-3.5-flash-lite`) | `sample_overcharge_receipt.png` extracted `4` items (`12,830 ms`, `review_required=True`); spoofed PNG `403` | **PASS** |
| `KIR-001..020` | Kiryana Connect private quotation, `PKR 3540`, isolation | Public HTTPS | `201`, total `3540.00`, `0` budget deduction, Session B `0` quotes | **PASS** |
| `MART-001..025` | MartCompare single/multi/balanced optimization | Pytest (`test_phase6_martcompare.py`) + UI | Deterministic optimizer & snapshots pass in Pytest; UI route `/compare` `200` | **PASS** |
| `PRICE-001..020` | PricePulse trends, city comparison, personal inflation, spending | Public HTTPS + Vitest + Pytest | `15/15` commodities, chronological charts, authentic basket `3840.32 -> 4029.02` | **PASS** |
| `AI-001..020` | Google ADK (`35` tools), Roman Urdu, Native Urdu, prompt injection | Public HTTPS (`gemini-3.5-flash-lite`) | Roman Urdu `4,910.00 PKR` (`9,236 ms`), Native Urdu Sargodha PBS (`5,440 ms`), injection inert | **PASS** |
| `ADAPT-001..020` | Adaptive outbox, budget shock, human approval, no auto-purchase | Public HTTPS + Pytest (`test_phase10_adaptive.py`) | `durable_sqlite_outbox_post_commit`, active plan unchanged until explicit approval | **PASS** |
| `LANG-001..015` & `MOB-001+` | EN/UR RTL, `320–1440px`, `16/16` axe-core | Public HTTPS Playwright | `16/16` axe scans `0` violations; `0px` overflow `360–1440px` (`+13px` `/assistant` at `320px`) | **PARTIAL** |
| `PWA-001..015` | HTTPS SW, manifest, icons, offline reload, private exclusion | Public HTTPS Playwright | `isSecureContext: true`, `swState: activated`, `offline_shell_loaded: true`, `privCount: 0`; physical device `NOT TESTED` | **PARTIAL** |
| `SEC-001..020` | `Secure`+`HttpOnly` cookies, CSRF, CSP, HSTS, `no-store`, SHA-256, limits | Public HTTPS + Pytest | All enforced; `0` secrets in repo/dist | **PASS** |
