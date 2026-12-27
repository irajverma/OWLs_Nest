"""Pure, deterministic Stage 2 allergen processor enforcing D-016, D-M1-02, and D-M1-06."""

from __future__ import annotations

import hashlib
import re

from app.integrations.open_food_facts.schemas import OFFFetchedProduct, OFFProductRaw
from app.services.normalization_types import (
    AllergenConflict,
    AllergenProcessingResult,
    AllergenSource,
    AllergenStatus,
    NormalizedAllergenItem,
)

_MAX_TAG_LEN = 100
_MAX_NAME_LEN = 100
_MAX_WARNING_PREVIEW_LEN = 64

_SOURCE_PRIORITY: dict[AllergenSource, int] = {
    "declared": 0,
    "off_tag": 1,
    "inferred": 2,
}

_STATUS_SORT_ORDER: dict[AllergenStatus, int] = {
    "contains": 0,
    "may_contain": 1,
    "free_from": 2,
    "unknown": 3,
}

_CANONICAL_ALLERGEN_NAMES: dict[str, str] = {
    "en:almonds": "Almonds",
    "en:barley": "Barley",
    "en:brazil-nuts": "Brazil Nuts",
    "en:cashews": "Cashews",
    "en:celery": "Celery",
    "en:coconut": "Coconut",
    "en:corn": "Corn",
    "en:crustaceans": "Crustaceans",
    "en:eggs": "Eggs",
    "en:fish": "Fish",
    "en:gelatin": "Gelatin",
    "en:gluten": "Gluten",
    "en:hazelnuts": "Hazelnuts",
    "en:kamut": "Kamut",
    "en:lupin": "Lupin",
    "en:macadamia-nuts": "Macadamia Nuts",
    "en:milk": "Milk",
    "en:molluscs": "Molluscs",
    "en:mustard": "Mustard",
    "en:nuts": "Tree Nuts",
    "en:oats": "Oats",
    "en:peanuts": "Peanuts",
    "en:pecans": "Pecans",
    "en:pistachios": "Pistachios",
    "en:rye": "Rye",
    "en:sesame-seeds": "Sesame Seeds",
    "en:soybeans": "Soybeans",
    "en:spelt": "Spelt",
    "en:sulphur-dioxide-and-sulphites": "Sulphur Dioxide and Sulphites",
    "en:tree-nuts": "Tree Nuts",
    "en:walnuts": "Walnuts",
    "en:wheat": "Wheat",
}

_IGNORED_NON_ALLERGEN_TAGS = frozenset({"none", "en:none", "__all__", "unknown", "en:unknown"})
_NEGATION_OR_ABSENCE_PATTERN = re.compile(
    r"(?:"
    r"(?:^|\b)(?:none|free\s+(?:from|of)|free-from|no\s+\w+|sans|without|not\s+contain\w*)\b"
    r"|(?:-|\s+)free(?:\b|$)"
    r")",
    re.IGNORECASE,
)
_LANG_PREFIX_PATTERN = re.compile(r"^[a-z]{2,3}:")
_TOKEN_SPLIT_PATTERN = re.compile(r"[,;]+")
_PRECAUTIONARY_CLAUSE_PATTERN = re.compile(
    r"(?:^|[.;:(\n])\s*(?:may\s+(?:also\s+)?contains?|traces?\s+of|contains?\s+traces?\s+of)\b[:\-\s]*([^.;\n]+)",
    re.IGNORECASE,
)
_PRECAUTIONARY_ITEM_SPLIT_PATTERN = re.compile(
    r"(?:[,&/()]|\b(?:and|or|including|such\s+as)\b)+",
    re.IGNORECASE,
)
_PRECAUTIONARY_FILLER_PREFIX_RE = re.compile(
    r"^(?:traces?\s+of|trace\s+amounts?\s+of|small\s+amounts?\s+of|residual\s+amounts?\s+of)\s+",
    re.IGNORECASE,
)
_PRECAUTIONARY_IGNORED_TOKENS = frozenset(
    {"other", "others", "traces", "trace", "allergen", "allergens"}
)

_PRECAUTIONARY_ALLERGEN_ALIASES: dict[str, str] = {
    "almond": "en:almonds",
    "almonds": "en:almonds",
    "barley": "en:barley",
    "brazil nut": "en:brazil-nuts",
    "brazil nuts": "en:brazil-nuts",
    "cashew": "en:cashews",
    "cashew nut": "en:cashews",
    "cashew nuts": "en:cashews",
    "cashews": "en:cashews",
    "celery": "en:celery",
    "coconut": "en:coconut",
    "corn": "en:corn",
    "crustacean": "en:crustaceans",
    "crustaceans": "en:crustaceans",
    "dairy": "en:milk",
    "egg": "en:eggs",
    "eggs": "en:eggs",
    "fish": "en:fish",
    "gelatin": "en:gelatin",
    "gluten": "en:gluten",
    "hazelnut": "en:hazelnuts",
    "hazelnuts": "en:hazelnuts",
    "kamut": "en:kamut",
    "lupin": "en:lupin",
    "lupine": "en:lupin",
    "macadamia": "en:macadamia-nuts",
    "macadamia nut": "en:macadamia-nuts",
    "macadamia nuts": "en:macadamia-nuts",
    "milk": "en:milk",
    "milk solids": "en:milk",
    "mollusc": "en:molluscs",
    "molluscs": "en:molluscs",
    "mollusk": "en:molluscs",
    "mollusks": "en:molluscs",
    "mustard": "en:mustard",
    "mustard seed": "en:mustard",
    "mustard seeds": "en:mustard",
    "nut": "en:nuts",
    "nuts": "en:nuts",
    "oat": "en:oats",
    "oats": "en:oats",
    "peanut": "en:peanuts",
    "peanuts": "en:peanuts",
    "pecan": "en:pecans",
    "pecans": "en:pecans",
    "pistachio": "en:pistachios",
    "pistachios": "en:pistachios",
    "rye": "en:rye",
    "sesame": "en:sesame-seeds",
    "sesame seed": "en:sesame-seeds",
    "sesame seeds": "en:sesame-seeds",
    "shellfish": "en:crustaceans",
    "soy": "en:soybeans",
    "soya": "en:soybeans",
    "soya bean": "en:soybeans",
    "soya beans": "en:soybeans",
    "soybean": "en:soybeans",
    "soybeans": "en:soybeans",
    "spelt": "en:spelt",
    "sulfite": "en:sulphur-dioxide-and-sulphites",
    "sulfites": "en:sulphur-dioxide-and-sulphites",
    "sulphite": "en:sulphur-dioxide-and-sulphites",
    "sulphites": "en:sulphur-dioxide-and-sulphites",
    "sulphur dioxide": "en:sulphur-dioxide-and-sulphites",
    "sulfur dioxide": "en:sulphur-dioxide-and-sulphites",
    "sulphur dioxide and sulphites": "en:sulphur-dioxide-and-sulphites",
    "tree nut": "en:tree-nuts",
    "tree nuts": "en:tree-nuts",
    "walnut": "en:walnuts",
    "walnuts": "en:walnuts",
    "wheat": "en:wheat",
}


def _add_unique(items: list[str], value: str) -> None:
    if value not in items:
        items.append(value)


def _derive_allergen_name(normalized_tag: str) -> str:
    canonical = _CANONICAL_ALLERGEN_NAMES.get(normalized_tag)
    if canonical is not None:
        return canonical

    stripped = _LANG_PREFIX_PATTERN.sub("", normalized_tag)
    words = " ".join(stripped.replace("-", " ").replace("_", " ").split())
    display = words.title() if words else normalized_tag
    if len(display) > _MAX_NAME_LEN:
        return display[:_MAX_NAME_LEN]
    return display


def _should_skip_token(raw_token: str, normalized_tag: str) -> bool:
    if normalized_tag in _IGNORED_NON_ALLERGEN_TAGS:
        return True
    return bool(_NEGATION_OR_ABSENCE_PATTERN.search(raw_token))


def _format_overlength_warning(normalized_tag: str) -> str:
    preview = normalized_tag[: _MAX_WARNING_PREVIEW_LEN - 3]
    digest = hashlib.sha256(normalized_tag.encode("utf-8")).hexdigest()[:8]
    return f"overlength_allergen_tag_skipped:{preview}...#{digest}"


def _collect_claims_from_tags(
    raw_tags: list[str] | None,
    *,
    status: AllergenStatus,
    source: AllergenSource,
    claims: list[NormalizedAllergenItem],
    token_warnings: list[str],
) -> None:
    for entry in raw_tags or ():
        if not isinstance(entry, str):
            continue
        cleaned = entry.strip()
        if not cleaned:
            continue
        normalized_tag = cleaned.lower()
        if _should_skip_token(cleaned, normalized_tag):
            _add_unique(token_warnings, f"ignored_non_allergen_tag:{normalized_tag[:64]}")
            continue
        if len(normalized_tag) > _MAX_TAG_LEN:
            _add_unique(token_warnings, _format_overlength_warning(normalized_tag))
            continue
        claims.append(
            NormalizedAllergenItem(
                allergen_tag=normalized_tag,
                allergen_name=_derive_allergen_name(normalized_tag),
                status=status,
                source=source,
                raw_tag=cleaned,
            )
        )


def _collect_claims_from_ingredients_text(
    raw_from_ingredients: str | None,
    *,
    status: AllergenStatus = "contains",
    claims: list[NormalizedAllergenItem],
    token_warnings: list[str],
) -> None:
    if not isinstance(raw_from_ingredients, str) or not raw_from_ingredients.strip():
        return
    for raw_token in _TOKEN_SPLIT_PATTERN.split(raw_from_ingredients):
        cleaned = raw_token.strip()
        if not cleaned:
            continue
        normalized_tag = " ".join(cleaned.lower().split())
        if _should_skip_token(cleaned, normalized_tag):
            _add_unique(
                token_warnings,
                f"ignored_ambiguous_allergen_token:{normalized_tag[:64]}",
            )
            continue
        if status == "may_contain":
            normalized_tag = _PRECAUTIONARY_ALLERGEN_ALIASES.get(normalized_tag, normalized_tag)
        if len(normalized_tag) > _MAX_TAG_LEN:
            _add_unique(token_warnings, _format_overlength_warning(normalized_tag))
            continue
        claims.append(
            NormalizedAllergenItem(
                allergen_tag=normalized_tag,
                allergen_name=_derive_allergen_name(normalized_tag),
                status=status,
                source="inferred",
                raw_tag=cleaned,
            )
        )


def _collect_claims_from_traces_string(
    raw_traces: str | None,
    *,
    claims: list[NormalizedAllergenItem],
    token_warnings: list[str],
) -> None:
    if not isinstance(raw_traces, str) or not raw_traces.strip():
        return
    for raw_token in _TOKEN_SPLIT_PATTERN.split(raw_traces):
        cleaned = raw_token.strip()
        if not cleaned:
            continue
        lowered = " ".join(cleaned.lower().split())
        if _should_skip_token(cleaned, lowered):
            _add_unique(token_warnings, f"ignored_non_allergen_tag:{lowered[:64]}")
            continue
        if _LANG_PREFIX_PATTERN.match(lowered):
            normalized_tag = lowered
            claim_source: AllergenSource = "off_tag"
        else:
            normalized_tag = _PRECAUTIONARY_ALLERGEN_ALIASES.get(lowered, lowered)
            claim_source = "inferred"
        if len(normalized_tag) > _MAX_TAG_LEN:
            _add_unique(token_warnings, _format_overlength_warning(normalized_tag))
            continue
        claims.append(
            NormalizedAllergenItem(
                allergen_tag=normalized_tag,
                allergen_name=_derive_allergen_name(normalized_tag),
                status="may_contain",
                source=claim_source,
                raw_tag=cleaned,
            )
        )


def _collect_precautionary_traces_from_ingredients_text(
    raw_ingredients_text: str | None,
    *,
    claims: list[NormalizedAllergenItem],
    warnings: list[str],
) -> None:
    if not isinstance(raw_ingredients_text, str) or not raw_ingredients_text.strip():
        return

    matched_any_known = False
    saw_unparsed = False

    for match in _PRECAUTIONARY_CLAUSE_PATTERN.finditer(raw_ingredients_text):
        clause = match.group(1).strip()
        if not clause:
            continue
        clause = _PRECAUTIONARY_FILLER_PREFIX_RE.sub("", clause).strip()
        if not clause:
            continue
        for raw_token in _PRECAUTIONARY_ITEM_SPLIT_PATTERN.split(clause):
            cleaned = raw_token.strip(" .,:;\"'()[]\u00ae\u2122*")
            if not cleaned:
                continue
            cleaned = _PRECAUTIONARY_FILLER_PREFIX_RE.sub("", cleaned).strip()
            if not cleaned:
                continue
            lowered = " ".join(cleaned.lower().split())
            if lowered in _PRECAUTIONARY_IGNORED_TOKENS:
                continue
            if _should_skip_token(cleaned, lowered):
                _add_unique(
                    warnings,
                    f"ignored_ambiguous_allergen_token:{lowered[:64]}",
                )
                continue
            canonical_tag = _PRECAUTIONARY_ALLERGEN_ALIASES.get(lowered)
            if canonical_tag is None:
                saw_unparsed = True
                continue
            matched_any_known = True
            claims.append(
                NormalizedAllergenItem(
                    allergen_tag=canonical_tag,
                    allergen_name=_derive_allergen_name(canonical_tag),
                    status="may_contain",
                    source="inferred",
                    raw_tag=cleaned[:100],
                )
            )

    if matched_any_known:
        _add_unique(warnings, "precautionary_allergen_inferred_from_ingredients_text")
    if saw_unparsed:
        _add_unique(warnings, "unparsed_precautionary_allergen_text")


def _collect_allergen_state_warnings(product: OFFProductRaw, warnings: list[str]) -> None:
    for tag in product.states_tags or ():
        if not isinstance(tag, str):
            continue
        cleaned = tag.strip()
        if not cleaned:
            continue
        if "allergen" in cleaned.lower():
            _add_unique(warnings, f"off_state:{cleaned}")


def normalize_allergens(
    source: OFFFetchedProduct | OFFProductRaw,
) -> AllergenProcessingResult:
    """Normalize OFF API v3 allergen claims conservatively into immutable items."""
    product = source.product if isinstance(source, OFFFetchedProduct) else source
    warnings: list[str] = []
    errors: list[str] = []

    _collect_allergen_state_warnings(product, warnings)

    if isinstance(product.allergens_from_user, str) and product.allergens_from_user.strip():
        _add_unique(warnings, "off_allergens_from_user_unverified")

    claims: list[NormalizedAllergenItem] = []
    token_warnings: list[str] = []

    _collect_claims_from_tags(
        product.allergens_tags,
        status="contains",
        source="off_tag",
        claims=claims,
        token_warnings=token_warnings,
    )
    _collect_claims_from_tags(
        product.traces_tags,
        status="may_contain",
        source="off_tag",
        claims=claims,
        token_warnings=token_warnings,
    )
    _collect_claims_from_traces_string(
        product.traces,
        claims=claims,
        token_warnings=token_warnings,
    )
    _collect_claims_from_ingredients_text(
        product.allergens_from_ingredients,
        status="contains",
        claims=claims,
        token_warnings=token_warnings,
    )
    _collect_claims_from_ingredients_text(
        product.traces_from_ingredients,
        status="may_contain",
        claims=claims,
        token_warnings=token_warnings,
    )
    precautionary_warnings: list[str] = []
    _collect_precautionary_traces_from_ingredients_text(
        product.ingredients_text,
        claims=claims,
        warnings=precautionary_warnings,
    )

    for w in sorted(token_warnings):
        _add_unique(warnings, w)
    for w in sorted(precautionary_warnings):
        _add_unique(warnings, w)

    # Deduplicate by (allergen_tag, status) using confirmed precedence: off_tag > inferred.
    grouped_by_key: dict[tuple[str, AllergenStatus], list[NormalizedAllergenItem]] = {}
    for claim in claims:
        key = (claim.allergen_tag, claim.status)
        grouped_by_key.setdefault(key, []).append(claim)

    deduped_items: list[NormalizedAllergenItem] = []
    for tag, status in sorted(
        grouped_by_key,
        key=lambda pair: (pair[0], _STATUS_SORT_ORDER[pair[1]]),
    ):
        candidates = sorted(
            grouped_by_key[(tag, status)],
            key=lambda item: (_SOURCE_PRIORITY[item.source], item.raw_tag or ""),
        )
        winner = candidates[0]
        deduped_items.append(winner)

        distinct_sources = {c.source for c in candidates}
        if len(distinct_sources) > 1:
            discarded = sorted(src for src in distinct_sources if src != winner.source)
            _add_unique(
                warnings,
                f"duplicate_allergen_claim_merged:{tag}:{status}:"
                f"kept={winner.source}:discarded={','.join(discarded)}",
            )

    if not deduped_items:
        fallback = NormalizedAllergenItem(
            allergen_tag="__all__",
            allergen_name="Allergens",
            status="unknown",
            source="off_tag",
            raw_tag=None,
        )
        return AllergenProcessingResult(
            items=(fallback,),
            conflicts=(),
            warnings=tuple(warnings),
            errors=tuple(errors),
        )

    has_may_contain = any(item.status == "may_contain" for item in deduped_items)
    has_contains = any(item.status == "contains" for item in deduped_items)
    has_free_from = any(item.status == "free_from" for item in deduped_items)
    if has_contains and not has_may_contain and not has_free_from:
        _add_unique(warnings, "missing_trace_allergen_information")

    # Detect and explicitly disclose any allergen_tag carrying distinct statuses.
    by_tag: dict[str, list[NormalizedAllergenItem]] = {}
    for item in deduped_items:
        by_tag.setdefault(item.allergen_tag, []).append(item)

    conflicts: list[AllergenConflict] = []
    for tag in sorted(by_tag):
        tag_items = sorted(by_tag[tag], key=lambda entry: _STATUS_SORT_ORDER[entry.status])
        if len(tag_items) > 1:
            statuses = tuple(entry.status for entry in tag_items)
            ordered_sources: list[AllergenSource] = []
            for entry in tag_items:
                if entry.source not in ordered_sources:
                    ordered_sources.append(entry.source)
            conflicts.append(
                AllergenConflict(
                    allergen_tag=tag,
                    allergen_name=tag_items[0].allergen_name,
                    statuses=statuses,
                    sources=tuple(ordered_sources),
                )
            )
            _add_unique(warnings, f"allergen_conflict:{tag}:{'+'.join(statuses)}")

    return AllergenProcessingResult(
        items=tuple(deduped_items),
        conflicts=tuple(conflicts),
        warnings=tuple(warnings),
        errors=tuple(errors),
    )
