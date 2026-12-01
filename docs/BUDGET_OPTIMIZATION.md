# Rashan360 AI — Budget Optimization & Shortfall Handling

## Objective Hierarchy
1. Fulfill all confirmed `ESSENTIAL` minimum quantities within `max_affordable_new_spending_minor` (protecting emergency reserve).
2. Upgrade essential items to target quantities if affordable.
3. Maximize `IMPORTANT` then `OPTIONAL` fulfillment without ever displacing essential minimums.
4. Minimize total estimated cost (groceries + store activation/delivery/travel costs) and excess package quantity.

## Shortfall & Reserve Protection
- Default reserve is `0` (`none`); supports fixed PKR or percentage reserve (`ROUND_HALF_UP`, frozen into each plan snapshot).
- Shortfall = `max(0, min_essential_cost - available_planning_budget)`.
- Missing offers (`MISSING_OFFERS`) and unknown shipping/travel costs (`UNKNOWN_COSTS`) are explicitly separated from cash shortfalls (`BUDGET_SHORTFALL`).
- Hypothetical reserve release is displayed as an alternative scenario requiring explicit approval; reserves are never released automatically.
