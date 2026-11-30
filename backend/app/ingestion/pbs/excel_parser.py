"""Deterministic Excel parser for authentic PBS Weekly SPI Appendix-A workbooks."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

import openpyxl

PARSER_VERSION = "pbs_spi_xlsx_v1"
CITY_HEADER_RE = re.compile(r"^([A-Za-z\s\-]+?)\s*\((\d{2})\)$")
DATE_ROW_RE = re.compile(r"PRICES\s+ON\s+(\d{2})-(\d{2})-(\d{4})", re.IGNORECASE)


class PBSParseError(ValueError):
    """Raised when an Excel file does not conform to the expected PBS Appendix-A schema."""


@dataclass(frozen=True)
class RawPBSObservation:
    worksheet: str
    source_row: int
    item_number: int
    original_description: str
    original_unit: str
    city_name_raw: str
    pbs_city_code: str
    observation_date: date
    min_raw: str | None
    avg_raw: str | None
    max_raw: str | None
    min_pkr: Decimal | None
    avg_pkr: Decimal | None
    max_pkr: Decimal | None


@dataclass
class PBSParseResult:
    parser_version: str
    worksheet: str
    observation_date: date
    rows: list[RawPBSObservation] = field(default_factory=list)
    rejected: list[dict[str, str | int]] = field(default_factory=list)
    cities_found: list[tuple[str, str]] = field(default_factory=list)


def _parse_cell_decimal(val: object) -> tuple[Decimal | None, str | None]:
    if val is None:
        return None, None
    raw = str(val).strip()
    if not raw or raw.upper() in {"N.A.", "NA", "-", "--", "NULL"}:
        return None, raw
    cleaned = raw.replace(",", "")
    try:
        dec = Decimal(cleaned)
    except InvalidOperation:
        return None, raw
    if not dec.is_finite():
        return None, raw
    return dec, raw


class PBSExcelParser:
    """Parse PBS Weekly SPI Appendix-A Excel workbooks into structured city-level observations."""

    def parse_file(self, file_path: Path) -> PBSParseResult:
        wb = openpyxl.load_workbook(file_path, data_only=True)
        if "Appendix-A" not in wb.sheetnames:
            raise PBSParseError(
                f"Expected worksheet 'Appendix-A' not found (available: {wb.sheetnames})."
            )

        ws = wb["Appendix-A"]
        rows: list[RawPBSObservation] = []
        rejected: list[dict[str, str | int]] = []
        cities_found: list[tuple[str, str]] = []
        detected_date: date | None = None

        current_cities: list[tuple[int, str, str]] = []  # (start_col, city_name, city_code)
        block_date: date | None = None

        for r_idx in range(1, ws.max_row + 1):
            c1 = ws.cell(r_idx, 1).value
            c2 = ws.cell(r_idx, 2).value
            c3 = ws.cell(r_idx, 3).value
            c4 = ws.cell(r_idx, 4).value

            # Detect city block header row (SL. | None | None | Islamabad (01) ...)
            if str(c1 or "").strip().upper() == "SL.":
                next_cities: list[tuple[int, str, str]] = []
                for col in range(4, ws.max_column + 1):
                    hdr = str(ws.cell(r_idx, col).value or "").strip()
                    m = CITY_HEADER_RE.match(hdr)
                    if m:
                        sub1 = str(ws.cell(r_idx + 1, col).value or "").strip().upper()
                        sub2 = str(ws.cell(r_idx + 1, col + 1).value or "").strip().upper()
                        sub3 = str(ws.cell(r_idx + 1, col + 2).value or "").strip().upper()
                        if (sub1, sub2, sub3) == ("MIN", "AVG", "MAX"):
                            cname = m.group(1).strip()
                            ccode = m.group(2).strip()
                            next_cities.append((col, cname, ccode))
                            if (cname, ccode) not in cities_found:
                                cities_found.append((cname, ccode))
                current_cities = next_cities
                continue

            # Detect observation date banner row (PRICES ON DD-MM-YYYY)
            if c4 and isinstance(c4, str):
                dm = DATE_ROW_RE.search(c4)
                if dm:
                    block_date = date(int(dm.group(3)), int(dm.group(2)), int(dm.group(1)))
                    if detected_date is None:
                        detected_date = block_date
                    continue

            # Skip non-item rows (column numbering row [1, 2, 3...], blanks, footnotes)
            if not isinstance(c1, int) or c1 < 1 or c1 > 100:
                continue
            if not isinstance(c2, str) or not c2.strip():
                continue
            if not current_cities or block_date is None:
                continue

            desc = " ".join(c2.strip().split())
            unit_raw = str(c3 or "").strip()

            for start_col, cname, ccode in current_cities:
                min_dec, min_raw = _parse_cell_decimal(ws.cell(r_idx, start_col).value)
                avg_dec, avg_raw = _parse_cell_decimal(ws.cell(r_idx, start_col + 1).value)
                max_dec, max_raw = _parse_cell_decimal(ws.cell(r_idx, start_col + 2).value)

                # PBS encodes unavailable city observations as 0, 0, 0 — never import zero as a real price
                if (
                    (min_dec is None or min_dec == 0)
                    and (avg_dec is None or avg_dec == 0)
                    and (max_dec is None or max_dec == 0)
                ):
                    rejected.append(
                        {
                            "row": r_idx,
                            "item": desc,
                            "city": cname,
                            "reason": "missing_or_zero_observation",
                        }
                    )
                    continue

                # Validate non-negative and MIN <= AVG <= MAX when all three exist
                if any(v is not None and v <= 0 for v in (min_dec, avg_dec, max_dec)):
                    rejected.append(
                        {
                            "row": r_idx,
                            "item": desc,
                            "city": cname,
                            "reason": "non_positive_price_value",
                        }
                    )
                    continue

                if (
                    min_dec is not None
                    and avg_dec is not None
                    and max_dec is not None
                    and not (min_dec <= avg_dec <= max_dec)
                ):
                    rejected.append(
                        {
                            "row": r_idx,
                            "item": desc,
                            "city": cname,
                            "reason": f"inconsistent_range: min={min_dec} avg={avg_dec} max={max_dec}",
                        }
                    )
                    continue

                rows.append(
                    RawPBSObservation(
                        worksheet="Appendix-A",
                        source_row=r_idx,
                        item_number=c1,
                        original_description=desc,
                        original_unit=unit_raw,
                        city_name_raw=cname,
                        pbs_city_code=ccode,
                        observation_date=block_date,
                        min_raw=min_raw,
                        avg_raw=avg_raw,
                        max_raw=max_raw,
                        min_pkr=min_dec,
                        avg_pkr=avg_dec,
                        max_pkr=max_dec,
                    )
                )

        if not cities_found or detected_date is None or not rows:
            raise PBSParseError(
                "Workbook did not match expected PBS Appendix-A city/price table structure."
            )

        return PBSParseResult(
            parser_version=PARSER_VERSION,
            worksheet="Appendix-A",
            observation_date=detected_date,
            rows=rows,
            rejected=rejected,
            cities_found=cities_found,
        )
