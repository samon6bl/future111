"""
Factor Management System - Unified Facade

提供因子管理系统的统一入口，整合所有管理器和功能模块。
"""

from __future__ import annotations

import os
from datetime import datetime
from typing import Any, Dict, List, Optional, TYPE_CHECKING

from factor_management.models.entities import (
    BacktestRecord,
    Category,
    Document,
    Factor,
    FactorStatus,
)
from factor_management.models.extraction import (
    FactorExtraction,
    LLMConfig,
    OCRConfig,
)
from factor_management.storage.database import DatabaseManager
from factor_management.storage.export_import import (
    FactorLibraryExporter,
    FactorLibraryImporter,
    ImportMode,
)
from factor_management.managers.factor_manager import FactorManager
from factor_management.managers.category_manager import CategoryManager
from factor_management.managers.backtest_manager import BacktestRecordManager
from factor_management.managers.document_manager import DocumentManager
from factor_management.ai.ocr_extractor import OCRExtractor
from factor_management.ai.llm_parser import LLMParser

if TYPE_CHECKING:
    from vbt_backtest.data import BacktestResult


class FactorManagementSystem:
    """
    因子管理系统统一入口
    
    整合所有管理器，提供便捷的API访问因子管理的全部功能。
    
    Attributes:
        db: 数据库管理器
        factors: 因子管理器
        categories: 分类管理器
        backtests: 回测记录管理器
        documents: 文档管理器
        ocr: OCR提取器（可选）
        llm: LLM解析器（可选）
    
    Usage:
        # 基本使用
        system = FactorManagementSystem(db_path="factors.db")
        
        # 创建因子
        factor = system.create_factor("MA_Cross", "移动平均交叉策略")
        
        # 记录回测
        record = system.record_backtest(factor.id, backtest_result)
        
        # 导出因子库
        system.export_library("backup.json")
    """
    
    def __init__(
        self,
        db_path: Optional[str] = None,
        storage_path: Optional[str] = None,
        ocr_config: Optional[OCRConfig] = None,
        llm_config: Optional[LLMConfig] = None,
        auto_initialize: bool = True,
    ):
        """
        初始化因子管理系统
        
        Args:
            db_path: 数据库文件路径，None表示使用内存数据库
            storage_path: 文档存储路径，None表示使用当前目录下的documents
            ocr_config: OCR配置（可选）
            llm_config: LLM配置（可选）
            auto_initialize: 是否自动初始化数据库schema
        """
        # Initialize database
        self.db = DatabaseManager(db_path)
        if auto_initialize:
            self.db.initialize_schema()
        
        # Set storage path
        self._storage_path = storage_path or os.path.join(os.getcwd(), "documents")
        
        # Initialize managers
        self.factors = FactorManager(self.db, self._storage_path)
        self.categories = CategoryManager(self.db)
        self.backtests = BacktestRecordManager(self.db)
        self.documents = DocumentManager(self.db, self._storage_path)
        
        # Initialize AI components (optional)
        self._ocr: Optional[OCRExtractor] = None
        self._llm: Optional[LLMParser] = None
        self._ocr_config = ocr_config
        self._llm_config = llm_config

    # =========================================================================
    # Properties for lazy-loaded AI components
    # =========================================================================
    
    @property
    def ocr(self) -> OCRExtractor:
        """
        获取OCR提取器（懒加载）
        
        Returns:
            OCRExtractor: OCR提取器实例
            
        Raises:
            ValueError: 未配置OCR
        """
        if self._ocr is None:
            if self._ocr_config is None:
                raise ValueError("OCR not configured. Provide ocr_config when initializing.")
            self._ocr = OCRExtractor(self._ocr_config)
        return self._ocr
    
    @property
    def llm(self) -> LLMParser:
        """
        获取LLM解析器（懒加载）
        
        Returns:
            LLMParser: LLM解析器实例
            
        Raises:
            ValueError: 未配置LLM
        """
        if self._llm is None:
            if self._llm_config is None:
                raise ValueError("LLM not configured. Provide llm_config when initializing.")
            self._llm = LLMParser(self._llm_config)
        return self._llm
    
    # =========================================================================
    # Factor convenience methods
    # =========================================================================
    
    def create_factor(
        self,
        name: str,
        description: str = "",
        category_id: Optional[str] = None,
        formula: Optional[str] = None,
        parameters: Optional[Dict[str, Any]] = None,
        data_requirements: Optional[List[str]] = None,
        status: FactorStatus = FactorStatus.DRAFT,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Factor:
        """
        创建因子
        
        Args:
            name: 因子名称（必须唯一）
            description: 因子描述
            category_id: 所属分类ID
            formula: 因子计算公式
            parameters: 因子参数
            data_requirements: 数据需求列表
            status: 因子状态
            metadata: 额外元数据
            
        Returns:
            Factor: 创建的因子
        """
        return self.factors.create_factor(
            name=name,
            description=description,
            category_id=category_id,
            formula=formula,
            parameters=parameters,
            data_requirements=data_requirements,
            status=status,
            metadata=metadata,
        )
    
    def get_factor(self, factor_id: str) -> Optional[Factor]:
        """获取因子"""
        return self.factors.get_factor(factor_id)
    
    def get_factor_by_name(self, name: str) -> Optional[Factor]:
        """按名称获取因子"""
        return self.factors.get_factor_by_name(name)
    
    def update_factor(self, factor_id: str, **kwargs) -> Factor:
        """更新因子"""
        return self.factors.update_factor(factor_id, **kwargs)
    
    def delete_factor(self, factor_id: str) -> bool:
        """删除因子（级联删除回测记录和文档）"""
        return self.factors.delete_factor(factor_id)
    
    def list_factors(self, category_id: Optional[str] = None) -> List[Factor]:
        """列出因子"""
        return self.factors.list_factors(category_id)
    
    def search_factors(self, query: str) -> List[Factor]:
        """搜索因子"""
        return self.factors.search_factors(query)
    
    # =========================================================================
    # Category convenience methods
    # =========================================================================
    
    def create_category(
        self,
        name: str,
        description: str = "",
        parent_id: Optional[str] = None,
    ) -> Category:
        """创建分类"""
        return self.categories.create_category(name, description, parent_id)
    
    def get_category(self, category_id: str) -> Optional[Category]:
        """获取分类"""
        return self.categories.get_category(category_id)
    
    def delete_category(self, category_id: str) -> bool:
        """删除分类（因子移至未分类）"""
        return self.categories.delete_category(category_id)
    
    def get_category_tree(self) -> Dict[str, Any]:
        """获取分类树"""
        return self.categories.get_category_tree()
    
    def list_factors_in_category(
        self,
        category_id: str,
        include_subcategories: bool = True,
    ) -> List[Factor]:
        """列出分类下的因子"""
        return self.categories.list_factors_in_category(category_id, include_subcategories)

    # =========================================================================
    # Backtest record convenience methods
    # =========================================================================
    
    def record_backtest(
        self,
        factor_id: str,
        result: 'BacktestResult',
        notes: str = "",
        tags: Optional[List[str]] = None,
    ) -> BacktestRecord:
        """
        记录回测结果
        
        Args:
            factor_id: 因子ID
            result: BacktestResult对象
            notes: 备注
            tags: 标签列表
            
        Returns:
            BacktestRecord: 创建的回测记录
        """
        return self.backtests.create_record(factor_id, result, notes, tags)
    
    def record_backtest_direct(
        self,
        factor_id: str,
        params: Optional[Dict[str, Any]] = None,
        total_return: float = 0.0,
        sharpe_ratio: float = 0.0,
        max_drawdown: float = 0.0,
        win_rate: float = 0.0,
        trade_count: int = 0,
        rank_ic_mean: Optional[float] = None,
        rank_ic_std: Optional[float] = None,
        rank_ic_ir: Optional[float] = None,
        positive_ratio: Optional[float] = None,
        notes: str = "",
        tags: Optional[List[str]] = None,
    ) -> BacktestRecord:
        """
        直接创建回测记录（不通过BacktestResult）
        
        Args:
            factor_id: 因子ID
            params: 回测参数
            total_return: 总收益率
            sharpe_ratio: 夏普比率
            max_drawdown: 最大回撤
            win_rate: 胜率
            trade_count: 交易次数
            rank_ic_mean: RankIC均值
            rank_ic_std: RankIC标准差
            rank_ic_ir: RankIC信息比率
            positive_ratio: RankIC正比例
            notes: 备注
            tags: 标签列表
            
        Returns:
            BacktestRecord: 创建的回测记录
        """
        return self.backtests.create_record_direct(
            factor_id=factor_id,
            params=params,
            total_return=total_return,
            sharpe_ratio=sharpe_ratio,
            max_drawdown=max_drawdown,
            win_rate=win_rate,
            trade_count=trade_count,
            rank_ic_mean=rank_ic_mean,
            rank_ic_std=rank_ic_std,
            rank_ic_ir=rank_ic_ir,
            positive_ratio=positive_ratio,
            notes=notes,
            tags=tags,
        )
    
    def get_backtest_history(
        self,
        factor_id: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[BacktestRecord]:
        """
        获取因子的回测历史（按时间戳降序）
        
        Args:
            factor_id: 因子ID
            start_date: 开始日期
            end_date: 结束日期
            
        Returns:
            List[BacktestRecord]: 回测记录列表
        """
        return self.backtests.get_records(factor_id, start_date, end_date)
    
    def filter_backtests(
        self,
        factor_id: str,
        min_sharpe: Optional[float] = None,
        min_ic_mean: Optional[float] = None,
        min_return: Optional[float] = None,
        max_drawdown: Optional[float] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[BacktestRecord]:
        """
        按指标筛选回测记录
        
        Args:
            factor_id: 因子ID
            min_sharpe: 最小夏普比率
            min_ic_mean: 最小RankIC均值
            min_return: 最小收益率
            max_drawdown: 最大回撤上限
            start_date: 开始日期
            end_date: 结束日期
            
        Returns:
            List[BacktestRecord]: 符合条件的回测记录列表
        """
        return self.backtests.filter_records(
            factor_id=factor_id,
            min_sharpe=min_sharpe,
            min_ic_mean=min_ic_mean,
            min_return=min_return,
            max_drawdown=max_drawdown,
            start_date=start_date,
            end_date=end_date,
        )
    
    def export_backtests(
        self,
        factor_id: str,
        format: str = "csv",
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> str:
        """
        导出回测记录
        
        Args:
            factor_id: 因子ID
            format: 导出格式（csv或json）
            start_date: 开始日期
            end_date: 结束日期
            
        Returns:
            str: 导出的内容字符串
        """
        return self.backtests.export_records(factor_id, format, start_date, end_date)
    
    # =========================================================================
    # Document convenience methods
    # =========================================================================
    
    def upload_document(
        self,
        backtest_record_id: str,
        file_path: str,
        content: Optional[str] = None,
    ) -> Document:
        """
        上传文档
        
        Args:
            backtest_record_id: 回测记录ID
            file_path: 源文件路径
            content: Markdown内容（可选）
            
        Returns:
            Document: 创建的文档
        """
        return self.documents.upload_document(backtest_record_id, file_path, content)
    
    def get_documents(self, backtest_record_id: str) -> List[Document]:
        """获取回测记录的所有文档"""
        return self.documents.get_documents(backtest_record_id)
    
    def search_documents(self, query: str) -> List[Document]:
        """全文搜索文档"""
        return self.documents.search_documents(query)

    # =========================================================================
    # AI extraction convenience methods
    # =========================================================================
    
    def extract_from_image(self, image_path: str) -> str:
        """
        从图片提取Markdown
        
        Args:
            image_path: 图片文件路径
            
        Returns:
            str: 提取的Markdown内容
        """
        return self.ocr.extract_from_image(image_path)
    
    def extract_from_pdf(self, pdf_path: str) -> str:
        """
        从PDF提取Markdown
        
        Args:
            pdf_path: PDF文件路径
            
        Returns:
            str: 提取的Markdown内容
        """
        return self.ocr.extract_from_pdf(pdf_path)
    
    def extract_factor_info(self, markdown_content: str) -> FactorExtraction:
        """
        从Markdown提取因子信息
        
        Args:
            markdown_content: Markdown内容
            
        Returns:
            FactorExtraction: 提取的因子信息
        """
        return self.llm.extract_factor_info(markdown_content)
    
    def refine_extraction(
        self,
        current: FactorExtraction,
        user_feedback: str,
    ) -> FactorExtraction:
        """
        对话式优化提取结果
        
        Args:
            current: 当前提取结果
            user_feedback: 用户反馈
            
        Returns:
            FactorExtraction: 优化后的提取结果
        """
        return self.llm.refine_extraction(current, user_feedback)
    
    def create_factor_from_extraction(
        self,
        extraction: FactorExtraction,
        category_id: Optional[str] = None,
    ) -> Factor:
        """
        从提取结果创建因子
        
        Args:
            extraction: 因子提取结果
            category_id: 分类ID（可选，覆盖提取的建议分类）
            
        Returns:
            Factor: 创建的因子
            
        Raises:
            ValueError: 提取结果缺少必要字段
        """
        if not extraction.name:
            raise ValueError("Extraction missing required field: name")
        
        return self.create_factor(
            name=extraction.name,
            description=extraction.description or "",
            category_id=category_id,
            formula=extraction.formula,
            parameters=extraction.parameters,
            data_requirements=extraction.data_requirements,
            metadata={
                "extraction_confidence": extraction.confidence,
                "category_suggestion": extraction.category_suggestion,
                "expected_performance": extraction.expected_performance,
            },
        )
    
    # =========================================================================
    # Export/Import convenience methods
    # =========================================================================
    
    def export_library(self, file_path: Optional[str] = None) -> str:
        """
        导出整个因子库
        
        Args:
            file_path: 导出文件路径（可选，不提供则返回JSON字符串）
            
        Returns:
            str: JSON字符串（如果未提供file_path）
        """
        exporter = FactorLibraryExporter(self.db)
        if file_path:
            exporter.export_to_file(file_path)
            return file_path
        return exporter.export_to_json()
    
    def import_library(
        self,
        source: str,
        mode: str = "merge",
    ) -> Dict[str, int]:
        """
        导入因子库
        
        Args:
            source: JSON字符串或文件路径
            mode: 导入模式（"merge"或"replace"）
            
        Returns:
            Dict[str, int]: 导入统计 {类型: 数量}
        """
        importer = FactorLibraryImporter(self.db)
        import_mode = ImportMode.MERGE if mode == "merge" else ImportMode.REPLACE
        
        # Check if source is a file path
        if os.path.isfile(source):
            return importer.import_from_file(source, import_mode)
        else:
            return importer.import_from_json(source, import_mode)
    
    # =========================================================================
    # Workflow convenience methods
    # =========================================================================
    
    def extract_and_create_factor(
        self,
        document_path: str,
        category_id: Optional[str] = None,
    ) -> Factor:
        """
        从文档提取并创建因子（完整工作流）
        
        1. 使用OCR提取文档内容
        2. 使用LLM解析因子信息
        3. 创建因子
        
        Args:
            document_path: 文档路径（图片或PDF）
            category_id: 分类ID（可选）
            
        Returns:
            Factor: 创建的因子
        """
        # Determine file type and extract
        ext = os.path.splitext(document_path)[1].lower()
        if ext == ".pdf":
            markdown = self.extract_from_pdf(document_path)
        else:
            markdown = self.extract_from_image(document_path)
        
        # Parse factor info
        extraction = self.extract_factor_info(markdown)
        
        # Create factor
        return self.create_factor_from_extraction(extraction, category_id)
    
    def get_factor_summary(self, factor_id: str) -> Dict[str, Any]:
        """
        获取因子摘要信息
        
        Args:
            factor_id: 因子ID
            
        Returns:
            Dict[str, Any]: 因子摘要，包含基本信息和统计数据
        """
        factor = self.get_factor(factor_id)
        if factor is None:
            return {}
        
        records = self.get_backtest_history(factor_id)
        
        # Calculate statistics
        total_records = len(records)
        avg_sharpe = sum(r.sharpe_ratio for r in records) / total_records if total_records > 0 else 0
        avg_return = sum(r.total_return for r in records) / total_records if total_records > 0 else 0
        best_sharpe = max((r.sharpe_ratio for r in records), default=0)
        
        return {
            "factor": factor,
            "total_backtests": total_records,
            "avg_sharpe_ratio": avg_sharpe,
            "avg_total_return": avg_return,
            "best_sharpe_ratio": best_sharpe,
            "latest_backtest": records[0] if records else None,
        }
    
    # =========================================================================
    # Context manager and cleanup
    # =========================================================================
    
    def close(self) -> None:
        """关闭系统，释放资源"""
        self.db.close()
    
    def __enter__(self) -> 'FactorManagementSystem':
        """上下文管理器入口"""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """上下文管理器出口"""
        self.close()
