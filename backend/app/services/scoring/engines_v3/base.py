"""Shared strategy base, decimal scoring helpers, and coverage/scoreability tier builders."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import TYPE_CHECKING, Protocol

from app.services.scoring.categories_v3_hierarchy import CATEGORIES_GOVERNED_ANCESTORS_V3
from app.services.scoring.taxonomy_v2 import contains_nns_evidence
from app.services.scoring.taxonomy_v3 import LEAF_TO_CANONICAL_PARENT_TAGS_V3
from app.services.scoring.types import (
    ActiveBasis,
    CoverageTierV3,
    DimensionEvidenceStatus,
    ScoreabilityTierV3,
    ScoringInputV3,
    ScoringNutrientSnapshot,
    ScoringResultV3,
    SugarBasisV3,
    WithholdingReasonV3,
)
from app.services.scoring.v1 import _score_tiers

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from app.services.scoring.registry_v3 import (
        CategoryRegistrySnapshotV3,
        ProfileThresholdSpecV3,
    )

_QUANT2 = Decimal("0.01")
_USABLE_STATUSES = frozenset({"direct_label", "derived_from_label", "proxy_substituted"})

DIM_TO_DISPLAY_NAME: dict[str, str] = {
    "energy": "Energy",
    "saturated_fat": "Saturated fat",
    "sugars_metric": "Sugars",
    "sodium": "Sodium / salt",
    "fiber": "Fiber",
    "proteins": "Protein",
}


class WithholdFactory(Protocol):
    """Callable producing an insufficient-evidence ScoringResultV3."""

    def __call__(
        self,
        reason: WithholdingReasonV3,
        *,
        category_id: str | None = ...,
        profile: str | None = ...,
        basis: ActiveBasis | None = ...,
        sugar_basis: SugarBasisV3 | None = ...,
        missing_inputs: tuple[str, ...] = ...,
        warnings: tuple[str, ...] = ...,
        direct_cov: Decimal | None = ...,
        eff_cov: Decimal | None = ...,
        avail_count: int = ...,
        total_count: int = ...,
        explanation: str | None = ...,
    ) -> ScoringResultV3: ...


@dataclass(frozen=True, slots=True)
class ScoringEvaluationContextV3:
    """Validated context handed from ScoreEngineV3 Gates 0-4c into an EngineFamilyStrategy."""

    scoring_input: ScoringInputV3
    registry: CategoryRegistrySnapshotV3
    profile_spec: ProfileThresholdSpecV3
    active_cat_id: str
    active_basis: ActiveBasis
    mandatory_negative_keys: tuple[str, ...]
    input_hash: str
    by_key: Mapping[str, ScoringNutrientSnapshot]
    breakdown: Mapping[str, DimensionEvidenceStatus]
    missing_inputs: tuple[str, ...]
    direct_count: int
    effective_count: int
    total_dims: int
    direct_cov: Decimal
    eff_cov: Decimal
    withhold: WithholdFactory


class EngineFamilyStrategy(Protocol):
    """Contract implemented by each pluggable v3.0.0 category engine family."""

    family_id: str

    def evaluate(self, ctx: ScoringEvaluationContextV3) -> ScoringResultV3: ...


def compute_decimal_score(
    profile_spec: ProfileThresholdSpecV3,
    n_pts: Decimal,
    p_pts: Decimal,
) -> Decimal:
    """Compute bounded [0, 100] score from canonical N and P points."""
    scale = profile_spec.scale_spec
    raw = (scale.max_score * (Decimal(scale.n_max) - (n_pts - p_pts))) / scale.span
    clamped = max(scale.min_score, min(scale.max_score, raw))
    return clamped.quantize(scale.quantize_step, rounding=ROUND_HALF_UP)


def resolve_coverage_tier(
    *,
    direct_count: int,
    effective_count: int,
    total_count: int,
    neg_avail_count: int,
    expected_neg_count: int = 4,
) -> CoverageTierV3:
    """Classify label completeness independently of final scoreability tier."""
    if direct_count == total_count:
        return "complete_direct"
    if effective_count == total_count:
        return "proxy_complete"
    if effective_count >= total_count - 1 and neg_avail_count >= max(1, expected_neg_count - 1):
        return "high_partial"
    return "moderate_partial"


def resolve_scoreability_tier(
    *,
    scoreable: bool,
    source_api_version: str,
    direct_count: int,
    total_count: int,
    neg_direct_count: int,
    expected_neg_count: int,
    uses_proxy: bool,
    partial_grade_capped: bool,
) -> ScoreabilityTierV3:
    """Distinguish State A (reliable), State B (partial), and State C (insufficient)."""
    if not scoreable:
        return "insufficient"
    if (
        source_api_version == "v3.6"
        and not uses_proxy
        and not partial_grade_capped
        and neg_direct_count == expected_neg_count
        and direct_count >= max(1, total_count - 1)
    ):
        return "reliable"
    return "partial"


_PLAIN_DAIRY_TAGS: frozenset[str] = frozenset(
    {
        "en:plain-milks",
        "en:whole-milks",
        "en:semi-skimmed-milks",
        "en:skimmed-milks",
        "en:uht-milks",
        "en:pasteurized-milks",
        "en:buttermilks",
        "en:plain-yogurts",
        "en:plain-greek-yogurts",
        "en:unsweetened-yogurts",
        "en:unsweetened-milks",
        "en:fat-free-plain-yogurts",
        "en:greek-style-yogurts-plain",
        "en:plain-cow-milk-yogurts",
        "en:plain-goat-yogurts",
        "en:plain-low-fat-yogurts",
        "en:plain-low-fat-yogurts-with-uht-milk",
        "en:plain-sheep-milk-yogurts",
        "en:plain-stirred-yogurts",
        "en:plain-yogurts-with-uht-milk",
        "en:thermised-milk-plain-yogurts",
    }
)
_FLAVORED_OR_SWEETENED_DAIRY_TAGS: frozenset[str] = frozenset(
    {
        "en:flavored-milks",
        "en:flavoured-milks",
        "en:chocolate-milks",
        "en:sweetened-milks",
        "en:flavoured-buttermilks",
        "en:strawberry-milks",
        "en:vanilla-milks",
        "en:evaporated-milks-with-sugar",
        "en:whole-condensed-milk-with-sugar",
        "en:plain-fermented-milk-drinks-with-sugar",
        "en:sweetened-fermented-milk-drinks-with-l-casei",
        "en:flavored-yogurts",
        "en:flavoured-yogurts",
        "en:flavoured-yogurts-with-uht-milk",
        "en:low-fat-flavoured-yogurts-with-uht-milk",
        "en:thermised-milk-flavoured-yogurts",
        "en:fruit-yogurts",
        "en:fruit-stirred-yogurts",
        "en:fruit-yogurts-with-fruit-chunks",
        "en:sweetened-yogurts",
        "en:plain-yogurt-with-sugar",
        "en:plain-yogurt-drinks-with-sugar",
        "en:drinking-yogurts",
        "en:yogurt-drinks",
        "en:yogurt-drinks-with-sugar",
        "en:flavoured-yogurt-drinks",
        "en:flavoured-yogurt-drinks-with-sugar",
        "en:fruit-flavoured-yogurt-drinks",
        "en:raspberry-yogurt-drinks",
        "en:strawberry-yogurt-drinks",
        "en:vanilla-yogurt-drinks",
        "en:yogurt-with-fruits-and-sugar",
        "en:yogurts-with-fruits-and-sugar",
        "en:yogurt-with-fruits-no-0-fat",
        "en:yogurts-with-fruits-and-sugar-no-0-fat",
        "en:yogurt-fruit-flavoured-with-sugar-no-0-fat",
        "en:yogurts-high-in-protein-on-a-fruit-layer",
        "en:greek-style-yogurts-on-a-bed-of-fruits",
        "en:apple-yogurts",
        "en:apricot-yogurts",
        "en:banana-yogurts",
        "en:blackberry-yogurts",
        "en:blueberry-yogurts",
        "en:caramel-yogurts",
        "en:cherry-yogurts",
        "en:chestnut-yogurts",
        "en:chocolate-chunks-yogurts",
        "en:coconut-yogurts",
        "en:fig-yogurts",
        "en:grapefruit-yogurts",
        "en:hazelnut-yogurts",
        "en:honey-yogurts",
        "en:kiwifruit-yogurts",
        "en:lemon-yogurts",
        "en:mango-yogurts",
        "en:multifruit-yoghurts",
        "en:peach-yogurts",
        "en:pear-yogurts",
        "en:pineapple-yogurts",
        "en:plum-yogurts",
        "en:prune-yogurts",
        "en:raspberry-yogurts",
        "en:red-fruit-yoghurts",
        "en:rhubarb-yogurts",
        "en:stirred-vanilla-yogurt",
        "en:strawberry-yogurts",
        "en:vanilla-yogurt",
        "en:fat-free-fermented-yogurt-with-cereals",
        "en:fermented-milk-yogurt-with-cereals",
        "en:yogurts-with-cereals",
        "en:twin-pot-yogurts",
        "fr:yaourts-a-la-confiture-de-lait",
        "fr:yaourts-sucres-au-sucre-de-canne",
        "ru:биойогурт-фруктово-ягодный",
        "ru:йогурт-фруктово-ягодный",
        "en:dairy-drinks",
        "en:fermented-dairy-desserts",
        "en:fermented-dairy-desserts-with-fruits",
        "en:fermented-dairy-desserts-with-fruits-and-sweeteners",
        "en:flavoured-fermented-dairy-desserts",
        "en:sweetened-plain-bifidus-yogurts",
        "en:flavoured-bifidus-yogurts",
        "en:fruit-bifidus-yogurts",
        "en:dairy-mousses",
        "en:dairy-chocolate-desserts",
        "en:creamy-puddings",
        "en:custard-puddings",
        "en:creme-brulee",
        "en:crema-catalana",
        "en:ice-creams",
        "en:ice-creams-and-sorbets",
        "en:milkshakes",
        "en:non-dairy-yogurts",
        "en:plant-based-milk-alternatives",
        "en:milk-substitutes",
    }
)
# In OFF taxonomy, en:yogurts inherits en:dairy-desserts as a structural ancestor.
# Only veto en:dairy-desserts on non-yogurt dairy profiles (actual dairy desserts already
# route to general_solid_foods_100g where applies_plain_dairy_lactose_attenuation is False).
_NON_YOGURT_DESSERT_PARENT_VETO_TAGS: frozenset[str] = frozenset({"en:dairy-desserts"})


def expand_canonical_tags_v3(raw_tags: Sequence[str]) -> frozenset[str]:
    """Expand raw category tags through governed OFF ancestors and Stage 2B aliases."""
    out: set[str] = set()
    for raw_tag in raw_tags:
        out.add(raw_tag)
        out.update(CATEGORIES_GOVERNED_ANCESTORS_V3.get(raw_tag, ()))
        out.update(LEAF_TO_CANONICAL_PARENT_TAGS_V3.get(raw_tag, ()))
    return frozenset(out)


def resolve_nns_penalty(ctx: ScoringEvaluationContextV3) -> tuple[Decimal, bool]:
    """Return `(nns_penalty_points, applied)` when profile uses NNS penalty scoring."""
    penalty = ctx.profile_spec.nns_penalty_points
    if penalty is None or penalty <= Decimal("0"):
        return Decimal("0"), False
    expanded = expand_canonical_tags_v3(ctx.scoring_input.normalized_categories_tags)
    if contains_nns_evidence(tuple(sorted(expanded)), ctx.scoring_input.normalized_additives_tags):
        return penalty, True
    return Decimal("0"), False


def resolve_effective_dairy_sugars_g(
    ctx: ScoringEvaluationContextV3,
    *,
    sug_key: str,
    raw_sugars_g: Decimal,
) -> tuple[Decimal, bool, bool]:
    """Apply bounded intrinsic lactose attenuation ONLY when verified from label or plain-dairy carb evidence.

    Returns `(effective_sugars_g, explicit_lactose_applied, carb_proxy_derived)`:
    - Never subtracts from `added_sugars`.
    - Uses explicit `lactose` (`known`) when confirmed plain unflavored dairy.
    - When `lactose` is missing, allows a carbohydrate-derived proxy ONLY when plain-dairy category
      AND verified unflavored plain-dairy ingredients AND consistent low carbohydrate (`<= 5.5 g`,
      within `1.0 g` of total sugars) all hold; forces partial scoreability via `carb_proxy_derived`.
    - Otherwise never guesses `4.8 g` (returns 0 attenuation).
    """
    profile_spec = ctx.profile_spec
    s_in = ctx.scoring_input
    if not profile_spec.applies_plain_dairy_lactose_attenuation:
        return raw_sugars_g, False, False
    if sug_key != "sugars" or s_in.sugar_basis != "total_sugars_fallback":
        return raw_sugars_g, False, False
    if raw_sugars_g <= Decimal("0"):
        return raw_sugars_g, False, False
    if s_in.has_disqualifying_sweetened_dairy_ingredients:
        return raw_sugars_g, False, False

    expanded = expand_canonical_tags_v3(s_in.normalized_categories_tags)
    if not (expanded & _PLAIN_DAIRY_TAGS):
        return raw_sugars_g, False, False
    if expanded & _FLAVORED_OR_SWEETENED_DAIRY_TAGS:
        return raw_sugars_g, False, False
    if profile_spec.profile_id != "dairy_yogurts_100g" and (
        expanded & _NON_YOGURT_DESSERT_PARENT_VETO_TAGS
    ):
        return raw_sugars_g, False, False
    if contains_nns_evidence(tuple(sorted(expanded)), s_in.normalized_additives_tags):
        return raw_sugars_g, False, False

    lactose_row = ctx.by_key.get("lactose")
    max_attenuation = profile_spec.max_lactose_attenuation_g
    if (
        lactose_row is not None
        and lactose_row.row_present
        and lactose_row.data_state == "known"
        and lactose_row.value is not None
        and lactose_row.value >= Decimal("0")
    ):
        attenuation = min(max_attenuation, lactose_row.value, raw_sugars_g)
        return max(Decimal("0"), raw_sugars_g - attenuation), (attenuation > Decimal("0")), False

    carbs_row = ctx.by_key.get("carbohydrates")
    if (
        s_in.has_verified_plain_dairy_ingredients
        and carbs_row is not None
        and carbs_row.row_present
        and carbs_row.data_state == "known"
        and carbs_row.value is not None
        and Decimal("0") <= carbs_row.value <= Decimal("5.5")
        and abs(carbs_row.value - raw_sugars_g) <= Decimal("1.0")
    ):
        attenuation = min(max_attenuation, carbs_row.value, raw_sugars_g)
        return max(Decimal("0"), raw_sugars_g - attenuation), False, (attenuation > Decimal("0"))

    return raw_sugars_g, False, False


def build_score_explanation(
    *,
    effective_count: int,
    direct_count: int,
    total_count: int,
    sugar_basis: SugarBasisV3 | None,
    breakdown: Mapping[str, DimensionEvidenceStatus],
    is_v3: bool,
    applicable_dim_keys: tuple[str, ...] = (
        "energy",
        "saturated_fat",
        "sugars_metric",
        "sodium",
        "fiber",
        "proteins",
    ),
    extra_notes: Sequence[str] = (),
) -> str:
    """Generate consumer-clear summary distinguishing direct, proxy, intrinsic, and missing dims."""
    missing = [
        DIM_TO_DISPLAY_NAME[k]
        for k in applicable_dim_keys
        if breakdown.get(k) in ("missing", "excluded_unreliable")
        and not (sugar_basis == "intrinsic_fruit_sugars" and k == "sugars_metric")
    ]
    parts = [f"Calculated from {effective_count} of {total_count} core nutrients"]
    if direct_count < effective_count:
        parts.append(f"({direct_count} direct label, {effective_count - direct_count} proxy)")
    if sugar_basis == "total_sugars_fallback":
        parts.append("using total sugars in place of undeclared added sugars")
    elif sugar_basis == "total_sugars_free_sugars":
        parts.append("using total free sugars")
    elif sugar_basis == "intrinsic_fruit_sugars":
        parts.append("intrinsic fruit sugars were not penalized as added sugars")
    if is_v3:
        parts.append("from legacy Open Food Facts v3 nutrition records")
    for note in extra_notes:
        if note:
            parts.append(note)
    if missing:
        parts.append(f"without assuming missing values are zero (missing: {', '.join(missing)})")
    return "; ".join(parts) + "."


def evaluate_canonical_matrix(
    ctx: ScoringEvaluationContextV3,
    *,
    applicable_neg_keys: tuple[str, ...] = ("energy", "saturated_fat", "sugars_metric", "sodium"),
    applicable_dim_keys: tuple[str, ...] | None = None,
    custom_neg_dim_points: Mapping[str, int] | None = None,
    nns_penalty_pts: Decimal = Decimal("0"),
    nns_applied: bool = False,
    lactose_attenuated: bool = False,
    extra_warnings: Sequence[str] = (),
    extra_notes: Sequence[str] = (),
) -> ScoringResultV3:
    """Shared available-data evaluator preserving shrinkage, caps, bounds, and tier invariants."""
    profile_spec = ctx.profile_spec
    by_key = ctx.by_key
    breakdown = ctx.breakdown
    s_in = ctx.scoring_input

    if applicable_dim_keys is None:
        applicable_list = list(applicable_neg_keys)
        if not profile_spec.non_applicable_fiber and "fiber" not in applicable_list:
            applicable_list.append("fiber")
        if (
            not profile_spec.zero_positive_points
            and not profile_spec.excludes_protein_bonus
            and "proteins" not in applicable_list
        ):
            applicable_list.append("proteins")
        applicable_dim_keys = tuple(applicable_list)

    expected_neg_count = len(applicable_neg_keys)
    total_eval_dims = len(applicable_dim_keys)

    mandatory_dim_map = {
        "energy_kj": "energy",
        "saturated_fat": "saturated_fat",
        "sugars_metric": "sugars_metric",
        "sodium": "sodium",
    }
    missing_mandatory = [
        DIM_TO_DISPLAY_NAME[mandatory_dim_map[req]]
        for req in ctx.mandatory_negative_keys
        if breakdown.get(mandatory_dim_map[req]) not in _USABLE_STATUSES
    ]
    overrides = custom_neg_dim_points or {}
    avail_neg_dims = [
        k for k in applicable_neg_keys if breakdown.get(k) in _USABLE_STATUSES or k in overrides
    ]

    direct_for_eval = sum(
        1
        for dk in applicable_dim_keys
        if breakdown.get(dk) in ("direct_label", "derived_from_label")
    )
    eff_for_eval = sum(
        1 for dk in applicable_dim_keys if breakdown.get(dk) in _USABLE_STATUSES or dk in overrides
    )
    eval_direct_cov = (
        ((Decimal(direct_for_eval) * Decimal("100")) / Decimal(total_eval_dims)).quantize(
            _QUANT2, rounding=ROUND_HALF_UP
        )
        if total_eval_dims > 0
        else Decimal("0.00")
    )
    eval_eff_cov = (
        ((Decimal(eff_for_eval) * Decimal("100")) / Decimal(total_eval_dims)).quantize(
            _QUANT2, rounding=ROUND_HALF_UP
        )
        if total_eval_dims > 0
        else Decimal("0.00")
    )

    if missing_mandatory:
        return ctx.withhold(
            "missing_mandatory_category_nutrient",
            missing_inputs=ctx.missing_inputs,
            direct_cov=eval_direct_cov,
            eff_cov=eval_eff_cov,
            avail_count=eff_for_eval,
            total_count=total_eval_dims,
            explanation=(
                f"Missing key category nutrient(s): {', '.join(missing_mandatory)}. "
                f"Found {eff_for_eval} of {total_eval_dims} metrics."
            ),
        )

    if (
        len(avail_neg_dims) < profile_spec.min_negative_dimensions
        or eff_for_eval < profile_spec.min_total_dimensions
    ):
        missing_names = [
            DIM_TO_DISPLAY_NAME[k]
            for k in applicable_dim_keys
            if breakdown.get(k) not in _USABLE_STATUSES
        ]
        return ctx.withhold(
            "insufficient_available_nutrients",
            missing_inputs=ctx.missing_inputs,
            direct_cov=eval_direct_cov,
            eff_cov=eval_eff_cov,
            avail_count=eff_for_eval,
            total_count=total_eval_dims,
            explanation=(
                f"Only {eff_for_eval} of {total_eval_dims} label nutrients are verified "
                f"(missing: {', '.join(missing_names)})."
            ),
        )

    warnings: list[str] = []
    notes: list[str] = list(extra_notes)
    if s_in.source_api_version == "v3":
        warnings.append("legacy_off_v3_source")
    if s_in.sugar_basis == "total_sugars_fallback":
        warnings.append("total_sugars_proxy_substituted")
    if s_in.sugar_basis == "total_sugars_free_sugars":
        warnings.append("fruit_juice_free_sugars_basis")
    if s_in.sugar_basis == "intrinsic_fruit_sugars":
        warnings.append("intrinsic_fruit_sugars_excluded")
    if lactose_attenuated:
        warnings.append("plain_dairy_lactose_attenuation_applied")
        notes.append("intrinsic plain-dairy lactose attenuated")
    if nns_applied:
        warnings.append("nns_penalty_applied")
        notes.append("includes a non-nutritive sweetener penalty")
    if profile_spec.requires_as_prepared_input_set:
        warnings.append("scored_as_prepared_per_label")
        notes.append("scored as prepared per verified label instructions")
    if (
        ctx.active_basis == "100g"
        and profile_spec.profile_id.endswith("_100g")
        and (
            profile_spec.engine_family == "beverage"
            or profile_spec.engine_family == "dairy_plant_milk"
        )
    ):
        warnings.append("scored_on_declared_100g_basis")
    for w in extra_warnings:
        if w not in warnings:
            warnings.append(w)

    n_avail = Decimal("0")
    w_avail = Decimal("0")
    lactose_proxy_derived = False

    for dim_key in applicable_neg_keys:
        if dim_key in overrides:
            n_avail += Decimal(overrides[dim_key])
            w_avail += Decimal("10")
            continue
        if breakdown.get(dim_key) not in _USABLE_STATUSES:
            continue
        if dim_key == "energy":
            n_avail += _score_tiers(by_key["energy_kj"].value, profile_spec.energy_kj_tiers)
            w_avail += Decimal("10")
        elif dim_key == "saturated_fat":
            n_avail += _score_tiers(by_key["saturated_fat"].value, profile_spec.saturated_fat_tiers)
            w_avail += Decimal("10")
        elif dim_key == "sugars_metric":
            sug_key = "added_sugars" if s_in.sugar_basis == "added_sugars" else "sugars"
            eff_sug_g, attenuated_explicit, attenuated_proxy = resolve_effective_dairy_sugars_g(
                ctx, sug_key=sug_key, raw_sugars_g=by_key[sug_key].value
            )
            if attenuated_explicit and "plain_dairy_lactose_attenuation_applied" not in warnings:
                warnings.append("plain_dairy_lactose_attenuation_applied")
                notes.append("intrinsic plain-dairy lactose attenuated from measured lactose")
            if attenuated_proxy:
                lactose_proxy_derived = True
                if "plain_dairy_lactose_proxy_derived" not in warnings:
                    warnings.append("plain_dairy_lactose_proxy_derived")
                    notes.append(
                        "intrinsic dairy lactose estimated from verified plain-dairy ingredients and carbohydrates"
                    )
            n_avail += _score_tiers(eff_sug_g, profile_spec.sugars_tiers)
            w_avail += Decimal("10")
        elif dim_key == "sodium":
            n_avail += _score_tiers(
                by_key["sodium"].value * Decimal("1000"), profile_spec.sodium_mg_tiers
            )
            w_avail += Decimal("10")

    w_cat_max = Decimal(10 * expected_neg_count)
    r_avail = n_avail / w_avail
    w_miss = w_cat_max - w_avail
    r_miss = (
        profile_spec.shrinkage_alpha * r_avail
        + (Decimal("1") - profile_spec.shrinkage_alpha) * profile_spec.shrinkage_anchor
    )
    n_max_cap = Decimal(profile_spec.scale_spec.n_max)
    scale_factor = Decimal("40") / w_cat_max if n_max_cap == Decimal("40") else Decimal("1")
    n_eff = min(n_max_cap, (n_avail + w_miss * r_miss) * scale_factor + nns_penalty_pts)
    n_worst = min(n_max_cap, (n_avail + w_miss) * scale_factor + nns_penalty_pts)
    n_best = min(n_max_cap, n_avail * scale_factor + nns_penalty_pts)

    if profile_spec.zero_positive_points:
        p_fiber = Decimal("0")
        p_prot_raw = Decimal("0")
        protein_capped = False
        p_eff = Decimal("0")
        p_floor_max = Decimal("0")
        p_ceil = Decimal("0")
    else:
        p_fiber = (
            Decimal(_score_tiers(by_key["fiber"].value, profile_spec.fiber_tiers))
            if (
                not profile_spec.non_applicable_fiber
                and "fiber" in applicable_dim_keys
                and breakdown.get("fiber") in _USABLE_STATUSES
            )
            else Decimal("0")
        )
        p_prot_raw = (
            Decimal(_score_tiers(by_key["proteins"].value, profile_spec.proteins_tiers))
            if ("proteins" in applicable_dim_keys and breakdown.get("proteins") in _USABLE_STATUSES)
            else Decimal("0")
        )

        if profile_spec.excludes_protein_bonus:
            raw_prot_for_warn = (
                Decimal(_score_tiers(by_key["proteins"].value, profile_spec.proteins_tiers))
                if breakdown.get("proteins") in _USABLE_STATUSES
                else Decimal("0")
            )
            protein_capped = raw_prot_for_warn > Decimal("0") or p_prot_raw > Decimal("0")
            if profile_spec.engine_family == "protein_mains":
                warnings.append("processed_meat_protein_cap_applied")
                notes.append("protein bonus excluded for cured or processed meat")
            p_eff = p_fiber
            p_floor_max = p_fiber
            p_ceil = (
                p_fiber
                if (profile_spec.non_applicable_fiber or breakdown.get("fiber") in _USABLE_STATUSES)
                else Decimal("5")
            )
        else:
            cap_cutoff = profile_spec.protein_cap_min_negative_points
            if cap_cutoff is not None:
                if profile_spec.cap_on_observed:
                    protein_capped = (r_avail + (nns_penalty_pts / Decimal("40"))) >= (
                        Decimal(cap_cutoff) / Decimal("40")
                    )
                else:
                    protein_capped = n_eff >= Decimal(cap_cutoff)
            else:
                protein_capped = False
            p_eff = p_fiber + (Decimal("0") if protein_capped else p_prot_raw)
            p_floor_max = p_fiber + (
                Decimal("0") if (cap_cutoff is not None and n_worst >= cap_cutoff) else p_prot_raw
            )
            fiber_ceil = (
                p_fiber
                if (profile_spec.non_applicable_fiber or breakdown.get("fiber") in _USABLE_STATUSES)
                else Decimal("5")
            )
            prot_ceil = (
                Decimal("0")
                if (
                    "proteins" not in applicable_dim_keys
                    or (cap_cutoff is not None and n_best >= cap_cutoff)
                )
                else (p_prot_raw if breakdown.get("proteins") in _USABLE_STATUSES else Decimal("5"))
            )
            p_ceil = fiber_ceil + prot_ceil

    raw_score = compute_decimal_score(profile_spec, n_eff, p_eff)
    raw_score_floor = compute_decimal_score(profile_spec, n_worst, p_floor_max)
    raw_score_ceiling = compute_decimal_score(profile_spec, n_best, p_ceil)

    incomplete_neg = w_avail < w_cat_max
    active_caps: list[Decimal] = []
    partial_ceiling_applies = profile_spec.forbid_grade_a_when_partial_negative and (
        incomplete_neg or lactose_proxy_derived
    )
    if partial_ceiling_applies:
        active_caps.append(profile_spec.partial_negative_max_score)
    if nns_applied:
        active_caps.append(profile_spec.partial_negative_max_score)
    if profile_spec.policy_max_score_override is not None:
        active_caps.append(profile_spec.policy_max_score_override)

    effective_cap = min(active_caps) if active_caps else None

    score = raw_score
    score_floor = raw_score_floor
    score_ceiling = raw_score_ceiling
    partial_capped = False

    if effective_cap is not None:
        if (
            partial_ceiling_applies
            and score > profile_spec.partial_negative_max_score
            and effective_cap == profile_spec.partial_negative_max_score
        ):
            partial_capped = True
            warnings.append("grade_capped_to_b_partial_negative_coverage")
        if (
            profile_spec.policy_max_score_override is not None
            and effective_cap == profile_spec.policy_max_score_override
            and profile_spec.policy_cap_warning is not None
            and profile_spec.policy_cap_warning not in warnings
        ):
            warnings.append(profile_spec.policy_cap_warning)
        score = min(raw_score, effective_cap)
        score_floor = min(raw_score_floor, effective_cap)
        score_ceiling = min(raw_score_ceiling, effective_cap)

    grade = profile_spec.scale_spec.map_grade(score)
    neg_direct_count = sum(
        1
        for dk in applicable_neg_keys
        if breakdown.get(dk) in ("direct_label", "derived_from_label")
    )
    uses_proxy = (
        s_in.sugar_basis == "total_sugars_fallback"
        or lactose_proxy_derived
        or any(breakdown.get(dk) == "proxy_substituted" for dk in applicable_dim_keys)
        or s_in.sugar_basis == "intrinsic_fruit_sugars"
    )
    applicable_breakdown = {k: breakdown[k] for k in applicable_dim_keys if k in breakdown}
    coverage_tier = resolve_coverage_tier(
        direct_count=direct_for_eval,
        effective_count=eff_for_eval,
        total_count=total_eval_dims,
        neg_avail_count=len(avail_neg_dims),
        expected_neg_count=expected_neg_count,
    )
    scoreability_tier = resolve_scoreability_tier(
        scoreable=True,
        source_api_version=s_in.source_api_version,
        direct_count=direct_for_eval,
        total_count=total_eval_dims,
        neg_direct_count=neg_direct_count,
        expected_neg_count=expected_neg_count,
        uses_proxy=uses_proxy,
        partial_grade_capped=partial_capped,
    )
    explanation = build_score_explanation(
        effective_count=eff_for_eval,
        direct_count=direct_for_eval,
        total_count=total_eval_dims,
        sugar_basis=s_in.sugar_basis,
        breakdown=applicable_breakdown,
        is_v3=s_in.source_api_version == "v3",
        applicable_dim_keys=applicable_dim_keys,
        extra_notes=notes,
    )

    cat_entry = ctx.registry.get(ctx.active_cat_id)
    return ScoringResultV3(
        engine_version=s_in.engine_version,
        input_hash=ctx.input_hash,
        classification_domain=s_in.classification.domain,
        category_id=ctx.active_cat_id,
        registry_hash=ctx.registry.registry_hash,
        classifier_rule_hash=s_in.classification.classifier_rule_hash,
        scoreable=True,
        profile=profile_spec.profile_id,
        engine_family=profile_spec.engine_family,
        scoreability_tier=scoreability_tier,
        basis=ctx.active_basis,
        sugar_basis=s_in.sugar_basis,
        is_interval=False,
        score=score,
        score_min=None,
        score_max=None,
        grade=grade,
        grade_min=None,
        grade_max=None,
        withholding_reason=None,
        missing_inputs=ctx.missing_inputs,
        warnings=tuple(warnings),
        negative_points=int(n_eff.quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
        positive_points_min=int(p_eff),
        positive_points_max=int(p_ceil),
        protein_capped=protein_capped,
        policy_status=cat_entry.status if cat_entry is not None else None,
        direct_coverage_percent=eval_direct_cov,
        effective_coverage_percent=eval_eff_cov,
        coverage_tier=coverage_tier,
        available_dimensions_count=eff_for_eval,
        total_dimensions_count=total_eval_dims,
        dimension_breakdown=applicable_breakdown,
        score_floor=score_floor,
        score_ceiling=score_ceiling,
        explanation_summary=explanation,
    )
