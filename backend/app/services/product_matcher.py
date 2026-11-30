"""Deterministic + RapidFuzz-assisted ProductMatcher service."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from rapidfuzz import fuzz, process
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalog import Brand, CanonicalProduct, ProductAlias, ProductVariant
from app.services.product_normalizer import ProductNormalizer

# Attribute conflict pairs that must NEVER silently merge
CONFLICT_PAIRS: list[tuple[set[str], set[str], str]] = [
    ({"fresh", "khula", "loose", "تازہ"}, {"powder", "powdered", "dried", "خشک"}, "milk_form_conflict"),
    ({"ghee", "banaspati", "گھی"}, {"oil", "cooking oil", "تیل"}, "oil_vs_ghee_conflict"),
    ({"basmati", "super kernel", "باسمتی"}, {"irri", "sella", "tota", "broken", "ٹوٹا"}, "rice_grade_conflict"),
    ({"chakki", "whole wheat", "چکی"}, {"fine", "maida", "میدہ"}, "flour_spec_conflict"),
]


@dataclass
class MatchResult:
    original_input: str
    normalized_input: str
    candidate_product_ids: list[str] = field(default_factory=list)
    matched_variant_id: str | None = None
    match_classification: str = "UNMATCHED"
    similarity_score: float | None = None
    matching_evidence: list[str] = field(default_factory=list)
    conflicting_attributes: list[str] = field(default_factory=list)
    missing_attributes: list[str] = field(default_factory=list)
    requires_confirmation: bool = True


class ProductMatcher:
    """Match multilingual grocery inputs to canonical products and branded variants."""

    def __init__(self, normalizer: ProductNormalizer | None = None) -> None:
        self._normalizer = normalizer or ProductNormalizer()

    def _detect_conflicts(
        self,
        input_text: str,
        product: CanonicalProduct,
        input_brand: str | None,
        variant_brand_name: str | None = None,
    ) -> list[str]:
        conflicts: list[str] = []
        low_in = input_text.lower()
        low_prod = f"{product.canonical_name} {product.product_type} {product.specification or ''} {product.grade or ''}".lower()

        for group_a, group_b, label in CONFLICT_PAIRS:
            in_a = any(tok in low_in for tok in group_a)
            in_b = any(tok in low_in for tok in group_b)
            prod_a = any(tok in low_prod for tok in group_a)
            prod_b = any(tok in low_prod for tok in group_b)
            if (in_a and prod_b and not prod_a) or (in_b and prod_a and not prod_b):
                conflicts.append(label)

        if input_brand and variant_brand_name:
            if input_brand.strip().lower() != variant_brand_name.strip().lower():
                conflicts.append("brand_mismatch")

        return conflicts

    def match(
        self,
        db: Session,
        raw_input: str,
        *,
        barcode: str | None = None,
        brand_name: str | None = None,
        expected_unit: str | None = None,
    ) -> MatchResult:
        norm = self._normalizer.normalize(raw_input)
        missing: list[str] = []
        if norm.normalized_quantity is None:
            missing.append("package_quantity")

        # 1. Verified barcode match
        if barcode and barcode.strip():
            variant = db.scalar(
                select(ProductVariant).where(ProductVariant.barcode == barcode.strip())
            )
            if variant:
                return MatchResult(
                    original_input=raw_input,
                    normalized_input=norm.normalized_text,
                    candidate_product_ids=[variant.canonical_product_id],
                    matched_variant_id=variant.id,
                    match_classification="EXACT_VARIANT",
                    similarity_score=100.0,
                    matching_evidence=[f"Verified barcode match: {barcode.strip()}"],
                    missing_attributes=[],
                    requires_confirmation=False,
                )

        # 2. Exact verified product variant match (by brand + normalized quantity + canonical name/alias)
        if brand_name and norm.normalized_quantity is not None and norm.normalized_unit:
            brand = db.scalar(
                select(Brand).where(Brand.normalized_name == brand_name.strip().lower())
            )
            if brand:
                variants = db.scalars(
                    select(ProductVariant).where(
                        ProductVariant.brand_id == brand.id,
                        ProductVariant.normalized_unit == norm.normalized_unit,
                    )
                ).all()
                for v in variants:
                    if Decimal(v.normalized_quantity) == norm.normalized_quantity:
                        prod = db.get(CanonicalProduct, v.canonical_product_id)
                        if prod and (
                            norm.product_query in v.variant_name.lower()
                            or norm.product_query in prod.canonical_name.lower()
                        ):
                            return MatchResult(
                                original_input=raw_input,
                                normalized_input=norm.normalized_text,
                                candidate_product_ids=[prod.id],
                                matched_variant_id=v.id,
                                match_classification="EXACT_VARIANT",
                                similarity_score=100.0,
                                matching_evidence=[
                                    f"Exact brand+variant+quantity match: {v.variant_name}"
                                ],
                                missing_attributes=[],
                                requires_confirmation=False,
                            )

        # Load canonical products and aliases for deterministic & RapidFuzz steps
        products = {
            p.id: p
            for p in db.scalars(
                select(CanonicalProduct).where(CanonicalProduct.is_active.is_(True))
            ).all()
        }
        aliases = db.scalars(select(ProductAlias)).all()

        # Check ambiguous flour specification (e.g. generic 'aata' or 'flour' without chakki/fine)
        ambiguous_flour = norm.product_query in {"aata", "atta", "flour", "آٹا"}

        # 3 & 4. Exact canonical name or verified multilingual alias match
        query = norm.product_query or norm.normalized_text
        exact_alias_matches: list[tuple[CanonicalProduct, str]] = []
        for p in products.values():
            if query == p.canonical_name.lower() or (
                p.name_urdu and query == p.name_urdu.strip()
            ):
                exact_alias_matches.append((p, f"Exact canonical match: {p.canonical_name}"))

        if not exact_alias_matches:
            for al in aliases:
                if al.normalized_alias == query:
                    prod = products.get(al.canonical_product_id)
                    if prod:
                        exact_alias_matches.append(
                            (prod, f"Multilingual alias match ({al.language}): {al.alias}")
                        )

        if exact_alias_matches:
            prod, evidence = exact_alias_matches[0]
            conflicts = self._detect_conflicts(norm.normalized_text, prod, brand_name)
            if expected_unit and expected_unit != prod.base_unit:
                conflicts.append(f"unit_mismatch:{expected_unit}!={prod.base_unit}")
            if norm.normalized_unit and norm.normalized_unit != prod.base_unit:
                conflicts.append(
                    f"unit_dimension_mismatch:{norm.normalized_unit}!={prod.base_unit}"
                )

            if conflicts:
                return MatchResult(
                    original_input=raw_input,
                    normalized_input=norm.normalized_text,
                    candidate_product_ids=[prod.id],
                    match_classification="INCOMPATIBLE",
                    similarity_score=100.0,
                    matching_evidence=[evidence],
                    conflicting_attributes=conflicts,
                    missing_attributes=missing,
                    requires_confirmation=True,
                )

            if ambiguous_flour or missing:
                return MatchResult(
                    original_input=raw_input,
                    normalized_input=norm.normalized_text,
                    candidate_product_ids=[prod.id],
                    match_classification="POSSIBLE_MATCH" if ambiguous_flour else "COMPARABLE_COMMODITY",
                    similarity_score=100.0,
                    matching_evidence=[evidence],
                    missing_attributes=(
                        missing + (["flour_specification"] if ambiguous_flour else [])
                    ),
                    requires_confirmation=True,
                )

            # Distinct brand requested when only generic commodity matched
            if brand_name:
                return MatchResult(
                    original_input=raw_input,
                    normalized_input=norm.normalized_text,
                    candidate_product_ids=[prod.id],
                    match_classification="COMPARABLE_COMMODITY",
                    similarity_score=100.0,
                    matching_evidence=[
                        evidence,
                        f"Brand '{brand_name}' not verified as exact variant; classified as comparable commodity.",
                    ],
                    missing_attributes=["verified_brand_variant"],
                    requires_confirmation=True,
                )

            return MatchResult(
                original_input=raw_input,
                normalized_input=norm.normalized_text,
                candidate_product_ids=[prod.id],
                match_classification="COMPARABLE_COMMODITY",
                similarity_score=100.0,
                matching_evidence=[evidence],
                missing_attributes=[],
                requires_confirmation=False,
            )

        # 5 & 6. RapidFuzz candidate retrieval (never treated as exact proof)
        choices: dict[str, tuple[str, str]] = {}
        for p in products.values():
            choices[p.canonical_name.lower()] = (p.id, p.canonical_name)
        for al in aliases:
            if al.normalized_alias not in choices:
                choices[al.normalized_alias] = (al.canonical_product_id, al.alias)

        if not choices or not query:
            return MatchResult(
                original_input=raw_input,
                normalized_input=norm.normalized_text,
                match_classification="UNMATCHED",
                missing_attributes=missing,
                requires_confirmation=True,
            )

        top = process.extract(
            query, list(choices.keys()), scorer=fuzz.WRatio, limit=3
        )
        good_candidates: list[str] = []
        best_score: float | None = None
        evidence_list: list[str] = []
        top_conflicts: list[str] = []

        for matched_str, score, _ in top:
            if score < 70.0:
                continue
            prod_id, label = choices[matched_str]
            prod = products.get(prod_id)
            if not prod:
                continue
            conflicts = self._detect_conflicts(norm.normalized_text, prod, brand_name)
            if norm.normalized_unit and norm.normalized_unit != prod.base_unit:
                conflicts.append(
                    f"unit_dimension_mismatch:{norm.normalized_unit}!={prod.base_unit}"
                )
            if best_score is None:
                best_score = round(float(score), 2)
                top_conflicts = conflicts
            if prod_id not in good_candidates:
                good_candidates.append(prod_id)
                evidence_list.append(
                    f"RapidFuzz candidate '{label}' (text similarity {score:.1f}; not a probability)"
                )

        if not good_candidates:
            return MatchResult(
                original_input=raw_input,
                normalized_input=norm.normalized_text,
                match_classification="UNMATCHED",
                missing_attributes=missing,
                requires_confirmation=True,
            )

        if top_conflicts:
            return MatchResult(
                original_input=raw_input,
                normalized_input=norm.normalized_text,
                candidate_product_ids=good_candidates,
                match_classification="INCOMPATIBLE",
                similarity_score=best_score,
                matching_evidence=evidence_list,
                conflicting_attributes=top_conflicts,
                missing_attributes=missing,
                requires_confirmation=True,
            )

        return MatchResult(
            original_input=raw_input,
            normalized_input=norm.normalized_text,
            candidate_product_ids=good_candidates,
            match_classification="POSSIBLE_MATCH",
            similarity_score=best_score,
            matching_evidence=evidence_list,
            missing_attributes=missing,
            requires_confirmation=True,
        )
