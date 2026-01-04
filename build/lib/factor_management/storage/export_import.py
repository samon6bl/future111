"""
Export and import functionality for the Factor Management System.

提供因子库的JSON导出和导入功能，支持合并和替换模式。
"""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from factor_management.models.entities import (
    BacktestRecord,
    Category,
    Document,
    Factor,
    FactorStatus,
)
from factor_management.storage.database import DatabaseManager
from factor_management.storage.repositories import (
    BacktestRecordRepository,
    CategoryRepository,
    DocumentRepository,
    FactorRepository,
)


class ImportMode(Enum):
    """导入模式"""
    MERGE = "merge"      # 合并：保留现有数据，添加新数据
    REPLACE = "replace"  # 替换：清空现有数据，导入新数据


class ExportImportError(Exception):
    """导出导入错误"""
    pass


class FactorLibraryExporter:
    """
    因子库导出器
    
    将整个因子库导出为JSON格式。
    """
    
    # 导出格式版本
    EXPORT_VERSION = "1.0"
    
    def __init__(self, db_manager: DatabaseManager):
        """
        初始化导出器
        
        Args:
            db_manager: 数据库管理器
        """
        self.db = db_manager
        self.factor_repo = FactorRepository(db_manager)
        self.category_repo = CategoryRepository(db_manager)
        self.record_repo = BacktestRecordRepository(db_manager)
        self.doc_repo = DocumentRepository(db_manager)
    
    def export_to_dict(self) -> Dict[str, Any]:
        """
        导出因子库为字典
        
        Returns:
            Dict[str, Any]: 包含所有数据的字典
        """
        # 导出分类
        categories = self.category_repo.list()
        categories_data = [self._category_to_dict(c) for c in categories]
        
        # 导出因子
        factors = self.factor_repo.list()
        factors_data = [self._factor_to_dict(f) for f in factors]
        
        # 导出回测记录
        records_data = []
        for factor in factors:
            records = self.record_repo.get_by_factor(factor.id)
            for record in records:
                records_data.append(self._record_to_dict(record))
        
        # 导出文档（仅元数据，不包含文件内容）
        documents_data = []
        for factor in factors:
            records = self.record_repo.get_by_factor(factor.id)
            for record in records:
                docs = self.doc_repo.get_by_backtest_record(record.id)
                for doc in docs:
                    documents_data.append(self._document_to_dict(doc))
        
        return {
            "version": self.EXPORT_VERSION,
            "exported_at": datetime.now().isoformat(),
            "categories": categories_data,
            "factors": factors_data,
            "backtest_records": records_data,
            "documents": documents_data,
        }
    
    def export_to_json(self, indent: int = 2) -> str:
        """
        导出因子库为JSON字符串
        
        Args:
            indent: JSON缩进空格数
            
        Returns:
            str: JSON字符串
        """
        data = self.export_to_dict()
        return json.dumps(data, indent=indent, ensure_ascii=False, default=str)
    
    def export_to_file(self, file_path: str, indent: int = 2) -> None:
        """
        导出因子库到文件
        
        Args:
            file_path: 文件路径
            indent: JSON缩进空格数
        """
        json_content = self.export_to_json(indent=indent)
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(json_content)
    
    def _category_to_dict(self, category: Category) -> Dict[str, Any]:
        """将Category转换为字典"""
        return {
            "id": category.id,
            "name": category.name,
            "description": category.description,
            "parent_id": category.parent_id,
            "created_at": category.created_at.isoformat(),
        }
    
    def _factor_to_dict(self, factor: Factor) -> Dict[str, Any]:
        """将Factor转换为字典"""
        return {
            "id": factor.id,
            "name": factor.name,
            "description": factor.description,
            "category_id": factor.category_id,
            "formula": factor.formula,
            "parameters": factor.parameters,
            "data_requirements": factor.data_requirements,
            "status": factor.status.value,
            "created_at": factor.created_at.isoformat(),
            "updated_at": factor.updated_at.isoformat(),
            "metadata": factor.metadata,
        }
    
    def _record_to_dict(self, record: BacktestRecord) -> Dict[str, Any]:
        """将BacktestRecord转换为字典"""
        return {
            "id": record.id,
            "factor_id": record.factor_id,
            "params": record.params,
            "total_return": record.total_return,
            "sharpe_ratio": record.sharpe_ratio,
            "max_drawdown": record.max_drawdown,
            "win_rate": record.win_rate,
            "trade_count": record.trade_count,
            "rank_ic_mean": record.rank_ic_mean,
            "rank_ic_std": record.rank_ic_std,
            "rank_ic_ir": record.rank_ic_ir,
            "positive_ratio": record.positive_ratio,
            "created_at": record.created_at.isoformat(),
            "notes": record.notes,
            "tags": record.tags,
        }
    
    def _document_to_dict(self, document: Document) -> Dict[str, Any]:
        """将Document转换为字典"""
        return {
            "id": document.id,
            "backtest_record_id": document.backtest_record_id,
            "filename": document.filename,
            "file_type": document.file_type,
            "content": document.content,
            "file_path": document.file_path,
            "created_at": document.created_at.isoformat(),
        }


class FactorLibraryImporter:
    """
    因子库导入器
    
    从JSON格式导入因子库，支持合并和替换模式。
    """
    
    def __init__(self, db_manager: DatabaseManager):
        """
        初始化导入器
        
        Args:
            db_manager: 数据库管理器
        """
        self.db = db_manager
        self.factor_repo = FactorRepository(db_manager)
        self.category_repo = CategoryRepository(db_manager)
        self.record_repo = BacktestRecordRepository(db_manager)
        self.doc_repo = DocumentRepository(db_manager)
    
    def import_from_dict(
        self,
        data: Dict[str, Any],
        mode: ImportMode = ImportMode.MERGE,
    ) -> Dict[str, int]:
        """
        从字典导入因子库
        
        Args:
            data: 导出的数据字典
            mode: 导入模式（合并或替换）
            
        Returns:
            Dict[str, int]: 导入统计 {类型: 数量}
            
        Raises:
            ExportImportError: 导入失败时抛出
        """
        # 验证数据格式
        self._validate_import_data(data)
        
        stats = {
            "categories": 0,
            "factors": 0,
            "backtest_records": 0,
            "documents": 0,
        }
        
        if mode == ImportMode.REPLACE:
            # 替换模式：先清空现有数据
            self._clear_all_data()
        
        # 导入分类（按层级顺序）
        categories_data = data.get("categories", [])
        stats["categories"] = self._import_categories(categories_data, mode)
        
        # 导入因子
        factors_data = data.get("factors", [])
        stats["factors"] = self._import_factors(factors_data, mode)
        
        # 导入回测记录
        records_data = data.get("backtest_records", [])
        stats["backtest_records"] = self._import_records(records_data, mode)
        
        # 导入文档
        documents_data = data.get("documents", [])
        stats["documents"] = self._import_documents(documents_data, mode)
        
        return stats
    
    def import_from_json(
        self,
        json_content: str,
        mode: ImportMode = ImportMode.MERGE,
    ) -> Dict[str, int]:
        """
        从JSON字符串导入因子库
        
        Args:
            json_content: JSON字符串
            mode: 导入模式
            
        Returns:
            Dict[str, int]: 导入统计
        """
        try:
            data = json.loads(json_content)
        except json.JSONDecodeError as e:
            raise ExportImportError(f"Invalid JSON format: {str(e)}") from e
        
        return self.import_from_dict(data, mode)
    
    def import_from_file(
        self,
        file_path: str,
        mode: ImportMode = ImportMode.MERGE,
    ) -> Dict[str, int]:
        """
        从文件导入因子库
        
        Args:
            file_path: 文件路径
            mode: 导入模式
            
        Returns:
            Dict[str, int]: 导入统计
        """
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                json_content = f.read()
        except IOError as e:
            raise ExportImportError(f"Failed to read file: {str(e)}") from e
        
        return self.import_from_json(json_content, mode)
    
    def _validate_import_data(self, data: Dict[str, Any]) -> None:
        """
        验证导入数据格式
        
        Args:
            data: 导入数据
            
        Raises:
            ExportImportError: 数据格式无效时抛出
        """
        if not isinstance(data, dict):
            raise ExportImportError("Import data must be a dictionary")
        
        # 检查必需字段
        required_fields = ["version"]
        for field in required_fields:
            if field not in data:
                raise ExportImportError(f"Missing required field: {field}")
    
    def _clear_all_data(self) -> None:
        """清空所有数据（替换模式使用）"""
        with self.db.transaction() as cursor:
            # 按外键依赖顺序删除
            cursor.execute("DELETE FROM documents")
            cursor.execute("DELETE FROM backtest_records")
            cursor.execute("DELETE FROM factors")
            # 保留默认的Uncategorized分类
            cursor.execute(
                "DELETE FROM categories WHERE id != ?",
                (Category.UNCATEGORIZED_ID,),
            )
    
    def _import_categories(
        self,
        categories_data: List[Dict[str, Any]],
        mode: ImportMode,
    ) -> int:
        """
        导入分类
        
        按层级顺序导入，确保父分类先于子分类创建。
        """
        count = 0
        
        # 按parent_id排序，None（顶级）在前
        sorted_categories = sorted(
            categories_data,
            key=lambda c: (c.get("parent_id") is not None, c.get("parent_id", "")),
        )
        
        for cat_data in sorted_categories:
            category = self._dict_to_category(cat_data)
            
            # 跳过默认的Uncategorized分类
            if category.id == Category.UNCATEGORIZED_ID:
                continue
            
            # 检查是否已存在
            existing = self.category_repo.get(category.id)
            
            if existing is None:
                # 不存在则创建
                self.category_repo.create(category)
                count += 1
            elif mode == ImportMode.MERGE:
                # 合并模式：更新现有分类
                self.category_repo.update(category)
                count += 1
        
        return count
    
    def _import_factors(
        self,
        factors_data: List[Dict[str, Any]],
        mode: ImportMode,
    ) -> int:
        """导入因子"""
        count = 0
        
        for factor_data in factors_data:
            factor = self._dict_to_factor(factor_data)
            
            # 检查是否已存在
            existing = self.factor_repo.get(factor.id)
            
            if existing is None:
                # 检查名称是否冲突
                if self.factor_repo.name_exists(factor.name):
                    # 名称冲突，跳过或生成新名称
                    if mode == ImportMode.MERGE:
                        continue  # 合并模式跳过冲突
                
                self.factor_repo.create(factor)
                count += 1
            elif mode == ImportMode.MERGE:
                # 合并模式：更新现有因子
                self.factor_repo.update(factor)
                count += 1
        
        return count
    
    def _import_records(
        self,
        records_data: List[Dict[str, Any]],
        mode: ImportMode,
    ) -> int:
        """导入回测记录"""
        count = 0
        
        for record_data in records_data:
            record = self._dict_to_record(record_data)
            
            # 检查因子是否存在
            if not self.factor_repo.exists(record.factor_id):
                continue  # 跳过孤立的记录
            
            # 检查是否已存在
            existing = self.record_repo.get(record.id)
            
            if existing is None:
                self.record_repo.create(record)
                count += 1
            elif mode == ImportMode.MERGE:
                self.record_repo.update(record)
                count += 1
        
        return count
    
    def _import_documents(
        self,
        documents_data: List[Dict[str, Any]],
        mode: ImportMode,
    ) -> int:
        """导入文档"""
        count = 0
        
        for doc_data in documents_data:
            document = self._dict_to_document(doc_data)
            
            # 检查回测记录是否存在
            if self.record_repo.get(document.backtest_record_id) is None:
                continue  # 跳过孤立的文档
            
            # 检查是否已存在
            existing = self.doc_repo.get(document.id)
            
            if existing is None:
                self.doc_repo.create(document)
                count += 1
            elif mode == ImportMode.MERGE:
                self.doc_repo.update(document)
                count += 1
        
        return count
    
    def _dict_to_category(self, data: Dict[str, Any]) -> Category:
        """将字典转换为Category"""
        return Category(
            id=data["id"],
            name=data["name"],
            description=data.get("description", ""),
            parent_id=data.get("parent_id"),
            created_at=datetime.fromisoformat(data["created_at"]) if "created_at" in data else datetime.now(),
        )
    
    def _dict_to_factor(self, data: Dict[str, Any]) -> Factor:
        """将字典转换为Factor"""
        return Factor(
            id=data["id"],
            name=data["name"],
            description=data.get("description", ""),
            category_id=data.get("category_id"),
            formula=data.get("formula"),
            parameters=data.get("parameters", {}),
            data_requirements=data.get("data_requirements", []),
            status=FactorStatus(data.get("status", "draft")),
            created_at=datetime.fromisoformat(data["created_at"]) if "created_at" in data else datetime.now(),
            updated_at=datetime.fromisoformat(data["updated_at"]) if "updated_at" in data else datetime.now(),
            metadata=data.get("metadata", {}),
        )
    
    def _dict_to_record(self, data: Dict[str, Any]) -> BacktestRecord:
        """将字典转换为BacktestRecord"""
        return BacktestRecord(
            id=data["id"],
            factor_id=data["factor_id"],
            params=data.get("params", {}),
            total_return=data.get("total_return", 0.0),
            sharpe_ratio=data.get("sharpe_ratio", 0.0),
            max_drawdown=data.get("max_drawdown", 0.0),
            win_rate=data.get("win_rate", 0.0),
            trade_count=data.get("trade_count", 0),
            rank_ic_mean=data.get("rank_ic_mean"),
            rank_ic_std=data.get("rank_ic_std"),
            rank_ic_ir=data.get("rank_ic_ir"),
            positive_ratio=data.get("positive_ratio"),
            created_at=datetime.fromisoformat(data["created_at"]) if "created_at" in data else datetime.now(),
            notes=data.get("notes", ""),
            tags=data.get("tags", []),
        )
    
    def _dict_to_document(self, data: Dict[str, Any]) -> Document:
        """将字典转换为Document"""
        return Document(
            id=data["id"],
            backtest_record_id=data["backtest_record_id"],
            filename=data["filename"],
            file_type=data["file_type"],
            content=data.get("content"),
            file_path=data.get("file_path", ""),
            created_at=datetime.fromisoformat(data["created_at"]) if "created_at" in data else datetime.now(),
        )
