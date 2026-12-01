# Agent Tool Registry (`backend/app/tools/` & `backend/app/agents/tool_registry.py`)

All 22 tools are bound via closure to server-side `ToolExecutionContext` (authenticated `household_id`, `conversation_id`, `db`, `max_tool_calls`).

1. **Household Intelligence** (`household_tools.py` — `READ_ONLY / CALCULATE`):
   `get_household_state`, `get_remaining_budget`, `get_pantry_inventory`, `get_grocery_requirements`, `calculate_net_requirements`, `get_confirmed_purchase_summary`
2. **Market Intelligence** (`market_tools.py` — `READ_ONLY`):
   `get_supported_cities`, `get_pbs_prices`, `get_pbs_price_history`, `get_applicable_notified_prices`, `get_price_source_status`
3. **Retail Intelligence** (`retailer_tools.py` — `READ_ONLY`):
   `get_supported_retailers`, `search_retail_products`, `get_confirmed_kiryana_quotations`
4. **Shopping Optimization** (`optimization_tools.py` — `CALCULATE / CREATE_PROPOSAL`):
   `optimize_grocery_basket`, `compare_baskets`
5. **Consumer Protection** (`haqcheck_tools.py` — `READ_ONLY / WRITE_AUDIT_OR_DRAFT`):
   `get_confirmed_receipt_summary`, `verify_confirmed_receipt`, `get_receipt_evidence_report`, `prepare_complaint_draft`
6. **Plan Management** (`plan_tools.py` — `READ_ONLY / REQUIRES_CONFIRMATION`):
   `get_active_shopping_plan`, `prepare_plan_approval`, `prepare_purchase_confirmation`, `prepare_budget_adjustment`

Forbidden tools (never registered): arbitrary SQL, shell execution, filesystem access, arbitrary URL fetching, automatic purchases, automatic complaint submission.
