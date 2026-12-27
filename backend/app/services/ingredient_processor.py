"""Pure, deterministic Stage 2 ingredient processor enforcing D-M1-02 and D-M1-06."""

from __future__ import annotations

import math
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from app.integrations.open_food_facts.schemas import OFFFetchedProduct, OFFProductRaw
from app.services.normalization_types import (
    IngredientParseStatus,
    IngredientProcessingResult,
    NormalizedIngredientItem,
    NormalizedIngredientNode,
)

SOURCE_NAME = "open_food_facts"

_MAX_LANGUAGE_LEN = 10
_FALLBACK_LANGUAGE = "und"
_MAX_INGREDIENT_DEPTH = 16
_MAX_FLAG_LEN = 32
_PERCENT_MIN = Decimal("0")
_PERCENT_MAX = Decimal("100")
_EXPLICIT_PERCENT_SUM_LIMIT = Decimal("100.5")
_TOTAL_PERCENT_SUM_LIMIT = Decimal("105")
_PERCENT_CONFLICT_DELTA = Decimal("5")
_MAX_QUANTITY_LEN = 64

_LANGUAGE_PATTERN = re.compile(r"^[a-z]{2,3}(?:-[a-z0-9]{2,6})?\Z")
_PERCENT_FIELDS: tuple[str, ...] = ("percent", "percent_estimate", "percent_min", "percent_max")
_CONTAMINATED_DISTRIBUTOR_RE = re.compile(
    r"\b(?:marketed|manufactured|packed|distributed|imported|exported)\s+by\b"
    r"|\b(?:customer\s+care|consumer\s+products\s+limited)\b",
    re.IGNORECASE,
)
_CONTAMINATED_ADDRESS_RE = re.compile(
    r"\b(?:floor-\d+|plot\s+\d+|court\s+house)\b|(?:^|[-,\s])\d{6}\Z",
    re.IGNORECASE,
)
_LANG_PREFIX_RE = re.compile(r"^[a-z]{2,3}:", re.IGNORECASE)


def _add_unique(items: list[str], value: str) -> None:
    if value not in items:
        items.append(value)


def _resolve_language(raw_lang: Any, warnings: list[str]) -> str:
    if isinstance(raw_lang, str):
        cleaned = raw_lang.strip().lower()
        if cleaned and len(cleaned) <= _MAX_LANGUAGE_LEN and _LANGUAGE_PATTERN.fullmatch(cleaned):
            return cleaned
    _add_unique(warnings, "missing_or_invalid_ingredient_language")
    return _FALLBACK_LANGUAGE


def _extract_raw_text(raw_ingredients_text: Any) -> str | None:
    if not isinstance(raw_ingredients_text, str):
        return None
    cleaned = raw_ingredients_text.strip()
    return cleaned or None


def _parse_percent(raw_val: Any) -> Decimal | None:
    if raw_val is None or isinstance(raw_val, bool):
        return None
    if isinstance(raw_val, Decimal):
        dec = raw_val
    elif isinstance(raw_val, (int, float)):
        try:
            dec = Decimal(str(raw_val))
        except InvalidOperation:
            return None
    elif isinstance(raw_val, str):
        stripped = raw_val.strip()
        if not stripped or "_" in stripped:
            return None
        try:
            dec = Decimal(stripped)
        except InvalidOperation:
            return None
    else:
        return None

    if not dec.is_finite():
        return None
    if dec < _PERCENT_MIN or dec > _PERCENT_MAX:
        return None
    if dec == Decimal("0"):
        return Decimal("0")
    return dec


def _clean_optional_text(raw_val: Any, max_len: int | None = None) -> str | None:
    if not isinstance(raw_val, str):
        return None
    cleaned = raw_val.strip()
    if not cleaned:
        return None
    if max_len is not None and len(cleaned) > max_len:
        return None
    return cleaned


def _clean_optional_flag(raw_val: Any) -> str | None:
    cleaned = _clean_optional_text(raw_val, max_len=_MAX_FLAG_LEN)
    return cleaned.lower() if cleaned is not None else None


def _clean_quantity(raw_val: Any) -> str | None:
    if isinstance(raw_val, str):
        return _clean_optional_text(raw_val, max_len=_MAX_QUANTITY_LEN)
    if (
        isinstance(raw_val, (int, float))
        and not isinstance(raw_val, bool)
        and math.isfinite(raw_val)
    ):
        return str(raw_val)[:_MAX_QUANTITY_LEN]
    return None


def _parse_is_in_taxonomy(raw_val: Any) -> bool | None:
    if isinstance(raw_val, bool):
        return raw_val
    if isinstance(raw_val, int):
        if raw_val in (0, 1):
            return raw_val == 1
        return None
    if isinstance(raw_val, str):
        stripped = raw_val.strip()
        if stripped in ("0", "1"):
            return stripped == "1"
    return None


def _is_contaminated_node(node: NormalizedIngredientNode) -> bool:
    candidates = [c for c in (node.text, node.id) if c]
    stripped_candidates = [_LANG_PREFIX_RE.sub("", c).strip() for c in candidates]
    for raw in stripped_candidates:
        if _CONTAMINATED_DISTRIBUTOR_RE.search(raw):
            return True
    if node.is_in_taxonomy is not True:
        for raw in stripped_candidates:
            if _CONTAMINATED_ADDRESS_RE.search(raw):
                return True
            if raw.isdigit():
                return True
    return False


def _has_contaminated_nodes(nodes: tuple[NormalizedIngredientNode, ...]) -> bool:
    for node in nodes:
        if _is_contaminated_node(node) or _has_contaminated_nodes(node.sub_ingredients):
            return True
    return False


def _clear_contaminated_estimates(
    nodes: tuple[NormalizedIngredientNode, ...],
) -> tuple[NormalizedIngredientNode, ...]:
    cleared: list[NormalizedIngredientNode] = []
    for node in nodes:
        cleared.append(
            NormalizedIngredientNode(
                position=node.position,
                id=node.id,
                text=node.text,
                percent=node.percent,
                percent_estimate=None,
                percent_min=None,
                percent_max=None,
                raw_percentages=node.raw_percentages,
                vegan=node.vegan,
                vegetarian=node.vegetarian,
                from_palm_oil=node.from_palm_oil,
                sub_ingredients=_clear_contaminated_estimates(node.sub_ingredients),
                quantity=node.quantity,
                is_in_taxonomy=node.is_in_taxonomy,
            )
        )
    return tuple(cleared)


def _parse_ingredient_list(
    raw_list: list[Any],
    *,
    depth: int,
    warnings: list[str],
) -> tuple[tuple[NormalizedIngredientNode, ...], bool]:
    nodes: list[NormalizedIngredientNode] = []
    saw_malformed = False

    for entry in raw_list:
        if not isinstance(entry, dict):
            saw_malformed = True
            continue

        node_id = _clean_optional_text(entry.get("id"))
        node_text = _clean_optional_text(entry.get("text"))

        raw_sub = entry.get("ingredients")
        sub_nodes: tuple[NormalizedIngredientNode, ...] = ()
        if raw_sub is not None:
            if not isinstance(raw_sub, list):
                saw_malformed = True
            elif raw_sub:
                if depth >= _MAX_INGREDIENT_DEPTH:
                    _add_unique(warnings, "max_ingredient_nesting_depth_exceeded")
                else:
                    sub_nodes, child_malformed = _parse_ingredient_list(
                        raw_sub,
                        depth=depth + 1,
                        warnings=warnings,
                    )
                    if child_malformed:
                        saw_malformed = True

        # Reject empty/corrupt dict entries rather than inventing placeholder ingredients.
        if node_id is None and node_text is None and not sub_nodes:
            saw_malformed = True
            continue

        parsed_percents: dict[str, Decimal | None] = {}
        raw_percents: list[tuple[str, str]] = []
        for field_name in _PERCENT_FIELDS:
            raw_pval = entry.get(field_name)
            if raw_pval is None or (isinstance(raw_pval, str) and not raw_pval.strip()):
                parsed_percents[field_name] = None
                continue
            raw_percents.append((field_name, str(raw_pval)))
            parsed_p = _parse_percent(raw_pval)
            if field_name == "percent_estimate" and parsed_p == Decimal("0"):
                # Upstream percent_estimate=0 marks an unallocated tail estimate, not 0.0000%.
                parsed_percents[field_name] = None
                _add_unique(warnings, "unallocated_ingredient_percent_estimate")
                continue
            parsed_percents[field_name] = parsed_p
            if parsed_p is None:
                _add_unique(warnings, f"invalid_ingredient_percentage:{field_name}")

        p_min = parsed_percents["percent_min"]
        p_max = parsed_percents["percent_max"]
        if p_min is not None and p_max is not None and p_min > p_max:
            _add_unique(warnings, "invalid_ingredient_percent_range")

        is_in_taxonomy = _parse_is_in_taxonomy(entry.get("is_in_taxonomy"))
        if is_in_taxonomy is False:
            _add_unique(warnings, "unrecognized_ingredient_taxonomy_nodes")

        nodes.append(
            NormalizedIngredientNode(
                position=len(nodes) + 1,
                id=node_id,
                text=node_text,
                percent=parsed_percents["percent"],
                percent_estimate=parsed_percents["percent_estimate"],
                percent_min=p_min,
                percent_max=p_max,
                raw_percentages=tuple(raw_percents),
                vegan=_clean_optional_flag(entry.get("vegan")),
                vegetarian=_clean_optional_flag(entry.get("vegetarian")),
                from_palm_oil=_clean_optional_flag(entry.get("from_palm_oil")),
                sub_ingredients=sub_nodes,
                quantity=_clean_quantity(entry.get("quantity")),
                is_in_taxonomy=is_in_taxonomy,
            )
        )

    if nodes:
        explicit_sum = sum((n.percent for n in nodes if n.percent is not None), Decimal("0"))
        if explicit_sum > _EXPLICIT_PERCENT_SUM_LIMIT:
            _add_unique(warnings, "ingredient_percent_sum_exceeds_100")

        estimate_sum = sum(
            (n.percent_estimate for n in nodes if n.percent_estimate is not None),
            Decimal("0"),
        )
        combined_sum = sum(
            (
                n.percent
                if n.percent is not None
                else (n.percent_estimate if n.percent_estimate is not None else Decimal("0"))
                for n in nodes
            ),
            Decimal("0"),
        )
        if estimate_sum > _TOTAL_PERCENT_SUM_LIMIT or combined_sum > _TOTAL_PERCENT_SUM_LIMIT:
            _add_unique(warnings, "conflicting_ingredient_percentages")

        for n in nodes:
            if (
                n.percent is not None
                and n.percent_estimate is not None
                and abs(n.percent - n.percent_estimate) > _PERCENT_CONFLICT_DELTA
            ):
                _add_unique(warnings, "conflicting_ingredient_percentages")
                break

    return tuple(nodes), saw_malformed


def _collect_ingredient_state_warnings(product: OFFProductRaw, warnings: list[str]) -> None:
    for tag in product.states_tags or ():
        if not isinstance(tag, str):
            continue
        cleaned = tag.strip()
        if not cleaned:
            continue
        if "ingredient" in cleaned.lower():
            _add_unique(warnings, f"off_state:{cleaned}")


def normalize_ingredients(
    source: OFFFetchedProduct | OFFProductRaw,
) -> IngredientProcessingResult:
    """Normalize OFF API v3 ingredient statement and hierarchy into immutable items."""
    product = source.product if isinstance(source, OFFFetchedProduct) else source
    warnings: list[str] = []
    errors: list[str] = []

    language = _resolve_language(product.lang, warnings)
    _collect_ingredient_state_warnings(product, warnings)

    raw_text = _extract_raw_text(product.ingredients_text)
    raw_ingredients = product.ingredients

    parsed_items: tuple[NormalizedIngredientNode, ...] | None = None
    parse_status: IngredientParseStatus

    if isinstance(raw_ingredients, list) and len(raw_ingredients) > 0:
        nodes, saw_malformed = _parse_ingredient_list(
            raw_ingredients,
            depth=1,
            warnings=warnings,
        )
        if nodes:
            if _has_contaminated_nodes(nodes):
                _add_unique(warnings, "contaminated_ingredient_tree")
                nodes = _clear_contaminated_estimates(nodes)
            parsed_items = nodes
            parse_status = "parsed"
            if saw_malformed:
                _add_unique(warnings, "partially_parsed_ingredients")
        else:
            parsed_items = None
            parse_status = "unparseable"
            _add_unique(warnings, "unparseable_structured_ingredients")
    elif raw_text is not None:
        parse_status = "raw_only"
    else:
        parse_status = "unknown"

    item = NormalizedIngredientItem(
        language=language,
        raw_text=raw_text,
        parsed_items=parsed_items,
        parse_status=parse_status,
        source_name=SOURCE_NAME,
    )
    return IngredientProcessingResult(
        items=(item,),
        warnings=tuple(warnings),
        errors=tuple(errors),
    )
