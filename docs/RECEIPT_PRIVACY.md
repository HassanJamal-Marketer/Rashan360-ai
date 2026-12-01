# Receipt Privacy, Consent & Prompt-Injection Protection (`Phase 8`)

## Explicit External-AI Consent
- Users must check an explicit consent box (`consent_granted=true`) before any image is sent to Google Gemini.
- Requests with `consent_granted=false` are rejected with `HTTP 400`.
- Only non-sensitive consent metadata (`consent_type="receipt_processing"`) is recorded in `consent_records`.
- Users are explicitly advised to hide or crop card numbers, phone numbers, CNICs, personal addresses, and loyalty IDs before uploading.

## Zero Raw-Image Persistence
- Images are validated in memory and via random temporary filenames that are deleted in a `finally` block.
- EXIF/ICC metadata is stripped prior to base64 transmission.
- Raw receipt/shelf/quotation photographs are NEVER stored on disk, in SQLite, or in `localStorage`.
- Private receipts are NEVER used for public price feeds.

## Prompt-Injection & PII Defenses
- Extraction prompts strictly classify all image text, stamps, and QR codes as untrusted data.
- Gemini extraction has zero access to shell commands, database writes, purchase confirmation, messaging, or arbitrary URL fetching.
- Regex redaction scrubs CNICs, card numbers, Pakistani mobile numbers, and emails from extracted text.
