"""
Business logic managers for the Factor Management System.

包含因子管理器、分类管理器、回测记录管理器、文档管理器。
"""

from __future__ import annotations

from factor_management.managers.factor_manager import (
    FactorManager,
    DuplicateFactorNameError,
    FactorNotFoundError,
    InvalidFactorDataError,
)
from factor_management.managers.category_manager import (
    CategoryManager,
    CategoryNotFoundError,
    DuplicateCategoryNameError,
    CategoryHasChildrenError,
    InvalidCategoryDataError,
)
from factor_management.managers.backtest_manager import (
    BacktestRecordManager,
    BacktestRecordNotFoundError,
    FactorNotFoundError as BacktestFactorNotFoundError,
    InvalidBacktestResultError,
)
from factor_management.managers.document_manager import (
    DocumentManager,
    DocumentNotFoundError,
    BacktestRecordNotFoundError as DocumentBacktestRecordNotFoundError,
    UnsupportedFileTypeError,
    FileStorageError,
)

__all__ = [
    # Managers
    "FactorManager",
    "CategoryManager",
    "BacktestRecordManager",
    "DocumentManager",
    # Factor Manager Errors
    "DuplicateFactorNameError",
    "FactorNotFoundError",
    "InvalidFactorDataError",
    # Category Manager Errors
    "CategoryNotFoundError",
    "DuplicateCategoryNameError",
    "CategoryHasChildrenError",
    "InvalidCategoryDataError",
    # Backtest Record Manager Errors
    "BacktestRecordNotFoundError",
    "BacktestFactorNotFoundError",
    "InvalidBacktestResultError",
    # Document Manager Errors
    "DocumentNotFoundError",
    "DocumentBacktestRecordNotFoundError",
    "UnsupportedFileTypeError",
    "FileStorageError",
]

