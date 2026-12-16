"""Backward-compatible facade re-exporting `animelab.errors`."""
from __future__ import annotations

from animelab.errors import (
    ACTIONS,
    MESSAGES,
    Action,
    APIProblem,
    Category,
    ErrorContractMiddleware,
    Problem,
    install_error_handlers,
    problem_for,
)

__all__ = [
    "ACTIONS",
    "Action",
    "APIProblem",
    "Category",
    "ErrorContractMiddleware",
    "MESSAGES",
    "Problem",
    "install_error_handlers",
    "problem_for",
]
