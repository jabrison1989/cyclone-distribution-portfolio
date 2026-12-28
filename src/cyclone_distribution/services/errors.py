"""Transport-neutral release service errors."""


class ReleaseServiceError(Exception):
    code = "internal_error"
    message = "An unexpected service error occurred."


class ProductNotFound(ReleaseServiceError):
    code = "product_not_found"
    message = "Product was not found."


class ChannelNotFound(ReleaseServiceError):
    code = "channel_not_found"
    message = "Release channel was not found."


class ReleaseNotFound(ReleaseServiceError):
    code = "release_not_found"
    message = "No matching release was found."


class PackageNotFound(ReleaseServiceError):
    code = "package_not_found"
    message = "No compatible package was found."


class LauncherVersionUnsupported(ReleaseServiceError):
    code = "launcher_version_unsupported"
    message = "The launcher version is below the release minimum."
