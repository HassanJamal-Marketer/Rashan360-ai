"""Safe, SSRF-protected official source document downloader with SHA-256 hashing."""

from __future__ import annotations

import hashlib
import ipaddress
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import httpx

APPROVED_DOMAINS = frozenset(
    {
        "www.pbs.gov.pk",
        "pbs.gov.pk",
        "doi.punjab.gov.pk",
    }
)

ALLOWED_CONTENT_TYPES = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.ms-excel",
    "application/pdf",
    "text/csv",
    "application/octet-stream",
)

DISALLOWED_EXTENSIONS = frozenset({".exe", ".bat", ".cmd", ".ps1", ".sh", ".msi", ".dll", ".js"})
MAX_DOWNLOAD_BYTES = 15 * 1024 * 1024  # 15 MB
SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]")


class DownloadSecurityError(ValueError):
    """Raised when a URL, redirect, content type, or file size violates safety rules."""


@dataclass(frozen=True)
class DownloadedDocument:
    url: str
    final_url: str
    file_path: Path
    file_name: str
    content_type: str
    size_bytes: int
    sha256: str


def validate_approved_url(url: str) -> str:
    """Validate URL scheme, host allowlist, and block localhost/private IP SSRF targets."""
    parsed = urlparse(url.strip())
    if parsed.scheme != "https":
        raise DownloadSecurityError(f"Only HTTPS URLs are permitted (got '{parsed.scheme}').")

    hostname = (parsed.hostname or "").lower()
    if not hostname or hostname in {"localhost", "127.0.0.1", "::1"}:
        raise DownloadSecurityError("Localhost destinations are forbidden.")

    # Reject raw IP literals (private, loopback, link-local, or public)
    try:
        ipaddress.ip_address(hostname)
        raise DownloadSecurityError("Direct IP address URLs are forbidden.")
    except ValueError:
        pass

    if hostname not in APPROVED_DOMAINS:
        raise DownloadSecurityError(
            f"Domain '{hostname}' is not in the approved government allowlist."
        )

    lower_path = parsed.path.lower()
    for ext in DISALLOWED_EXTENSIONS:
        if lower_path.endswith(ext):
            raise DownloadSecurityError(f"Executable file extension '{ext}' is forbidden.")

    return url.strip()


def sanitize_filename(raw_name: str) -> str:
    """Produce a safe basename without path traversal characters."""
    base = Path(raw_name).name
    cleaned = SAFE_NAME_RE.sub("_", base).strip("._")
    return cleaned or "downloaded_document.bin"


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class SafeSourceDownloader:
    """Download approved government price documents with strict SSRF and size guards."""

    def __init__(
        self,
        destination_dir: Path,
        *,
        timeout_seconds: float = 25.0,
        max_retries: int = 2,
        max_bytes: int = MAX_DOWNLOAD_BYTES,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.destination_dir = destination_dir.resolve()
        self.destination_dir.mkdir(parents=True, exist_ok=True)
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.max_bytes = max_bytes
        self._transport = transport

    def download(self, url: str) -> DownloadedDocument:
        validated_url = validate_approved_url(url)
        headers = {
            "User-Agent": "Rashan360-AI/0.1 (Pakistan public open-data client)"
        }

        last_error: Exception | None = None
        for _ in range(self.max_retries + 1):
            try:
                with httpx.Client(
                    timeout=self.timeout_seconds,
                    follow_redirects=False,
                    headers=headers,
                    transport=self._transport,
                ) as client:
                    current_url = validated_url
                    for _hop in range(5):
                        resp = client.get(current_url)
                        if resp.status_code in {301, 302, 303, 307, 308}:
                            location = resp.headers.get("location")
                            if not location:
                                raise DownloadSecurityError("Redirect without Location header.")
                            current_url = validate_approved_url(location)
                            continue
                        break
                    else:
                        raise DownloadSecurityError("Too many redirects.")

                    if resp.status_code != 200:
                        raise RuntimeError(
                            f"Download failed with HTTP {resp.status_code} for {current_url}"
                        )

                    ct = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
                    if ct and not any(ct.startswith(allowed) for allowed in ALLOWED_CONTENT_TYPES):
                        raise DownloadSecurityError(f"Unexpected content-type '{ct}'.")

                    content = resp.content
                    if len(content) == 0:
                        raise DownloadSecurityError("Downloaded document is empty.")
                    if len(content) > self.max_bytes:
                        raise DownloadSecurityError(
                            f"Document exceeds maximum allowed size ({self.max_bytes} bytes)."
                        )

                    fname = sanitize_filename(urlparse(current_url).path.rsplit("/", 1)[-1])
                    target_path = (self.destination_dir / fname).resolve()
                    if target_path.parent != self.destination_dir:
                        raise DownloadSecurityError("Path traversal blocked.")

                    target_path.write_bytes(content)
                    return DownloadedDocument(
                        url=validated_url,
                        final_url=current_url,
                        file_path=target_path,
                        file_name=fname,
                        content_type=ct or "application/octet-stream",
                        size_bytes=len(content),
                        sha256=compute_sha256(content),
                    )
            except (DownloadSecurityError, RuntimeError):
                raise
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc

        raise RuntimeError(f"Download failed after retries: {last_error}")
