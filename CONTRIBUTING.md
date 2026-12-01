# Contributing to Rashan360 AI

Thank you for your interest in **Rashan360 AI** (*Team Agents of Change*).

## Engineering Principles
1. **Fixed-Precision Financial Math**: Use integer paisa (`int`) and `Decimal` for all monetary and quantity calculations. Never rely on LLM arithmetic for totals, subtotals, taxes, or budget balances.
2. **Data Integrity**: Never fabricate market prices, store locations, or government price limits. Always label synthetic fixtures explicitly and keep them isolated from authentic PBS/retailer observations.
3. **Security & Privacy**: Never commit `.env` files, API keys, private SQLite databases, or receipt images. Keep all private household APIs `Cache-Control: no-store, private` and `NetworkOnly` in the Service Worker.
4. **Accessibility & Localization**: Maintain 100% English/Urdu key parity, RTL layout integrity, and `0` critical or serious `@axe-core/playwright` violations across all 8 routes.

## Pull Request Checklist
- [ ] `cd backend && pytest -v` passes with zero regressions.
- [ ] `cd backend && pip-audit` reports zero unresolved vulnerabilities.
- [ ] `cd frontend && npx tsc --noEmit && npm run lint && npm run build && npm test -- --run` passes cleanly.
- [ ] No secrets, `.env`, or `.db` files staged (`git status`).
