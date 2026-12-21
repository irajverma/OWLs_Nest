"""Offline resource & latency benchmarks for bounded_json (Proposal B Phase 1A).

Run explicitly outside CI:
    pytest -o addopts="" benchmarks/test_bounded_json_bench.py -v

What ``tracemalloc`` measures:
- Exact CPython heap delta (dict hash tables, list pointer arrays, Decimal structs,
  int objects, decoded str buffers, and transient lexer chunks) allocated during
  ``parse_bounded_json()``.

What ``tracemalloc`` does NOT measure:
- Pre-existing interpreter baseline memory, non-Python C-library allocations outside
  CPython's traced allocator, OS allocator arena fragmentation, or noisy-neighbor variance.

Targets (``< 16 MiB`` traced peak delta, ``< 1.0 s`` median latency over 5 warm runs)
are quiet-environment benchmark targets, not unconditional cross-machine invariants.
"""

from __future__ import annotations

import statistics
import time
import tracemalloc

from app.integrations.open_food_facts.bounded_json import (
    MAX_ABS_EXPONENT,
    MAX_CONTAINER_ELEMENTS,
    MAX_DEPTH,
    MAX_NUMBER_CHARS,
    parse_bounded_json,
)


def _measure_5_runs(payload: bytes) -> tuple[float, float]:
    # Warm-up run
    parse_bounded_json(payload, parse_float="decimal", reject_duplicate_keys=True)

    # Measure wall-clock latency cleanly without tracemalloc instrumentation overhead
    latencies: list[float] = []
    for _ in range(5):
        t0 = time.perf_counter()
        result = parse_bounded_json(payload, parse_float="decimal", reject_duplicate_keys=True)
        elapsed = time.perf_counter() - t0
        del result
        latencies.append(elapsed)

    # Separately measure CPython traced peak memory delta
    tracemalloc.start()
    result_mem = parse_bounded_json(payload, parse_float="decimal", reject_duplicate_keys=True)
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    del result_mem

    return statistics.median(latencies), peak_bytes / (1024 * 1024)


def test_benchmark_adversarial_dense_decimal_dict() -> None:
    """~90,000 counted nodes across nested dicts of Decimals stays < 16 MiB and < 1.0 s."""
    # 5 buckets * 8_990 entries = 44_950 keys + 44_950 Decimals + 6 dicts = 89_906 counted nodes (< 100k)
    buckets = []
    for b in range(5):
        entries = ",".join(f'"k{b}_{i}":12.345' for i in range(8990))
        buckets.append(f'"b{b}":{{{entries}}}')
    payload = ("{" + ",".join(buckets) + "}").encode("utf-8")
    assert len(payload) < 2 * 1024 * 1024

    median_s, peak_mib = _measure_5_runs(payload)
    assert peak_mib < 16.0, f"Peak traced memory {peak_mib:.2f} MiB exceeded 16 MiB"
    assert median_s < 1.0, f"Median latency {median_s:.3f}s exceeded 1.0s"


def test_benchmark_adversarial_wide_and_deep_containers() -> None:
    """MAX_DEPTH=32 wrapping a 10,000-key object stays < 16 MiB and < 1.0 s."""
    wide = ",".join(f'"k{i}":1.5' for i in range(MAX_CONTAINER_ELEMENTS))
    nested = ('{"d":' * (MAX_DEPTH - 1)) + f"{{{wide}}}" + ("}" * (MAX_DEPTH - 1))
    payload = nested.encode("utf-8")

    median_s, peak_mib = _measure_5_runs(payload)
    assert peak_mib < 16.0, f"Peak traced memory {peak_mib:.2f} MiB exceeded 16 MiB"
    assert median_s < 1.0, f"Median latency {median_s:.3f}s exceeded 1.0s"


def test_benchmark_adversarial_supplementary_unicode_strings() -> None:
    """~1.8 MiB supplementary-plane UTF-8 emoji string chunks stay < 16 MiB and < 1.0 s."""
    chunk = "😀" * 65_000  # 260,000 UTF-8 bytes per string, within MAX_STRING_CHARS
    entries = ",".join(f'"u{i}":"{chunk}"' for i in range(7))  # ~1.82 MiB wire JSON
    payload = ("{" + entries + "}").encode("utf-8")
    assert len(payload) <= 2 * 1024 * 1024

    median_s, peak_mib = _measure_5_runs(payload)
    assert peak_mib < 16.0, f"Peak traced memory {peak_mib:.2f} MiB exceeded 16 MiB"
    assert median_s < 1.0, f"Median latency {median_s:.3f}s exceeded 1.0s"


def test_benchmark_adversarial_max_numeric_tokens() -> None:
    """Thousands of 128-char exponent-1000 Decimal literals stay < 16 MiB and < 1.0 s."""
    # Exact 128-char token: "-1." + 119 digits + "e+1000" = 3 + 119 + 6 = 128 chars
    tok = "-1." + ("9" * (MAX_NUMBER_CHARS - 9)) + f"e+{MAX_ABS_EXPONENT}"
    assert len(tok) == MAX_NUMBER_CHARS
    items = ",".join(f'"n{i}":{tok}' for i in range(8_000))
    payload = ("{" + items + "}").encode("utf-8")
    assert len(payload) <= 2 * 1024 * 1024

    median_s, peak_mib = _measure_5_runs(payload)
    assert peak_mib < 16.0, f"Peak traced memory {peak_mib:.2f} MiB exceeded 16 MiB"
    assert median_s < 1.0, f"Median latency {median_s:.3f}s exceeded 1.0s"
