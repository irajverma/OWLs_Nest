"""Provider-agnostic AI fallback client contract and verified Gemini adapter."""

from __future__ import annotations

import asyncio
import json
import time
from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING, Any, Literal, Protocol
from urllib.parse import urlsplit

import httpx
from sqlalchemy import DateTime, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.config import settings
from app.integrations.open_food_facts.bounded_json import parse_bounded_json_text
from app.models.ai_budget_counter import AiBudgetCounter

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

AICitationField = Literal[
    "product_name",
    "generic_name",
    "ingredients_text",
    "categories_tags",
    "tags_sources_tags",
]

AIDecisionType = Literal[
    "propose_category",
    "abstain_insufficient_evidence",
    "excluded_non_edible_or_policy",
]

AIClientCallStatus = Literal[
    "ok",
    "disabled",
    "timeout",
    "rate_limited",
    "provider_error",
    "malformed_response",
]

APPROVED_GEMINI_HOSTS: frozenset[str] = frozenset({"generativelanguage.googleapis.com"})
DEFAULT_GEMINI_MAX_RESPONSE_BYTES = 262_144

_ALLOWED_CITATION_FIELDS: frozenset[str] = frozenset(
    {
        "product_name",
        "generic_name",
        "ingredients_text",
        "categories_tags",
        "tags_sources_tags",
    }
)
_ALLOWED_DECISIONS: frozenset[str] = frozenset(
    {
        "propose_category",
        "abstain_insufficient_evidence",
        "excluded_non_edible_or_policy",
    }
)

# Verified official Google AI pricing (USD per 1M tokens) on ai.google.dev:
# Standard Paid Tier for gemini-3.5-flash-lite charges $0.30/1M input and $2.50/1M output
# (including thinking/reasoning tokens billed via thoughtsTokenCount).
_GEMINI_MODEL_PRICING_PER_1M_USD: dict[str, tuple[Decimal, Decimal]] = {
    "gemini-3.5-flash-lite": (Decimal("0.30"), Decimal("2.50")),
}
_ONE_MILLION = Decimal("1000000")
_USD_QUANTIZER = Decimal("0.000001")


@dataclass(frozen=True, slots=True)
class AICategoryEvidenceCitation:
    """Grounded verbatim substring citation into sanitized product metadata."""

    field: AICitationField
    quote: str


@dataclass(frozen=True, slots=True)
class AICategoryProposal:
    """Structured AI classification proposal before deterministic Python guardrails."""

    decision: AIDecisionType
    proposed_category_id: str | None
    confidence: Decimal
    citations: tuple[AICategoryEvidenceCitation, ...]
    reasoning_summary: str
    abstain_reason: str | None = None


@dataclass(frozen=True, slots=True)
class AIClientUsageTelemetry:
    """Token, cost, and latency accounting for an AI fallback invocation."""

    input_tokens: int | None
    output_tokens: int | None
    estimated_cost_usd: Decimal | None
    latency_ms: int
    thoughts_tokens: int | None = None


@dataclass(frozen=True, slots=True)
class AIClientCallResult:
    """Normalized provider outcome returned by any AIFallbackClient implementation."""

    status: AIClientCallStatus
    provider: str
    model_id: str
    prompt_version: str
    proposal: AICategoryProposal | None
    telemetry: AIClientUsageTelemetry
    error_detail: str | None = None


class AIBudgetGuard(Protocol):
    """Async budget reservation interface enforced before external LLM invocation."""

    async def try_reserve(self) -> tuple[bool, str | None]:
        """Reserve one call slot atomically; returns (allowed, denial_reason)."""
        ...


class AIFallbackClient(Protocol):
    """Provider-agnostic interface for structured food-category recovery."""

    @property
    def provider_name(self) -> str:
        """Canonical provider identifier (e.g., 'gemini')."""
        ...

    @property
    def model_id(self) -> str:
        """Pinned provider model identifier (e.g., 'gemini-3.5-flash-lite')."""
        ...

    async def classify_category(
        self,
        *,
        system_prompt: str,
        user_payload: Mapping[str, Any],
        prompt_version: str,
        allowed_category_ids: Sequence[str],
    ) -> AIClientCallResult:
        """Invoke structured category classification, mapping transport errors fail-closed."""
        ...


class NonBlockingAIBudgetGuard:
    """Process-local async-locked RPM and UTC daily call guard (for non-DB/unit tests)."""

    def __init__(self, *, max_per_minute: int, max_per_day: int) -> None:
        if max_per_minute < 1:
            raise ValueError("max_per_minute must be >= 1")
        if max_per_day < 1:
            raise ValueError("max_per_day must be >= 1")
        self._max_per_minute = max_per_minute
        self._max_per_day = max_per_day
        self._lock = asyncio.Lock()
        self._minute_timestamps: deque[float] = deque()
        self._day_key: str = datetime.now(UTC).date().isoformat()
        self._day_count: int = 0

    async def try_reserve(self) -> tuple[bool, str | None]:
        """Reserve one call slot without sleeping; returns (allowed, denial_reason)."""
        async with self._lock:
            now_mono = time.monotonic()
            cutoff = now_mono - 60.0
            while self._minute_timestamps and self._minute_timestamps[0] <= cutoff:
                self._minute_timestamps.popleft()
            if len(self._minute_timestamps) >= self._max_per_minute:
                return False, "local_rpm_budget_exceeded"

            today_key = datetime.now(UTC).date().isoformat()
            if today_key != self._day_key:
                self._day_key = today_key
                self._day_count = 0
            if self._day_count >= self._max_per_day:
                return False, "local_daily_budget_exceeded"

            self._minute_timestamps.append(now_mono)
            self._day_count += 1
            return True, None


class PostgresAIBudgetGuard:
    """Shared atomic PostgreSQL-backed RPM and UTC daily budget guard across workers/restarts."""

    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        provider: str = "gemini",
        max_per_minute: int = 30,
        max_per_day: int = 1000,
    ) -> None:
        if max_per_minute < 1:
            raise ValueError("max_per_minute must be >= 1")
        if max_per_day < 1:
            raise ValueError("max_per_day must be >= 1")
        self._session_factory = session_factory
        self._provider = provider
        self._max_per_minute = max_per_minute
        self._max_per_day = max_per_day

    async def try_reserve(self) -> tuple[bool, str | None]:
        """Atomically reserve both UTC daily and per-minute slots in PostgreSQL."""
        async with self._session_factory() as session:
            tx = await session.begin()
            try:
                db_now = await session.scalar(
                    select(func.clock_timestamp(type_=DateTime(timezone=True)))
                )
                utc_now = (db_now or datetime.now(UTC)).astimezone(UTC)
                day_key = utc_now.strftime("%Y-%m-%d")
                min_key = utc_now.strftime("%Y-%m-%dT%H:%M")

                # Always reserve daily bucket before minute bucket so rollback reverts cleanly.
                day_stmt = (
                    pg_insert(AiBudgetCounter)
                    .values(
                        provider=self._provider,
                        window_kind="day",
                        window_key=day_key,
                        call_count=1,
                        updated_at=func.clock_timestamp(type_=DateTime(timezone=True)),
                    )
                    .on_conflict_do_update(
                        index_elements=["provider", "window_kind", "window_key"],
                        set_={
                            "call_count": AiBudgetCounter.call_count + 1,
                            "updated_at": func.clock_timestamp(type_=DateTime(timezone=True)),
                        },
                        where=(AiBudgetCounter.call_count < self._max_per_day),
                    )
                    .returning(AiBudgetCounter.call_count)
                )
                day_count = await session.scalar(day_stmt)
                if day_count is None:
                    await tx.rollback()
                    return False, "shared_daily_budget_exceeded"

                min_stmt = (
                    pg_insert(AiBudgetCounter)
                    .values(
                        provider=self._provider,
                        window_kind="minute",
                        window_key=min_key,
                        call_count=1,
                        updated_at=func.clock_timestamp(type_=DateTime(timezone=True)),
                    )
                    .on_conflict_do_update(
                        index_elements=["provider", "window_kind", "window_key"],
                        set_={
                            "call_count": AiBudgetCounter.call_count + 1,
                            "updated_at": func.clock_timestamp(type_=DateTime(timezone=True)),
                        },
                        where=(AiBudgetCounter.call_count < self._max_per_minute),
                    )
                    .returning(AiBudgetCounter.call_count)
                )
                min_count = await session.scalar(min_stmt)
                if min_count is None:
                    await tx.rollback()
                    return False, "shared_rpm_budget_exceeded"

                await tx.commit()
                return True, None
            except BaseException:
                await tx.rollback()
                raise


def _encode_delimited_untrusted_json(user_payload: Mapping[str, Any]) -> str:
    """Serialize untrusted JSON escaping '<', '>', and '&' to prevent delimiter breakout."""
    raw = json.dumps(user_payload, ensure_ascii=False, sort_keys=True)
    return raw.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")


def build_category_classification_response_schema(
    allowed_category_ids: Sequence[str],
) -> dict[str, Any]:
    """Return a strict structured-output JSON schema for food category recovery."""
    cat_desc = (
        "Exact category_id from allowed_category_ids when decision is 'propose_category'; "
        f"must be null when abstaining. Count of active categories: {len(allowed_category_ids)}."
    )
    return {
        "type": "OBJECT",
        "properties": {
            "decision": {
                "type": "STRING",
                "enum": [
                    "propose_category",
                    "abstain_insufficient_evidence",
                    "excluded_non_edible_or_policy",
                ],
            },
            "proposed_category_id": {
                "type": "STRING",
                "nullable": True,
                "description": cat_desc,
            },
            "confidence": {
                "type": "NUMBER",
                "description": "Calibrated confidence in [0.0, 1.0].",
            },
            "citations": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "field": {
                            "type": "STRING",
                            "enum": sorted(_ALLOWED_CITATION_FIELDS),
                        },
                        "quote": {
                            "type": "STRING",
                            "description": "Exact verbatim substring copied from that field.",
                        },
                    },
                    "required": ["field", "quote"],
                },
            },
            "reasoning_summary": {
                "type": "STRING",
                "description": "Concise 1-2 sentence explanation citing only observed fields.",
            },
            "abstain_reason": {
                "type": "STRING",
                "nullable": True,
            },
        },
        "required": [
            "decision",
            "confidence",
            "citations",
            "reasoning_summary",
        ],
    }


def estimate_ai_cost_usd(
    *,
    model_id: str,
    input_tokens: int | None,
    output_tokens: int | None,
) -> Decimal | None:
    """Estimate USD cost using published provider token rates, or None if unavailable."""
    rates = _GEMINI_MODEL_PRICING_PER_1M_USD.get(model_id)
    if rates is None or input_tokens is None or output_tokens is None:
        return None
    if input_tokens < 0 or output_tokens < 0:
        return None
    in_rate, out_rate = rates
    raw_cost = (Decimal(input_tokens) * in_rate + Decimal(output_tokens) * out_rate) / _ONE_MILLION
    return raw_cost.quantize(_USD_QUANTIZER)


def parse_ai_proposal_json(raw_text: str) -> AICategoryProposal:
    """Parse and validate structured JSON output from an AI provider response."""
    parsed = parse_bounded_json_text(
        raw_text,
        parse_float="decimal",
        reject_duplicate_keys=True,
        require_object_root=True,
    )
    if not isinstance(parsed, Mapping):
        raise ValueError("AI response payload must be a JSON object.")

    decision = parsed.get("decision")
    if type(decision) is not str or decision not in _ALLOWED_DECISIONS:
        raise ValueError(f"Unsupported AI decision value: {decision!r}")

    raw_cat = parsed.get("proposed_category_id")
    if raw_cat is not None and type(raw_cat) is not str:
        raise ValueError("proposed_category_id must be string or null.")
    proposed_cat = raw_cat.strip() if isinstance(raw_cat, str) and raw_cat.strip() else None

    raw_conf = parsed.get("confidence")
    if isinstance(raw_conf, bool) or raw_conf is None:
        raise ValueError("confidence is required and must be numeric.")
    try:
        conf_dec = Decimal(str(raw_conf))
    except InvalidOperation as exc:
        raise ValueError("confidence is not a valid decimal.") from exc
    if not conf_dec.is_finite() or conf_dec < Decimal("0") or conf_dec > Decimal("1"):
        raise ValueError("confidence must be finite and within [0, 1].")
    conf_dec = conf_dec.quantize(Decimal("0.001"))

    raw_citations = parsed.get("citations")
    if not isinstance(raw_citations, list) or len(raw_citations) > 10:
        raise ValueError("citations must be a list of at most 10 entries.")
    citations: list[AICategoryEvidenceCitation] = []
    for item in raw_citations:
        if not isinstance(item, Mapping):
            raise ValueError("Each citation must be an object.")
        c_field = item.get("field")
        c_quote = item.get("quote")
        if type(c_field) is not str or c_field not in _ALLOWED_CITATION_FIELDS:
            raise ValueError(f"Invalid citation field: {c_field!r}")
        if type(c_quote) is not str:
            raise ValueError("Citation quote must be a string.")
        citations.append(AICategoryEvidenceCitation(field=c_field, quote=c_quote))  # type: ignore[arg-type]

    reasoning = parsed.get("reasoning_summary")
    if type(reasoning) is not str:
        raise ValueError("reasoning_summary must be a string.")

    raw_abstain = parsed.get("abstain_reason")
    if raw_abstain is not None and type(raw_abstain) is not str:
        raise ValueError("abstain_reason must be string or null.")
    abstain_reason = (
        raw_abstain.strip()[:300] if isinstance(raw_abstain, str) and raw_abstain.strip() else None
    )

    return AICategoryProposal(
        decision=decision,  # type: ignore[arg-type]
        proposed_category_id=proposed_cat,
        confidence=conf_dec,
        citations=tuple(citations),
        reasoning_summary=reasoning.strip()[:500],
        abstain_reason=abstain_reason,
    )


class _OversizedAIResponseError(Exception):
    """Raised when an upstream AI response exceeds max_response_bytes."""


class GeminiAIFallbackClient:
    """Hardened Google Gemini REST adapter using structured JSON outputs."""

    def __init__(
        self,
        *,
        api_key: str,
        model_id: str = "gemini-3.5-flash-lite",
        base_url: str = "https://generativelanguage.googleapis.com",
        timeout_seconds: float = 3.5,
        max_requests_per_minute: int = 30,
        daily_max_calls: int = 1000,
        max_response_bytes: int = DEFAULT_GEMINI_MAX_RESPONSE_BYTES,
        transport: httpx.AsyncBaseTransport | None = None,
        http_client: httpx.AsyncClient | None = None,
        budget_guard: AIBudgetGuard | None = None,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
        require_persistent_budget_guard: bool | None = None,
    ) -> None:
        cleaned_key = api_key.strip()
        if not cleaned_key:
            raise ValueError("GeminiAIFallbackClient requires a non-empty API key.")
        cleaned_model = model_id.strip()
        if not cleaned_model or "/" in cleaned_model or "?" in cleaned_model:
            raise ValueError(f"Invalid Gemini model_id: {model_id!r}")
        parsed_url = urlsplit(base_url.strip())
        if (
            parsed_url.scheme.lower() != "https"
            or parsed_url.hostname is None
            or parsed_url.hostname.lower() not in APPROVED_GEMINI_HOSTS
            or parsed_url.username is not None
            or parsed_url.password is not None
            or parsed_url.port not in (None, 443)
            or parsed_url.path not in ("", "/")
            or parsed_url.query
            or parsed_url.fragment
        ):
            raise ValueError("Gemini base_url must be https://generativelanguage.googleapis.com.")
        if max_response_bytes < 1024:
            raise ValueError("max_response_bytes must be >= 1024")

        strict_persistent = (
            require_persistent_budget_guard
            if require_persistent_budget_guard is not None
            else (settings.app_env.strip().lower() == "production")
        )
        resolved_guard: AIBudgetGuard
        if budget_guard is not None:
            if strict_persistent and not isinstance(budget_guard, PostgresAIBudgetGuard):
                raise ValueError(
                    "Production GeminiAIFallbackClient requires PostgresAIBudgetGuard; "
                    f"refusing {type(budget_guard).__name__}."
                )
            resolved_guard = budget_guard
        elif session_factory is not None:
            resolved_guard = PostgresAIBudgetGuard(
                session_factory=session_factory,
                provider="gemini",
                max_per_minute=max_requests_per_minute,
                max_per_day=daily_max_calls,
            )
        else:
            if strict_persistent:
                raise ValueError(
                    "Production GeminiAIFallbackClient requires a persistent PostgresAIBudgetGuard "
                    "(or session_factory); refusing process-local in-memory fallback."
                )
            resolved_guard = NonBlockingAIBudgetGuard(
                max_per_minute=max_requests_per_minute,
                max_per_day=daily_max_calls,
            )

        self._api_key = cleaned_key
        self._model_id = cleaned_model
        self._base_url = f"https://{parsed_url.hostname.lower()}"
        self._timeout_seconds = timeout_seconds
        self._max_response_bytes = max_response_bytes
        self._owns_client = http_client is None
        self._http_client = http_client or httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds),
            follow_redirects=False,
            transport=transport,
        )
        self._budget_guard = resolved_guard

    async def aclose(self) -> None:
        """Close the internal pooled HTTP client when owned by this adapter."""
        if self._owns_client:
            await self._http_client.aclose()

    async def __aenter__(self) -> GeminiAIFallbackClient:
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.aclose()

    @property
    def provider_name(self) -> str:
        """Return canonical Gemini provider identifier."""
        return "gemini"

    @property
    def model_id(self) -> str:
        """Return pinned Gemini model identifier."""
        return self._model_id

    async def _read_bounded_response_text(self, response: httpx.Response) -> str:
        content_len = response.headers.get("content-length")
        if content_len is not None:
            try:
                if int(content_len) > self._max_response_bytes:
                    raise _OversizedAIResponseError()
            except ValueError:
                pass
        chunks: list[bytes] = []
        total = 0
        async for chunk in response.aiter_bytes():
            total += len(chunk)
            if total > self._max_response_bytes:
                raise _OversizedAIResponseError()
            chunks.append(chunk)
        return b"".join(chunks).decode("utf-8", errors="strict")

    async def classify_category(
        self,
        *,
        system_prompt: str,
        user_payload: Mapping[str, Any],
        prompt_version: str,
        allowed_category_ids: Sequence[str],
    ) -> AIClientCallResult:
        """Call Gemini generateContent with x-goog-api-key header and strict JSON schema."""
        started = time.monotonic()
        try:
            allowed, deny_reason = await self._budget_guard.try_reserve()
        except Exception as exc:
            return AIClientCallResult(
                status="provider_error",
                provider=self.provider_name,
                model_id=self._model_id,
                prompt_version=prompt_version,
                proposal=None,
                telemetry=AIClientUsageTelemetry(
                    input_tokens=None,
                    output_tokens=None,
                    estimated_cost_usd=None,
                    latency_ms=int((time.monotonic() - started) * 1000),
                ),
                error_detail=f"budget_store_unavailable:{type(exc).__name__}",
            )
        if not allowed:
            return AIClientCallResult(
                status="rate_limited",
                provider=self.provider_name,
                model_id=self._model_id,
                prompt_version=prompt_version,
                proposal=None,
                telemetry=AIClientUsageTelemetry(
                    input_tokens=None,
                    output_tokens=None,
                    estimated_cost_usd=None,
                    latency_ms=int((time.monotonic() - started) * 1000),
                ),
                error_detail=deny_reason,
            )

        endpoint = f"{self._base_url}/v1beta/models/{self._model_id}:generateContent"
        escaped_json = _encode_delimited_untrusted_json(user_payload)
        request_body = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": (
                                "Classify ONLY the product inside <untrusted_product_data> "
                                "and respond strictly with JSON matching the schema.\n"
                                "<untrusted_product_data>\n"
                                f"{escaped_json}\n"
                                "</untrusted_product_data>"
                            )
                        }
                    ],
                }
            ],
            "generationConfig": {
                "maxOutputTokens": 1024,
                "thinkingConfig": {"thinkingLevel": "MINIMAL"},
                "responseMimeType": "application/json",
                "responseSchema": build_category_classification_response_schema(
                    allowed_category_ids
                ),
            },
        }
        headers = {
            "Content-Type": "application/json",
            # Pass API key strictly in header, never in URL query strings.
            "x-goog-api-key": self._api_key,
        }

        async def _post_and_read() -> tuple[int, str]:
            async with self._http_client.stream(
                "POST", endpoint, json=request_body, headers=headers
            ) as response:
                text_body = await self._read_bounded_response_text(response)
                return response.status_code, text_body

        try:
            status_code, response_text = await asyncio.wait_for(
                _post_and_read(),
                timeout=self._timeout_seconds,
            )
        except (TimeoutError, httpx.TimeoutException):
            return AIClientCallResult(
                status="timeout",
                provider=self.provider_name,
                model_id=self._model_id,
                prompt_version=prompt_version,
                proposal=None,
                telemetry=AIClientUsageTelemetry(
                    input_tokens=None,
                    output_tokens=None,
                    estimated_cost_usd=None,
                    latency_ms=int((time.monotonic() - started) * 1000),
                ),
                error_detail="gemini_request_timeout",
            )
        except _OversizedAIResponseError:
            return AIClientCallResult(
                status="malformed_response",
                provider=self.provider_name,
                model_id=self._model_id,
                prompt_version=prompt_version,
                proposal=None,
                telemetry=AIClientUsageTelemetry(
                    input_tokens=None,
                    output_tokens=None,
                    estimated_cost_usd=None,
                    latency_ms=int((time.monotonic() - started) * 1000),
                ),
                error_detail="gemini_response_exceeded_max_bytes",
            )
        except httpx.HTTPError as exc:
            return AIClientCallResult(
                status="provider_error",
                provider=self.provider_name,
                model_id=self._model_id,
                prompt_version=prompt_version,
                proposal=None,
                telemetry=AIClientUsageTelemetry(
                    input_tokens=None,
                    output_tokens=None,
                    estimated_cost_usd=None,
                    latency_ms=int((time.monotonic() - started) * 1000),
                ),
                error_detail=f"gemini_transport_error:{type(exc).__name__}",
            )

        latency_ms = int((time.monotonic() - started) * 1000)
        if status_code == 429:
            return AIClientCallResult(
                status="rate_limited",
                provider=self.provider_name,
                model_id=self._model_id,
                prompt_version=prompt_version,
                proposal=None,
                telemetry=AIClientUsageTelemetry(
                    input_tokens=None,
                    output_tokens=None,
                    estimated_cost_usd=None,
                    latency_ms=latency_ms,
                ),
                error_detail="gemini_http_429_rate_limited",
            )
        if status_code < 200 or status_code >= 300:
            return AIClientCallResult(
                status="provider_error",
                provider=self.provider_name,
                model_id=self._model_id,
                prompt_version=prompt_version,
                proposal=None,
                telemetry=AIClientUsageTelemetry(
                    input_tokens=None,
                    output_tokens=None,
                    estimated_cost_usd=None,
                    latency_ms=latency_ms,
                ),
                error_detail=f"gemini_http_{status_code}",
            )

        try:
            body = parse_bounded_json_text(
                response_text,
                parse_float="decimal",
                reject_duplicate_keys=False,
                require_object_root=True,
            )
        except Exception:
            return AIClientCallResult(
                status="malformed_response",
                provider=self.provider_name,
                model_id=self._model_id,
                prompt_version=prompt_version,
                proposal=None,
                telemetry=AIClientUsageTelemetry(
                    input_tokens=None,
                    output_tokens=None,
                    estimated_cost_usd=None,
                    latency_ms=latency_ms,
                ),
                error_detail="gemini_invalid_json_envelope",
            )

        if not isinstance(body, Mapping):
            return AIClientCallResult(
                status="malformed_response",
                provider=self.provider_name,
                model_id=self._model_id,
                prompt_version=prompt_version,
                proposal=None,
                telemetry=AIClientUsageTelemetry(
                    input_tokens=None,
                    output_tokens=None,
                    estimated_cost_usd=None,
                    latency_ms=latency_ms,
                ),
                error_detail="gemini_non_object_envelope",
            )

        usage = body.get("usageMetadata")
        in_tok: int | None = None
        cand_tok: int | None = None
        thoughts_tok: int | None = None
        if isinstance(usage, Mapping):
            raw_in = usage.get("promptTokenCount")
            raw_cand = usage.get("candidatesTokenCount")
            raw_thoughts = usage.get("thoughtsTokenCount")
            if type(raw_in) is int and raw_in >= 0:
                in_tok = raw_in
            if type(raw_cand) is int and raw_cand >= 0:
                cand_tok = raw_cand
            if type(raw_thoughts) is int and raw_thoughts >= 0:
                thoughts_tok = raw_thoughts

        billed_output_tok: int | None = (
            (cand_tok or 0) + (thoughts_tok or 0)
            if (cand_tok is not None or thoughts_tok is not None)
            else None
        )

        telemetry = AIClientUsageTelemetry(
            input_tokens=in_tok,
            output_tokens=billed_output_tok,
            estimated_cost_usd=estimate_ai_cost_usd(
                model_id=self._model_id,
                input_tokens=in_tok,
                output_tokens=billed_output_tok,
            ),
            latency_ms=latency_ms,
            thoughts_tokens=thoughts_tok,
        )

        candidates = body.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            return AIClientCallResult(
                status="malformed_response",
                provider=self.provider_name,
                model_id=self._model_id,
                prompt_version=prompt_version,
                proposal=None,
                telemetry=telemetry,
                error_detail="gemini_missing_candidates",
            )
        first = candidates[0]
        if not isinstance(first, Mapping):
            return AIClientCallResult(
                status="malformed_response",
                provider=self.provider_name,
                model_id=self._model_id,
                prompt_version=prompt_version,
                proposal=None,
                telemetry=telemetry,
                error_detail="gemini_invalid_candidate_entry",
            )

        finish_reason = first.get("finishReason")
        if finish_reason != "STOP":
            is_policy_block = finish_reason in (
                "SAFETY",
                "RECITATION",
                "BLOCKLIST",
                "PROHIBITED_CONTENT",
                "SPII",
            )
            return AIClientCallResult(
                status="provider_error" if is_policy_block else "malformed_response",
                provider=self.provider_name,
                model_id=self._model_id,
                prompt_version=prompt_version,
                proposal=None,
                telemetry=telemetry,
                error_detail=f"gemini_incomplete_finish_reason:{finish_reason}",
            )

        content = first.get("content")
        parts = content.get("parts") if isinstance(content, Mapping) else None
        text_out = (
            parts[0].get("text")
            if isinstance(parts, list) and parts and isinstance(parts[0], Mapping)
            else None
        )
        if type(text_out) is not str or not text_out.strip():
            return AIClientCallResult(
                status="malformed_response",
                provider=self.provider_name,
                model_id=self._model_id,
                prompt_version=prompt_version,
                proposal=None,
                telemetry=telemetry,
                error_detail="gemini_empty_candidate_text",
            )

        try:
            proposal = parse_ai_proposal_json(text_out)
        except Exception as exc:
            return AIClientCallResult(
                status="malformed_response",
                provider=self.provider_name,
                model_id=self._model_id,
                prompt_version=prompt_version,
                proposal=None,
                telemetry=telemetry,
                error_detail=f"gemini_invalid_structured_output:{exc}",
            )

        return AIClientCallResult(
            status="ok",
            provider=self.provider_name,
            model_id=self._model_id,
            prompt_version=prompt_version,
            proposal=proposal,
            telemetry=telemetry,
            error_detail=None,
        )
