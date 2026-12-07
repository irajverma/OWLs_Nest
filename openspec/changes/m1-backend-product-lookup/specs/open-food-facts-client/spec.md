# open-food-facts-client Specification

## Purpose

Defines Milestone 1 Open Food Facts API v3 client transport constraints, timeout and body limits, rate-limit awareness, and strict per-hop redirect and network security validation (`D-M1-01`).

## ADDED Requirements

### Requirement: Open Food Facts API v3 timeout, body cap, and retry bounds

The Open Food Facts client MUST target API v3 with the configured `User-Agent`, enforce a `3s` connect timeout, `8s` read timeout, a `10s` overall request deadline enforced separately via `asyncio.timeout(10.0)`, and a `2 MB` body cap (`D-M1-01`), and retry at most once strictly on timeout or HTTP `502`/`503`/`504`.

#### Scenario: Oversized or timed-out upstream response fails cleanly
- **WHEN** an Open Food Facts API v3 response exceeds the `2 MB` body cap or timeout bounds
- **THEN** the client aborts cleanly with `OFFMalformedResponseError` (`> 2 MB`) or `OFFUpstreamError` without retrying `HTTP 400`, `404`, or oversized responses

### Requirement: Open Food Facts read rate limit and Retry-After preservation

The client MUST enforce a process-local sliding-window limiter for the `15 req/min` read budget that fails fast with `OFFRateLimitError` without sleeping (no search limiter in M1), MUST NEVER automatically retry `HTTP 429`, and MUST preserve `Retry-After` metadata on `OFFRateLimitError` when returned.

#### Scenario: Local budget exhaustion or HTTP 429 fails fast without retrying
- **WHEN** outbound reads exceed `15 req/min` locally or Open Food Facts returns `HTTP 429` (with or without `Retry-After`)
- **THEN** the client immediately raises `OFFRateLimitError` (preserving parsed `Retry-After` if present) and issues zero automatic retries

### Requirement: Manual per-hop HTTPS redirect allow-list and path validation

The client MUST disable automatic redirects (`follow_redirects=False`) and validate the initial URL and up to `2` redirect hops per request attempt: requiring `https`, port `443`, no URL credentials, expected `/api/v3` product path, and exact or label-bounded OFF hostnames (`world.openfoodfacts.net` only when `off_allow_staging=True`, default `False`).

#### Scenario: Valid bounded HTTPS redirect within hop limit is followed
- **WHEN** Open Food Facts returns a redirect (`<= 2` hops in one attempt) targeting an allowed `https` food host and valid API v3 product path
- **THEN** the client revalidates and follows the hop

#### Scenario: Unsafe redirect, third hop, or disallowed staging host is blocked
- **WHEN** a redirect uses `http`, embeds credentials, targets a non-`443` port, invalid path, unapproved host (or `.net` when `off_allow_staging=False`), or exceeds `2` hops in one attempt
- **THEN** the client aborts with `OFFUpstreamError` (or `OFFNonFoodProductError` only for allow-listed non-food OFF sister product URLs)

### Requirement: Defense-in-depth destination and DNS IP validation

The client MUST reject IP literals and `localhost` targets and perform non-blocking `loop.getaddrinfo` checks rejecting private, loopback, and link-local resolved IPs as defense-in-depth, acknowledging that pre-request DNS checks do not prevent TOCTOU DNS rebinding without socket-level pinning.

#### Scenario: IP literal or private DNS target is rejected
- **WHEN** a URL targets an IP literal, `localhost`, or a hostname resolving to a private, loopback, or link-local address
- **THEN** the client rejects the request immediately with `OFFUpstreamError` before dispatching the HTTP request
