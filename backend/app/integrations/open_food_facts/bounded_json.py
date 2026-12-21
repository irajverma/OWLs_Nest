"""Bounded RFC 8259 JSON parser, canonical snapshot serializer, and exact-Decimal hasher.

Pure-Python iterative (zero-recursion) implementation enforcing pre-tree structural,
string, and numeric limits before full Python object-graph allocation:
- ``MAX_BYTES`` checked prior to UTF-8 decoding.
- ``MAX_DEPTH``, ``MAX_CONTAINER_ELEMENTS``, ``MAX_TOTAL_NODES`` (counting every
  container, object key string, and scalar value), ``MAX_KEY_CHARS``,
  ``MAX_STRING_CHARS``, ``MAX_TOTAL_STRING_CHARS``, ``MAX_NUMBER_CHARS``, and
  ``MAX_ABS_EXPONENT`` enforced incrementally during scanning.
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Literal

from app.integrations.open_food_facts.exceptions import OFFMalformedResponseError

if TYPE_CHECKING:
    from collections.abc import Sequence

MAX_BYTES = 2 * 1024 * 1024  # 2 MiB
MAX_DEPTH = 32
MAX_CONTAINER_ELEMENTS = 10_000
MAX_TOTAL_NODES = 100_000
MAX_KEY_CHARS = 4_096
MAX_STRING_CHARS = 262_144
MAX_TOTAL_STRING_CHARS = 2 * 1024 * 1024
MAX_NUMBER_CHARS = 128
MAX_ABS_EXPONENT = 1_000

_PLAIN_DECIMAL_MIN_ADJ_EXP = -6
_PLAIN_DECIMAL_MAX_ADJ_EXP = 20

_RFC8259_WHITESPACE = frozenset((" ", "\t", "\n", "\r"))
_WS_RUN_RE = re.compile(r"[ \t\n\r]+")
_STR_SPECIAL_RE = re.compile(r'["\\\x00-\x1f]')
_NUMBER_LEX_RE = re.compile(
    r"-?(?:0(?![0-9])|[1-9][0-9]{0,130})(?:\.[0-9]{1,130})?(?:[eE]([+-]?[0-9]{1,16}))?"
)
_HEX4_RE = re.compile(r"^[0-9a-fA-F]{4}\Z")
_CONTROL_ESCAPE_MAP: dict[int, str] = {
    0x08: r"\b",
    0x09: r"\t",
    0x0A: r"\n",
    0x0C: r"\f",
    0x0D: r"\r",
    0x22: r"\"",
    0x5C: r"\\",
}
_OBSERVATION_HASH_FIELDS: tuple[str, ...] = (
    "basis",
    "canonical_nutrient_key",
    "canonical_unit",
    "canonical_value_numeric",
    "eligibility_status",
    "modifier",
    "notes",
    "observation_ordinal",
    "preparation",
    "raw_basis",
    "raw_basis_truncated",
    "raw_basis_value_type",
    "raw_modifier",
    "raw_nutrient_key",
    "raw_unit",
    "raw_value_numeric",
    "raw_value_text",
    "set_kind",
    "set_ordinal",
    "source_class",
    "value_computed_numeric",
)


class CanonicalSerializationError(ValueError):
    """Raised when an unsupported Python type or non-finite/out-of-bounds value is serialized."""


@dataclass(frozen=True, slots=True)
class BoundedJsonLimits:
    """Resource boundaries enforced by the bounded RFC 8259 JSON parser."""

    max_bytes: int = MAX_BYTES
    max_depth: int = MAX_DEPTH
    max_container_elements: int = MAX_CONTAINER_ELEMENTS
    max_total_nodes: int = MAX_TOTAL_NODES
    max_key_chars: int = MAX_KEY_CHARS
    max_string_chars: int = MAX_STRING_CHARS
    max_total_string_chars: int = MAX_TOTAL_STRING_CHARS
    max_number_chars: int = MAX_NUMBER_CHARS
    max_abs_exponent: int = MAX_ABS_EXPONENT

    def __post_init__(self) -> None:
        for field_name in (
            "max_bytes",
            "max_depth",
            "max_container_elements",
            "max_total_nodes",
            "max_key_chars",
            "max_string_chars",
            "max_total_string_chars",
            "max_number_chars",
        ):
            if getattr(self, field_name) <= 0:
                raise ValueError(f"{field_name} must be positive.")
        if self.max_abs_exponent < 0:
            raise ValueError("max_abs_exponent must be non-negative.")
        if self.max_depth > MAX_DEPTH:
            raise ValueError(f"max_depth must not exceed {MAX_DEPTH}.")
        if self.max_number_chars > MAX_NUMBER_CHARS:
            raise ValueError(f"max_number_chars must not exceed {MAX_NUMBER_CHARS}.")
        if self.max_abs_exponent > MAX_ABS_EXPONENT:
            raise ValueError(f"max_abs_exponent must not exceed {MAX_ABS_EXPONENT}.")


DEFAULT_JSON_LIMITS = BoundedJsonLimits()


@dataclass(slots=True)
class _ContainerFrame:
    """Explicit stack frame avoiding Python call-stack recursion."""

    kind: Literal["object", "array"]
    container: dict[str, Any] | list[Any]
    # Object state: 'key_or_end' -> 'colon' -> 'value' -> 'comma_or_end'
    # Array state:  'value_or_end' -> 'comma_or_end'
    expect: str
    pending_key: str | None = None
    element_count: int = 0


def _skip_ws(text: str, pos: int, n: int) -> int:
    if pos < n and text[pos] in _RFC8259_WHITESPACE:
        m = _WS_RUN_RE.match(text, pos)
        return m.end() if m is not None else pos
    return pos


def _parse_hex4(text: str, pos: int, n: int, http_status: int | None) -> int:
    if pos + 4 > n:
        raise OFFMalformedResponseError(
            "Truncated Unicode escape in Open Food Facts JSON response.",
            http_status=http_status,
        )
    digits = text[pos : pos + 4]
    if _HEX4_RE.match(digits) is None:
        raise OFFMalformedResponseError(
            "Invalid hex digits in Unicode escape in Open Food Facts JSON response.",
            http_status=http_status,
        )
    return int(digits, 16)


def _scan_string(
    text: str,
    pos: int,
    n: int,
    *,
    is_key: bool,
    total_str_chars: int,
    limits: BoundedJsonLimits,
    http_status: int | None,
) -> tuple[str, int, int]:
    """Scan and validate a quoted RFC 8259 string incrementally with surrogate checks."""
    # Caller already matched opening quote at text[pos - 1].
    char_limit = limits.max_key_chars if is_key else limits.max_string_chars
    chunks: list[str] | None = None
    seg_start = pos
    cur_len = 0

    while True:
        match = _STR_SPECIAL_RE.search(text, pos)
        if match is None:
            raise OFFMalformedResponseError(
                "Unterminated JSON string in Open Food Facts response.",
                http_status=http_status,
            )
        mpos = match.start()
        seg_len = mpos - pos
        cur_len += seg_len
        if cur_len > char_limit:
            kind_label = "object key" if is_key else "string"
            raise OFFMalformedResponseError(
                f"JSON {kind_label} exceeds maximum length of {char_limit} characters.",
                http_status=http_status,
            )
        if total_str_chars + cur_len > limits.max_total_string_chars:
            raise OFFMalformedResponseError(
                "JSON payload exceeds maximum cumulative string character limit.",
                http_status=http_status,
            )

        ch = text[mpos]
        if ch == '"':
            tail = text[seg_start:mpos]
            result = tail if chunks is None else "".join((*chunks, tail))
            return result, mpos + 1, total_str_chars + cur_len

        if ch < "\x20":
            raise OFFMalformedResponseError(
                "Unescaped control character in JSON string.",
                http_status=http_status,
            )

        # Escape sequence at mpos (`\`).
        if chunks is None:
            chunks = []
        if mpos > seg_start:
            chunks.append(text[seg_start:mpos])

        esc_pos = mpos + 1
        if esc_pos >= n:
            raise OFFMalformedResponseError(
                "Unterminated escape sequence in JSON string.",
                http_status=http_status,
            )
        esc = text[esc_pos]
        if esc == '"':
            decoded = '"'
            next_pos = esc_pos + 1
        elif esc == "\\":
            decoded = "\\"
            next_pos = esc_pos + 1
        elif esc == "/":
            decoded = "/"
            next_pos = esc_pos + 1
        elif esc == "b":
            decoded = "\b"
            next_pos = esc_pos + 1
        elif esc == "f":
            decoded = "\f"
            next_pos = esc_pos + 1
        elif esc == "n":
            decoded = "\n"
            next_pos = esc_pos + 1
        elif esc == "r":
            decoded = "\r"
            next_pos = esc_pos + 1
        elif esc == "t":
            decoded = "\t"
            next_pos = esc_pos + 1
        elif esc == "u":
            code = _parse_hex4(text, esc_pos + 1, n, http_status)
            next_pos = esc_pos + 5
            if 0xD800 <= code <= 0xDBFF:
                # High surrogate must be paired immediately with `\uXXXX` low surrogate.
                if next_pos + 2 > n or text[next_pos] != "\\" or text[next_pos + 1] != "u":
                    raise OFFMalformedResponseError(
                        "Unpaired high UTF-16 surrogate in JSON string.",
                        http_status=http_status,
                    )
                low = _parse_hex4(text, next_pos + 2, n, http_status)
                if not (0xDC00 <= low <= 0xDFFF):
                    raise OFFMalformedResponseError(
                        "Invalid low UTF-16 surrogate pair in JSON string.",
                        http_status=http_status,
                    )
                decoded = chr(0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00))
                next_pos += 6
            elif 0xDC00 <= code <= 0xDFFF:
                raise OFFMalformedResponseError(
                    "Unpaired low UTF-16 surrogate in JSON string.",
                    http_status=http_status,
                )
            else:
                decoded = chr(code)
        else:
            raise OFFMalformedResponseError(
                f"Invalid JSON escape sequence '\\{esc}'.",
                http_status=http_status,
            )

        cur_len += 1
        if cur_len > char_limit:
            kind_label = "object key" if is_key else "string"
            raise OFFMalformedResponseError(
                f"JSON {kind_label} exceeds maximum length of {char_limit} characters.",
                http_status=http_status,
            )
        if total_str_chars + cur_len > limits.max_total_string_chars:
            raise OFFMalformedResponseError(
                "JSON payload exceeds maximum cumulative string character limit.",
                http_status=http_status,
            )

        chunks.append(decoded)
        pos = next_pos
        seg_start = next_pos


def _scan_number(
    text: str,
    start: int,
    n: int,
    *,
    parse_float: Literal["decimal", "float"],
    limits: BoundedJsonLimits,
    http_status: int | None,
) -> tuple[int | Decimal | float, int]:
    """Scan an RFC 8259 number via bounded C regex, validating length and exponent first."""
    m = _NUMBER_LEX_RE.match(text, start)
    if m is None:
        raise OFFMalformedResponseError(
            "Invalid numeric token in JSON.",
            http_status=http_status,
        )
    end = m.end()
    # If stopped at greedy cap or invalid trailing numeric char like `01`, `1.`, `.` or overflow digits:
    if end < n:
        nxt = text[end]
        if ("0" <= nxt <= "9") or nxt in (".", "e", "E"):
            # Distinguish leading-zero (`01`), truncated exp/frac (`1.`, `1e`), vs >130 digit overflow
            raise OFFMalformedResponseError(
                "Malformed or oversized numeric token in JSON.",
                http_status=http_status,
            )

    if end - start > limits.max_number_chars:
        raise OFFMalformedResponseError(
            f"JSON number exceeds {limits.max_number_chars} characters.",
            http_status=http_status,
        )

    exp_group = m.group(1)
    if exp_group is not None:
        exp_abs = abs(int(exp_group))
        if exp_abs > limits.max_abs_exponent:
            raise OFFMalformedResponseError(
                f"JSON numeric exponent exceeds ±{limits.max_abs_exponent}.",
                http_status=http_status,
            )

    lexeme = text[start:end]
    if exp_group is None and "." not in lexeme:
        return int(lexeme), end

    if parse_float == "decimal":
        dec_val = Decimal(lexeme)
        tup = dec_val.as_tuple()
        exp = tup.exponent
        if (
            not isinstance(exp, int)
            or abs(exp) > limits.max_abs_exponent
            or (
                any(d != 0 for d in tup.digits)
                and abs(dec_val.adjusted()) > limits.max_abs_exponent
            )
        ):
            raise OFFMalformedResponseError(
                f"Decimal exponent exceeds ±{limits.max_abs_exponent}.",
                http_status=http_status,
            )
        return dec_val, end

    float_val = float(lexeme)
    if not math.isfinite(float_val):
        raise OFFMalformedResponseError(
            "Non-finite floating-point overflow in JSON.",
            http_status=http_status,
        )
    return float_val, end


def parse_bounded_json_text(
    text: str,
    *,
    parse_float: Literal["decimal", "float"] = "decimal",
    reject_duplicate_keys: bool = True,
    require_object_root: bool = True,
    limits: BoundedJsonLimits = DEFAULT_JSON_LIMITS,
    http_status: int | None = None,
) -> Any:
    """Parse already-decoded JSON text iteratively with strict RFC 8259 & resource bounds."""
    if not isinstance(text, str):
        raise TypeError(f"Expected str JSON text, got {type(text).__name__}.")
    if parse_float not in ("decimal", "float"):
        raise ValueError(f"Unsupported parse_float mode: {parse_float!r}.")

    # Every Unicode character encodes to at least 1 UTF-8 byte; reject oversized raw text in O(1).
    n = len(text)
    if n > limits.max_bytes:
        raise OFFMalformedResponseError(
            f"JSON payload exceeds maximum allowed size of {limits.max_bytes} bytes.",
            http_status=http_status,
        )

    pos = _skip_ws(text, 0, n)
    if pos >= n:
        raise OFFMalformedResponseError("Empty JSON payload.", http_status=http_status)

    stack: list[_ContainerFrame] = []
    root_assigned = False
    root_value: Any = None
    total_nodes = 0
    total_str_chars = 0

    def _bump_nodes(count: int = 1) -> None:
        nonlocal total_nodes
        total_nodes += count
        if total_nodes > limits.max_total_nodes:
            raise OFFMalformedResponseError(
                f"JSON payload exceeds maximum {limits.max_total_nodes} nodes.",
                http_status=http_status,
            )

    def _attach_value(val: Any) -> None:
        nonlocal root_assigned, root_value
        if not stack:
            root_value = val
            root_assigned = True
            return
        top = stack[-1]
        if top.kind == "array":
            top.element_count += 1
            if top.element_count > limits.max_container_elements:
                raise OFFMalformedResponseError(
                    f"JSON array exceeds maximum {limits.max_container_elements} elements.",
                    http_status=http_status,
                )
            assert isinstance(top.container, list)
            top.container.append(val)
            top.expect = "comma_or_end"
            return

        assert top.kind == "object" and isinstance(top.container, dict)
        assert top.pending_key is not None
        # New entry count was checked when key was parsed.
        top.container[top.pending_key] = val
        top.pending_key = None
        top.expect = "comma_or_end"

    while True:
        pos = _skip_ws(text, pos, n)
        if not stack:
            if root_assigned:
                if pos < n:
                    raise OFFMalformedResponseError(
                        "Trailing content after JSON root value.",
                        http_status=http_status,
                    )
                return root_value
            # Root value start
            if pos >= n:
                raise OFFMalformedResponseError("Unexpected end of JSON.", http_status=http_status)
            ch = text[pos]
            if require_object_root and ch != "{":
                raise OFFMalformedResponseError(
                    "Open Food Facts response JSON root must be an object.",
                    http_status=http_status,
                )
        else:
            top = stack[-1]
            if pos >= n:
                raise OFFMalformedResponseError(
                    "Unexpected end of JSON inside open container.",
                    http_status=http_status,
                )
            ch = text[pos]
            if top.kind == "object":
                if top.expect == "key_or_end":
                    if ch == "}":
                        if top.element_count > 0:
                            raise OFFMalformedResponseError(
                                "Trailing comma in JSON object.",
                                http_status=http_status,
                            )
                        closed = stack.pop().container
                        pos += 1
                        _attach_value(closed)
                        continue
                    if ch != '"':
                        raise OFFMalformedResponseError(
                            "Expected JSON object key string.",
                            http_status=http_status,
                        )
                    _bump_nodes(1)  # Count every allocated object key string node.
                    key, pos, total_str_chars = _scan_string(
                        text,
                        pos + 1,
                        n,
                        is_key=True,
                        total_str_chars=total_str_chars,
                        limits=limits,
                        http_status=http_status,
                    )
                    assert isinstance(top.container, dict)
                    if reject_duplicate_keys and key in top.container:
                        raise OFFMalformedResponseError(
                            f"Duplicate JSON object key {key!r} is not permitted.",
                            http_status=http_status,
                        )
                    top.element_count += 1
                    if top.element_count > limits.max_container_elements:
                        raise OFFMalformedResponseError(
                            f"JSON object exceeds maximum {limits.max_container_elements} entries.",
                            http_status=http_status,
                        )
                    top.pending_key = key
                    top.expect = "colon"
                    continue

                if top.expect == "key":
                    if ch != '"':
                        raise OFFMalformedResponseError(
                            "Trailing comma or invalid key in JSON object.",
                            http_status=http_status,
                        )
                    _bump_nodes(1)
                    key, pos, total_str_chars = _scan_string(
                        text,
                        pos + 1,
                        n,
                        is_key=True,
                        total_str_chars=total_str_chars,
                        limits=limits,
                        http_status=http_status,
                    )
                    assert isinstance(top.container, dict)
                    if reject_duplicate_keys and key in top.container:
                        raise OFFMalformedResponseError(
                            f"Duplicate JSON object key {key!r} is not permitted.",
                            http_status=http_status,
                        )
                    top.element_count += 1
                    if top.element_count > limits.max_container_elements:
                        raise OFFMalformedResponseError(
                            f"JSON object exceeds maximum {limits.max_container_elements} entries.",
                            http_status=http_status,
                        )
                    top.pending_key = key
                    top.expect = "colon"
                    continue

                if top.expect == "colon":
                    if ch != ":":
                        raise OFFMalformedResponseError(
                            "Expected ':' after JSON object key.",
                            http_status=http_status,
                        )
                    top.expect = "value"
                    pos += 1
                    continue

                if top.expect == "comma_or_end":
                    if ch == ",":
                        top.expect = "key"
                        pos += 1
                        continue
                    if ch == "}":
                        closed = stack.pop().container
                        pos += 1
                        _attach_value(closed)
                        continue
                    raise OFFMalformedResponseError(
                        "Expected ',' or '}' in JSON object.",
                        http_status=http_status,
                    )
            else:
                # top.kind == "array"
                if top.expect == "value_or_end":
                    if ch == "]":
                        closed = stack.pop().container
                        pos += 1
                        _attach_value(closed)
                        continue
                elif top.expect == "comma_or_end":
                    if ch == ",":
                        top.expect = "value"
                        pos += 1
                        continue
                    if ch == "]":
                        closed = stack.pop().container
                        pos += 1
                        _attach_value(closed)
                        continue
                    raise OFFMalformedResponseError(
                        "Expected ',' or ']' in JSON array.",
                        http_status=http_status,
                    )

        # Parse a value starting at text[pos] (`ch`).
        if ch == "{":
            _bump_nodes(1)
            if len(stack) + 1 > limits.max_depth:
                raise OFFMalformedResponseError(
                    f"JSON nesting depth exceeds maximum {limits.max_depth}.",
                    http_status=http_status,
                )
            if (
                stack
                and stack[-1].kind == "array"
                and stack[-1].element_count >= limits.max_container_elements
            ):
                raise OFFMalformedResponseError(
                    f"JSON array exceeds maximum {limits.max_container_elements} elements.",
                    http_status=http_status,
                )
            stack.append(_ContainerFrame(kind="object", container={}, expect="key_or_end"))
            pos += 1
            continue

        if ch == "[":
            _bump_nodes(1)
            if len(stack) + 1 > limits.max_depth:
                raise OFFMalformedResponseError(
                    f"JSON nesting depth exceeds maximum {limits.max_depth}.",
                    http_status=http_status,
                )
            if (
                stack
                and stack[-1].kind == "array"
                and stack[-1].element_count >= limits.max_container_elements
            ):
                raise OFFMalformedResponseError(
                    f"JSON array exceeds maximum {limits.max_container_elements} elements.",
                    http_status=http_status,
                )
            stack.append(_ContainerFrame(kind="array", container=[], expect="value_or_end"))
            pos += 1
            continue

        if ch == '"':
            _bump_nodes(1)
            s_val, pos, total_str_chars = _scan_string(
                text,
                pos + 1,
                n,
                is_key=False,
                total_str_chars=total_str_chars,
                limits=limits,
                http_status=http_status,
            )
            _attach_value(s_val)
            continue

        if ch == "-" or ("0" <= ch <= "9"):
            _bump_nodes(1)
            num_val, pos = _scan_number(
                text,
                pos,
                n,
                parse_float=parse_float,
                limits=limits,
                http_status=http_status,
            )
            _attach_value(num_val)
            continue

        if ch == "t" and text.startswith("true", pos):
            _bump_nodes(1)
            pos += 4
            _attach_value(True)
            continue

        if ch == "f" and text.startswith("false", pos):
            _bump_nodes(1)
            pos += 5
            _attach_value(False)
            continue

        if ch == "n" and text.startswith("null", pos):
            _bump_nodes(1)
            pos += 4
            _attach_value(None)
            continue

        raise OFFMalformedResponseError(
            "Invalid or unsupported JSON token in Open Food Facts response.",
            http_status=http_status,
        )


def parse_bounded_json(
    raw_body: bytes | bytearray | memoryview,
    *,
    parse_float: Literal["decimal", "float"] = "decimal",
    reject_duplicate_keys: bool = True,
    require_object_root: bool = True,
    limits: BoundedJsonLimits = DEFAULT_JSON_LIMITS,
    http_status: int | None = None,
) -> Any:
    """Enforce ``MAX_BYTES`` pre-decode, then parse UTF-8 bytes via bounded iterative parser."""
    if not isinstance(raw_body, (bytes, bytearray, memoryview)):
        raise TypeError(f"Expected bytes-like raw_body, got {type(raw_body).__name__}.")
    if len(raw_body) > limits.max_bytes:
        raise OFFMalformedResponseError(
            f"Open Food Facts response exceeds maximum {limits.max_bytes} bytes.",
            http_status=http_status,
        )
    try:
        decoded = bytes(raw_body).decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise OFFMalformedResponseError(
            "Open Food Facts response is not valid UTF-8.",
            http_status=http_status,
        ) from exc
    return parse_bounded_json_text(
        decoded,
        parse_float=parse_float,
        reject_duplicate_keys=reject_duplicate_keys,
        require_object_root=require_object_root,
        limits=limits,
        http_status=http_status,
    )


def _canonicalize_int_or_decimal(value: int | Decimal) -> str:
    """Context-independent canonical JSON numeric formatting using Decimal.as_tuple()."""
    if type(value) is bool:
        raise CanonicalSerializationError("Boolean values must not be serialized as numbers.")
    if type(value) is int:
        dec = Decimal(value)
    elif type(value) is Decimal:
        dec = value
    else:
        raise CanonicalSerializationError(
            f"Unsupported numeric type {type(value).__name__!r}; expected exact int or Decimal."
        )

    tup = dec.as_tuple()
    exp = tup.exponent
    if not isinstance(exp, int):
        raise CanonicalSerializationError("Non-finite Decimal values cannot be canonicalized.")
    digits = tup.digits
    if not digits or all(d == 0 for d in digits):
        return "0"

    n = len(digits)
    if n > MAX_NUMBER_CHARS:
        raise CanonicalSerializationError(
            f"Decimal coefficient length {n} exceeds bound {MAX_NUMBER_CHARS}."
        )
    if abs(exp) > MAX_ABS_EXPONENT:
        raise CanonicalSerializationError(
            f"Decimal exponent {exp} exceeds bound ±{MAX_ABS_EXPONENT}."
        )

    tz = 0
    while tz < n and digits[n - 1 - tz] == 0:
        tz += 1
    trimmed = digits[: n - tz]
    eff_exp = exp + tz
    adj_exp = (len(trimmed) - 1) + eff_exp
    if abs(adj_exp) > MAX_ABS_EXPONENT:
        raise CanonicalSerializationError(
            f"Normalized scientific exponent {adj_exp} exceeds bound ±{MAX_ABS_EXPONENT}."
        )

    sign = "-" if tup.sign else ""
    coeff = "".join(str(d) for d in trimmed)

    if _PLAIN_DECIMAL_MIN_ADJ_EXP <= adj_exp <= _PLAIN_DECIMAL_MAX_ADJ_EXP:
        if eff_exp >= 0:
            return f"{sign}{coeff}{'0' * eff_exp}"
        frac_len = -eff_exp
        if len(coeff) <= frac_len:
            return f"{sign}0.{coeff.rjust(frac_len, '0')}"
        split = len(coeff) - frac_len
        return f"{sign}{coeff[:split]}.{coeff[split:]}"

    mantissa = coeff[0] if len(coeff) == 1 else f"{coeff[0]}.{coeff[1:]}"
    exp_sign = "+" if adj_exp >= 0 else "-"
    return f"{sign}{mantissa}e{exp_sign}{abs(adj_exp)}"


def _canonicalize_string(value: str) -> str:
    """Validate and minimally escape a strict built-in str as a UTF-8 JSON string."""
    chunks: list[str] = ['"']
    for ch in value:
        code = ord(ch)
        if 0xD800 <= code <= 0xDFFF:
            raise CanonicalSerializationError(
                "Unpaired UTF-16 surrogate code point cannot be serialized as UTF-8 JSON."
            )
        esc = _CONTROL_ESCAPE_MAP.get(code)
        if esc is not None:
            chunks.append(esc)
        elif code < 0x20:
            chunks.append(f"\\u{code:04x}")
        else:
            chunks.append(ch)
    chunks.append('"')
    return "".join(chunks)


def _exact_int_or_decimal_token(value: int | Decimal) -> str:
    """Format int or Decimal as an exact RFC 8259 number token preserving Decimal scale."""
    if type(value) is bool:
        raise CanonicalSerializationError("Boolean values must not be serialized as numbers.")
    if type(value) is int:
        if len(str(abs(value))) > MAX_NUMBER_CHARS:
            raise CanonicalSerializationError(f"Integer length exceeds bound {MAX_NUMBER_CHARS}.")
        return str(value)
    if type(value) is Decimal:
        tup = value.as_tuple()
        exp = tup.exponent
        if not isinstance(exp, int):
            raise CanonicalSerializationError("Non-finite Decimal values cannot be serialized.")
        if len(tup.digits) > MAX_NUMBER_CHARS:
            raise CanonicalSerializationError(
                f"Decimal coefficient length exceeds bound {MAX_NUMBER_CHARS}."
            )
        if abs(exp) > MAX_ABS_EXPONENT or (
            any(d != 0 for d in tup.digits) and abs(value.adjusted()) > MAX_ABS_EXPONENT
        ):
            raise CanonicalSerializationError(
                f"Decimal exponent {exp} exceeds bound ±{MAX_ABS_EXPONENT}."
            )
        return str(value)
    raise CanonicalSerializationError(
        f"Unsupported numeric type {type(value).__name__!r}; expected exact int or Decimal."
    )


def _serialize_value(
    value: Any,
    *,
    canonical_numbers: bool,
    depth: int = 0,
) -> str:
    """Exhaustive deterministic type-dispatch serializer (`bool` strictly precedes `int`)."""
    if value is None:
        return "null"
    if type(value) is bool:
        return "true" if value else "false"
    if type(value) is int or type(value) is Decimal:
        return (
            _canonicalize_int_or_decimal(value)
            if canonical_numbers
            else _exact_int_or_decimal_token(value)
        )
    if type(value) is str:
        return _canonicalize_string(value)
    if type(value) is list:
        if depth + 1 > MAX_DEPTH:
            raise CanonicalSerializationError(f"Canonical JSON depth exceeds {MAX_DEPTH}.")
        return (
            "["
            + ",".join(
                _serialize_value(item, canonical_numbers=canonical_numbers, depth=depth + 1)
                for item in value
            )
            + "]"
        )
    if type(value) is dict:
        if depth + 1 > MAX_DEPTH:
            raise CanonicalSerializationError(f"Canonical JSON depth exceeds {MAX_DEPTH}.")
        items: list[tuple[str, Any]] = []
        for k, v in value.items():
            if type(k) is not str:
                raise CanonicalSerializationError(
                    f"JSON object keys must be built-in str, got {type(k).__name__!r}."
                )
            items.append((k, v))
        items.sort(key=lambda kv: kv[0])
        parts = [
            f"{_canonicalize_string(k)}:{_serialize_value(v, canonical_numbers=canonical_numbers, depth=depth + 1)}"
            for k, v in items
        ]
        return "{" + ",".join(parts) + "}"

    raise CanonicalSerializationError(
        f"Unsupported value type {type(value).__name__!r} for canonical JSON serialization."
    )


def canonicalize_source_snapshot(payload: dict[str, Any]) -> str:
    """Canonicalize an exact semantic OFF JSON object for deterministic snapshot hashing."""
    if type(payload) is not dict:
        raise CanonicalSerializationError(
            f"Source snapshot payload must be a built-in dict, got {type(payload).__name__!r}."
        )
    return _serialize_value(payload, canonical_numbers=True, depth=0)


def dumps_exact_json(payload: dict[str, Any]) -> str:
    """Serialize a validated semantic JSON dict preserving exact Decimal scale for JSONB cast."""
    if type(payload) is not dict:
        raise CanonicalSerializationError(
            f"Source payload must be a built-in dict, got {type(payload).__name__!r}."
        )
    return _serialize_value(payload, canonical_numbers=False, depth=0)


def compute_source_snapshot_hash(payload: dict[str, Any]) -> str:
    """Compute SHA-256 hex digest over canonicalized semantic JSON snapshot bytes."""
    canonical = canonicalize_source_snapshot(payload)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _extract_obs_attr(obs: Any, field: str) -> Any:
    if isinstance(obs, dict):
        return obs[field]
    return getattr(obs, field)


def compute_observation_set_hash(observations: Sequence[Any]) -> str:
    """Compute deterministic SHA-256 hash over normalized observation records.

    Numeric columns (``raw_value_numeric``, ``canonical_value_numeric``,
    ``value_computed_numeric``) are canonicalized through ``_canonicalize_int_or_decimal``
    as canonical decimal strings (or ``null`` when ``None``) so pre-persistence and
    post-PostgreSQL ``NUMERIC`` retrieval hashes agree identically.
    """
    ordered = sorted(
        observations,
        key=lambda o: (
            _extract_obs_attr(o, "set_kind"),
            _extract_obs_attr(o, "set_ordinal"),
            _extract_obs_attr(o, "observation_ordinal"),
        ),
    )

    records: list[dict[str, Any]] = []
    numeric_cols = frozenset(
        {"raw_value_numeric", "canonical_value_numeric", "value_computed_numeric"}
    )
    for obs in ordered:
        entry: dict[str, Any] = {}
        for field in _OBSERVATION_HASH_FIELDS:
            val = _extract_obs_attr(obs, field)
            if field in numeric_cols:
                entry[field] = None if val is None else _canonicalize_int_or_decimal(val)
            else:
                entry[field] = val
        records.append(entry)

    serialized = _serialize_value(records, canonical_numbers=True, depth=0)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()
