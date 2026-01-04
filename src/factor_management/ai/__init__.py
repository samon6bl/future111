"""
AI extraction layer for the Factor Management System.

包含OCR提取器和LLM解析器，用于从文档中自动提取因子信息。
"""

from __future__ import annotations

from factor_management.ai.ocr_extractor import OCRExtractor, OCRAPIError, IOCRExtractor
from factor_management.ai.llm_parser import (
    LLMParser,
    LLMAPIError,
    SchemaValidationError,
    ILLMParser,
    FACTOR_SCHEMA,
    VALID_CATEGORIES,
)

__all__ = [
    "OCRExtractor",
    "OCRAPIError",
    "IOCRExtractor",
    "LLMParser",
    "LLMAPIError",
    "SchemaValidationError",
    "ILLMParser",
    "FACTOR_SCHEMA",
    "VALID_CATEGORIES",
]
