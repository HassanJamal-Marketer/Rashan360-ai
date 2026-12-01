# Verified Notified-Price Verification (`Layer 3`)

- **Engine**: `NotifiedPriceAuditService` (`backend/app/services/haqcheck/notified_price_audit.py`), reusing `NotifiedPriceApplicabilityService` and `UnitConverter`.
- **Outcomes**: `WITHIN_NOTIFIED_LIMIT`, `POTENTIAL_NOTIFIED_PRICE_VIOLATION`, `NO_APPLICABLE_VERIFIED_RULE`, `EXPIRED_RULE`, `UNVERIFIED_RULE`, `INSUFFICIENT_INFORMATION`, `CONFLICTING_RULES`.
- **Authentic Coverage Honesty**:
  - Punjab DOI automated price acquisition remains **BLOCKED** (access controls respected; never bypassed).
  - Until verified official notifications are imported via the authorized manual CSV importer, Layer 3 honestly returns `NO_APPLICABLE_VERIFIED_RULE` rather than fabricating legal caps or treating PBS statistical averages as law.
- **Language Policy**: Always frames findings as a *potential* discrepancy requiring grade/exemption verification — never a final legal determination.
