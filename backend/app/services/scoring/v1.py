"""Pure ScoreEngineV1 implementing OWL's Nest Nutrition Scoring Methodology v1.0.0."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from app.services.scoring.hashing import canonicalize_scoring_input, hash_scoring_input
from app.services.scoring.taxonomy import EXCLUSION_TAGS
from app.services.scoring.types import (
    ENGINE_VERSION_V1,
    GATE_4D_NUTRIENT_ORDER,
    OPTIONAL_POSITIVE_KEYS_LEXICAL,
    REQUIRED_NEGATIVE_KEYS_LEXICAL,
    ActiveBasis,
    GradeBand,
    ScoringInput,
    ScoringNutrientSnapshot,
    ScoringProfile,
    ScoringResult,
    SugarBasis,
    WithholdingReason,
)

_SOLID_ENERGY_TIERS: tuple[Decimal, ...] = (
    Decimal("335"),
    Decimal("670"),
    Decimal("1005"),
    Decimal("1340"),
    Decimal("1675"),
    Decimal("2010"),
    Decimal("2345"),
    Decimal("2680"),
    Decimal("3015"),
    Decimal("3350"),
)
_BEVERAGE_ENERGY_TIERS: tuple[Decimal, ...] = (
    Decimal("30"),
    Decimal("60"),
    Decimal("90"),
    Decimal("120"),
    Decimal("150"),
    Decimal("180"),
    Decimal("210"),
    Decimal("240"),
    Decimal("270"),
    Decimal("300"),
)
_SAT_FAT_TIERS: tuple[Decimal, ...] = tuple(Decimal(str(i)) for i in range(1, 11))
_SODIUM_MG_TIERS: tuple[Decimal, ...] = tuple(Decimal(90 * i) for i in range(1, 11))
_SOLID_ADDED_SUGARS_TIERS: tuple[Decimal, ...] = (
    Decimal("2.5"),
    Decimal("5.0"),
    Decimal("7.5"),
    Decimal("10.0"),
    Decimal("12.5"),
    Decimal("15.0"),
    Decimal("17.5"),
    Decimal("20.0"),
    Decimal("22.5"),
    Decimal("25.0"),
)
_BEVERAGE_ADDED_SUGARS_TIERS: tuple[Decimal, ...] = tuple(Decimal(str(i)) for i in range(0, 10))
_FIBER_TIERS: tuple[Decimal, ...] = (
    Decimal("0.9"),
    Decimal("1.8"),
    Decimal("2.7"),
    Decimal("3.6"),
    Decimal("4.5"),
)
_SOLID_PROTEIN_TIERS: tuple[Decimal, ...] = (
    Decimal("1.6"),
    Decimal("3.2"),
    Decimal("4.8"),
    Decimal("6.4"),
    Decimal("8.0"),
)
_BEVERAGE_PROTEIN_TIERS: tuple[Decimal, ...] = (
    Decimal("1.2"),
    Decimal("1.6"),
    Decimal("2.0"),
    Decimal("2.4"),
    Decimal("2.8"),
)

_EXPECTED_UNITS: dict[str, str] = {
    "energy_kj": "kJ",
    "saturated_fat": "g",
    "added_sugars": "g",
    "sodium": "g",
    "fiber": "g",
    "proteins": "g",
}

_DERIVED_TARGET_SPEC: dict[str, tuple[str, str, str]] = {
    "energy_kj": ("derived_from_energy_kcal", "energy_kcal", "kcal"),
    "sodium": ("derived_from_salt", "salt", "g"),
}


def _score_tiers(value: Decimal, upper_bounds: tuple[Decimal, ...]) -> int:
    for pts, bound in enumerate(upper_bounds):
        if value <= bound:
            return pts
    return len(upper_bounds)


def _finalize_score(raw_score: Decimal) -> Decimal:
    clamped = min(Decimal("100"), max(Decimal("0"), raw_score))
    quantized = clamped.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return Decimal("0.00") if quantized == Decimal("0") else quantized


def _map_grade(score: Decimal) -> GradeBand:
    if score >= Decimal("80.00"):
        return "A"
    if score >= Decimal("60.00"):
        return "B"
    if score >= Decimal("40.00"):
        return "C"
    if score >= Decimal("20.00"):
        return "D"
    return "E"


def _is_valid_decimal(value: object) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, Decimal)
        and value.is_finite()
        and value >= Decimal("0")
    )


def _canonicalize_zero(val: Decimal) -> Decimal:
    return Decimal("0.0000") if val == Decimal("0") else val


def _verify_derived_snapshot(snap: ScoringNutrientSnapshot, active_basis: ActiveBasis) -> bool:
    spec = _DERIVED_TARGET_SPEC.get(snap.nutrient_key)
    if spec is None:
        return False
    expected_note, expected_up_key, expected_up_unit = spec
    if snap.derivation_note != expected_note or snap.derivation_rule_version != "m1c-v1":
        return False
    up = snap.upstream
    if up is None or not up.upstream_present:
        return False
    if up.upstream_nutrient_key != expected_up_key:
        return False
    if up.upstream_basis != active_basis:
        return False
    if up.upstream_data_state != "known":
        return False
    if up.upstream_value_origin not in ("declared", "inferred"):
        return False
    if up.upstream_unit != expected_up_unit:
        return False
    if not _is_valid_decimal(up.upstream_value):
        return False
    up_val: Decimal = up.upstream_value
    if snap.nutrient_key == "energy_kj":
        expected = _canonicalize_zero(
            (up_val * Decimal("4.184")).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        )
    else:
        expected = _canonicalize_zero(
            (up_val / Decimal("2.5")).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        )
    return snap.value == expected


def _collect_missing_inputs(
    by_key: dict[str, ScoringNutrientSnapshot], active_basis: ActiveBasis
) -> tuple[str, ...]:
    missing: list[str] = []
    for key in (*REQUIRED_NEGATIVE_KEYS_LEXICAL, *OPTIONAL_POSITIVE_KEYS_LEXICAL):
        row = by_key.get(key)
        if row is None or not row.row_present or row.data_state in ("unknown", "not_declared"):
            missing.append(f"{active_basis}:{key}")
    return tuple(sorted(set(missing)))


class ScoreEngineV1:
    """Provisional OWL's Nest v1.0.0 scoring engine (pure, side-effect-free)."""

    engine_version: str = ENGINE_VERSION_V1

    def serialize_scoring_input(self, scoring_input: ScoringInput) -> str:
        """Serialize ScoringInput canonically."""
        return canonicalize_scoring_input(scoring_input)

    def compute_input_hash(self, scoring_input: ScoringInput) -> str:
        """Compute deterministic SHA-256 input_hash for ScoringInput."""
        return hash_scoring_input(scoring_input)

    def evaluate_score(self, scoring_input: ScoringInput) -> ScoringResult:
        """Evaluate Gate 1-5 eligibility and compute normalized score or withholding."""
        input_hash = self.compute_input_hash(scoring_input)

        def _withhold(
            reason: WithholdingReason,
            *,
            profile: ScoringProfile | None = None,
            basis: ActiveBasis | None = None,
            sugar_basis: SugarBasis | None = None,
            missing_inputs: tuple[str, ...] = (),
            warnings: tuple[str, ...] = (),
            negative_points: int | None = None,
            protein_capped: bool = False,
        ) -> ScoringResult:
            return ScoringResult(
                engine_version=self.engine_version,
                input_hash=input_hash,
                scoreable=False,
                profile=profile,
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
                negative_points=negative_points,
                positive_points_min=None,
                positive_points_max=None,
                protein_capped=protein_capped,
            )

        # Gate 1(i)-(v)
        if scoring_input.raw_product_type != {"present": True, "type": "str", "value": "food"}:
            return _withhold("unsupported_product_type")

        if (
            scoring_input.raw_schema_version != {"present": True, "type": "int", "value": 1004}
            or type(scoring_input.source_schema_version) is not int
            or scoring_input.source_schema_version != 1004
        ):
            return _withhold("unsupported_source_schema_version")

        if scoring_input.categories_tags_state == "malformed":
            return _withhold("malformed_categories_tags")

        if scoring_input.categories_tags_state != "valid":
            return _withhold("missing_categories_tags")

        if (
            scoring_input.raw_nutriments_state != "present_mapping"
            or len(scoring_input.duplicate_nutrition_rows) > 0
        ):
            return _withhold("missing_or_invalid_nutriments")

        # Gate 2: universal exclusion precedence
        if any(tag in EXCLUSION_TAGS for tag in scoring_input.normalized_categories_tags) or any(
            tag in EXCLUSION_TAGS for tag in scoring_input.tags_sources_canonical
        ):
            return _withhold("out_of_profile_coverage")

        # Gate 3: provenance, allowlist & active_basis alignment
        if (
            scoring_input.tags_sources_state != "present"
            or scoring_input.category_provenance != "attributed_accepted"
            or scoring_input.profile is None
            or scoring_input.basis is None
            or len(scoring_input.nutrients) == 0
        ):
            return _withhold("ambiguous_category")

        active_profile = scoring_input.profile
        active_basis = scoring_input.basis
        by_key = {n.nutrient_key: n for n in scoring_input.nutrients}
        missing_inputs = _collect_missing_inputs(by_key, active_basis)

        # Gate 4a: explicit error/applicability states on required negative nutrients
        for key in REQUIRED_NEGATIVE_KEYS_LEXICAL:
            row = by_key.get(key)
            if row is not None and row.row_present:
                if row.data_state in ("invalid", "conflicting") or row.data_state not in (
                    "known",
                    "unknown",
                    "not_declared",
                    "not_applicable",
                ):
                    return _withhold(
                        "invalid_or_conflicting_required_nutrient",
                        profile=active_profile,
                        basis=active_basis,
                        missing_inputs=missing_inputs,
                    )
                if row.data_state == "not_applicable":
                    return _withhold(
                        "not_applicable_required_nutrient",
                        profile=active_profile,
                        basis=active_basis,
                        missing_inputs=missing_inputs,
                    )

        # Gate 4b: total-sugars validation strictly before unit/comparability decisions
        sugars = by_key.get("sugars")
        if sugars is not None and sugars.row_present:
            if sugars.data_state in ("invalid", "conflicting") or sugars.data_state not in (
                "known",
                "unknown",
                "not_declared",
                "not_applicable",
            ):
                return _withhold(
                    "conflicting_or_invalid_total_sugars",
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )
            if sugars.data_state == "known" and (
                sugars.value_origin not in ("declared", "inferred")
                or not _is_valid_decimal(sugars.value)
            ):
                return _withhold(
                    "conflicting_or_invalid_total_sugars",
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )

        # Gate 4c: explicit error/applicability states on optional positive nutrients
        for key in OPTIONAL_POSITIVE_KEYS_LEXICAL:
            row = by_key.get(key)
            if row is not None and row.row_present:
                if row.data_state in ("invalid", "conflicting") or row.data_state not in (
                    "known",
                    "unknown",
                    "not_declared",
                    "not_applicable",
                ):
                    return _withhold(
                        "invalid_or_conflicting_positive_nutrient",
                        profile=active_profile,
                        basis=active_basis,
                        missing_inputs=missing_inputs,
                    )
                if row.data_state == "not_applicable":
                    return _withhold(
                        "not_applicable_positive_nutrient",
                        profile=active_profile,
                        basis=active_basis,
                        missing_inputs=missing_inputs,
                    )

        # Gate 4d: structural, unit, basis, numeric & derived verification
        for key in GATE_4D_NUTRIENT_ORDER:
            row = by_key.get(key)
            if row is None or not row.row_present or row.data_state != "known":
                continue
            if row.value_origin not in ("declared", "inferred", "derived"):
                return _withhold(
                    "ineligible_value_origin",
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )
            if row.basis != active_basis:
                return _withhold(
                    "mismatched_nutrient_basis",
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )
            if row.unit != _EXPECTED_UNITS[key]:
                return _withhold(
                    "unsupported_nutrient_unit",
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )
            if not _is_valid_decimal(row.value):
                return _withhold(
                    "ineligible_numeric_value",
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )
            if row.value_origin == "derived" and not _verify_derived_snapshot(row, active_basis):
                return _withhold(
                    "ineligible_derived_nutrient",
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )

        # Gate 4e: missing individual required negative nutrients
        for key in ("energy_kj", "saturated_fat", "sodium"):
            row = by_key.get(key)
            if row is None or not row.row_present or row.data_state in ("unknown", "not_declared"):
                return _withhold(
                    "missing_required_negative_nutrient",
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )

        added_sugars_row = by_key.get("added_sugars")
        if (
            added_sugars_row is None
            or not added_sugars_row.row_present
            or added_sugars_row.data_state in ("unknown", "not_declared")
        ):
            return _withhold(
                "missing_or_ineligible_added_sugars",
                profile=active_profile,
                basis=active_basis,
                missing_inputs=missing_inputs,
                warnings=("total_sugars_proxy_disabled:insufficient_ingredient_evidence",),
            )

        # Gate 4f: same-basis added_sugars <= sugars + 0.5g consistency check
        warnings: list[str] = []
        added_sugars_val: Decimal = added_sugars_row.value
        if (
            sugars is not None
            and sugars.row_present
            and sugars.data_state == "known"
            and sugars.unit == "g"
        ):
            if added_sugars_val > sugars.value + Decimal("0.5"):
                return _withhold(
                    "added_sugars_exceeds_total_sugars",
                    profile=active_profile,
                    basis=active_basis,
                    missing_inputs=missing_inputs,
                )
        else:
            warnings.append("total_sugars_unavailable_for_added_sugars_crosscheck")

        if scoring_input.sugar_basis != "added_sugars":
            return _withhold(
                "missing_or_ineligible_added_sugars",
                profile=active_profile,
                basis=active_basis,
                sugar_basis=None,
                missing_inputs=missing_inputs,
            )

        # Calculate N points
        energy_val: Decimal = by_key["energy_kj"].value
        sat_fat_val: Decimal = by_key["saturated_fat"].value
        sodium_mg_val: Decimal = by_key["sodium"].value * Decimal("1000")

        if active_profile == "general_solid_foods_100g":
            n_energy = _score_tiers(energy_val, _SOLID_ENERGY_TIERS)
            n_sugars = _score_tiers(added_sugars_val, _SOLID_ADDED_SUGARS_TIERS)
            protein_tiers = _SOLID_PROTEIN_TIERS
        else:
            n_energy = _score_tiers(energy_val, _BEVERAGE_ENERGY_TIERS)
            n_sugars = _score_tiers(added_sugars_val, _BEVERAGE_ADDED_SUGARS_TIERS)
            protein_tiers = _BEVERAGE_PROTEIN_TIERS

        n_sat_fat = _score_tiers(sat_fat_val, _SAT_FAT_TIERS)
        n_sodium = _score_tiers(sodium_mg_val, _SODIUM_MG_TIERS)
        total_n = n_energy + n_sat_fat + n_sugars + n_sodium
        protein_capped = total_n >= 11

        # Gate 5: positive candidate states & joint interval enumeration
        fiber_row = by_key.get("fiber")
        if fiber_row is not None and fiber_row.row_present and fiber_row.data_state == "known":
            s_fiber: tuple[int, ...] = (_score_tiers(fiber_row.value, _FIBER_TIERS),)
        else:
            s_fiber = (0, 5)

        prot_row = by_key.get("proteins")
        if prot_row is not None and prot_row.row_present and prot_row.data_state == "known":
            s_prot: tuple[int, ...] = (_score_tiers(prot_row.value, protein_tiers),)
        else:
            s_prot = (0, 5)

        candidate_scores: list[Decimal] = []
        positive_totals: list[int] = []
        for f_pts in s_fiber:
            for p_pts in s_prot:
                elig_p = 0 if protein_capped else p_pts
                total_p = f_pts + elig_p
                positive_totals.append(total_p)
                net = total_n - total_p
                raw_score = (Decimal("100") * (Decimal("40") - Decimal(net))) / Decimal("50")
                candidate_scores.append(_finalize_score(raw_score))

        raw_min = min(candidate_scores)
        raw_max = max(candidate_scores)
        p_min = min(positive_totals)
        p_max = max(positive_totals)

        if raw_max - raw_min > Decimal("10.00"):
            return _withhold(
                "withheld_insufficient_positive_data",
                profile=active_profile,
                basis=active_basis,
                sugar_basis="added_sugars",
                missing_inputs=missing_inputs,
                warnings=tuple(warnings),
                negative_points=total_n,
                protein_capped=protein_capped,
            )

        if raw_min == raw_max:
            return ScoringResult(
                engine_version=self.engine_version,
                input_hash=input_hash,
                scoreable=True,
                profile=active_profile,
                basis=active_basis,
                sugar_basis="added_sugars",
                is_interval=False,
                score=raw_min,
                score_min=None,
                score_max=None,
                grade=_map_grade(raw_min),
                grade_min=None,
                grade_max=None,
                withholding_reason=None,
                missing_inputs=missing_inputs,
                warnings=tuple(warnings),
                negative_points=total_n,
                positive_points_min=p_min,
                positive_points_max=p_max,
                protein_capped=protein_capped,
            )

        g_min = _map_grade(raw_min)
        g_max = _map_grade(raw_max)
        return ScoringResult(
            engine_version=self.engine_version,
            input_hash=input_hash,
            scoreable=True,
            profile=active_profile,
            basis=active_basis,
            sugar_basis="added_sugars",
            is_interval=True,
            score=None,
            score_min=raw_min,
            score_max=raw_max,
            grade=g_min if g_min == g_max else None,
            grade_min=g_min,
            grade_max=g_max,
            withholding_reason=None,
            missing_inputs=missing_inputs,
            warnings=tuple(warnings),
            negative_points=total_n,
            positive_points_min=p_min,
            positive_points_max=p_max,
            protein_capped=protein_capped,
        )
