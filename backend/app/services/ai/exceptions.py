class AIProviderError(Exception):
    """Base class for safe provider-facing failures."""


class AIConfigurationError(AIProviderError):
    """The provider is not configured."""


class AIAuthenticationError(AIProviderError):
    """The provider rejected credentials."""


class AIRateLimitError(AIProviderError):
    """The provider rate limit was reached."""


class AITimeoutError(AIProviderError):
    """The provider request timed out."""


class AIUnavailableError(AIProviderError):
    """The provider could not be reached."""


class AIInvalidResponseError(AIProviderError):
    """The provider returned an unusable response."""
