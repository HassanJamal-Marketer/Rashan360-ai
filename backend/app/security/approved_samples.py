"""Server-side SHA-256 verification for approved Buildathon synthetic sample images.

Never trust client-supplied filenames or headers when PUBLIC_BUILDATHON_DEMO=true.
"""

from __future__ import annotations

import hashlib

from fastapi import HTTPException, status

from app.config import Settings

# Verified SHA-256 digests of the 4 non-sensitive synthetic samples in frontend/public/samples/
APPROVED_SYNTHETIC_SAMPLE_SHA256: dict[str, str] = {
    "71e5ea626a2b18ed826cacb3549e55d9a3c4edf3e701011d4fc59b8fd39e3355": "sample_kiryana_quotation.png",
    "b1bc8e6817f723bda4e555c7ac8bfd3163c1042a5d5082f20648e8ef7f928520": "sample_overcharge_receipt.png",
    "5592a56071cc82dd633c8625973dd10bc89d14abab84a2dfddba1f410d22646e": "sample_printed_receipt.png",
    "3bb10141b45bf806f5f563cf596a095a3f382d76dcc0eb175d97b64794a28618": "sample_shelf_tag.png",
}


def enforce_public_demo_sample_only(settings: Settings, raw_bytes: bytes) -> None:
    """Reject non-approved uploads in Public Buildathon Demo mode using SHA-256 content hashes."""
    if not settings.public_buildathon_demo:
        return
    digest = hashlib.sha256(raw_bytes).hexdigest().lower()
    if digest not in APPROVED_SYNTHETIC_SAMPLE_SHA256:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "demo_privacy_restriction: Public Buildathon demo restricts external AI "
                "image extraction to verified built-in synthetic sample images."
            ),
        )
