"""Application exception hierarchy."""


class MailMindError(Exception):
    """Base class for domain-specific exceptions."""


class AuthError(MailMindError):
    """Raised for authentication and authorization failures."""


class FetchError(MailMindError):
    """Raised when fetching email data fails."""


class AIError(MailMindError):
    """Raised for AI provider and classification failures."""


class ConfigError(MailMindError):
    """Raised for missing or invalid configuration."""
