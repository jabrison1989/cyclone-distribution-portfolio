# Security

Cyclone Distribution is a release-discovery and package-delivery service. Making
the source repository visible does not imply that a live deployment is ready
for the public internet.

## Reporting a security issue

Please do not post credentials, signed URLs, working exploit details, or
private deployment information in a public issue. Use GitHub private
vulnerability reporting if it is enabled, or contact the maintainer privately
through their GitHub profile.

## Configuration and deployment

- Keep real runtime configuration in an untracked environment file or a
  deployment secret store. The tracked environment examples are templates.
- Use separate, high-entropy publisher and download-signing secrets. Use a
  narrowly scoped GitHub credential with read access to the required Actions
  artifacts only. Rotate any credential suspected of exposure.
- Keep the production environment file outside the checkout and restrict its
  permissions to the service account. Never place credentials in build
  arguments, container images, release manifests, or client applications.
- Use TLS and a trusted reverse proxy before exposing an installation. The
  default host-side deployment is loopback-only.
- The download grant endpoint is public by design; signed grants restrict
  package delivery but do not authenticate the recipient. Add entitlement
  checks if distributing restricted content. Configure request limits,
  rate limiting, and monitoring before exposing the service.
- The Cyclone CLI disables Uvicorn's default access log because signed download
  grants are passed in query parameters. Keep proxy and external server logs
  free of query strings, authorization headers, and tokens.
- Protect database and package backups as private runtime data. Never publish
  a development or production backup, logs, real artifacts, or local secrets.
- Use synthetic fixtures only for demonstrations. Do not deploy seeded
  development builds to a production service.

## Before publishing changes

Review staged files and Git history for credentials, private repository or
infrastructure details, and data or third-party code you are not authorized to
share. Use an independent secret scanner on all refs; a clean scan is not a
guarantee that no sensitive information is present. Keep dependency and secret
scanning enabled where available.
