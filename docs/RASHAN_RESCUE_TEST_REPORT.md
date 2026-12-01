# Rashan360 AI — Phase 7 Rashan Rescue Test Report

- **Backend Pytest**: **34 / 34 passed** (`test_phase7_rashan_rescue.py` + all Phases 1, 3, 4, 5, 6 regression tests).
- **Verified Deterministic Fixtures**:
  - **Budget & Salary-Cycle**: `25,000 - 18,500 = 6,500`, reserve `500` -> `6,000` available; `12` days -> daily allowance `PKR 541.67`, daily spendable `PKR 500.00`; negative balances preserved; zero days safe; `10%` reserve = `650`.
  - **Pantry Non-Duplication & Expiry**: Expired stock excluded; `2.5 kg` usable sugar allocated `2.0 kg` to essential + `0.5 kg` to optional (zero double-counting).
  - **Section 27 Essential Fixture**: Subtotal `PKR 5,380`, additional `PKR 100`, Total `PKR 5,480`, Projected remaining `PKR 1,020`, Reserve `PKR 500`, Unallocated `PKR 520`, Sugar excess `0.5 kg`, Essential coverage `100%`, Actual remaining untouched at `PKR 6,500`.
  - **Section 28 Optional Tea**: `@ PKR 450` -> included (`PKR 5,930`, unallocated `PKR 70`); `@ PKR 600` -> deferred (essentials stay `PKR 5,480`).
  - **Section 29 Shortfall**: Remaining `PKR 5,000`, reserve `PKR 500`, available `PKR 4,500` vs essential `PKR 5,480` -> Shortfall `PKR 980`; hypothetical reserve release -> shortfall `PKR 480` (requires explicit approval).
  - **Section 30 Purchase Accounting**: Remaining `6,500` -> propose `5,480` (still `6,500`) -> approve (still `6,500`) -> confirm purchase `5,500` (`1,000`) -> replay same idempotency key (still `1,000`); approved plan remains immutable at `5,480`.
