
PROTECTED_ENVIRONMENTS = {"production"}


def requires_strong_confirmation(environment_name: str) -> bool:
    """Check whether an environment requires additional confirmation."""
    return environment_name.strip().casefold() in PROTECTED_ENVIRONMENTS


def validate_strong_confirmation(
    environment_name: str,
    confirmation: str,
) -> bool:
    """Require the exact environment name for protected environments."""
    if not requires_strong_confirmation(environment_name):
        return True

    return confirmation == environment_name
