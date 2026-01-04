"""
Factor Manager for the Factor Management System.

提供因子的业务逻辑操作，包括CRUD、重名验证等。
"""

from __future__ import annotations

import os
from typing import List, Optional, Any

from factor_management.models.entities import Factor, FactorStatus
from factor_management.storage.database import DatabaseManager
from factor_management.storage.repositories import (
    FactorRepository,
    BacktestRecordRepository,
    DocumentRepository,
)


class DuplicateFactorNameError(Exception):
    """因子名称重复错误"""
    pass


class FactorNotFoundError(Exception):
    """因子不存在错误"""
    pass


class InvalidFactorDataError(Exception):
    """因子数据不合法错误"""
    pass


class FactorManager:
    """
    因子管理器
    
    实现IFactorManager接口，提供因子的业务逻辑操作。
    
    Attributes:
        db: 数据库管理器
        factor_repo: 因子仓库
        record_repo: 回测记录仓库
        doc_repo: 文档仓库
        storage_path: 文档存储路径（用于级联删除时清理文件）
    """
    
    def __init__(self, db_manager: DatabaseManager, storage_path: Optional[str] = None):
        """
        初始化因子管理器
        
        Args:
            db_manager: 数据库管理器
            storage_path: 文档存储路径（可选，用于级联删除时清理文件）
        """
        self.db = db_manager
        self.factor_repo = FactorRepository(db_manager)
        self.record_repo = BacktestRecordRepository(db_manager)
        self.doc_repo = DocumentRepository(db_manager)
        self.storage_path = storage_path or os.path.join(os.getcwd(), "documents")
    
    def create_factor(
        self,
        name: str,
        description: str = "",
        category_id: Optional[str] = None,
        formula: Optional[str] = None,
        parameters: Optional[dict] = None,
        data_requirements: Optional[List[str]] = None,
        status: FactorStatus = FactorStatus.DRAFT,
        metadata: Optional[dict] = None,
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
            
        Raises:
            DuplicateFactorNameError: 因子名称已存在
            InvalidFactorDataError: 因子数据不合法
        """
        # Validate name
        if not name or not name.strip():
            raise InvalidFactorDataError("Factor name cannot be empty")
        
        # Check for duplicate name
        if self.factor_repo.name_exists(name):
            raise DuplicateFactorNameError(f"Factor with name '{name}' already exists")
        
        # Create factor entity
        factor = Factor(
            name=name.strip(),
            description=description,
            category_id=category_id,
            formula=formula,
            parameters=parameters or {},
            data_requirements=data_requirements or [],
            status=status,
            metadata=metadata or {},
        )
        
        # Persist and return
        return self.factor_repo.create(factor)
    
    def get_factor(self, factor_id: str) -> Optional[Factor]:
        """
        获取因子
        
        Args:
            factor_id: 因子ID
            
        Returns:
            Optional[Factor]: 因子对象，不存在返回None
        """
        return self.factor_repo.get(factor_id)
    
    def get_factor_by_name(self, name: str) -> Optional[Factor]:
        """
        按名称获取因子
        
        Args:
            name: 因子名称
            
        Returns:
            Optional[Factor]: 因子对象，不存在返回None
        """
        return self.factor_repo.get_by_name(name)
    
    def update_factor(
        self,
        factor_id: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
        category_id: Optional[str] = None,
        formula: Optional[str] = None,
        parameters: Optional[dict] = None,
        data_requirements: Optional[List[str]] = None,
        status: Optional[FactorStatus] = None,
        metadata: Optional[dict] = None,
    ) -> Factor:
        """
        更新因子
        
        更新因子元数据，不影响关联的回测记录。
        
        Args:
            factor_id: 因子ID
            name: 新名称（可选）
            description: 新描述（可选）
            category_id: 新分类ID（可选）
            formula: 新公式（可选）
            parameters: 新参数（可选）
            data_requirements: 新数据需求（可选）
            status: 新状态（可选）
            metadata: 新元数据（可选）
            
        Returns:
            Factor: 更新后的因子
            
        Raises:
            FactorNotFoundError: 因子不存在
            DuplicateFactorNameError: 新名称已被其他因子使用
            InvalidFactorDataError: 因子数据不合法
        """
        # Get existing factor
        factor = self.factor_repo.get(factor_id)
        if factor is None:
            raise FactorNotFoundError(f"Factor with ID '{factor_id}' not found")
        
        # Update name if provided
        if name is not None:
            if not name.strip():
                raise InvalidFactorDataError("Factor name cannot be empty")
            # Check for duplicate name (excluding current factor)
            if self.factor_repo.name_exists(name, exclude_id=factor_id):
                raise DuplicateFactorNameError(f"Factor with name '{name}' already exists")
            factor.name = name.strip()
        
        # Update other fields if provided
        if description is not None:
            factor.description = description
        if category_id is not None:
            factor.category_id = category_id
        if formula is not None:
            factor.formula = formula
        if parameters is not None:
            factor.parameters = parameters
        if data_requirements is not None:
            factor.data_requirements = data_requirements
        if status is not None:
            factor.status = status
        if metadata is not None:
            factor.metadata = metadata
        
        # Persist and return
        return self.factor_repo.update(factor)
    
    def delete_factor(self, factor_id: str) -> bool:
        """
        删除因子
        
        删除因子及其所有关联的回测记录和文档（通过数据库级联删除）。
        同时清理文件系统中的文档文件。
        
        Args:
            factor_id: 因子ID
            
        Returns:
            bool: 是否删除成功
            
        Raises:
            FactorNotFoundError: 因子不存在
        """
        # Check if factor exists
        if not self.factor_repo.exists(factor_id):
            raise FactorNotFoundError(f"Factor with ID '{factor_id}' not found")
        
        # Get all backtest records for this factor to clean up document files
        records = self.record_repo.get_by_factor(factor_id)
        
        # Collect all document file paths for cleanup
        file_paths_to_delete = []
        for record in records:
            documents = self.doc_repo.get_by_backtest_record(record.id)
            for doc in documents:
                if doc.file_path:
                    file_paths_to_delete.append(doc.file_path)
        
        # Delete factor (cascade will handle backtest records and documents in DB)
        result = self.factor_repo.delete(factor_id)
        
        # Clean up document files from file system
        if result:
            for file_path in file_paths_to_delete:
                try:
                    if os.path.exists(file_path):
                        os.remove(file_path)
                        # Try to remove parent directory if empty
                        parent_dir = os.path.dirname(file_path)
                        if os.path.isdir(parent_dir) and not os.listdir(parent_dir):
                            os.rmdir(parent_dir)
                except Exception:
                    pass  # Ignore file deletion errors
        
        return result
    
    def list_factors(self, category_id: Optional[str] = None) -> List[Factor]:
        """
        列出因子
        
        Args:
            category_id: 分类ID（可选，用于过滤）
            
        Returns:
            List[Factor]: 因子列表
        """
        return self.factor_repo.list(category_id)
    
    def search_factors(self, query: str) -> List[Factor]:
        """
        搜索因子
        
        按名称和描述进行模糊搜索。
        
        Args:
            query: 搜索关键词
            
        Returns:
            List[Factor]: 匹配的因子列表
        """
        return self.factor_repo.search(query)
    
    def factor_exists(self, factor_id: str) -> bool:
        """
        检查因子是否存在
        
        Args:
            factor_id: 因子ID
            
        Returns:
            bool: 是否存在
        """
        return self.factor_repo.exists(factor_id)
    
    def get_backtest_record_count(self, factor_id: str) -> int:
        """
        获取因子的回测记录数量
        
        Args:
            factor_id: 因子ID
            
        Returns:
            int: 回测记录数量
        """
        return self.record_repo.count_by_factor(factor_id)

