# open-food-facts-client Specification

## Purpose

Defines Milestone 1 Open Food Facts API v3 client transport constraints, timeout and body limits, rate-limit awareness, and strict per-hop redirect and network security validation (`D-M1-01`).

## ADDED Requirements

### Requirement: Open Food Facts API v3 transport, timeout, and body limits

The Open Food Facts client MUST target API v3, enforce `10s` total (`3s` connect, `8s` read) request timeouts, enforce a `2 MB` maximum response body cap, and apply the approved outbound rate-limit budgets (`15 req/min` read, `10 req/min` search) with `User-Agent` identification.

#### Scenario: Oversized or timed-out upstream response fails cleanly
- **WHEN** an Open Food Facts API v3 response exceeds the `2 MB` body cap or the configured connect/read/total timeout
- **THEN** the client aborts the transfer cleanly and surfaces an upstream failure eligible for stale fallback or cooldown handling

### Requirement: Manual per-hop HTTPS redirect and destination security validation

The Open Food Facts client MUST disable automatic redirects and manually validate the initial target and every redirect hop up to a maximum of `2` hops: requiring `https`, exact allowed Open Food Facts hostnames (or explicitly bounded allowed subdomains rather than loose suffix matches), expected API path/port, absence of embedded URL credentials, and rejection of IP literals and private/internal network destinations including DNS-resolved targets.

#### Scenario: Valid bounded HTTPS redirect within hop limit is followed
- **WHEN** Open Food Facts responds with a redirect (`<= 2` hops) whose resolved target satisfies HTTPS, allowed host, allowed port/path, no URL credentials, and public non-internal destination rules
- **THEN** the client performs the next request after full revalidation of the redirect target

#### Scenario: Unsafe redirect, third hop, or private network target is blocked
- **WHEN** a redirect uses HTTP, embeds URL credentials, targets an unapproved host or disallowed path/port, resolves to a private/loopback/link-local IP address, or exceeds `2` redirect hops
- **THEN** the client blocks the request immediately without following the unsafe hop
