"""Strict GS1 barcode validation, GTIN-14 canonicalization, and lookup key separation."""

from dataclasses import dataclass
from typing import Literal

BarcodeFormat = Literal["EAN_8", "UPC_A", "EAN_13", "GTIN_14"]

_LENGTH_TO_FORMAT: dict[int, BarcodeFormat] = {
    8: "EAN_8",
    12: "UPC_A",
    13: "EAN_13",
    14: "GTIN_14",
}

MAX_RAW_BARCODE_LENGTH = 64


class BarcodeValidationError(ValueError):
    """Raised when a barcode fails GS1 length, character, all-zero, or check-digit rules."""

    def __init__(self, message: str, *, code: str = "INVALID_BARCODE") -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True, slots=True)
class ValidatedBarcode:
    """Validated barcode keeping canonical internal GTIN-14 separate from external input."""

    raw_input: str
    submitted: str
    barcode_format: BarcodeFormat
    gtin14: str


def _compute_gs1_check_digit(body_digits: str) -> int:
    """Calculate the GS1 Mod-10 check digit over payload digits (excluding trailing check)."""
    total = 0
    for idx, ch in enumerate(reversed(body_digits)):
        weight = 3 if idx % 2 == 0 else 1
        total += int(ch) * weight
    return (10 - (total % 10)) % 10


def validate_barcode(raw_barcode: str) -> ValidatedBarcode:
    """Validate a barcode strictly per D-M1-03 without UPC-E expansion.

    - Trims surrounding whitespace only.
    - Accepts only ASCII numeric strings of length 8, 12, 13, or 14.
    - Interprets all 8-digit inputs as EAN-8 (UPC-E is unsupported in M1).
    - Rejects all-zero barcodes even though their Mod-10 check digit is mathematically 0.
    - Derives 14-digit ``gtin14`` strictly for internal canonical identification while
      retaining the unpadded ``submitted`` barcode for provenance and external lookups.
    """
    if not isinstance(raw_barcode, str):
        raise BarcodeValidationError("Barcode must be a string.")

    cleaned = raw_barcode.strip()
    if not cleaned:
        raise BarcodeValidationError("Barcode must not be empty.")

    if len(raw_barcode) > MAX_RAW_BARCODE_LENGTH:
        raise BarcodeValidationError(
            f"Barcode input exceeds maximum supported length of {MAX_RAW_BARCODE_LENGTH}."
        )

    if not (cleaned.isascii() and cleaned.isdigit()):
        raise BarcodeValidationError(
            "Barcode must contain ASCII digits only (surrounding whitespace allowed)."
        )

    barcode_format = _LENGTH_TO_FORMAT.get(len(cleaned))
    if barcode_format is None:
        raise BarcodeValidationError(
            f"Unsupported barcode length {len(cleaned)}; allowed lengths are 8, 12, 13, or 14."
        )

    if set(cleaned) == {"0"}:
        raise BarcodeValidationError("All-zero barcodes are not valid GS1 identifiers.")

    expected_check = _compute_gs1_check_digit(cleaned[:-1])
    actual_check = int(cleaned[-1])
    if actual_check != expected_check:
        raise BarcodeValidationError("Invalid GS1 check digit.")

    return ValidatedBarcode(
        raw_input=raw_barcode,
        submitted=cleaned,
        barcode_format=barcode_format,
        gtin14=cleaned.zfill(14),
    )


def to_gtin14(raw_barcode: str) -> str:
    """Validate and return the internal canonical 14-digit GTIN-14 string."""
    return validate_barcode(raw_barcode).gtin14


def select_off_lookup_barcode(
    validated: ValidatedBarcode,
    source_product_id: str | None = None,
) -> str:
    """Select the external Open Food Facts lookup barcode.

    Uses ``source_product_id`` when refreshing an existing record (if non-empty),
    otherwise uses the preserved unpadded ``validated.submitted`` barcode — never
    blindly substituting the zero-padded internal ``gtin14``.
    """
    if source_product_id is not None:
        trimmed = source_product_id.strip()
        if trimmed:
            return trimmed
    return validated.submitted
