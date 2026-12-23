"""Verbatim, auditable context compaction."""

from .protocol import Block
from .selection import (
    BudgetError,
    Coverage,
    Decision,
    Scorer,
    ScoringUnavailable,
    Selection,
    compact,
)
from .synthetic import overlap as word_overlap
from .tokens import TokenizerError, count_tokens
from .views import Candidate, Transcript

__all__ = [
    "Block",
    "BudgetError",
    "Candidate",
    "Coverage",
    "Decision",
    "Scorer",
    "ScoringUnavailable",
    "Selection",
    "TokenizerError",
    "Transcript",
    "compact",
    "count_tokens",
    "word_overlap",
]
