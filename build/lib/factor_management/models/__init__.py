"""
Data models for the Factor Management System.

包含因子、分类、回测记录、文档等核心实体定义。
"""

from __future__ import annotations

from .entities import (
    BacktestRecord,
    Category,
    Document,
    Factor,
    FactorStatus,
)
from .extraction import (
    FactorExtraction,
    LLMConfig,
    OCRConfig,
)

__all__ = [
    "BacktestRecord",
    "Category",
    "Document",
    "Factor",
    "FactorExtraction",
    "FactorStatus",
    "LLMConfig",
    "OCRConfig",
]
