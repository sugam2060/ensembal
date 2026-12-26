"""Errors that services raise. main.py turns them into HTTP responses."""


class AppError(Exception):
    status_code = 400


class InsufficientCreditError(AppError):
    status_code = 402


class NotFoundError(AppError):
    """Also used when the caller may not know the thing exists."""

    status_code = 404


class UnauthorizedError(AppError):
    status_code = 401


class ForbiddenError(AppError):
    status_code = 403


class ConflictError(AppError):
    status_code = 409


class InvalidInputError(AppError):
    status_code = 422


class TooManyRequestsError(AppError):
    status_code = 429


class StorageUnavailableError(AppError):
    status_code = 503


class ServiceUnavailableError(AppError):
    """A model provider is not set up or did not answer. The message is shown to people."""

    status_code = 503
