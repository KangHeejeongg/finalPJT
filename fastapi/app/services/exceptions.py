from __future__ import annotations


class ServiceError(Exception):
    """Base class for service-layer errors."""


class GlossInputEmptyError(ServiceError):
    """Raised when the normalized gloss input is empty."""


class TranslationFailedError(ServiceError):
    """Raised when gloss-to-korean translation returns no usable text."""
