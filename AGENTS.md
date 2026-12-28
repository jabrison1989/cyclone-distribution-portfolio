# AGENTS.md — Game Platform API

## 1. Project purpose

This repository contains a reusable, game-agnostic backend service for distributing game builds and supporting launcher-driven platform features.

The example consumer is **Package Example Launcher**; the service must remain product-agnostic in its architecture, routes, database schema, and business logic. Products are identified by stable product identifiers such as `package-example`.

The completed product is expected to provide:

1. Product and release-channel management.
2. Release discovery for launchers.
3. Platform-specific package selection.
4. Controlled package-download authorization.
5. Signed release metadata and package integrity information.
6. Build approval and recognition.
7. Launcher-version compatibility checks.
8. Run-token issuance and replay prevention.
9. Public leaderboards.
10. Separation of Official, Modified, and Local runs.
11. Safe, validated writes to PostgreSQL through the API only.
12. Operational health, observability, migrations, and deployment automation.

The launcher and game clients must never connect directly to the database.

---

## 2. Current implementation priority

Cyclone currently provides:

- FastAPI and versioned API routing.
- Product-aware SQLAlchemy release persistence.
- Explicit Alembic migrations.
- SQLite for local development behind PostgreSQL-compatible database abstractions.
- Product, channel, build, and platform-package records.
- A read-only latest-release endpoint with strict validation and structured errors.
- A local filesystem package-storage abstraction.
- Catalog-only provisioning of known products, channels, and required platforms.
- Authenticated GitHub Actions artifact import with provenance and all-platform approval.
- Short-lived HMAC-signed package grants and local package delivery.
- Rootless production Podman deployment through Quadlet.
- Separate repository-local direct-Podman lifecycle, backup, restore, and rollback scripts.
- Persistent database and package storage boundaries; temp storage is disposable.

The immediate roadmap is:

1. Keep the proven local rootless Podman lifecycle and publishing path covered end to end.
2. Extend publishing to independent release/version records for `package-example-launcher`;
   the data model already supports both product identities.
3. Continue validating launcher installation, update, and one-build rollback behavior locally.
4. Add public deployment and a landing page later.
5. Add leaderboards, run tokens, and Official/Modified classification later.

Do not implement later roadmap items during cleanup or deployment-validation work.

---

## 3. Core architectural rules

### 3.1 Layering

Use clear boundaries:

- `api/`: HTTP routes, request parsing, response mapping.
- `schemas/`: Pydantic request/response contracts.
- `models/`: domain models and enums.
- `services/`: business rules and orchestration.
- `repositories/`: data access interfaces and implementations.
- `db/`: database engine, sessions, ORM mappings, and migration assets.
- `security/`: signing, token, hashing, and access-policy helpers.
- `core/`: configuration, logging, application constants, and shared infrastructure.
- `middleware/`: request IDs, size limits, rate limiting hooks, and security middleware.

Routes must not contain database queries or large business-rule branches.

### 3.2 Dependency direction

Dependencies should point inward:

```text
API routes -> services -> repository interfaces -> repository implementations
```

Domain and schema modules must not import FastAPI route modules.

### 3.3 Client trust boundary

Treat launchers and games as untrusted clients.

Never trust client-supplied claims such as:

- `official: true`
- approved build status
- token validity
- score classification
- package hash correctness
- product ownership
- database identifiers

The server validates inputs and derives authoritative decisions from server-controlled data.

### 3.4 Database access

Only the API service may write to or query the production database.

Clients must never receive:

- database credentials
- direct connection strings
- SQL fragments
- internal row IDs when a public identifier is more appropriate

Use parameterized ORM/database operations and explicit transaction boundaries.

---

## 4. Technology baseline

Use:

- Python 3.12 or newer, unless deployment constraints require otherwise.
- FastAPI.
- Uvicorn for local development.
- Pydantic v2.
- SQLAlchemy 2.x.
- Alembic.
- SQLite for local development.
- PostgreSQL-compatible database abstractions and psycopg support for later PostgreSQL deployment.
- pytest.
- httpx/TestClient for API tests.
- Rootless Podman, direct lifecycle scripts locally, and Quadlet in production.
- Ruff for linting and formatting.
- mypy or pyright for static type checking if adopted consistently.

Avoid adding frameworks or dependencies without a concrete need.

---

## 5. Public API design

All public routes are versioned under:

```text
/api/v1
```

Use stable product identifiers in routes.

### Initial release endpoint

```http
GET /api/v1/products/{product_id}/releases/latest
```

Query parameters:

- `channel`: `demo` or `stable`
- `platform`: canonical platform identifier
- `launcher_version`: normalized launcher version

Canonical initial platforms:

- `linux-x86_64`
- `windows-x86_64`

Example response shape:

```json
{
  "schema_version": 1,
  "product_id": "package-example",
  "channel": "demo",
  "version": "0.1.9",
  "display_version": "v0.1.9-demo",
  "build_id": "abcdef123456",
  "published_at": "2026-07-12T15:00:00Z",
  "minimum_launcher_version": "0.1.0",
  "packages": {
    "linux-x86_64": {
      "filename": "package-example-linux-x86_64.tar.gz",
      "sha256": "64-lowercase-hex-characters",
      "size_bytes": 123456789
    }
  }
}
```

The API returns only the selected platform package. It does not expose storage
keys, internal row IDs, or download URLs. Discovery returns the server-owned
minimum launcher version even when the caller is older; download authorization
enforces compatibility server-side.

### Download authorization

```http
POST /api/v1/products/{product_id}/downloads
```

The service validates product, channel, platform, approved build, package presence,
and launcher version, then returns a short-lived HMAC-signed Cyclone download URL.

### Future run and leaderboard endpoints

```http
POST /api/v1/products/{product_id}/runs/start
POST /api/v1/products/{product_id}/runs/finish
GET  /api/v1/products/{product_id}/leaderboards
```

These are out of scope until release discovery and package delivery are stable.

---

## 6. Product and release model

The service must remain game-agnostic.

Expected concepts:

- Product
- Release channel
- Build
- Platform package
- Release manifest
- Download authorization
- Installation identity
- Run token
- Run
- Leaderboard entry

A product may have multiple channels and each build may have multiple platform packages.

```text
Product
└── ReleaseChannel
    └── Build
        └── Package
```

Initial channels:

- `demo`
- `stable`

Git branches are deployment inputs, not launcher-visible channels. CI may map a branch or tag to a channel, but the API and launcher use channel names only.

---

## 7. Current release repository and storage

Release metadata is server-owned relational data accessed through SQLAlchemy
repositories. Routes depend on services and repository boundaries; they must not
query the database or read files directly.

The current repository supports active product/channel lookup, latest approved
build selection, and one available package for the requested platform. Local seed
data is explicit and idempotent. It is development data, not a publishing API.

Package metadata belongs in the database, while package bytes remain behind a
storage abstraction. Local development and the current Podman deployment use a
persistent filesystem package directory. Temp storage is a separate disposable
boundary and is excluded from normal backups.

---

## 8. Database design and migrations

Persistence is implemented with SQLAlchemy and explicit Alembic migrations. SQLite
is the local runtime; mappings, constraints, repositories, and configuration remain
PostgreSQL-compatible. Do not use ORM metadata creation as a migration substitute.

Current tables:

- `products`
- `release_channels`
- `builds`
- `packages`

Future tables may include:

- `installations`
- `download_grants`
- `run_tokens`
- `runs`
- `leaderboard_entries`

### Common relational fields

Store fields that must be filtered, constrained, joined, or sorted as typed columns:

- product ID
- channel
- build ID
- platform
- version
- score
- wave
- classification
- timestamps
- token expiration/use status

Use a constrained JSONB column only for product-specific run details such as weapon variant, upgrades, specialty, or element.

Do not place all future game data into one unbounded JSON blob.

### Constraints

Use database constraints for:

- unique product identifiers
- unique build IDs per product
- one package per build/platform
- unique run IDs
- single-use run tokens
- nonnegative score/wave/duration values
- valid classification values
- token expiry relationships where practical

Every schema change requires a reviewed Alembic revision. Application image
rollback may run an older image against the current schema only when readiness
confirms compatibility; deployment scripts must never downgrade migrations
automatically.

---

## 9. Release and package security

### Signing

The completed release flow uses Ed25519 signatures.

- Private signing keys never ship with launchers or games.
- Private keys live in protected CI secrets or an offline signing process.
- Launchers contain only the public verification key.
- Release metadata is signed after package hashes and URLs are finalized.

### Package integrity

Each platform package has a SHA-256 hash.

The launcher must:

1. Download to a temporary `.part` file.
2. Verify the manifest signature.
3. Verify the package SHA-256.
4. Reject HTML/error responses masquerading as archives.
5. Extract only after verification succeeds.

### Download delivery

Prefer:

```text
Launcher -> API for authorization
Launcher -> object storage/CDN for package bytes
```

Avoid routing large package bodies through the API unless there is a specific operational reason.

During early testing, package URLs may point to link-accessible Google Drive files. Keep Drive-specific behavior out of domain services and API contracts. URLs must remain replaceable with object storage or a CDN.

---

## 10. GitHub Actions and deployment

Current deployment support targets rootless Podman. Production uses a dedicated
Linux account, systemd Quadlet, an external environment file, loopback-only port
publishing, and persistent database/package/temp mounts. Local validation uses
repository scripts with direct Podman commands and isolated state under
`var/podman-local/`; it must not depend on systemd, lingering, the production
account, or production paths.

Migrations run explicitly before application replacement. A failed update may
attempt the prior application image against the current schema, but it must report
rollback only after readiness succeeds. Never reverse migrations automatically.
Local and production deployment workflows remain intentionally separate.

The private game repository may build Windows and Linux artifacts in GitHub Actions.

The current workflow builds each platform on GitHub-hosted runners, emits schema-v2
product metadata, and uses a separate self-hosted notification job. Cyclone verifies
and downloads the artifact server-side. The longer-term workflow should additionally:

1. Build each platform package.
2. Generate `<product_id>-build.json` (or the configured metadata filename).
3. Create the final archive.
4. Calculate SHA-256.
5. Generate release metadata.
6. Sign the release metadata.
7. Upload packages and manifests to private object storage or the deployment server.
8. Register or update the approved build through a protected administrative path.

### Pulling the private API repository on a cloud server

A cloud server may deploy by pulling this private repository, but it requires a secure credential such as:

- a read-only SSH deploy key
- a narrowly scoped GitHub App installation token
- a short-lived CI deployment credential

Do not place a personal access token in source code or commit it to server configuration.

Prefer automated deployment from GitHub Actions over manually pulling on the server once the service matures.

The API source repository and downloadable game packages are separate concerns. Cloning the API repository onto a server does not by itself distribute game artifacts; packages must be uploaded to storage or a controlled server directory.

---

## 11. Run-token and leaderboard design

The completed flow is:

1. Game verifies its local build/data state.
2. Game requests a short-lived run token from the API.
3. API validates the product, build, installation, and request limits.
4. API returns a run ID, nonce, build ID, issue time, and expiration.
5. Game submits final run data once.
6. API rejects expired, reused, malformed, or unknown tokens.
7. API derives or verifies Official/Modified classification.
8. API stores the run and exposes it through leaderboard queries.

### Official does not mean cheat-proof

Official means the run appears to originate from:

- a recognized approved build
- expected build/data hashes
- normal run flow
- debug-disabled state
- a valid, unexpired, single-use run token

Do not claim that Official runs are guaranteed cheat-free.

### Modified runs

Modified runs remain accepted and are displayed separately. Do not shame or block modified players merely because their build differs.

Leaderboard views:

- Official
- Modified
- Local, handled by the launcher/game locally unless a server-backed local-history feature is later justified

---

## 12. Input validation and abuse resistance

The API cannot determine intent. It can only restrict accepted behavior.

Every public write endpoint must have:

- strict Pydantic schemas
- explicit field length limits
- numeric ranges
- enum validation
- request body size limits
- server-side product/build lookup
- token expiry and replay checks
- rate limiting or throttling hooks
- structured logging and request IDs
- database uniqueness and check constraints
- idempotency where duplicate client retries are possible

Never accept:

- raw SQL
- arbitrary database column names
- arbitrary filesystem paths
- unrestricted URLs from normal clients
- client-selected table names
- client-supplied ORM filters

Return consistent error structures without exposing stack traces or internal database details.

---

## 13. Configuration and secrets

Use environment-based configuration validated through one settings object.

Current settings include:

- environment name
- API host/port
- logging level
- public base URL
- SQLAlchemy database URL
- package and temp storage paths
- Catalog product identity and display name; GitHub repository, workflow allowlist,
  metadata filename override, Actions-read token, and legacy-product mapping
- publisher bearer token and download-signing key

Future settings may include:

- object-storage endpoint/bucket
- object-storage credentials
- signing public/private key references
- allowed origins if browser clients are later added
- request size and timeout limits

Provide `.env.example` with names only and safe example values.

Never commit real:

- database passwords
- API keys
- cloud credentials
- signing private keys
- Google credentials
- GitHub tokens

Fail startup clearly when a required production secret is missing.

---

## 14. Logging and observability

Use structured, useful logs.

Include:

- request ID
- route
- status code
- elapsed time
- product/channel/platform identifiers where safe
- error category

Do not log:

- secrets
- full tokens
- authorization headers
- database passwords
- signed URLs with sensitive query parameters

Current operational endpoints:

```http
GET /health/live
GET /health/ready
```

Readiness checks the database, package storage, and temp-storage dependency.

---

## 15. Testing expectations

Every milestone includes tests.

### Current release and deployment foundation

Test:

- application startup
- liveness endpoint
- valid product/channel/platform release lookup
- unsupported product
- unsupported channel
- unsupported platform
- launcher version below minimum
- missing package
- stable response schemas
- migrations from empty database
- repository transactions
- uniqueness constraints
- local rootless Podman persistence, backup/restore, update, and readiness
- production deployment asset invariants

### Later milestones

Test when implemented:

- token replay rejection
- expired token rejection
- concurrent token finish behavior
- leaderboard ordering and filters
- Official/Modified separation

Tests must not call real internet services.

---

## 16. Coding standards

- Use explicit type annotations.
- Prefer small functions and focused classes.
- Keep public contracts stable and versioned.
- Use enums or constrained literals for channels, platforms, and classifications.
- Avoid broad utility modules.
- Avoid service locators and dependency-injection frameworks.
- Use FastAPI dependency injection explicitly at route boundaries.
- Keep async code only where it provides concrete value.
- Do not suppress exceptions without logging or mapping them to a meaningful result.
- Do not add speculative abstractions for unimplemented games.

---

## 17. Scope discipline for Codex

Before editing:

1. Inspect only files relevant to the requested milestone.
2. Produce a concise implementation plan when asked to work in Plan Mode.
3. Name exact files to create or modify.
4. Identify tests before implementation.
5. Do not rediscover settled architecture.

During implementation:

- Do not add unrelated refactors.
- Do not implement future milestones early.
- Preserve existing API contracts unless the task explicitly changes them.
- Add or update tests with each behavior change.
- Report changed files and exact test results.

### Current non-goals

Until explicitly requested, do not implement:

- a production PostgreSQL rollout
- new database models or Alembic revisions unrelated to the requested milestone
- public object-storage/CDN delivery replacing local signed package delivery
- Ed25519 signing
- run tokens
- leaderboards
- user accounts
- passwords
- payment processing
- Steam integration

---

## 18. Definition of done for the local publishing milestone

This milestone is complete when:

1. Project guidance describes the database-backed and Podman-enabled architecture.
2. `cyclone migrate` discovers packaged migrations in a built image without a source mount.
3. The local rootless Podman lifecycle passes end to end with isolated state.
4. Failed startup preserves diagnostics and has explicit recovery commands.
5. Catalog-only startup does not invent releases.
6. GitHub artifact import remains pending until all required platforms arrive.
7. The launcher installs and updates only through signed grants with safe extraction.
8. Failed update reports recovery only after the prior image passes readiness.
9. Normal backup/restore preserves database and packages while recreating temp empty.
10. Test-only records prove independent product lookup without changing local seed data.
11. Existing public API contracts, schema history, production Quadlet behavior, and
    future-feature non-goals remain preserved around explicitly additive changes.
