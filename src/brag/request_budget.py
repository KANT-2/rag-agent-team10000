"""Request-scoped deadline for official API calls."""
from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic

_deadline = ContextVar("official_request_deadline", default=None)


@contextmanager
def request_budget(timeout_s: float):
    deadline = monotonic() + timeout_s
    current = _deadline.get()
    if current is not None:
        deadline = min(current, deadline)
    token = _deadline.set(deadline)
    try:
        yield
    finally:
        _deadline.reset(token)


def request_timeout_kwargs(default_timeout: float) -> dict:
    deadline = _deadline.get()
    if deadline is None:
        return {}

    remaining = deadline - monotonic()
    if remaining <= 0:
        raise TimeoutError("Official request deadline exceeded")

    return {"timeout": min(default_timeout, remaining)}
