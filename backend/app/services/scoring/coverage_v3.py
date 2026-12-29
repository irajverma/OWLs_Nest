"""Empirical v3.0.0 coverage evaluator for OFF packaged-food & beverage corpora."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import TYPE_CHECKING, Any

from app.integrations.open_food_facts.bounded_json import parse_bounded_json_text
from app.integrations.open_food_facts.exceptions import OFFIntegrationError
from app.integrations.open_food_facts.mapper import (
    map_off_product_response,
    map_off_v36_product_response,
)
from app.services.barcode import BarcodeValidationError, to_gtin14
from app.services.normalisation import normalize_product
from app.services.scoring.adapter_v3 import build_scoring_input_v3
from app.services.scoring.registry_v3 import (
    DEFAULT_CATEGORY_REGISTRY_V3,
    CategoryRegistrySnapshotV3,
)
from app.services.scoring.v3 import ScoreEngineV3

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
    from pathlib import Path

_HUNDRED = Decimal("100")
_QUANT2 = Decimal("0.01")

_NON_ELIGIBLE_WITHHOLDING_REASONS: frozenset[str] = frozenset(
    {
        "animal_pet_food",
        "non_food_product",
        "conflicting_product_classification",
        "insufficient_classification_evidence",
        "excluded_human_category",
        "unsupported_product_type",
        "unsupported_source_schema_version",
        "malformed_categories_tags",
        "missing_categories_tags",
        "missing_or_invalid_v36_nutrition",
        "unsupported_nutrition_preparation",
        "no_verified_nutrition_facts",
        "only_estimated_nutrition_available",
        "conflicting_nutrition_data",
        "invalid_nutrient_value",
        "invalid_or_conflicting_required_nutrient",
        "insufficient_available_nutrients",
        "missing_mandatory_category_nutrient",
        "mismatched_nutrient_basis",
    }
)


@dataclass(frozen=True, slots=True)
class CoverageEvaluationReportV3:
    """Structured benchmark & discovery coverage summary reporting honest denominator splits."""

    total_products: int
    scoreable_products: int
    overall_coverage_percent: Decimal
    nutrition_eligible_products: int
    nutrition_eligible_coverage_percent: Decimal
    scoreable_by_family: dict[str, int]
    scoreable_by_tier: dict[str, int]
    withholding_reason_counts: dict[str, int]
    category_breakdown: dict[str, int]
    skipped_or_unclassified_breakdown: dict[str, int]
    top_unsupported_tags: dict[str, int]


def _pct(num: int, den: int) -> Decimal:
    if den <= 0:
        return Decimal("0.00")
    return ((Decimal(num) * _HUNDRED) / Decimal(den)).quantize(_QUANT2, rounding=ROUND_HALF_UP)


def _infer_api_version(rec: Mapping[str, Any]) -> str:
    explicit = rec.get("source_api_version")
    if explicit in ("v3", "v3.6"):
        return str(explicit)
    raw_payload = rec.get("raw_payload")
    product = raw_payload.get("product") if isinstance(raw_payload, dict) else rec.get("product")
    if isinstance(product, dict) and (
        product.get("schema_version") == 1004 or "nutrition" in product
    ):
        return "v3.6"
    return "v3"


def evaluate_corpus_coverage_v3(
    records: Iterable[Mapping[str, Any]],
    *,
    registry: CategoryRegistrySnapshotV3 = DEFAULT_CATEGORY_REGISTRY_V3,
) -> CoverageEvaluationReportV3:
    """Evaluate every record in a corpus and compute honest overall & nutrition-eligible rates."""
    engine = ScoreEngineV3(registry=registry)
    total = 0
    scoreable = 0
    eligible = 0
    by_family: Counter[str] = Counter()
    by_tier: Counter[str] = Counter()
    withholding: Counter[str] = Counter()
    by_category: Counter[str] = Counter()
    skipped: Counter[str] = Counter()
    unsupported_tags: Counter[str] = Counter()

    for rec in records:
        total += 1
        raw_payload = rec.get("raw_payload")
        if not isinstance(raw_payload, dict):
            raw_payload = {"product": dict(rec)}
        elif not isinstance(raw_payload.get("product"), dict):
            raw_payload = {"product": dict(raw_payload)}
        api_ver = _infer_api_version({**rec, "raw_payload": raw_payload})
        prod = dict(raw_payload.get("product") or {})
        code = str(rec.get("code") or raw_payload.get("code") or prod.get("code") or "")
        prepared = dict(raw_payload)
        prepared["status"] = "success"
        prepared["code"] = code
        raw_pt = prod.get("product_type")
        has_valid_food_product_type = isinstance(raw_pt, str) and raw_pt == "food"
        if not has_valid_food_product_type:
            skipped["missing_or_invalid_product_type"] += 1
        prod["code"] = code
        prepared["product"] = prod

        try:
            raw_bytes = json.dumps(prepared).encode("utf-8")
            expected_gtin14 = to_gtin14(code)
            if api_ver == "v3.6":
                fetched = map_off_v36_product_response(
                    raw_body=raw_bytes,
                    http_status=200,
                    expected_gtin14=expected_gtin14,
                )
                parsed = parse_bounded_json_text(
                    raw_bytes.decode("utf-8"),
                    parse_float="decimal",
                    reject_duplicate_keys=True,
                    require_object_root=True,
                )
            else:
                fetched = map_off_product_response(
                    raw_body=raw_bytes,
                    http_status=200,
                    expected_gtin14=expected_gtin14,
                )
                parsed = prepared
            normalized = normalize_product(fetched)
        except (OFFIntegrationError, BarcodeValidationError) as exc:
            skipped[type(exc).__name__] += 1
            continue

        s_in = build_scoring_input_v3(
            normalized_product=normalized,
            raw_payload=parsed,
            registry=registry,
        )
        res = engine.evaluate_score(s_in)

        if res.scoreable:
            scoreable += 1
            eligible += 1
            if res.engine_family:
                by_family[res.engine_family] += 1
            by_tier[res.scoreability_tier] += 1
            if res.category_id:
                by_category[res.category_id] += 1
        else:
            reason = str(res.withholding_reason or "unknown")
            withholding[reason] += 1
            if reason not in _NON_ELIGIBLE_WITHHOLDING_REASONS:
                eligible += 1
            if reason in (
                "animal_pet_food",
                "non_food_product",
                "insufficient_classification_evidence",
                "conflicting_product_classification",
            ):
                skipped[reason] += 1
            if reason in (
                "unsupported_category",
                "category_pending_scientific_review",
                "ambiguous_category",
            ):
                for tag in s_in.normalized_categories_tags:
                    unsupported_tags[tag] += 1

    return CoverageEvaluationReportV3(
        total_products=total,
        scoreable_products=scoreable,
        overall_coverage_percent=_pct(scoreable, total),
        nutrition_eligible_products=eligible,
        nutrition_eligible_coverage_percent=_pct(scoreable, eligible),
        scoreable_by_family=dict(sorted(by_family.items())),
        scoreable_by_tier=dict(sorted(by_tier.items())),
        withholding_reason_counts=dict(sorted(withholding.items())),
        category_breakdown=dict(sorted(by_category.items())),
        skipped_or_unclassified_breakdown=dict(sorted(skipped.items())),
        top_unsupported_tags=dict(unsupported_tags.most_common(25)),
    )


def evaluate_corpus_file_v3(
    fixture_path: Path,
    *,
    registry: CategoryRegistrySnapshotV3 = DEFAULT_CATEGORY_REGISTRY_V3,
) -> CoverageEvaluationReportV3:
    """Load a JSON fixture file (`corpus_*.json` or `off_discovery_*.json`) and evaluate coverage."""
    data = json.loads(fixture_path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and isinstance(data.get("records"), list):
        records = data["records"]
    elif isinstance(data, list):
        records = data
    else:
        raise ValueError(f"Unsupported corpus JSON structure in {fixture_path}")
    return evaluate_corpus_coverage_v3(records, registry=registry)
