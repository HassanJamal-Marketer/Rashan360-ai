# Rashan360 AI — Phase 6 MartCompare Test Report

- **Backend Pytest**: **30 / 30 passed** (`test_phase6_martcompare.py` + all Phases 1, 3, 4, 5 regression tests).
- **Verified Deterministic Fixtures**:
  - Whole-package ceiling: `2 kg sugar` from `500g @ 90` = `4 pkgs / PKR 360`; `3 kg rice` from `2kg @ 500` = `2 pkgs / 4 kg / 1 kg excess / PKR 1,000`; `1.5 L oil` from `1L @ 550` = `2 pkgs / 0.5 L excess / PKR 1,100`.
  - Mixed-package DP (cross-checked against brute-force): `3 kg sugar` from `{1kg @ 180, 2kg @ 330, 5kg @ 800}` = `1 x 2kg + 1 x 1kg = PKR 510`.
  - 4-Product 3-Store Fixture (cross-checked against all `3^4 = 81` assignments): Store A `PKR 3,770`, Store B `PKR 3,820`, Kiryana `PKR 3,540`; zero-cost multi-store `PKR 3,500` (`PKR 40` savings); balanced within `PKR 100` tolerance = Kiryana `PKR 3,540`.
  - 5-Product Missing Item: `4/5` fulfilled (`80.00%` coverage), `INCOMPLETE_BASKET`, no misleading savings.
  - Unknown Delivery Cost: `PKR 3,000` subtotal, `estimated_total_minor = None`, `KNOWN_SUBTOTAL_ONLY`.
  - Savings Audit: `3,900 vs 3,600` = `PKR 300.00` (`7.69%`).
  - Security & Snapshot Immutability: Session B gets `404` on Session A's comparisons and cannot see Session A's private quotations; refresh creates a new snapshot without mutating the original; oversized basket (`41` items) and invalid product return `422`; CSRF returns `403`.
