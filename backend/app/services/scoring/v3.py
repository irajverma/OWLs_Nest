"""Generic available-data ScoreEngineV3 and EngineFamilyV3 strategy dispatcher.

Evaluates products through Gates 0-4c and delegates scoring calculation to the
registered category-specific EngineFamilyStrategy (`solid_core`, `beverage`, with
future Stage 2B-4 families guarded fail-closed until activated).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.services.scoring.categories_v3_hierarchy import CATEGORIES_GOVERNED_ANCESTORS_V3
from app.services.scoring.engines_v3 import (
    BeverageEngineStrategy,
    CheeseEngineStrategy,
    DairyPlantMilkEngineStrategy,
    EngineFamilyStrategy,
    FatsNutsSeedsEngineStrategy,
    PreparedCompositeEngineStrategy,
    ProteinMainsEngineStrategy,
    ScoringEvaluationContextV3,
    SolidCoreEngineStrategy,
    SweetenerRefEngineStrategy,
)
from app.services.scoring.engines_v3.base import _USABLE_STATUSES, DIM_TO_DISPLAY_NAME
from app.services.scoring.hashing import (
    _nutrient_to_dict,
    canonicalize_payload,
    sha256_canonical,
)
from app.services.scoring.registry_v3 import (
    DEFAULT_CATEGORY_REGISTRY_V3,
    CategoryRegistrySnapshotV3,
)
from app.services.scoring.taxonomy_v2 import contains_nns_evidence
from app.services.scoring.taxonomy_v3 import LEAF_TO_CANONICAL_PARENT_TAGS_V3
from app.services.scoring.types import (
    ENGINE_VERSION_V3,
    SCORED_DIMENSION_KEYS_V3,
    ActiveBasis,
    CoverageTierV3,
    DimensionEvidenceStatus,
    ScoringInputV3,
    ScoringNutrientSnapshot,
    ScoringObservationIntegrityError,
    ScoringResultV3,
    SugarBasisV3,
    WithholdingReasonV3,
)
from app.services.scoring.v1 import _collect_missing_inputs

_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_HUNDRED = Decimal("100")
_QUANT2 = Decimal("0.01")

_ENGINE_FAMILY_STRATEGIES: dict[str, EngineFamilyStrategy] = {
    "solid_core": SolidCoreEngineStrategy(),
    "dairy_plant_milk": DairyPlantMilkEngineStrategy(),
    "cheese": CheeseEngineStrategy(),
    "fats_nuts_seeds": FatsNutsSeedsEngineStrategy(),
    "protein_mains": ProteinMainsEngineStrategy(),
    "beverage": BeverageEngineStrategy(),
    "prepared_composite": PreparedCompositeEngineStrategy(),
    "sweetener_ref": SweetenerRefEngineStrategy(),
}


def scoring_input_v3_to_payload(scoring_input: ScoringInputV3) -> dict[str, Any]:
    """Convert ScoringInputV3 to its canonical JSON-safe input_snapshot / hash payload."""
    nutrients_dicts = [
        _nutrient_to_dict(n)
        for n in sorted(scoring_input.nutrients, key=lambda item: (item.nutrient_key, item.basis))
    ]
    dim_dicts = [
        {
            "detail": d.detail,
            "dimension_key": d.dimension_key,
            "source_nutrient_key": d.source_nutrient_key,
            "status": d.status,
        }
        for d in sorted(scoring_input.dimension_evidence, key=lambda item: item.dimension_key)
    ]
    tags_sources_dict = {
        tag: list(classes) for tag, classes in sorted(scoring_input.tags_sources_canonical.items())
    }
    raw_prep = (
        dict(scoring_input.raw_aggregated_preparation)
        if isinstance(scoring_input.raw_aggregated_preparation, Mapping)
        else scoring_input.raw_aggregated_preparation
    )
    cls = scoring_input.classification
    classification_dict = {
        "broad_only_tags": list(cls.broad_only_tags),
        "classifier_rule_hash": cls.classifier_rule_hash,
        "classifier_version": cls.classifier_version,
        "conflict_detected": cls.conflict_detected,
        "domain": cls.domain,
        "eligibility": cls.eligibility,
        "evidence_signals": [
            {
                "field": sig.field,
                "mapped_domain": sig.mapped_domain,
                "raw_value": sig.raw_value,
                "source_layer": sig.source_layer,
                "weight": sig.weight,
            }
            for sig in cls.evidence_signals
        ],
        "reason_code": cls.reason_code,
        "specific_food_tags": list(cls.specific_food_tags),
        "veto_tags": list(cls.veto_tags),
    }
    return {
        "basis": scoring_input.basis,
        "categories_tags_state": scoring_input.categories_tags_state,
        "category_id": scoring_input.category_id,
        "category_provenance": scoring_input.category_provenance,
        "category_routing_rule_version": scoring_input.category_routing_rule_version,
        "category_status": scoring_input.category_status,
        "classification": classification_dict,
        "classifier_rule_hash": scoring_input.classifier_rule_hash,
        "classifier_rule_version": scoring_input.classifier_rule_version,
        "derivation_rule_version": scoring_input.derivation_rule_version,
        "dimension_evidence": dim_dicts,
        "engine_family": scoring_input.engine_family,
        "engine_version": scoring_input.engine_version,
        "gate1_substage_stopped": scoring_input.gate1_substage_stopped,
        "has_any_v36_nutrition_entries": scoring_input.has_any_v36_nutrition_entries,
        "has_disqualifying_sweetened_dairy_ingredients": (
            scoring_input.has_disqualifying_sweetened_dairy_ingredients
        ),
        "has_unreliable_estimate_only_nutrition": (
            scoring_input.has_unreliable_estimate_only_nutrition
        ),
        "has_verified_plain_dairy_ingredients": (
            scoring_input.has_verified_plain_dairy_ingredients
        ),
        "input_completeness_stage": scoring_input.input_completeness_stage,
        "input_schema_version": scoring_input.input_schema_version,
        "macro_energy_conflict_detail": scoring_input.macro_energy_conflict_detail,
        "normalized_additives_tags": list(scoring_input.normalized_additives_tags),
        "normalized_categories_tags": list(scoring_input.normalized_categories_tags),
        "nutrients": nutrients_dicts,
        "observation_hash_version": scoring_input.observation_hash_version,
        "observation_set_hash": scoring_input.observation_set_hash,
        "profile": scoring_input.profile,
        "profile_registry_hash": scoring_input.profile_registry_hash,
        "raw_aggregated_preparation": raw_prep,
        "raw_categories_tags_snapshot": scoring_input.raw_categories_tags_snapshot,
        "raw_nutrition_container_state": scoring_input.raw_nutrition_container_state,
        "raw_product_type": dict(scoring_input.raw_product_type),
        "raw_schema_version": dict(scoring_input.raw_schema_version),
        "registry_hash": scoring_input.registry_hash,
        "registry_version": scoring_input.registry_version,
        "serving_scaling_status": scoring_input.serving_scaling_status,
        "source_api_version": scoring_input.source_api_version,
        "source_schema_version": scoring_input.source_schema_version,
        "sugar_basis": scoring_input.sugar_basis,
        "tags_sources_canonical": tags_sources_dict,
        "tags_sources_error_detail": scoring_input.tags_sources_error_detail,
        "tags_sources_state": scoring_input.tags_sources_state,
    }


def verify_input_snapshot_hash_v3(
    input_snapshot: Mapping[str, Any],
    expected_input_hash: str,
) -> bool:
    """Verify persisted v3.0.0 input_snapshot against input_hash."""
    canonical = canonicalize_payload(dict(input_snapshot))
    return sha256_canonical(canonical) == expected_input_hash


class ScoreEngineV3:
    """Deterministic OWL's Nest v3.0.0 Available-Data Nutrition Scoring Engine."""

    engine_version: str = ENGINE_VERSION_V3

    def __init__(
        self,
        *,
        registry: CategoryRegistrySnapshotV3 = DEFAULT_CATEGORY_REGISTRY_V3,
        strategies: Mapping[str, EngineFamilyStrategy] | None = None,
    ) -> None:
        self._registry = registry
        self._strategies = dict(_ENGINE_FAMILY_STRATEGIES)
        if strategies is not None:
            self._strategies.update(strategies)

    def serialize_scoring_input(self, scoring_input: ScoringInputV3) -> str:
        """Canonical JSON serialization of ScoringInputV3."""
        return canonicalize_payload(scoring_input_v3_to_payload(scoring_input))

    def compute_input_hash(self, scoring_input: ScoringInputV3) -> str:
        """Compute deterministic SHA-256 input_hash over ScoringInputV3."""
        return sha256_canonical(self.serialize_scoring_input(scoring_input))

    def evaluate_score(self, scoring_input: ScoringInputV3) -> ScoringResultV3:
        """Evaluate ScoringInputV3 through shared Gates 0-4c and EngineFamilyV3 strategy."""
        cls = scoring_input.classification
        input_hash = self.compute_input_hash(scoring_input)
        breakdown: dict[str, DimensionEvidenceStatus] = {
            d.dimension_key: d.status for d in scoring_input.dimension_evidence
        }

        if scoring_input.source_api_version == "v3.6" and (
            scoring_input.observation_hash_version != "obs-v2"
            or not scoring_input.observation_set_hash
            or not _HEX64_RE.fullmatch(scoring_input.observation_set_hash)
        ):
            raise ScoringObservationIntegrityError(
                "v3.0.0 requires verified obs-v2 observation_set_hash on v3.6 inputs."
            )

        active_cat_id = scoring_input.category_id
        active_profile = scoring_input.profile
        active_family = scoring_input.engine_family
        active_basis = scoring_input.basis

        def _withhold(
            reason: WithholdingReasonV3,
            *,
            category_id: str | None = active_cat_id,
            profile: str | None = active_profile,
            basis: ActiveBasis | None = active_basis,
            sugar_basis: SugarBasisV3 | None = scoring_input.sugar_basis,
            missing_inputs: tuple[str, ...] = (),
            warnings: tuple[str, ...] = (),
            direct_cov: Decimal | None = None,
            eff_cov: Decimal | None = None,
            avail_count: int = 0,
            total_count: int = 6,
            explanation: str | None = None,
        ) -> ScoringResultV3:
            cat_entry = self._registry.get(category_id) if category_id is not None else None
            cov_tier: CoverageTierV3 = "insufficient" if avail_count == 0 else "moderate_partial"
            return ScoringResultV3(
                engine_version=self.engine_version,
                input_hash=input_hash,
                classification_domain=cls.domain,
                category_id=category_id,
                registry_hash=self._registry.registry_hash,
                classifier_rule_hash=cls.classifier_rule_hash,
                scoreable=False,
                profile=profile,
                engine_family=active_family if profile is not None else None,
                scoreability_tier="insufficient",
                basis=basis,
                sugar_basis=sugar_basis,
                is_interval=False,
                score=None,
                score_min=None,
                score_max=None,
                grade=None,
                grade_min=None,
                grade_max=None,
                withholding_reason=reason,
                missing_inputs=missing_inputs,
                warnings=warnings,
                negative_points=None,
                positive_points_min=None,
                positive_points_max=None,
                protein_capped=False,
                policy_status=cat_entry.status if cat_entry is not None else None,
                direct_coverage_percent=direct_cov,
                effective_coverage_percent=eff_cov,
                coverage_tier=cov_tier,
                available_dimensions_count=avail_count,
                total_dimensions_count=total_count,
                dimension_breakdown=breakdown,
                score_floor=None,
                score_ceiling=None,
                explanation_summary=explanation or _default_withholding_explanation(reason),
            )

        # Gate 0: Product Safety Domain Separation
        if cls.domain == "animal_pet_food":
            return _withhold("animal_pet_food", category_id=None, profile=None, basis=None)
        if cls.domain == "non_food":
            return _withhold("non_food_product", category_id=None, profile=None, basis=None)
        if cls.domain == "uncertain_unclassified":
            reason: WithholdingReasonV3 = (
                "conflicting_product_classification"
                if cls.conflict_detected
                else "insufficient_classification_evidence"
            )
            return _withhold(reason, category_id=None, profile=None, basis=None)

        # Gate 1: Envelope & container checks
        if scoring_input.input_completeness_stage == "withheld_gate1":
            stop_map: dict[str, WithholdingReasonV3] = {
                "product_type": "unsupported_product_type",
                "schema_version": "unsupported_source_schema_version",
                "categories_tags_malformed": "malformed_categories_tags",
                "categories_tags_missing": "missing_categories_tags",
                "nutrition_container": "missing_or_invalid_v36_nutrition",
                "nutrition_preparation": "unsupported_nutrition_preparation",
            }
            return _withhold(
                stop_map.get(
                    scoring_input.gate1_substage_stopped, "missing_or_invalid_v36_nutrition"
                ),
                category_id=None,
                profile=None,
                basis=None,
            )

        # Gate 2 & Gate 3: Registry routing
        resolution = self._registry.resolve(
            normalized_categories_tags=scoring_input.normalized_categories_tags,
            tags_sources_canonical=scoring_input.tags_sources_canonical,
            source_api_version=scoring_input.source_api_version,
            available_bases=(scoring_input.basis,) if scoring_input.basis is not None else (),
        )
        if resolution.withholding_reason is not None:
            return _withhold(
                resolution.withholding_reason,
                category_id=resolution.category_id,
                profile=None,
                basis=None,
            )
        assert resolution.category_id is not None
        assert resolution.profile_id is not None
        assert resolution.required_basis is not None
        active_cat_id = resolution.category_id
        active_profile = resolution.profile_id
        active_basis = resolution.required_basis
        profile_spec = self._registry.profile_registry.get(active_profile)
        if profile_spec is None:
            return _withhold(
                "unsupported_category", category_id=active_cat_id, profile=None, basis=None
            )
        active_family = resolution.engine_family or profile_spec.engine_family

        strategy = self._strategies.get(active_family)
        if strategy is None:
            return _withhold(
                "category_pending_scientific_review",
                category_id=active_cat_id,
                profile=None,
                basis=None,
            )

        # Serving scaling conflicts
        if scoring_input.serving_scaling_status == "blocked_unit_mismatch":
            return _withhold("mismatched_nutrient_basis")
        if scoring_input.serving_scaling_status == "blocked_conflict":
            return _withhold("conflicting_nutrition_data")

        expanded_cats_for_nns = tuple(
            sorted(
                {
                    t
                    for raw_tag in scoring_input.normalized_categories_tags
                    for t in (
                        raw_tag,
                        *CATEGORIES_GOVERNED_ANCESTORS_V3.get(raw_tag, ()),
                        *LEAF_TO_CANONICAL_PARENT_TAGS_V3.get(raw_tag, ()),
                    )
                }
            )
        )
        if profile_spec.excludes_nns_beverages and contains_nns_evidence(
            expanded_cats_for_nns,
            scoring_input.normalized_additives_tags,
        ):
            return _withhold("non_nutritive_sweeteners_not_scored")

        by_key: dict[str, ScoringNutrientSnapshot] = {
            row.nutrient_key: row for row in scoring_input.nutrients
        }
        missing_inputs = _collect_missing_inputs(by_key, active_basis)

        total_dims = (
            1 if profile_spec.requires_strict_zero_energy_macros else len(SCORED_DIMENSION_KEYS_V3)
        )
        direct_count = sum(
            1
            for k, st in breakdown.items()
            if st in ("direct_label", "derived_from_label")
            and (not profile_spec.requires_strict_zero_energy_macros or k == "sodium")
        )
        effective_count = sum(
            1
            for k, st in breakdown.items()
            if st in _USABLE_STATUSES
            and (not profile_spec.requires_strict_zero_energy_macros or k == "sodium")
        )
        direct_cov = ((Decimal(direct_count) * _HUNDRED) / Decimal(total_dims)).quantize(
            _QUANT2, rounding=ROUND_HALF_UP
        )
        eff_cov = ((Decimal(effective_count) * _HUNDRED) / Decimal(total_dims)).quantize(
            _QUANT2, rounding=ROUND_HALF_UP
        )

        # Gate 4a: Estimate-only or zero-nutrition check
        if scoring_input.has_unreliable_estimate_only_nutrition:
            return _withhold(
                "only_estimated_nutrition_available",
                missing_inputs=missing_inputs,
                direct_cov=direct_cov,
                eff_cov=eff_cov,
                avail_count=effective_count,
                total_count=total_dims,
                explanation=(
                    "Only estimated or approximate Open Food Facts values were found; "
                    "no package nutrition facts were verified."
                ),
            )
        if effective_count == 0 and not any(
            st == "rejected_conflicting" for st in breakdown.values()
        ):
            return _withhold(
                "no_verified_nutrition_facts",
                missing_inputs=missing_inputs,
                direct_cov=direct_cov,
                eff_cov=eff_cov,
                avail_count=0,
                total_count=total_dims,
                explanation="No usable nutrition facts were found on this Open Food Facts listing.",
            )

        # Gate 4c: Any conflicting or physically invalid negative dimension fails closed
        neg_dim_keys = ("energy", "saturated_fat", "sugars_metric", "sodium")
        conflicting_neg_dims = [
            k for k in neg_dim_keys if breakdown.get(k) == "rejected_conflicting"
        ]
        if conflicting_neg_dims:
            bad_names = ", ".join(DIM_TO_DISPLAY_NAME[k] for k in conflicting_neg_dims)
            first_row = _first_nutrient_row_for_dim(by_key, conflicting_neg_dims[0])
            is_invalid = first_row is not None and first_row.data_state == "invalid"
            return _withhold(
                "invalid_nutrient_value" if is_invalid else "conflicting_nutrition_data",
                missing_inputs=missing_inputs,
                direct_cov=direct_cov,
                eff_cov=eff_cov,
                avail_count=effective_count,
                total_count=total_dims,
                explanation=(
                    f"Contradictory or physically impossible {bad_names.lower()} figures "
                    "on the product record prevented a safe rating."
                ),
            )

        ctx = ScoringEvaluationContextV3(
            scoring_input=scoring_input,
            registry=self._registry,
            profile_spec=profile_spec,
            active_cat_id=active_cat_id,
            active_basis=active_basis,
            mandatory_negative_keys=resolution.mandatory_negative_keys,
            input_hash=input_hash,
            by_key=by_key,
            breakdown=breakdown,
            missing_inputs=missing_inputs,
            direct_count=direct_count,
            effective_count=effective_count,
            total_dims=total_dims,
            direct_cov=direct_cov,
            eff_cov=eff_cov,
            withhold=_withhold,
        )
        return strategy.evaluate(ctx)


def _first_nutrient_row_for_dim(
    by_key: Mapping[str, ScoringNutrientSnapshot], dim_key: str
) -> ScoringNutrientSnapshot | None:
    keys = {
        "energy": ("energy_kj",),
        "saturated_fat": ("saturated_fat",),
        "sugars_metric": ("added_sugars", "sugars"),
        "sodium": ("sodium",),
    }.get(dim_key, ())
    for k in keys:
        row = by_key.get(k)
        if row is not None and row.row_present:
            return row
    return None


def _default_withholding_explanation(reason: WithholdingReasonV3) -> str:
    mapping: dict[WithholdingReasonV3, str] = {
        "animal_pet_food": "Identified as pet or animal food, outside human nutrition scoring.",
        "non_food_product": "Identified as a non-food item.",
        "insufficient_classification_evidence": (
            "Product category is missing or too broad on Open Food Facts to apply safe nutrition rules."
        ),
        "conflicting_product_classification": (
            "Conflicting product domain signals prevented safe classification."
        ),
        "excluded_human_category": (
            "This product belongs to a specialized category outside general food scoring."
        ),
        "category_pending_scientific_review": (
            "This category is awaiting a dedicated nutrition profile before scoring."
        ),
        "unsupported_category": (
            "This product category does not yet have an active scoring profile."
        ),
        "non_nutritive_sweeteners_not_scored": (
            "Contains non-nutritive sweeteners; withheld until a dedicated sweetener policy is set."
        ),
        "unsupported_nutrition_preparation": (
            "This product is listed only as a dry mix or concentrate and needs verified prepared "
            "nutrition data to rate."
        ),
        "no_verified_nutrition_facts": (
            "No usable nutrition facts were found on this Open Food Facts listing."
        ),
        "only_estimated_nutrition_available": (
            "Only estimated Open Food Facts values were present, without verified label facts."
        ),
        "conflicting_nutrition_data": (
            "Conflicting nutrition values on the label prevented a safe rating."
        ),
        "invalid_nutrient_value": (
            "A physically impossible nutrient value was found on the source listing."
        ),
    }
    return mapping.get(
        reason,
        "Not enough verified nutrition facts were available to calculate a reliable rating.",
    )
