# Rashan360 AI — Optimization Algorithm & Selection Rationale

## Selected Algorithm: Exact Bounded Dynamic Programming + Deterministic Store-Subset Enumeration
- **Rationale**: For Pakistani household MVP baskets (up to 40 items, up to 12 candidate stores, `maximum_stores <= 5`), exact integer-scaled DP (for mixed packages) + bounded subset enumeration (for multi-store allocation) achieves **provably optimal** results in milliseconds with zero heavy native dependencies (OR-Tools was evaluated and intentionally deferred as unnecessary for MVP bounds).
- **Precision**: All money is represented in integer paisa (`int`), and all quantities are scaled by `10,000` (`0.0001` precision) with GCD reduction in the DP table.
- **Termination Statuses**:
  - `OPTIMAL`: Exhaustive within bounds with no pruning.
  - `FEASIBLE_NOT_PROVEN_OPTIMAL`: Candidate stores/offers or DP states exceeded bounds and were pruned.
  - `INFEASIBLE`: No complete, minimum-order-met basket exists.
  - `INSUFFICIENT_DATA`: No eligible offers found for requested city/items.
  - `TIME_LIMIT_REACHED`: Solver exceeded `solver_timeout_seconds`.
- **Verification**: Cross-checked in `test_phase6_martcompare.py` against independent brute-force exhaustive enumeration for both mixed-package combinations (`3 kg sugar = PKR 510`) and the 4-product 3-store fixture (`3^4 = 81` assignments -> `PKR 3,500`).
