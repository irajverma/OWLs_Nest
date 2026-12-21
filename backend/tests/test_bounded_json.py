"""Deterministic unit and adversarial tests for bounded_json (Proposal B Phase 1A)."""

from __future__ import annotations

import decimal
import json
import pathlib
from decimal import Decimal
from enum import IntEnum
from typing import Any

import pytest

from app.integrations.open_food_facts.bounded_json import (
    MAX_ABS_EXPONENT,
    MAX_BYTES,
    MAX_CONTAINER_ELEMENTS,
    MAX_DEPTH,
    MAX_KEY_CHARS,
    MAX_NUMBER_CHARS,
    MAX_STRING_CHARS,
    MAX_TOTAL_NODES,
    MAX_TOTAL_STRING_CHARS,
    BoundedJsonLimits,
    CanonicalSerializationError,
    canonicalize_source_snapshot,
    compute_observation_set_hash,
    compute_source_snapshot_hash,
    dumps_exact_json,
    parse_bounded_json,
    parse_bounded_json_text,
)
from app.integrations.open_food_facts.exceptions import OFFMalformedResponseError
from app.integrations.open_food_facts.mapper import map_off_product_response


class _CustomInt(int):
    pass


class _CustomStr(str):
    pass


class _CustomIntEnum(IntEnum):
    ONE = 1


def test_exact_decimal_and_v36_valid_structures() -> None:
    """Valid v3.6 JSON preserves exact integer vs Decimal precision and paired surrogates."""
    raw = (
        b'{\n\t "int_v": 1004, "dec_v": 1004.0, "fine": 0.123456789012345678901234, '
        b'"neg_zero": -0.0, "tiny": 1e-24, "huge": 1e1000, "emoji": "\\uD83D\\uDE00", '
        b'"accent": "\\u00e9", "ctrl": "\\b\\f\\n\\r\\t\\u0001\\"\\\\/", '
        b'"arr": [true, false, null, -0, 1] }'
    )
    parsed = parse_bounded_json(raw, parse_float="decimal", reject_duplicate_keys=True)
    assert type(parsed["int_v"]) is int and parsed["int_v"] == 1004
    assert type(parsed["dec_v"]) is Decimal and parsed["dec_v"] == Decimal("1004.0")
    assert parsed["fine"] == Decimal("0.123456789012345678901234")
    assert type(parsed["neg_zero"]) is Decimal
    assert parsed["tiny"] == Decimal("1e-24")
    assert parsed["huge"] == Decimal("1e1000")
    assert parsed["emoji"] == "😀"
    assert parsed["accent"] == "é"
    assert parsed["ctrl"] == '\b\f\n\r\t\x01"\\/'
    assert parsed["arr"] == [True, False, None, 0, 1]
    assert type(parsed["arr"][0]) is bool and type(parsed["arr"][4]) is int


@pytest.mark.parametrize(
    "bad_bytes",
    [
        b"",
        b"   \t\r\n  ",
        b"\xef\xbb\xbf{}",  # UTF-8 BOM
        b'{"a":\x0b1}',  # vertical tab invalid RFC 8259 whitespace
        b'{"a":\x0c1}',  # form feed invalid RFC 8259 whitespace
        b'{"a":\xc2\xa01}',  # NBSP invalid RFC 8259 whitespace
        b"[]",  # non-object root (default require_object_root=True)
        b'"hello"',
        b"{}{}",  # trailing content
        b'{"a": 1} trailing',
        b'{"a": 1,}',  # trailing comma object
        b'{"a": [1,]}',  # trailing comma array
        b'{"a": 1 "b": 2}',  # missing comma
        b'{"a": [1 2]}',  # missing comma in array
        b'{"a"}',  # missing colon
        b'{"a": }',  # missing value
        b'{"a": +1}',  # leading plus
        b'{"a": 01}',  # leading zero
        b'{"a": -01}',  # negative leading zero
        b'{"a": 1.}',  # trailing dot
        b'{"a": .5}',  # leading dot
        b'{"a": 1e}',  # missing exponent digits
        b'{"a": 1e+}',  # missing exponent digits
        b'{"a": NaN}',
        b'{"a": Infinity}',
        b'{"a": -Infinity}',
        b'{"a": "unterminated}',
        b'{"a": "ctrl\x00char"}',
        b'{"a": "ctrl\nchar"}',
        b'{"a": "\\x41"}',  # invalid escape
        b'{"a": "\\u123"}',  # truncated unicode escape
        b'{"a": "\\uZZZZ"}',  # invalid hex escape
        b'{"a": "\\uD800"}',  # lone high surrogate
        b'{"a": "\\uDC00"}',  # lone low surrogate
        b'{"a": "\\uD800\\u0041"}',  # high surrogate followed by non-low-surrogate
        b'{"a": "\xff"}',  # invalid UTF-8
        b'{"a": {',  # unclosed container
        b'{"a": 1, "a": 2}',  # duplicate key (v3.6 strict)
        b'{"caf\\u00e9": 1, "caf\xc3\xa9": 2}',  # escaped vs UTF-8 duplicate key
        b'{"outer": {"x": 1, "x": 1}}',  # nested duplicate same value
    ],
)
def test_strict_rfc8259_and_unicode_rejections(bad_bytes: bytes) -> None:
    """All malformed RFC 8259, lone surrogate, non-UTF-8, and duplicate inputs fail closed."""
    with pytest.raises(OFFMalformedResponseError):
        parse_bounded_json(bad_bytes, parse_float="decimal", reject_duplicate_keys=True)


def test_legacy_v3_compatibility_vs_intentional_safety_rejections() -> None:
    """Legacy v3 preserves floats and duplicate keys while blocking 1e1000/NaN/surrogates."""
    # Preserved legacy v3 behavior: int, float, duplicate keys (last-key-wins), control/unicode
    legacy_bytes = (
        b'{"code": "012345678905", "i": 1004, "f": 12.5, "dup": 1, "dup": 2, "e": "\\uD83D\\uDE00"}'
    )
    legacy_parsed = parse_bounded_json(
        legacy_bytes,
        parse_float="float",
        reject_duplicate_keys=False,
    )
    assert type(legacy_parsed["i"]) is int and legacy_parsed["i"] == 1004
    assert type(legacy_parsed["f"]) is float and legacy_parsed["f"] == 12.5
    assert legacy_parsed["dup"] == 2
    assert legacy_parsed["e"] == "😀"

    # Prior M1 mapper + stdlib json.loads overflowed 1e1000 -> float('inf') (unsafe for JSONB):
    overflow_v3_payload = (
        b'{"status":"success","product":{"code":"012345678905","product_type":"food",'
        b'"nutriments":{"energy-kcal_100g":1e1000}}}'
    )
    legacy_m1 = map_off_product_response(
        raw_body=overflow_v3_payload,
        http_status=200,
        expected_gtin14="00012345678905",
    )
    assert legacy_m1.raw_payload["product"]["nutriments"]["energy-kcal_100g"] == float("inf")

    # Proposal B bounded_json in v3 mode intentionally rejects 1e1000 float overflow, NaN, Infinity, lone surrogates:
    for unsafe_v3 in (
        overflow_v3_payload,
        b'{"x": 1e309}',
        b'{"x": NaN}',
        b'{"x": Infinity}',
        b'{"x": -Infinity}',
        b'{"x": "\\uD800"}',
    ):
        with pytest.raises(OFFMalformedResponseError):
            parse_bounded_json(unsafe_v3, parse_float="float", reject_duplicate_keys=False)


def test_resource_limit_exact_boundaries() -> None:
    """Every structural, string, and numeric bound passes at limit and fails at limit + 1."""
    # 1. MAX_BYTES (2 MiB) vs MAX_BYTES + 1
    assert len(b'{"a":1}') <= MAX_BYTES
    with pytest.raises(OFFMalformedResponseError, match="bytes"):
        parse_bounded_json(b'{"a": "' + (b"x" * MAX_BYTES) + b'"}')
    oversized_text = '{"a": "' + ("x" * MAX_BYTES) + '"}'
    with pytest.raises(OFFMalformedResponseError, match="bytes"):
        parse_bounded_json_text(oversized_text)

    # 2. MAX_DEPTH (32 passes, 33 fails)
    # 32 nested objects: {"a": {"a": ... {"a": 1}...}}
    depth32 = ('{"a":' * (MAX_DEPTH - 1)) + '{"a":1}' + ("}" * (MAX_DEPTH - 1))
    assert parse_bounded_json_text(depth32)["a"] is not None
    depth33 = ('{"a":' * MAX_DEPTH) + '{"a":1}' + ("}" * MAX_DEPTH)
    with pytest.raises(OFFMalformedResponseError, match="depth"):
        parse_bounded_json_text(depth33)

    # 3. MAX_CONTAINER_ELEMENTS (10_000 array items passes, 10_001 fails)
    arr_ok = '{"a":[' + ",".join(["1"] * MAX_CONTAINER_ELEMENTS) + "]}"
    assert len(parse_bounded_json_text(arr_ok)["a"]) == MAX_CONTAINER_ELEMENTS
    arr_fail = '{"a":[' + ",".join(["1"] * (MAX_CONTAINER_ELEMENTS + 1)) + "]}"
    with pytest.raises(OFFMalformedResponseError, match="elements"):
        parse_bounded_json_text(arr_fail)

    # Object key count boundary using smaller custom limit so test stays fast
    small_lim = BoundedJsonLimits(max_container_elements=5)
    assert (
        len(parse_bounded_json_text('{"k0":1,"k1":1,"k2":1,"k3":1,"k4":1}', limits=small_lim)) == 5
    )
    with pytest.raises(OFFMalformedResponseError, match="entries"):
        parse_bounded_json_text('{"k0":1,"k1":1,"k2":1,"k3":1,"k4":1,"k5":1}', limits=small_lim)

    # 4. MAX_TOTAL_NODES counts containers + dict keys + scalar values!
    # {"k0":1, "k1":2} = 1 (dict) + 2 keys + 2 values = 5 nodes
    node_lim = BoundedJsonLimits(max_total_nodes=5)
    assert parse_bounded_json_text('{"k0":1,"k1":2}', limits=node_lim) == {"k0": 1, "k1": 2}
    with pytest.raises(OFFMalformedResponseError, match="nodes"):
        # Adding one key makes 6 nodes (even before its value)
        parse_bounded_json_text('{"k0":1,"k1":2,"k2":3}', limits=node_lim)

    # Also test default MAX_TOTAL_NODES = 100_000 exact boundary with arrays of 10_000 elements:
    # 1 root dict + 10 keys + 10 lists (21) + 9*10_000 + 9_979 ints = 100_000 nodes
    pass_100k = (
        "{"
        + ",".join(
            [f'"k{i}":[' + ",".join(["1"] * MAX_CONTAINER_ELEMENTS) + "]" for i in range(9)]
            + [
                '"k9":['
                + ",".join(["1"] * (MAX_TOTAL_NODES - 21 - 9 * MAX_CONTAINER_ELEMENTS))
                + "]"
            ]
        )
        + "}"
    )
    assert isinstance(parse_bounded_json_text(pass_100k), dict)
    fail_100k_plus_1 = (
        "{"
        + ",".join(
            [f'"k{i}":[' + ",".join(["1"] * MAX_CONTAINER_ELEMENTS) + "]" for i in range(9)]
            + [
                '"k9":['
                + ",".join(["1"] * (MAX_TOTAL_NODES - 21 - 9 * MAX_CONTAINER_ELEMENTS + 1))
                + "]"
            ]
        )
        + "}"
    )
    with pytest.raises(OFFMalformedResponseError, match="nodes"):
        parse_bounded_json_text(fail_100k_plus_1)

    # 5. MAX_KEY_CHARS (4096 passes, 4097 fails)
    assert parse_bounded_json_text('{"' + ("k" * MAX_KEY_CHARS) + '":1}') is not None
    with pytest.raises(OFFMalformedResponseError, match="object key"):
        parse_bounded_json_text('{"' + ("k" * (MAX_KEY_CHARS + 1)) + '":1}')

    # 6. MAX_STRING_CHARS (262_144 passes, 262_145 fails)
    assert parse_bounded_json_text('{"s":"' + ("a" * MAX_STRING_CHARS) + '"}') is not None
    with pytest.raises(OFFMalformedResponseError, match="string exceeds"):
        parse_bounded_json_text('{"s":"' + ("a" * (MAX_STRING_CHARS + 1)) + '"}')

    # 7. MAX_TOTAL_STRING_CHARS (using default limit via 8 strings of 262_144 chars -> 2_097_152 passes; + 1 key char fails!)
    # Check custom cumulative limit cleanly:
    cum_lim = BoundedJsonLimits(max_total_string_chars=10, max_string_chars=10, max_key_chars=10)
    assert parse_bounded_json_text('{"ab":"cdefghij"}', limits=cum_lim) == {"ab": "cdefghij"}
    with pytest.raises(OFFMalformedResponseError, match="cumulative string"):
        parse_bounded_json_text('{"ab":"cdefghijk"}', limits=cum_lim)
    # Default limit check: 8*262144 = 2_097_152 would exceed MAX_BYTES due to JSON syntax quotes,
    # so test exact MAX_TOTAL_STRING_CHARS via custom max_bytes=3_000_000 to verify cumulative char check independently.
    assert MAX_TOTAL_STRING_CHARS == 2 * 1024 * 1024
    big_str_lim = BoundedJsonLimits(max_bytes=3_000_000)
    chunks = [f'"k{i}":"' + ("x" * (MAX_STRING_CHARS - 2)) + '"' for i in range(8)]
    # 8 * 2 = 16 key chars + 8 * (262144 - 2) = 2_097_152 total chars exactly
    assert isinstance(
        parse_bounded_json_text("{" + ",".join(chunks) + "}", limits=big_str_lim), dict
    )
    with pytest.raises(OFFMalformedResponseError, match="cumulative string"):
        parse_bounded_json_text("{" + ",".join(chunks) + ',"z":"1"}', limits=big_str_lim)

    # 8. MAX_NUMBER_CHARS (128 passes, 129 fails) and MAX_ABS_EXPONENT (1000 passes, 1001 & 1e999999999 fail)
    num_128 = "0." + ("1" * (MAX_NUMBER_CHARS - 2))
    assert parse_bounded_json_text(f'{{"n":{num_128}}}')["n"] == Decimal(num_128)
    num_129 = "0." + ("1" * (MAX_NUMBER_CHARS - 1))
    with pytest.raises(OFFMalformedResponseError, match="128 characters"):
        parse_bounded_json_text(f'{{"n":{num_129}}}')

    assert parse_bounded_json_text(f'{{"a":1e{MAX_ABS_EXPONENT}}}')["a"] == Decimal(
        f"1e{MAX_ABS_EXPONENT}"
    )
    assert parse_bounded_json_text(f'{{"a":1e-{MAX_ABS_EXPONENT}}}')["a"] == Decimal(
        f"1e-{MAX_ABS_EXPONENT}"
    )
    for bad_exp in (
        f'{{"a":1e{MAX_ABS_EXPONENT + 1}}}',
        f'{{"a":1e-{MAX_ABS_EXPONENT + 1}}}',
        '{"a":1e999999999}',
        '{"a":1e00000000000000000001}',
        '{"a":' + ("1" * 135) + "}",
    ):
        with pytest.raises(OFFMalformedResponseError):
            parse_bounded_json_text(bad_exp)

    # Nested containers (`{` and `[`) at MAX_CONTAINER_ELEMENTS boundary in arrays
    arr_objs_ok = '{"a":[' + ",".join(["{}"] * MAX_CONTAINER_ELEMENTS) + "]}"
    assert len(parse_bounded_json_text(arr_objs_ok)["a"]) == MAX_CONTAINER_ELEMENTS
    arr_objs_fail = '{"a":[' + ",".join(["{}"] * (MAX_CONTAINER_ELEMENTS + 1)) + "]}"
    with pytest.raises(OFFMalformedResponseError, match="elements"):
        parse_bounded_json_text(arr_objs_fail)
    arr_lists_fail = '{"a":[' + ",".join(["[]"] * (MAX_CONTAINER_ELEMENTS + 1)) + "]}"
    with pytest.raises(OFFMalformedResponseError, match="elements"):
        parse_bounded_json_text(arr_lists_fail)


def test_m01_shifted_decimal_exponents_aligned_between_parser_and_serializer() -> None:
    """M-01: Shifted Decimal exponents failing serializer bounds fail at parse time instead."""
    for shifted_bad in (
        b'{"a":0.0000000001e-995}',  # tuple exponent = -1005
        b'{"a":100000e998}',  # adjusted() = 1003
        b'{"a":0.1e-1000}',  # tuple exponent = -1001
        b'{"a":100000e996}',  # adjusted() = 1001
        b'{"a":0.0e-1000}',  # zero with tuple exponent = -1001
    ):
        with pytest.raises(OFFMalformedResponseError, match="exponent"):
            parse_bounded_json(shifted_bad, parse_float="decimal", reject_duplicate_keys=True)

    # Accepted boundary cases round-trip cleanly through canonicalize & dumps_exact_json
    for boundary_ok in (
        b'{"a":1e-1000}',
        b'{"a":1.00e1000}',
        b'{"a":100000e995}',  # adjusted() == 1000
        b'{"a":10e-1000}',  # exp == -1000, adjusted() == -999
        b'{"a":0e-1000}',
    ):
        parsed = parse_bounded_json(boundary_ok, parse_float="decimal", reject_duplicate_keys=True)
        canon = canonicalize_source_snapshot(parsed)
        exact = dumps_exact_json(parsed)
        assert canon.startswith('{"a":')
        assert exact.startswith('{"a":')

    # Legacy v3 preserves finite floats within IEEE-754 while rejecting overflows cleanly
    v3_ok = parse_bounded_json(
        b'{"f":1e308,"g":1e-308}', parse_float="float", reject_duplicate_keys=False
    )
    assert v3_ok["f"] == 1e308 and v3_ok["g"] == 1e-308


def test_serializer_limits_constructor_validation_and_invalid_input_types() -> None:
    """I-01 coverage: constructor validation, input types, and serializer depth/digit bounds."""
    with pytest.raises(ValueError, match="max_bytes must be positive"):
        BoundedJsonLimits(max_bytes=0)
    with pytest.raises(ValueError, match="max_abs_exponent must be non-negative"):
        BoundedJsonLimits(max_abs_exponent=-1)
    with pytest.raises(ValueError, match=f"max_depth must not exceed {MAX_DEPTH}"):
        BoundedJsonLimits(max_depth=MAX_DEPTH + 1)
    with pytest.raises(ValueError, match=f"max_number_chars must not exceed {MAX_NUMBER_CHARS}"):
        BoundedJsonLimits(max_number_chars=MAX_NUMBER_CHARS + 1)
    with pytest.raises(ValueError, match=f"max_abs_exponent must not exceed {MAX_ABS_EXPONENT}"):
        BoundedJsonLimits(max_abs_exponent=MAX_ABS_EXPONENT + 1)

    # Exact canonical upper bounds succeed at construction
    ceiling_lim = BoundedJsonLimits(
        max_depth=MAX_DEPTH,
        max_number_chars=MAX_NUMBER_CHARS,
        max_abs_exponent=MAX_ABS_EXPONENT,
    )
    assert ceiling_lim.max_depth == MAX_DEPTH

    # Stricter custom limits work cleanly and never produce parser-success / serializer-failure drift
    strict_lim = BoundedJsonLimits(max_depth=3, max_number_chars=6, max_abs_exponent=2)
    for ok_raw in (
        b'{"a":{"b":{"c":123456}}}',
        b'{"a":{"b":1e+2}}',
        b'{"a":{"b":1e-2}}',
        b'{"a":{"b":0.1e-1}}',
        b'{"a":{"b":10e1}}',
        b'{"a":{"b":0e-2}}',
    ):
        parsed = parse_bounded_json(ok_raw, parse_float="decimal", limits=strict_lim)
        canon = canonicalize_source_snapshot(parsed)
        exact = dumps_exact_json(parsed)
        assert canon.startswith('{"a":')
        assert exact.startswith('{"a":')
        assert len(compute_source_snapshot_hash(parsed)) == 64

    for bad_raw in (
        b'{"a":{"b":{"c":{"d":1}}}}',  # depth 4 > 3
        b'{"n":1234567}',  # 7 chars > 6
        b'{"n":1e3}',  # exp 3 > 2
        b'{"n":1e-3}',  # exp -3 < -2
        b'{"n":0.001}',  # tup.exponent -3 < -2
        b'{"n":100e1}',  # adjusted() 3 > 2
    ):
        with pytest.raises(OFFMalformedResponseError):
            parse_bounded_json(bad_raw, parse_float="decimal", limits=strict_lim)

    zero_exp_lim = BoundedJsonLimits(max_number_chars=4, max_abs_exponent=0)
    parsed_zero_exp = parse_bounded_json(
        b'{"i":1000,"d":1e0}', parse_float="decimal", limits=zero_exp_lim
    )
    assert canonicalize_source_snapshot(parsed_zero_exp) == '{"d":1,"i":1000}'
    assert dumps_exact_json(parsed_zero_exp) == '{"d":1,"i":1000}'
    with pytest.raises(OFFMalformedResponseError, match="exponent"):
        parse_bounded_json(b'{"d":1.0}', parse_float="decimal", limits=zero_exp_lim)

    with pytest.raises(TypeError, match="bytes-like"):
        parse_bounded_json('{"a":1}')  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="str"):
        parse_bounded_json_text(b'{"a":1}')  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="parse_float"):
        parse_bounded_json_text('{"a":1}', parse_float="invalid")  # type: ignore[arg-type]

    for non_dict in ([1, 2], "str", 123):
        with pytest.raises(CanonicalSerializationError):
            canonicalize_source_snapshot(non_dict)  # type: ignore[arg-type]
        with pytest.raises(CanonicalSerializationError):
            dumps_exact_json(non_dict)  # type: ignore[arg-type]

    # Serializer depth: 32 accepted, 33 rejected (nested dicts and nested lists)
    d_ok: dict[str, Any] = {"x": 1}
    for _ in range(MAX_DEPTH - 1):
        d_ok = {"k": d_ok}
    l_ok: list[Any] = [1]
    for _ in range(MAX_DEPTH - 2):
        l_ok = [l_ok]
    assert canonicalize_source_snapshot(d_ok).startswith('{"k":')
    assert canonicalize_source_snapshot({"root": l_ok}).startswith('{"root":')

    d_too_deep = {"k": d_ok}
    with pytest.raises(CanonicalSerializationError, match="depth"):
        canonicalize_source_snapshot(d_too_deep)
    with pytest.raises(CanonicalSerializationError, match="depth"):
        canonicalize_source_snapshot({"root": [l_ok]})

    # Programmatic oversized numbers rejected in both canonicalize and dumps_exact_json
    too_long_int = int("1" * (MAX_NUMBER_CHARS + 1))
    too_long_dec = Decimal("0." + ("1" * (MAX_NUMBER_CHARS + 1)))
    for bad_num in (
        too_long_int,
        too_long_dec,
        Decimal("1e1001"),
        Decimal("1e-1001"),
        Decimal("100000e998"),
    ):
        with pytest.raises(CanonicalSerializationError):
            canonicalize_source_snapshot({"n": bad_num})
        with pytest.raises(CanonicalSerializationError):
            dumps_exact_json({"n": bad_num})


def test_canonical_type_dispatch_bool_vs_int_and_rejections() -> None:
    """Exhaustive type-dispatch prevents bool->int conflation and rejects unsupported types."""
    c_true = canonicalize_source_snapshot({"nested": {"flag": True, "arr": [True, False]}})
    c_one = canonicalize_source_snapshot({"nested": {"flag": 1, "arr": [1, 0]}})
    assert c_true == '{"nested":{"arr":[true,false],"flag":true}}'
    assert c_one == '{"nested":{"arr":[1,0],"flag":1}}'
    assert compute_source_snapshot_hash({"v": True}) != compute_source_snapshot_hash({"v": 1})
    assert compute_source_snapshot_hash({"v": False}) != compute_source_snapshot_hash({"v": 0})

    # Control characters & explicit null vs missing key
    assert canonicalize_source_snapshot({"k": None}) != canonicalize_source_snapshot({})
    assert canonicalize_source_snapshot({"s": '\x00\x1f\b\f\n\r\t"\\'}) == (
        '{"s":"\\u0000\\u001f\\b\\f\\n\\r\\t\\"\\\\"}'
    )

    # Unsupported types rejected strictly without coercion
    for bad_val in (
        1.5,
        float("nan"),
        Decimal("NaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
        _CustomInt(1),
        _CustomIntEnum.ONE,
        _CustomStr("abc"),
        (1, 2),
        {1, 2},
        b"bytes",
    ):
        with pytest.raises(CanonicalSerializationError):
            canonicalize_source_snapshot({"bad": bad_val})

    # Non-built-in-str dict keys and lone surrogates rejected
    for bad_key in (1, _CustomStr("k"), "\ud800"):
        with pytest.raises(CanonicalSerializationError):
            canonicalize_source_snapshot({bad_key: 1})  # type: ignore[dict-item]
    with pytest.raises(CanonicalSerializationError):
        canonicalize_source_snapshot({"v": "\udc00"})


def test_decimal_hash_canonicalization_and_dumps_exact_json_context_independent() -> None:
    """Decimal canonicalization is context-independent and separates hash equivalence from exact JSON."""
    with decimal.localcontext() as ctx:
        ctx.prec = 4  # Low precision context must NOT round canonicalization or parsing!
        p1 = {
            "i": 1004,
            "dz": Decimal("1004.0"),
            "exp": Decimal("1e2"),
            "tz": Decimal("1.500"),
            "nz": Decimal("-0"),
            "nzd": Decimal("-0.0"),
            "tiny": Decimal("1e-24"),
            "fine": Decimal("0.123456789012345678901234"),
            "big": Decimal("1e1000"),
        }
        p2 = {
            "i": 1004,
            "dz": Decimal("1004"),
            "exp": 100,
            "tz": Decimal("1.5"),
            "nz": 0,
            "nzd": Decimal("0.0000"),
            "tiny": Decimal("0.000000000000000000000001"),
            "fine": Decimal("0.123456789012345678901234"),
            "big": Decimal("1e+1000"),
        }
        assert compute_source_snapshot_hash(p1) == compute_source_snapshot_hash(p2)

        # dumps_exact_json preserves Decimal('.0') scale so PostgreSQL JSONB doesn't turn 1004.0 into int 1004
        exact_text = dumps_exact_json({"schema_int": 1004, "schema_dec": Decimal("1004.0")})
        assert exact_text == '{"schema_dec":1004.0,"schema_int":1004}'


def test_compute_observation_set_hash_parity_and_order_invariance() -> None:
    """Observation hash matches across Decimal scales, negative zero, and input order, while distinguishing None."""

    def _obs(
        idx: int,
        raw_num: Decimal | None,
        canon_num: Decimal | None,
        comp_num: Decimal | None,
    ) -> dict[str, Any]:
        return {
            "set_kind": "input_set",
            "set_ordinal": 0,
            "observation_ordinal": idx,
            "preparation": "as_sold",
            "source_class": "packaging",
            "raw_nutrient_key": f"k{idx}",
            "canonical_nutrient_key": f"k{idx}",
            "basis": "100g",
            "raw_basis": "100g",
            "raw_basis_truncated": False,
            "raw_basis_value_type": "str",
            "raw_value_numeric": raw_num,
            "raw_value_text": str(raw_num) if raw_num is not None else None,
            "raw_unit": "g",
            "canonical_value_numeric": canon_num,
            "canonical_unit": "g",
            "value_computed_numeric": comp_num,
            "modifier": None,
            "raw_modifier": None,
            "eligibility_status": "eligible_candidate",
            "notes": None,
        }

    # Note: raw_value_text kept equal here so we specifically test numeric-column Decimal canonicalization
    o1 = _obs(0, Decimal("1.50"), Decimal("-0.0"), Decimal("1E+2"))
    o2 = _obs(1, Decimal("1e-24"), Decimal("0.0000"), None)
    o1_equiv = dict(
        o1,
        raw_value_numeric=Decimal("1.5"),
        canonical_value_numeric=Decimal("0"),
        value_computed_numeric=Decimal("100"),
    )
    o2_equiv = dict(
        o2,
        raw_value_numeric=Decimal("0.000000000000000000000001"),
        canonical_value_numeric=Decimal("0"),
    )

    assert compute_observation_set_hash([o1, o2]) == compute_observation_set_hash(
        [o2_equiv, o1_equiv]
    )
    o2_zero = dict(o2_equiv, value_computed_numeric=Decimal("0"))
    assert compute_observation_set_hash([o1, o2]) != compute_observation_set_hash([o1, o2_zero])


def test_all_20_phase3a_fixtures_parse_strictly_with_bounded_json() -> None:
    """All 20 real sanitized OFF v3.6 Phase 3A fixtures pass bounded Decimal & duplicate-key parsing."""
    fixture_dir = pathlib.Path(__file__).resolve().parent / "fixtures" / "off_v3_6" / "fixtures"
    files = sorted(fixture_dir.glob("*.json"))
    assert len(files) == 20
    for fpath in files:
        raw_bytes = fpath.read_bytes()
        parsed = parse_bounded_json(
            raw_bytes,
            parse_float="decimal",
            reject_duplicate_keys=True,
        )
        assert isinstance(parsed, dict)
        # Re-hashing must be deterministic and exact JSON serialization must succeed
        h1 = compute_source_snapshot_hash(parsed)
        reparsed = parse_bounded_json_text(
            dumps_exact_json(parsed),
            parse_float="decimal",
            reject_duplicate_keys=True,
        )
        assert compute_source_snapshot_hash(reparsed) == h1
        assert json.loads(canonicalize_source_snapshot(parsed)) is not None
