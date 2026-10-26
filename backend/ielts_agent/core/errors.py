"""Shared error types independent of any provider or database driver."""


class ProviderError(RuntimeError):
    """Sanitized upstream failure without raw HTTP bodies or credentials."""


class InvalidAgentOutput(RuntimeError):
    """Retryable malformed model output."""
