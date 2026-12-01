# Consumer Evidence Report & Grounded Complaint Draft (`Phase 8`)

## Evidence Report (`evidence_report.py`)
Nine grounded sections:
1. Receipt summary
2. User-confirmed receipt items
3. Layer 1 arithmetic audit
4. Layer 2 shelf-to-checkout comparison
5. Layer 3 verified notified-price check
6. Separate PBS statistical market benchmark (`NOT_A_LEGAL_MAXIMUM`)
7. Source references
8. Unresolved uncertainties
9. Recommended next steps

## Aggregation Policy
- Rashan360 **NEVER** sums overlapping Layer 1 arithmetic discrepancies, Layer 2 shelf differences, Layer 3 notified differences, or PBS statistical differences into a single "total overcharging" figure.
- Rashan360 **NEVER** invents a synthetic merchant trust score.
- Output includes clean `printable_text` for copying or browser printing.

## Complaint Drafts (`complaint_draft.py`)
- Grounded strictly in confirmed audit evidence (English and Urdu).
- Neutral, factual language; recommends contacting the retailer first for clarification.
- Never invents complaint reference numbers or unverified government hotlines.
- Always persisted with `submission_status="draft_only"` and `auto_submitted=False` — never sends emails, WhatsApp messages, or government filings automatically.
