# Rashan360 AI — Judge Quick-Start Guide

**Public HTTPS URL**: `https://memorial-cambridge-societies-enrolled.trycloudflare.com`  
*(No login, developer setup, or APK installation required. Use fictional household data only.)*

---

## 2-Minute Guided Walkthrough
1. **Open the App & Try Sample Household**:
   - Open the public HTTPS URL on desktop or mobile.
   - Note the bilingual Buildathon Demo notice at the top. Click **"Try Sample Household"** (or switch to **Urdu / اردو** via the top-right Language button to see full RTL layout).
2. **Rashan Rescue (`/rescue`)**:
   - Review a salary-cycle grocery budget (`PKR 25,000` allocated, `PKR 18,500` spent, `PKR 6,500` remaining, `PKR 500` protected reserve).
   - Approving a plan never deducts money; only explicit confirmed purchases deduct exact integer-paisa amounts (with duplicate confirmation protection).
3. **HaqCheck 2.0 (`/haqcheck`)**:
   - Three-layer receipt auditing (deterministic arithmetic, shelf-tag verification, official benchmark comparison).
   - Built-in non-sensitive synthetic samples are available at `/samples/sample_overcharge_receipt.png` (PKR 100 arithmetic discrepancy: `3,490` expected vs `3,590` printed). Public demo mode blocks unrelated real receipt uploads via server-side SHA-256 verification.
4. **Kiryana Connect (`/kiryana`) & MartCompare (`/compare`)**:
   - Digitize local shop rates privately (`USER_REPORTED_QUOTATION`) and compare single-store vs multi-store baskets.
5. **PricePulse (`/prices`)**:
   - Explore `2,880` authentic PBS Weekly SPI observations across `17` cities and `16` staple commodities (`2026-11-26` latest benchmark) plus `42` verified Lahore Avenzo observations.
6. **Adaptive AI Assistant (`/assistant`)**:
   - Ask in English, Roman Urdu (e.g., *"Mera remaining grocery budget kitna bacha hai?"*), or Native Urdu (e.g., *"لاہور میں چینی کا تازہ PBS ریٹ کیا ہے؟"*).
   - Powered by Google ADK (`35` typed tools) + `gemini-3.5-flash-lite` with deterministic fallback if free-tier quota is reached.
