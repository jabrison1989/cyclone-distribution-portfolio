# GitHub Actions artifact importer

The protected `POST /api/v1/products/{product_id}/releases/publish/github-actions`
endpoint authenticates with `CYCLONE_PUBLISH_TOKEN`. It verifies the configured
repository, workflow allowlist, successful run, exact source revision, and one
non-expired artifact before downloading bytes with the server-only GitHub token.
The requested inner distribution archive is extracted after safe-entry checks and
embedded metadata validation. Cyclone retains the inner archive unchanged,
calculates its SHA-256 and size, and stores it locally.

Each package has a provenance record containing provider, repository, workflow/run,
artifact identity, source revision, and import time. Replaying the same artifact is
idempotent; conflicting reuse is rejected. A build becomes approved only when all
required channel platforms are available.

Schema-v2 metadata must contain `product_id`. Schema v1 is accepted only when the
configured repository is paired with `CYCLONE_GITHUB_LEGACY_PRODUCT_ID`; Cyclone
never infers a product from filenames. Future object storage must implement the
same boundary as `LocalPackageStorage`.

The inner archive must contain exactly one metadata file named
`<product_id>-build.json` (for example, `package-example-build.json`).
Set the server-only `CYCLONE_GITHUB_METADATA_FILENAME` to an exact JSON filename
when an existing publisher uses a different naming convention. The request and
embedded product metadata are still validated independently of the filename.
