"""Baysöz Labs <baysozlabs@proton.me> — input validation failures."""


class InputError(ValueError):
    """Raised when evidence or policy input is malformed; never silently guessed."""
