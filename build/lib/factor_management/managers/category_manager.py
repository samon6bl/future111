"""
Category Manager for the Factor Management System.

提供分类的业务逻辑操作，包括层级管理、因子迁移等。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from factor_management.models.entities import Category
from factor_management.storage.database import DatabaseManager
from factor_management.storage.repositories import (
    CategoryRepository,
    FactorRepository,
)


class CategoryNotFoundError(Exception):
    """分类不存在错误"""
    pass


class DuplicateCategoryNameError(Exception):
    """同级分类名称重复错误"""
    pass


class CategoryHasChildrenError(Exception):
    """分类有子分类错误"""
    pass


class InvalidCategoryDataError(Exception):
    """分类数据不合法错误"""
    pass


class CategoryManager:
    """
    分类管理器
    
    实现ICategoryManager接口，提供分类的业务逻辑操作。
    
    Attributes:
        db: 数据库管理器
        category_repo: 分类仓库
        factor_repo: 因子仓库
    """
    
    def __init__(self, db_manager: DatabaseManager):
        """
        初始化分类管理器
        
        Args:
            db_manager: 数据库管理器
        """
        self.db = db_manager
        self.category_repo = CategoryRepository(db_manager)
        self.factor_repo = FactorRepository(db_manager)
    
    def create_category(
        self,
        name: str,
        description: str = "",
        parent_id: Optional[str] = None,
    ) -> Category:
        """
        创建分类
        
        Args:
            name: 分类名称
            description: 分类描述
            parent_id: 父分类ID（None表示顶级分类）
            
        Returns:
            Category: 创建的分类
            
        Raises:
            DuplicateCategoryNameError: 同级分类名称已存在
            CategoryNotFoundError: 父分类不存在
            InvalidCategoryDataError: 分类数据不合法
        """
        # Validate name
        if not name or not name.strip():
            raise InvalidCategoryDataError("Category name cannot be empty")
        
        # Validate parent exists if provided
        if parent_id is not None:
            if not self.category_repo.exists(parent_id):
                raise CategoryNotFoundError(f"Parent category with ID '{parent_id}' not found")
        
        # Check for duplicate name at same level
        if self.category_repo.name_exists(name, parent_id):
            raise DuplicateCategoryNameError(
                f"Category with name '{name}' already exists at this level"
            )
        
        # Create category entity
        category = Category(
            name=name.strip(),
            description=description,
            parent_id=parent_id,
        )
        
        # Persist and return
        return self.category_repo.create(category)
    
    def get_category(self, category_id: str) -> Optional[Category]:
        """
        获取分类
        
        Args:
            category_id: 分类ID
            
        Returns:
            Optional[Category]: 分类对象，不存在返回None
        """
        return self.category_repo.get(category_id)
    
    def update_category(
        self,
        category_id: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
        parent_id: Optional[str] = None,
    ) -> Category:
        """
        更新分类
        
        Args:
            category_id: 分类ID
            name: 新名称（可选）
            description: 新描述（可选）
            parent_id: 新父分类ID（可选）
            
        Returns:
            Category: 更新后的分类
            
        Raises:
            CategoryNotFoundError: 分类不存在
            DuplicateCategoryNameError: 新名称在同级已存在
            InvalidCategoryDataError: 分类数据不合法
        """
        # Get existing category
        category = self.category_repo.get(category_id)
        if category is None:
            raise CategoryNotFoundError(f"Category with ID '{category_id}' not found")
        
        # Don't allow updating the uncategorized category
        if category_id == Category.UNCATEGORIZED_ID:
            raise InvalidCategoryDataError("Cannot modify the Uncategorized category")
        
        # Determine the effective parent_id for name uniqueness check
        effective_parent_id = parent_id if parent_id is not None else category.parent_id
        
        # Update name if provided
        if name is not None:
            if not name.strip():
                raise InvalidCategoryDataError("Category name cannot be empty")
            # Check for duplicate name (excluding current category)
            if self.category_repo.name_exists(name, effective_parent_id, exclude_id=category_id):
                raise DuplicateCategoryNameError(
                    f"Category with name '{name}' already exists at this level"
                )
            category.name = name.strip()
        
        # Update other fields if provided
        if description is not None:
            category.description = description
        if parent_id is not None:
            # Validate parent exists
            if parent_id and not self.category_repo.exists(parent_id):
                raise CategoryNotFoundError(f"Parent category with ID '{parent_id}' not found")
            category.parent_id = parent_id
        
        # Persist and return
        return self.category_repo.update(category)
    
    def delete_category(self, category_id: str) -> bool:
        """
        删除分类
        
        删除分类时，将该分类下的所有因子移至"未分类"分类。
        
        Args:
            category_id: 分类ID
            
        Returns:
            bool: 是否删除成功
            
        Raises:
            CategoryNotFoundError: 分类不存在
            InvalidCategoryDataError: 不能删除未分类分类
            CategoryHasChildrenError: 分类有子分类
        """
        # Check if category exists
        if not self.category_repo.exists(category_id):
            raise CategoryNotFoundError(f"Category with ID '{category_id}' not found")
        
        # Don't allow deleting the uncategorized category
        if category_id == Category.UNCATEGORIZED_ID:
            raise InvalidCategoryDataError("Cannot delete the Uncategorized category")
        
        # Check for child categories
        children = self.category_repo.get_subcategories(category_id)
        if children:
            raise CategoryHasChildrenError(
                f"Category has {len(children)} child categories. Delete them first."
            )
        
        # Move factors to uncategorized
        self.factor_repo.update_category(category_id, Category.UNCATEGORIZED_ID)
        
        # Delete category
        return self.category_repo.delete(category_id)
    
    def get_subcategories(self, parent_id: Optional[str] = None) -> List[Category]:
        """
        获取子分类
        
        Args:
            parent_id: 父分类ID（None表示获取顶级分类）
            
        Returns:
            List[Category]: 子分类列表
        """
        return self.category_repo.get_subcategories(parent_id)
    
    def get_category_tree(self) -> Dict[str, Any]:
        """
        获取分类树
        
        Returns:
            Dict[str, Any]: 分类树结构
        """
        return self.category_repo.get_category_tree()
    
    def get_all_descendant_ids(self, category_id: str) -> List[str]:
        """
        获取所有后代分类ID
        
        Args:
            category_id: 分类ID
            
        Returns:
            List[str]: 所有后代分类ID列表
        """
        return self.category_repo.get_all_descendant_ids(category_id)
    
    def list_factors_in_category(
        self,
        category_id: str,
        include_subcategories: bool = True,
    ) -> List:
        """
        列出分类下的因子
        
        Args:
            category_id: 分类ID
            include_subcategories: 是否包含子分类中的因子
            
        Returns:
            List[Factor]: 因子列表
        """
        if include_subcategories:
            # Get all category IDs (current + descendants)
            category_ids = [category_id] + self.get_all_descendant_ids(category_id)
            
            # Collect factors from all categories
            factors = []
            for cat_id in category_ids:
                factors.extend(self.factor_repo.list(cat_id))
            return factors
        else:
            return self.factor_repo.list(category_id)
    
    def category_exists(self, category_id: str) -> bool:
        """
        检查分类是否存在
        
        Args:
            category_id: 分类ID
            
        Returns:
            bool: 是否存在
        """
        return self.category_repo.exists(category_id)

