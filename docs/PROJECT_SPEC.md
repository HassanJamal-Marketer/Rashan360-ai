# Rashan360 AI — Project Specification

## 1. Identity
- **Project Name**: Rashan360 AI
- **Team**: Agents of Change
- **Tagline**: *Every Rupee Matters. Every Household Counts.*
- **Target Market**: Pakistan (initial supermarket pilot: Lahore)
- **Application Type**: Mobile-first, responsive, installable Progressive Web App (PWA)
- **Languages**: English and Urdu UI; English, Urdu, and Roman Urdu natural-language input.
- **Budget Target**: Zero additional dollars (open-source stack + eligible free-tier services).

## 2. Vision
Rashan360 AI is an adaptive household grocery affordability and consumer protection agent. It connects salary-cycle budgeting, pantry-aware purchasing, supermarket & local kiryana comparison, three-layer receipt auditing, official price intelligence, and continuous adaptive replanning.

It is **not** merely a price comparison app, **not** merely an AI chatbot, and **not** a grocery delivery marketplace.

## 3. Core Modules

### Module 1: Rashan Rescue (`/rescue`)
- **Purpose**: Manage household grocery expenditure until the next salary or budget-reset date.
- **Inputs**: City, household size, remaining budget, next salary/reset date, pantry inventory, required quantities, user-approved substitutions, brand preferences, shopping frequency, travel/delivery constraints.
- **Capabilities**: Remaining daily/weekly budget calculation, shortage detection, whole-package affordable shopping plans, essential-item preservation, infeasible-budget detection, approval-based alternatives, post-purchase budget updates.
- **Guardrail**: Never claim nutritional adequacy without validated nutritional analysis.

### Module 2: HaqCheck 2.0 (`/haqcheck`)
- **Purpose**: Evidence-based consumer transaction auditing across 3 independent layers:
  1. **Billing Accuracy**: Line totals, subtotal/grand total, possible duplicate charges (requires user quantity confirmation), unapplied discounts with evidence, tax/rounding discrepancies.
  2. **Shelf vs. Checkout**: Match photographed shelf prices (exact product, package spec, promo dates/conditions) against receipt charges.
  3. **Official Price Compliance**: Compare against verified official notified maximums; separately compare against PBS surveyed market prices (never treat PBS average as a legal maximum).
- **Outputs**: Editable extracted receipt items, evidence-backed discrepancy report, source references, neutral complaint drafts, verified official complaint channels.
- **Guardrails**: Never auto-submit complaints; never accuse a retailer without sufficient evidence.

### Module 3: Kiryana Connect (`/kiryana`)
- **Purpose**: Digitize local neighborhood grocery shops lacking websites/catalogues.
- **Capabilities**: Photo upload of handwritten price lists, quotations, WhatsApp screenshots, handwritten/printed bills; product/price/unit/quantity extraction; Urdu/Roman Urdu/English normalization; user confirmation for uncertain extractions; comparison against supermarket offers.
- **Guardrails**: Label user-submitted prices as user-reported or user-confirmed observations; require explicit consent and PII removal before any public sharing.

### Module 4: MartCompare (`/compare`)
- **Purpose**: Complete grocery basket comparison across supported retailers and local shop quotations.
- **Capabilities**: City-specific filtering (Lahore pilot), product/brand matching, package-size normalization, unit-price comparison, single-store and multi-store basket optimization, travel/delivery cost integration, promotional comparison, availability/missing-item indicators.
- **Guardrail**: Audit retailer access policies before building connectors; support verified manual/catalogue imports when automated retrieval is unavailable.

### Module 5: PricePulse (`/prices`)
- **Purpose**: Official commodity price intelligence and personal household inflation tracking.
- **Capabilities**: Latest official PBS observations, supported PBS city filtering, min/avg/max prices where published, historical trends, verified district notifications, household spending analytics, consistent-basket personal inflation, transparent estimated vs. confirmed savings.
- **Guardrail**: Never invent historical prices or missing observations; distinguish all 8 price source types.

### Module 6: Adaptive Agent (`/assistant`)
- **Purpose**: Genuine agentic workflow powered by Gemini + Google ADK with typed tools.
- **Workflow**: Understand requirements → retrieve confirmed household context → retrieve official & retailer prices → run deterministic optimization tools → propose plan → request approval → save plan → detect changes on data import/refresh/purchase/pantry/budget update → identify affected items & shortfalls → run replanning tools → explain changes → update plan only after user confirmation.
- **Guardrail**: MVP triggers price-change detection via data import or explicit refresh; do not claim continuous background monitoring without a real scheduler.
