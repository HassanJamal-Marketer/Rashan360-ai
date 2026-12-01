# Rashan360 AI — Phase 12 Localization, Accessibility, PWA & Multilingual AI Audit Report

**Date**: 2026-12-01  
**Live Stack**: Backend `http://127.0.0.1:8001` · Frontend `http://127.0.0.1:5173` · Migration `b1101_phase11_analytics`

## 1. Automated Test Summary (`94/94` Passing)
| Suite | Passed | Failed |
| --- | ---: | ---: |
| Backend Pytest (Phases 1–11 + Phase 12 cache-control/ADK) | **62** | 0 |
| Frontend Vitest (including `Localization.test.tsx`) | **22** | 0 |
| Playwright Desktop & Mobile Chromium (`smoke`, `adaptive`, `pricepulse`, `phase12_a11y_rtl_pwa`, `pwa_offline_security`) | **10** | 0 |
| **Total Automated Tests** | **94** | **0** |

## 2. Authentic Multi-Product Personal Basket Index (Phase 11 Evidence Gap Closed)
- **City**: Lahore (`PBS_AVERAGE`), **Periods**: `2026-11-12` → `2026-11-26` (**100.00% coverage**, 4/4 staples):
  - Wheat Flour (`10 kg`): `PKR 1,238.92 → 1,415.02` (`+176.10`, `+3.55` pts, `Annex_12.11.2026.xlsx#Appendix-A:R7` → `Annex_26.11.2026.xlsx#Appendix-A:R7`)
  - Cooking Oil (`3 L`): `PKR 1,854.00 → 1,869.00` (`+15.00`, `+0.30` pts, `Appendix-A:R19`)
  - White Sugar (`5 kg`): `PKR 726.15 → 720.15` (`-6.00`, `-0.12` pts, `Appendix-A:R30`)
  - Basmati Rice (`5 kg`): `PKR 1,142.35 → 1,142.35` (`0.00`, `0.00` pts, `Appendix-A:R8`)
- **Total**: `PKR 4,961.42 → 5,146.52` (`+PKR 185.10`), Index **`103.73`**, Personal Basket Inflation **`+3.73%`**, Purchasing Power **`96.40%`** (**`3.60%`** loss).

## 3. Genuine Multilingual ADK & Printed Urdu Receipt Extraction (`gemini-3.5-flash-lite`)
- **Native Urdu PBS**: `"لاہور میں چینی کی تازہ دستیاب قیمت کیا ہے؟"` → `5,438 ms`, `get_pbs_prices`, exact `26 نومبر 2026` Lahore `140.00 / 144.03 / 150.00 PKR/kg`, statistical benchmark disclaimer in Urdu.
- **Native Urdu Household**: `"میرے راشن کے بجٹ میں کتنی رقم باقی ہے اور میں کتنے دنوں کے لیے خریداری کر سکتا ہوں؟"` → `3,819 ms`, `get_remaining_budget`, exact `6,500.00 PKR`, `12` days, `541.67 PKR/day` informational allowance.
- **Roman Urdu + ADK Restart Recovery**: `"Mere paas 6500 rupay hain aur 12 din baqi hain..."` → `2,391 ms`, exact `PKR 6,500`, `12` days, `PKR 541.67/day`; persisted `4` messages in SQLite across fresh executor (`InMemorySessionService` resets on restart while SQLite history persists).
- **Printed Synthetic Urdu Receipt Extraction**: `12,225 ms` (`2,574` tokens), `metadata_stripped: true`, `raw_image_persisted: false`, all 4 items exact (`Cheeni 340`, `Atta 1250`, `Oil 1650`, `Eggs 300`, `grand_total 3540`), ambiguous line (`Cheeni 2 kg 170`) flagged in `warnings` with `review_required: true`.
- **Handwritten Urdu Receipt Extraction**: **NOT TESTED** (no genuine human-handwritten Urdu sample in repository; printed Urdu is never misclassified as handwritten).

## 4. Accessibility, PWA & Performance
- **Automated Accessibility (`@axe-core/playwright`)**: **0 critical violations** across all 8 routes in Urdu RTL on Desktop & Mobile Chromium; **0 horizontal overflow**. Manual screen reader testing (NVDA/VoiceOver) and physical Android/iOS device installation remain **NOT TESTED** in this local automated environment.
- **Production PWA (`vite preview`)**: Manifest valid (`200`), all icons `200`, Service Worker registered, public PBS prices cached & available offline with offline banner, **0 private API URLs in Cache Storage**, `Cache-Control: no-store, private` verified on all private endpoints, offline mutations blocked.
- **Bundle Optimization**: Main JS reduced from `495.34 kB` (`130.99 kB` gzip) to `283.00 kB` (`86.43 kB` gzip) — **`-42.9%`** via `React.lazy` route splitting.
