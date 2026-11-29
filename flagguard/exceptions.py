class FlagGuardError(Exception):
    pass


class AuthenticationError(FlagGuardError):
    pass


class PermissionDeniedError(FlagGuardError):
    pass


class ResourceNotFoundError(FlagGuardError):
    pass


class APIError(FlagGuardError):
    pass


class FlagGuardConnectionError(FlagGuardError):
    pass