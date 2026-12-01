"""Multimodal document extraction orchestrator for receipts, shelf labels, and Kiryana quotations.

Enforces:
- Explicit external-AI processing consent before transmission.
- Secure image validation and EXIF stripping via upload_validator.
- Structured JSON extraction via Gemini Interactions API.
- Strict Pydantic validation & PII redaction.
- Deterministic ProductNormalizer + ProductMatcher enrichment (never auto-confirming fuzzy matches).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.config import Settings
from app.services.ai.extraction_prompts import (
    KIRYANA_QUOTATION_EXTRACTION_SYSTEM_PROMPT,
    PROMPT_VERSION,
    RECEIPT_EXTRACTION_SYSTEM_PROMPT,
    SHELF_LABEL_EXTRACTION_SYSTEM_PROMPT,
)
from app.services.ai.extraction_schemas import (
    ExtractedQuotationDocument,
    ExtractedReceiptDocument,
    ExtractedShelfLabel,
)
from app.services.ai.gemini_client import GeminiClientService, MultimodalExtractionProvider
from app.services.ai.response_validator import validate_structured_json
from app.services.ai.upload_validator import ImageUploadError, validate_and_sanitize_image
from app.services.product_matcher import ProductMatcher
from app.services.product_normalizer import ProductNormalizer
from app.services.unit_converter import UnitConverter


@dataclass(frozen=True)
class ExtractionEnvelope:
    """Validated multimodal extraction response with product-match proposals and metadata."""

    extracted: dict[str, Any]
    product_matches: list[dict[str, Any]]
    warnings: list[str]
    model_used: str
    prompt_version: str
    duration_ms: int
    usage: dict[str, int] | None
    image_metadata: dict[str, Any]
    review_required: bool = True


class MultimodalExtractionService:
    """Coordinates consent check, image sanitization, Gemini extraction, and product matching."""

    def __init__(
        self,
        settings: Settings,
        *,
        provider: MultimodalExtractionProvider | None = None,
    ) -> None:
        self._settings = settings
        self._provider = provider or GeminiClientService(settings)
        self._converter = UnitConverter()
        self._normalizer = ProductNormalizer(self._converter)
        self._matcher = ProductMatcher(self._normalizer)

    def _require_consent(self, consent_granted: bool) -> None:
        if not consent_granted:
            raise ImageUploadError(
                "CONSENT_REQUIRED",
                "Explicit user consent is required before sending an image to the external Gemini AI service.",
                http_status=400,
            )

    def _match_text(self, db: Session | None, text: str) -> dict[str, Any]:
        if db is None or not text.strip():
            return {
                "canonical_product_id": None,
                "canonical_product_name": None,
                "match_classification": "UNMATCHED",
                "requires_confirmation": True,
                "candidate_product_ids": [],
            }
        res = self._matcher.match(db, text)
        best_id = res.candidate_product_ids[0] if res.candidate_product_ids else None
        needs_confirm = res.match_classification not in {"EXACT_VARIANT"}
        return {
            "canonical_product_id": best_id,
            "canonical_product_name": getattr(res, "matched_canonical_name", None),
            "match_classification": res.match_classification,
            "requires_confirmation": needs_confirm,
            "candidate_product_ids": list(res.candidate_product_ids[:5]),
        }

    def extract_receipt_image(
        self,
        raw_bytes: bytes,
        *,
        declared_content_type: str | None,
        consent_granted: bool,
        session_key: str,
        db: Session | None = None,
    ) -> ExtractionEnvelope:
        """Extract structured printed or handwritten receipt fields for human review."""
        self._require_consent(consent_granted)
        validated_img = validate_and_sanitize_image(
            raw_bytes,
            declared_content_type=declared_content_type,
            max_file_size_bytes=self._settings.ai_max_file_size_bytes,
        )

        raw_result = self._provider.extract_structured_from_image(
            image_base64=validated_img.base64_data,
            mime_type=validated_img.mime_type,
            system_instruction=RECEIPT_EXTRACTION_SYSTEM_PROMPT,
            user_prompt=(
                "Extract all visible grocery receipt fields from this image into the required JSON schema. "
                "Leave unreadable fields as null and flag them for human review."
            ),
            json_schema=ExtractedReceiptDocument.model_json_schema(),
            request_type="receipt_extraction",
            session_key=session_key,
        )

        doc, val_warnings = validate_structured_json(
            raw_result.text,
            ExtractedReceiptDocument,
            max_items=self._settings.ai_max_extracted_items,
        )

        matches: list[dict[str, Any]] = []
        for item in doc.items:
            lookup_text = item.product_name_candidate or item.original_product_text
            m = self._match_text(db, lookup_text)
            m["line_number"] = item.line_number
            m["original_product_text"] = item.original_product_text
            matches.append(m)

        all_warnings = list(doc.extraction_warnings) + val_warnings
        return ExtractionEnvelope(
            extracted=doc.model_dump(),
            product_matches=matches,
            warnings=all_warnings,
            model_used=raw_result.model_used,
            prompt_version=PROMPT_VERSION,
            duration_ms=raw_result.duration_ms,
            usage=raw_result.usage,
            image_metadata={
                "mime_type": validated_img.mime_type,
                "width": validated_img.width,
                "height": validated_img.height,
                "original_size_bytes": validated_img.original_size_bytes,
                "metadata_stripped": True,
                "raw_image_persisted": False,
            },
            review_required=True,
        )

    def extract_shelf_price_image(
        self,
        raw_bytes: bytes,
        *,
        declared_content_type: str | None,
        consent_granted: bool,
        session_key: str,
        db: Session | None = None,
    ) -> ExtractionEnvelope:
        """Extract structured supermarket shelf-label fields for human confirmation."""
        self._require_consent(consent_granted)
        validated_img = validate_and_sanitize_image(
            raw_bytes,
            declared_content_type=declared_content_type,
            max_file_size_bytes=self._settings.ai_max_file_size_bytes,
        )

        raw_result = self._provider.extract_structured_from_image(
            image_base64=validated_img.base64_data,
            mime_type=validated_img.mime_type,
            system_instruction=SHELF_LABEL_EXTRACTION_SYSTEM_PROMPT,
            user_prompt=(
                "Extract visible product and shelf-price tag information into the required JSON schema. "
                "Do not guess store branches or unprinted offer terms."
            ),
            json_schema=ExtractedShelfLabel.model_json_schema(),
            request_type="shelf_extraction",
            session_key=session_key,
        )

        label, val_warnings = validate_structured_json(
            raw_result.text,
            ExtractedShelfLabel,
            max_items=self._settings.ai_max_extracted_items,
        )

        matches: list[dict[str, Any]] = []
        if label.product_name:
            matches.append(self._match_text(db, label.product_name))

        all_warnings = list(label.extraction_warnings) + val_warnings
        return ExtractionEnvelope(
            extracted=label.model_dump(),
            product_matches=matches,
            warnings=all_warnings,
            model_used=raw_result.model_used,
            prompt_version=PROMPT_VERSION,
            duration_ms=raw_result.duration_ms,
            usage=raw_result.usage,
            image_metadata={
                "mime_type": validated_img.mime_type,
                "width": validated_img.width,
                "height": validated_img.height,
                "original_size_bytes": validated_img.original_size_bytes,
                "metadata_stripped": True,
                "raw_image_persisted": False,
            },
            review_required=True,
        )

    def extract_kiryana_quotation_image(
        self,
        raw_bytes: bytes,
        *,
        declared_content_type: str | None,
        consent_granted: bool,
        session_key: str,
        db: Session | None = None,
    ) -> ExtractionEnvelope:
        """Extract structured Kiryana shop quotation fields (always USER_REPORTED_QUOTATION)."""
        self._require_consent(consent_granted)
        validated_img = validate_and_sanitize_image(
            raw_bytes,
            declared_content_type=declared_content_type,
            max_file_size_bytes=self._settings.ai_max_file_size_bytes,
        )

        raw_result = self._provider.extract_structured_from_image(
            image_base64=validated_img.base64_data,
            mime_type=validated_img.mime_type,
            system_instruction=KIRYANA_QUOTATION_EXTRACTION_SYSTEM_PROMPT,
            user_prompt=(
                "Extract visible kiryana shop quotation items and prices into the required JSON schema. "
                "Keep source classification as user-reported quotation and flag all items for user review."
            ),
            json_schema=ExtractedQuotationDocument.model_json_schema(),
            request_type="quotation_extraction",
            session_key=session_key,
        )

        doc, val_warnings = validate_structured_json(
            raw_result.text,
            ExtractedQuotationDocument,
            max_items=self._settings.ai_max_extracted_items,
        )

        matches: list[dict[str, Any]] = []
        for item in doc.items:
            lookup_text = item.product_name_candidate or item.original_product_text
            m = self._match_text(db, lookup_text)
            m["line_number"] = item.line_number
            m["original_product_text"] = item.original_product_text
            matches.append(m)

        all_warnings = list(doc.extraction_warnings) + val_warnings
        return ExtractionEnvelope(
            extracted=doc.model_dump(),
            product_matches=matches,
            warnings=all_warnings,
            model_used=raw_result.model_used,
            prompt_version=PROMPT_VERSION,
            duration_ms=raw_result.duration_ms,
            usage=raw_result.usage,
            image_metadata={
                "mime_type": validated_img.mime_type,
                "width": validated_img.width,
                "height": validated_img.height,
                "original_size_bytes": validated_img.original_size_bytes,
                "metadata_stripped": True,
                "raw_image_persisted": False,
            },
            review_required=True,
        )
