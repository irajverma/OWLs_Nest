# barcode-validation Specification

## Purpose

Defines Milestone 1 backend barcode parsing, GS1 check-digit validation, internal GTIN-14 canonicalization, and original barcode preservation requirements (`D-M1-03`).

## ADDED Requirements

### Requirement: Strict GS1 barcode format and check-digit validation

The backend MUST accept only valid GS1 numeric barcodes of length `8`, `12`, `13`, or `14` digits with a valid GS1 check digit, MUST reject all-zero barcodes even when their GS1 check digit is mathematically valid, and MUST reject non-digit inputs, invalid lengths (such as `9` to `11` digits), and invalid check digits.

#### Scenario: Supported GS1 barcode length with valid check digit is accepted
- **WHEN** a client supplies a non-zero `8`, `12`, `13`, or `14` digit numeric barcode whose GS1 check digit matches the calculated check digit
- **THEN** validation succeeds and classifies the identifier without error

#### Scenario: Unsupported length, all-zero input, or bad check digit is rejected
- **WHEN** a client supplies an input of invalid length (such as `9`–`11` digits), non-numeric characters, an all-zero barcode, or an invalid GS1 check digit
- **THEN** validation fails deterministically with a client-facing validation error before any external lookup occurs

### Requirement: Eight-digit barcodes treated as EAN-8 without UPC-E expansion

The backend MUST interpret valid `8`-digit barcodes as EAN-8 and MUST NOT perform UPC-E recognition or expansion heuristics in M1.

#### Scenario: Eight-digit barcode is handled as EAN-8
- **WHEN** a valid `8`-digit GS1 barcode is submitted
- **THEN** it is interpreted as EAN-8 and zero-padded only when deriving its internal `gtin14` key, without attempting UPC-E expansion

### Requirement: Separate internal GTIN-14 identity from preserved lookup barcode

The backend MUST normalize valid identifiers to `gtin14` strictly as the internal canonical database identity, MUST preserve the original submitted/source barcode in lookup provenance, and MUST use the appropriate preserved/unpadded external barcode when querying Open Food Facts rather than blindly sending a zero-padded GTIN-14.

#### Scenario: Canonical internal lookup uses GTIN-14 while OFF lookup preserves original barcode
- **WHEN** a client submits a valid `12`-digit UPC-A or `13`-digit EAN-13 barcode
- **THEN** internal persistence and cache lookup resolve against its `14`-digit canonical `gtin14` key while external Open Food Facts requests and lookup provenance retain the original unpadded barcode representation
