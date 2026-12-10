"""Exceptions raised by the mock back-end services (Member 3)."""


class ServiceError(Exception):
    """Business-rule rejection from a service (the request itself was invalid)."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class NotFoundError(ServiceError):
    """No record matches the given identifier."""


class ServiceUnavailableError(ServiceError):
    """Simulated outage / timeout. Nothing was written; the call may be retried."""
