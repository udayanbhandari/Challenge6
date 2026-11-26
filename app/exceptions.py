"""Custom domain exceptions for the Urban Air Quality Assistant."""


class UrbanAirQualityError(Exception):
    """Base exception for all application-specific errors."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class AirQualityServiceError(UrbanAirQualityError):
    """Raised when the air quality service encounters an unrecoverable error."""


class AirQualityTimeoutError(AirQualityServiceError):
    """Raised when remote meteorology/air quality API calls exceed the timeout."""


class AssistantPlanError(UrbanAirQualityError):
    """Raised when personalized plan generation or JSON parsing fails."""


class RateLimitExceededError(UrbanAirQualityError):
    """Raised when client IP exceeds permitted request budget."""


class InvalidProfileError(UrbanAirQualityError):
    """Raised when user profile violates domain constraints or schema."""
