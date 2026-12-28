# API v1 release discovery

`GET /api/v1/products/{product_key}/releases/latest` requires `channel`,
`platform`, and `launcher_version`. It returns the approved selected-platform
package under `packages[platform]`, with filename, SHA-256, and size only.
Download URLs are intentionally absent until download authorization exists.

The response includes the server-owned `minimum_launcher_version`. Discovery
still returns a release to an older launcher so it can present an update-required
state; a future authorization endpoint will enforce the minimum server-side.

Error responses use `error.code`, a safe message, and `request_id`; clients may
log the request ID for diagnostics but must not show internal details.
