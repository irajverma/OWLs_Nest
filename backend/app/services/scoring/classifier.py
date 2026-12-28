"""Pure Gate 0 Product Safety Classifier for OWL's Nest v2.0.0.

Separates product domain classification strictly before any nutritional profile
routing or calculation. Preserves domain fidelity: human-consumable policy
exclusions (spices, herbs, infant formula, baby foods, medical foods, alcohol,
meal kits) remain `human_edible` here and fail closed inside the Category Registry.

Known limitations (explicitly documented; no 100% recall claim):
- Crowdsourced Open Food Facts records may omit category tags, mis-tag a non-food
  or pet product under an ordinary human food tag, use unmapped languages/slang, or
  state pet-only usage only inside product imagery.
- Accordingly, Gate 0 guarantees fail-closed withholding on recognized domain veto
  signals AND on missing, empty, malformed, or broad-root-only evidence
  (`uncertain_unclassified`)—never claiming guaranteed detection of every
  adversarial or mislabeled record.
"""

from __future__ import annotations

import re
import unicodedata
from typing import TYPE_CHECKING, Any

from app.services.scoring.taxonomy_v2 import (
    CLASSIFIER_RULE_HASH_V2,
    IGNORED_BROAD_PARENTS_V2,
    NON_FOOD_PHRASE_VETOES,
    NON_FOOD_PRODUCT_TYPE_VALUES,
    NON_FOOD_VETO_TAGS,
    OFF_SISTER_NON_FOOD_HOST_PREFIXES,
    OFF_SISTER_PET_FOOD_HOST_PREFIXES,
    PET_FOOD_PHRASE_VETOES,
    PET_FOOD_PRODUCT_TYPE_VALUES,
    PET_FOOD_VETO_TAGS,
)
from app.services.scoring.types import (
    CLASSIFIER_RULE_VERSION_V2,
    ClassificationSignal,
    ProductClassificationSnapshot,
    ProductDomain,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping


def normalize_classification_tag(raw_tag: str) -> str:
    """Normalize an OFF category tag with Unicode NFKC and casefold."""
    return unicodedata.normalize("NFKC", raw_tag).strip().casefold()


def _normalize_text_for_phrase_match(raw_text: Any) -> str:
    if type(raw_text) is not str or not raw_text.strip():
        return ""
    collapsed = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", raw_text).casefold()).strip()
    return collapsed


def _compile_phrase_pattern(phrase: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])")


_PET_PHRASE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (p, _compile_phrase_pattern(p)) for p in PET_FOOD_PHRASE_VETOES
)
_NON_FOOD_PHRASE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (p, _compile_phrase_pattern(p)) for p in NON_FOOD_PHRASE_VETOES
)


def _match_host_domain(source_host: str | None) -> tuple[ProductDomain | None, str | None]:
    if type(source_host) is not str or not source_host.strip():
        return None, None
    host = source_host.strip().casefold()
    for suffix in OFF_SISTER_PET_FOOD_HOST_PREFIXES:
        if host.endswith(suffix) or host == suffix.lstrip("."):
            return "animal_pet_food", host
    for suffix in OFF_SISTER_NON_FOOD_HOST_PREFIXES:
        if host.endswith(suffix) or host == suffix.lstrip("."):
            return "non_food", host
    return None, host


def classify_product(
    *,
    raw_product_type: Mapping[str, Any],
    categories_tags_state: str,
    raw_category_tags: Iterable[str],
    tags_sources_tags: Iterable[str] = (),
    product_name: Any = None,
    generic_name: Any = None,
    ingredients_text: Any = None,
    source_host: str | None = None,
) -> ProductClassificationSnapshot:
    """Classify product into human_edible, animal_pet_food, non_food, or uncertain_unclassified."""
    signals: list[ClassificationSignal] = []

    host_domain, normalized_host = _match_host_domain(source_host)
    if host_domain is not None and normalized_host is not None:
        signals.append(
            ClassificationSignal(
                source_layer="host",
                field="source_host",
                raw_value=normalized_host,
                mapped_domain=host_domain,
                weight="hard_veto",
            )
        )

    raw_pt_is_food = raw_product_type == {"present": True, "type": "str", "value": "food"}
    raw_pt_val = raw_product_type.get("value")
    raw_pt_type = raw_product_type.get("type")

    pt_domain: ProductDomain
    if raw_pt_is_food:
        pt_domain = "human_edible"
        signals.append(
            ClassificationSignal(
                source_layer="envelope",
                field="product_type",
                raw_value="food",
                mapped_domain="human_edible",
                weight="provisional_candidate",
            )
        )
    elif raw_pt_type == "str" and type(raw_pt_val) is str:
        norm_pt = normalize_classification_tag(raw_pt_val)
        if norm_pt in PET_FOOD_PRODUCT_TYPE_VALUES:
            pt_domain = "animal_pet_food"
        elif norm_pt in NON_FOOD_PRODUCT_TYPE_VALUES:
            pt_domain = "non_food"
        else:
            pt_domain = "uncertain_unclassified"
        signals.append(
            ClassificationSignal(
                source_layer="envelope",
                field="product_type",
                raw_value=norm_pt,
                mapped_domain=pt_domain,
                weight="hard_veto" if pt_domain != "uncertain_unclassified" else "insufficient",
            )
        )
    else:
        pt_domain = "uncertain_unclassified"
        signals.append(
            ClassificationSignal(
                source_layer="envelope",
                field="product_type",
                raw_value=str(raw_pt_type or "absent"),
                mapped_domain="uncertain_unclassified",
                weight="insufficient",
            )
        )

    # Collect normalized tags from ALL buckets for contradiction/veto checks, while
    # tracking primary categories_tags specificity separately.
    norm_primary_cats: list[str] = []
    for raw in raw_category_tags:
        if type(raw) is str and raw.strip():
            norm_primary_cats.append(normalize_classification_tag(raw))

    norm_ts_cats: list[str] = []
    for raw in tags_sources_tags:
        if type(raw) is str and raw.strip():
            norm_ts_cats.append(normalize_classification_tag(raw))

    all_tags = sorted(set(norm_primary_cats) | set(norm_ts_cats))
    veto_tags: list[str] = []
    broad_only_tags: list[str] = []
    specific_food_tags: list[str] = []

    has_pet_tag = False
    has_non_food_tag = False
    for tag in all_tags:
        if tag in PET_FOOD_VETO_TAGS:
            has_pet_tag = True
            veto_tags.append(tag)
            signals.append(
                ClassificationSignal(
                    source_layer="taxonomy",
                    field="category_tag",
                    raw_value=tag,
                    mapped_domain="animal_pet_food",
                    weight="hard_veto",
                )
            )
        elif tag in NON_FOOD_VETO_TAGS:
            has_non_food_tag = True
            veto_tags.append(tag)
            signals.append(
                ClassificationSignal(
                    source_layer="taxonomy",
                    field="category_tag",
                    raw_value=tag,
                    mapped_domain="non_food",
                    weight="hard_veto",
                )
            )
        elif tag in IGNORED_BROAD_PARENTS_V2:
            broad_only_tags.append(tag)
        else:
            specific_food_tags.append(tag)

    # Guarded text phrase veto scan (never promotes human_edible; only catches contradictions).
    has_pet_phrase = False
    has_non_food_phrase = False
    for field_name, raw_text in (
        ("product_name", product_name),
        ("generic_name", generic_name),
        ("ingredients_text", ingredients_text),
    ):
        text_norm = _normalize_text_for_phrase_match(raw_text)
        if not text_norm:
            continue
        for phrase, pattern in _PET_PHRASE_PATTERNS:
            if pattern.search(text_norm):
                has_pet_phrase = True
                signals.append(
                    ClassificationSignal(
                        source_layer="text_veto",
                        field=field_name,
                        raw_value=phrase,
                        mapped_domain="animal_pet_food",
                        weight="contradiction_veto",
                    )
                )
        for phrase, pattern in _NON_FOOD_PHRASE_PATTERNS:
            if pattern.search(text_norm):
                has_non_food_phrase = True
                signals.append(
                    ClassificationSignal(
                        source_layer="text_veto",
                        field=field_name,
                        raw_value=phrase,
                        mapped_domain="non_food",
                        weight="contradiction_veto",
                    )
                )

    pet_signal = (
        host_domain == "animal_pet_food"
        or pt_domain == "animal_pet_food"
        or (has_pet_tag or has_pet_phrase)
    )
    non_food_signal = (
        host_domain == "non_food"
        or pt_domain == "non_food"
        or (has_non_food_tag or has_non_food_phrase)
    )

    sorted_signals = tuple(
        sorted(
            signals,
            key=lambda s: (s.source_layer, s.field, s.mapped_domain, s.raw_value),
        )
    )

    def _snapshot(
        domain: ProductDomain,
        *,
        reason_code: str,
        conflict_detected: bool,
    ) -> ProductClassificationSnapshot:
        return ProductClassificationSnapshot(
            domain=domain,
            eligibility="eligible_for_profile_routing" if domain == "human_edible" else "withheld",
            reason_code=reason_code,
            conflict_detected=conflict_detected,
            specific_food_tags=tuple(sorted(specific_food_tags)),
            broad_only_tags=tuple(sorted(broad_only_tags)),
            veto_tags=tuple(sorted(veto_tags)),
            evidence_signals=sorted_signals,
            classifier_version=CLASSIFIER_RULE_VERSION_V2,
            classifier_rule_hash=CLASSIFIER_RULE_HASH_V2,
        )

    # Resolve conflicting or vetoed domain evidence fail-closed first.
    if pet_signal and non_food_signal:
        return _snapshot(
            "uncertain_unclassified",
            reason_code="conflicting_pet_and_non_food_signals",
            conflict_detected=True,
        )
    if pet_signal:
        return _snapshot(
            "animal_pet_food",
            reason_code=(
                "pet_food_envelope_or_host"
                if (host_domain == "animal_pet_food" or pt_domain == "animal_pet_food")
                else "pet_food_contradiction_on_food_envelope"
            ),
            conflict_detected=raw_pt_is_food,
        )
    if non_food_signal:
        return _snapshot(
            "non_food",
            reason_code=(
                "non_food_envelope_or_host"
                if (host_domain == "non_food" or pt_domain == "non_food")
                else "non_food_contradiction_on_food_envelope"
            ),
            conflict_detected=raw_pt_is_food,
        )

    if not raw_pt_is_food:
        return _snapshot(
            "uncertain_unclassified",
            reason_code="invalid_or_missing_product_type",
            conflict_detected=False,
        )

    # Clean food envelope without vetoes STILL requires corroborated non-broad food taxonomy.
    if categories_tags_state != "valid":
        return _snapshot(
            "uncertain_unclassified",
            reason_code="missing_or_malformed_categories_tags",
            conflict_detected=False,
        )

    primary_specific = [t for t in norm_primary_cats if t not in IGNORED_BROAD_PARENTS_V2]
    if not primary_specific:
        return _snapshot(
            "uncertain_unclassified",
            reason_code="broad_root_only_categories_tags",
            conflict_detected=False,
        )

    return _snapshot(
        "human_edible",
        reason_code="corroborated_human_edible_taxonomy",
        conflict_detected=False,
    )
