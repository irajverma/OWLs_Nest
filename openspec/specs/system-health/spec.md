# system-health Specification

## Purpose

Defines the verified Milestone 0 (M0) backend health check endpoint, API documentation surface, and frontend health-verification client behaviour for OWL's Nest.

## Requirements

### Requirement: Backend health endpoint returns verified service metadata

The backend MUST expose `GET /health` returning HTTP `200` with `application/json` content and the exact fields `status` (`"ok"`), `service` (`"owls-nest-backend"`), and `version` matching the FastAPI application version (`"0.1.0"`).

#### Scenario: Health check returns expected JSON payload
- **WHEN** a client sends `GET /health` to the FastAPI application
- **THEN** the response status code is `200`, the content type contains `application/json`, and the JSON body is `{"status": "ok", "service": "owls-nest-backend", "version": "0.1.0"}`

### Requirement: OpenAPI documentation endpoints are served

The backend MUST expose interactive Swagger UI documentation at `GET /docs` and the OpenAPI JSON schema at `GET /openapi.json`.

#### Scenario: Documentation and OpenAPI schema requests succeed
- **WHEN** a client requests `GET /docs` or `GET /openapi.json`
- **THEN** both requests return HTTP `200` and `/openapi.json` includes `"paths"` and `"info"`

### Requirement: Frontend health client validates backend identity and response shape

The frontend health client MUST request `GET ${API_BASE_URL}/health` (`NEXT_PUBLIC_API_URL` or `http://localhost:8000`) with `Accept: application/json` and `cache: "no-store"`, and MUST accept the backend as connected only when the JSON body is a plain object with `service === "owls-nest-backend"`, a non-empty string `version`, and `status === "ok"`.

#### Scenario: Valid backend health payload resolves as connected
- **WHEN** the backend responds to `GET /health` with HTTP `200` and `{"status": "ok", "service": "owls-nest-backend", "version": "0.1.0"}`
- **THEN** `parseHealthResponse` and `checkBackendHealth` report a connected state with the parsed service metadata

#### Scenario: Unrecognized or malformed health payload is rejected
- **WHEN** the health endpoint returns HTTP error status, non-JSON output, a mismatched `service` identifier, an empty `version`, or a `status` other than `"ok"`
- **THEN** `checkBackendHealth` reports an unreachable or unexpected response rather than treating the target as a healthy OWL's Nest backend
