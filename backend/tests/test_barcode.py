"""Unit tests for strict GS1 barcode validation and canonical identity separation."""

from __future__ import annotations

import pytest

from app.services.barcode import (
    BarcodeValidationError,
    select_off_lookup_barcode,
    to_gtin14,
    validate_barcode,
)


@pytest.mark.parametrize(
    ("raw_barcode", "expected_submitted", "expected_format", "expected_gtin14"),
    [
        ("96385074", "96385074", "EAN_8", "00000096385074"),
        ("01234565", "01234565", "EAN_8", "00000001234565"),
        ("012345678905", "012345678905", "UPC_A", "00012345678905"),
        ("3017620422003", "3017620422003", "EAN_13", "03017620422003"),
        ("10012345678902", "10012345678902", "GTIN_14", "10012345678902"),
        ("  3017620422003\n", "3017620422003", "EAN_13", "03017620422003"),
    ],
)
def test_validate_barcode_supported_lengths_and_formats(
    raw_barcode: str,
    expected_submitted: str,
    expected_format: str,
    expected_gtin14: str,
) -> None:
    """Valid 8, 12, 13, and 14 digit GS1 codes map to expected format and GTIN-14."""
    result = validate_barcode(raw_barcode)
    assert result.raw_input == raw_barcode
    assert result.submitted == expected_submitted
    assert result.barcode_format == expected_format
    assert result.gtin14 == expected_gtin14
    assert to_gtin14(raw_barcode) == expected_gtin14


def test_eight_digit_upc_e_style_code_not_expanded() -> None:
    """Eight-digit inputs are strictly EAN-8; UPC-E expansion must never occur."""
    # Valid EAN-8 (01234565) is never expanded to 12-digit UPC-A
    result = validate_barcode("01234565")
    assert result.barcode_format == "EAN_8"
    assert result.submitted == "01234565"
    assert result.gtin14 == "00000001234565"


def test_upca_and_zero_prefixed_ean13_share_gtin14_but_preserve_original() -> None:
    """Equivalent UPC-A and 0-prefixed EAN-13 collapse internally without losing lookup key."""
    upca = validate_barcode("012345678905")
    ean13 = validate_barcode("0012345678905")

    assert upca.gtin14 == ean13.gtin14 == "00012345678905"
    assert select_off_lookup_barcode(upca) == "012345678905"
    assert select_off_lookup_barcode(ean13) == "0012345678905"
    assert select_off_lookup_barcode(upca, source_product_id="0012345678905") == "0012345678905"
    assert select_off_lookup_barcode(upca, source_product_id="   ") == "012345678905"


@pytest.mark.parametrize(
    "bad_input",
    [
        "",
        "   ",
        "1234567",  # 7 digits
        "123456789",  # 9 digits
        "1234567890",  # 10 digits
        "12345678901",  # 11 digits
        "123456789012345",  # 15 digits
        "3017 620422003",  # internal whitespace
        "301762042200a",  # non-digit
        "+3017620422003",  # sign prefix
        "301762042200\u0663",  # non-ASCII Unicode digit
        "96385075",  # bad EAN-8 check digit
        "012345678906",  # bad UPC-A check digit
        "3017620422004",  # bad EAN-13 check digit
        "10012345678903",  # bad GTIN-14 check digit
        "00000000",  # all-zero 8-digit
        "000000000000",  # all-zero 12-digit
        "0000000000000",  # all-zero 13-digit
        "00000000000000",  # all-zero 14-digit
        "0" * 70,  # over raw max length
    ],
)
def test_validate_barcode_rejects_invalid_and_all_zero_inputs(bad_input: str) -> None:
    """Invalid lengths, characters, check digits, and all-zero inputs fail with INVALID_BARCODE."""
    with pytest.raises(BarcodeValidationError) as exc_info:
        validate_barcode(bad_input)
    assert exc_info.value.code == "INVALID_BARCODE"
