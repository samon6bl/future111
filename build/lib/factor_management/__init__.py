"""
Factor Management System - 因子管理系统

提供因子的全生命周期管理能力，包括：
- 因子CRUD操作和分类管理
- 回测记录追踪
- 文档管理和全文搜索
- AI提取（OCR + LLM）
- SQLite持久化
- 与VectorBT回测框架集成

Usage:
    from factor_management import FactorManagementSystem, Factor, Category
    from factor_management.integration import record_backtest
    
    # 创建系统实例
    system = FactorManagementSystem(db_path="factors.db")
    
    # 创建因子
    factor = system.create_factor("MA_Cross", "移动平均交叉策略")
    
    # 记录回测
    record = system.record_backtest_direct(
        factor_id=factor.id,
        total_return=0.15,
        sharpe_ratio=1.5,
    )
    
    # 导出因子库
    system.export_library("backup.json")
"""

from __future__ import annotations

# Core entities
from .models import (
    BacktestRecord,
    Category,
    Document,
    Factor,
    FactorExtraction,
    FactorStatus,
    LLMConfig,
    OCRConfig,
)

# Main facade
from .system import FactorManagementSystem

# Integration hooks
from .integration import record_backtest
from .integration.hooks import BacktestRecorder

# Managers (for advanced usage)
from .managers import (
    FactorManager,
    CategoryManager,
    BacktestRecordManager,
    DocumentManager,
    # Errors
    DuplicateFactorNameError,
    FactorNotFoundError,
    InvalidFactorDataError,
    CategoryNotFoundError,
    DuplicateCategoryNameError,
    CategoryHasChildrenError,
    InvalidCategoryDataError,
    BacktestRecordNotFoundError,
    InvalidBacktestResultError,
    DocumentNotFoundError,
    UnsupportedFileTypeError,
    FileStorageError,
)

# AI components (for advanced usage)
from .ai import (
    OCRExtractor,
    LLMParser,
    OCRAPIError,
    LLMAPIError,
    SchemaValidationError,
)

# Storage (for advanced usage)
from .storage.database import DatabaseManager
from .storage.export_import import (
    FactorLibraryExporter,
    FactorLibraryImporter,
    ImportMode,
    ExportImportError,
)

__all__ = [
    # Main facade
    "FactorManagementSystem",
    
    # Core entities
    "BacktestRecord",
    "Category",
    "Document",
    "Factor",
    "FactorExtraction",
    "FactorStatus",
    "LLMConfig",
    "OCRConfig",
    
    # Integration
    "record_backtest",
    "BacktestRecorder",
    
    # Managers
    "FactorManager",
    "CategoryManager",
    "BacktestRecordManager",
    "DocumentManager",
    
    # AI components
    "OCRExtractor",
    "LLMParser",
    
    # Storage
    "DatabaseManager",
    "FactorLibraryExporter",
    "FactorLibraryImporter",
    "ImportMode",
    
    # Errors
    "DuplicateFactorNameError",
    "FactorNotFoundError",
    "InvalidFactorDataError",
    "CategoryNotFoundError",
    "DuplicateCategoryNameError",
    "CategoryHasChildrenError",
    "InvalidCategoryDataError",
    "BacktestRecordNotFoundError",
    "InvalidBacktestResultError",
    "DocumentNotFoundError",
    "UnsupportedFileTypeError",
    "FileStorageError",
    "OCRAPIError",
    "LLMAPIError",
    "SchemaValidationError",
    "ExportImportError",
]
