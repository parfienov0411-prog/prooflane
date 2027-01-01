"""Optional exact-arithmetic mathematics toolkit; standard library only."""

from .core import DomainError, evaluate, generate_linear, rational, verify

__all__ = ["DomainError", "evaluate", "generate_linear", "rational", "verify"]
