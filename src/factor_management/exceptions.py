"""
factor_management 异常类定义

定义所有因子管理相关的自定义异常。
"""

# 从AI模块导入异常
from factor_management.ai.ocr_extractor import OCRAPIError
from factor_management.ai.llm_parser import LLMAPIError, SchemaValidationError

# 从managers导入异常
from factor_management.managers.factor_manager import (
    DuplicateFactorNameError,
    FactorNotFoundError,
    InvalidFactorDataError,
)

from factor_management.managers.category_manager import (
    CategoryNotFoundError,
    DuplicateCategoryNameError,
    CategoryHasChildrenError,
    InvalidCategoryDataError,
)

__all__ = [
    # AI异常
    "OCRAPIError",
    "LLMAPIError",
    "SchemaValidationError",
    # 因子异常
    "DuplicateFactorNameError",
    "FactorNotFoundError",
    "InvalidFactorDataError",
    # 分类异常
    "CategoryNotFoundError",
    "DuplicateCategoryNameError",
    "CategoryHasChildrenError",
    "InvalidCategoryDataError",
]
