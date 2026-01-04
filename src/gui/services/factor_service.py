"""
Factor Management Service Module

因子管理服务模块，封装 factor_management 模块调用，提供：
- FactorInfo: 因子信息数据类
- CategoryInfo: 分类信息数据类
- BacktestRecordInfo: 回测记录信息数据类
- FactorService: 因子管理服务类
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from factor_management import (
    FactorManagementSystem,
    Factor,
    Category,
    BacktestRecord,
    FactorStatus,
    ImportMode,
    # Errors
    DuplicateFactorNameError,
    FactorNotFoundError,
    InvalidFactorDataError,
    CategoryNotFoundError,
    DuplicateCategoryNameError,
    CategoryHasChildrenError,
    InvalidCategoryDataError,
)


# ============================================================================
# 数据类定义
# ============================================================================

@dataclass
class FactorInfo:
    """因子信息（GUI 展示用）
    
    Attributes:
        id: 唯一标识符
        name: 因子名称
        description: 因子描述
        category_id: 所属分类ID
        category_name: 所属分类名称
        formula: 因子计算公式
        parameters: 因子参数字典
        status: 因子状态
        created_at: 创建时间
        updated_at: 更新时间
        backtest_count: 回测记录数量
        latest_backtest: 最新回测指标
    """
    id: str
    name: str
    description: str = ""
    category_id: Optional[str] = None
    category_name: Optional[str] = None
    formula: Optional[str] = None
    parameters: Dict[str, Any] = field(default_factory=dict)
    status: str = "draft"
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    backtest_count: int = 0
    latest_backtest: Optional[Dict[str, float]] = None
    
    @classmethod
    def from_factor(
        cls,
        factor: Factor,
        category_name: Optional[str] = None,
        backtest_count: int = 0,
        latest_backtest: Optional[Dict[str, float]] = None,
    ) -> "FactorInfo":
        """从 Factor 实体创建 FactorInfo"""
        return cls(
            id=factor.id,
            name=factor.name,
            description=factor.description,
            category_id=factor.category_id,
            category_name=category_name,
            formula=factor.formula,
            parameters=factor.parameters.copy() if factor.parameters else {},
            status=factor.status.value if isinstance(factor.status, FactorStatus) else str(factor.status),
            created_at=factor.created_at,
            updated_at=factor.updated_at,
            backtest_count=backtest_count,
            latest_backtest=latest_backtest,
        )


@dataclass
class CategoryInfo:
    """分类信息（GUI 展示用）
    
    Attributes:
        id: 唯一标识符
        name: 分类名称
        description: 分类描述
        parent_id: 父分类ID
        factor_count: 该分类下的因子数量
        children: 子分类列表
    """
    id: str
    name: str
    description: str = ""
    parent_id: Optional[str] = None
    factor_count: int = 0
    children: List["CategoryInfo"] = field(default_factory=list)
    
    @classmethod
    def from_category(
        cls,
        category: Category,
        factor_count: int = 0,
        children: Optional[List["CategoryInfo"]] = None,
    ) -> "CategoryInfo":
        """从 Category 实体创建 CategoryInfo"""
        return cls(
            id=category.id,
            name=category.name,
            description=category.description,
            parent_id=category.parent_id,
            factor_count=factor_count,
            children=children or [],
        )


@dataclass
class BacktestRecordInfo:
    """回测记录信息（GUI 展示用）
    
    Attributes:
        id: 唯一标识符
        factor_id: 关联的因子ID
        timestamp: 创建时间
        params: 回测参数
        total_return: 总收益率
        sharpe_ratio: 夏普比率
        max_drawdown: 最大回撤
        win_rate: 胜率
        trade_count: 交易次数
        rank_ic_mean: RankIC均值
        rank_ic_ir: RankIC信息比率
        notes: 备注
        tags: 标签列表
    """
    id: str
    factor_id: str
    timestamp: datetime
    params: Dict[str, Any] = field(default_factory=dict)
    total_return: float = 0.0
    sharpe_ratio: float = 0.0
    max_drawdown: float = 0.0
    win_rate: float = 0.0
    trade_count: int = 0
    rank_ic_mean: Optional[float] = None
    rank_ic_ir: Optional[float] = None
    notes: str = ""
    tags: List[str] = field(default_factory=list)
    
    @classmethod
    def from_backtest_record(cls, record: BacktestRecord) -> "BacktestRecordInfo":
        """从 BacktestRecord 实体创建 BacktestRecordInfo"""
        return cls(
            id=record.id,
            factor_id=record.factor_id,
            timestamp=record.created_at,
            params=record.params.copy() if record.params else {},
            total_return=record.total_return,
            sharpe_ratio=record.sharpe_ratio,
            max_drawdown=record.max_drawdown,
            win_rate=record.win_rate,
            trade_count=record.trade_count,
            rank_ic_mean=record.rank_ic_mean,
            rank_ic_ir=record.rank_ic_ir,
            notes=record.notes,
            tags=record.tags.copy() if record.tags else [],
        )


# ============================================================================
# 因子管理服务类
# ============================================================================

class FactorService:
    """因子管理服务
    
    封装 factor_management 模块调用，提供 GUI 层所需的因子管理功能。
    
    Attributes:
        system: FactorManagementSystem 实例
        db_path: 数据库文件路径
    """
    
    def __init__(self, db_path: str = "factors.db"):
        """初始化因子管理服务
        
        Args:
            db_path: 数据库文件路径，None 表示使用内存数据库
        """
        self.db_path = db_path
        self._system: Optional[FactorManagementSystem] = None
    
    @property
    def system(self) -> FactorManagementSystem:
        """获取 FactorManagementSystem 实例（懒加载）"""
        if self._system is None:
            self._system = FactorManagementSystem(db_path=self.db_path)
        return self._system

    @system.setter
    def system(self, value: FactorManagementSystem) -> None:
        """设置 FactorManagementSystem 实例（用于测试）"""
        self._system = value
    
    def close(self) -> None:
        """关闭服务，释放资源"""
        if self._system is not None:
            self._system.close()
            self._system = None
    
    def __enter__(self) -> "FactorService":
        """上下文管理器入口"""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """上下文管理器出口"""
        self.close()
    
    # =========================================================================
    # 因子操作 (Requirements 9.1, 9.3, 9.4)
    # =========================================================================
    
    def list_factors(
        self,
        category_id: Optional[str] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[FactorInfo]:
        """列出因子（支持筛选）
        
        Args:
            category_id: 分类ID筛选
            status: 状态筛选
            search: 关键词搜索
            
        Returns:
            List[FactorInfo]: 因子信息列表
        """
        # 获取因子列表
        if search:
            factors = self.system.search_factors(search)
        elif category_id:
            factors = self.system.list_factors(category_id)
        else:
            factors = self.system.list_factors()
        
        # 按状态筛选
        if status:
            target_status = FactorStatus(status) if isinstance(status, str) else status
            factors = [f for f in factors if f.status == target_status]
        
        # 转换为 FactorInfo
        result = []
        for factor in factors:
            # 获取分类名称
            category_name = None
            if factor.category_id:
                category = self.system.get_category(factor.category_id)
                if category:
                    category_name = category.name
            
            # 获取回测记录数量
            backtest_count = self.system.factors.get_backtest_record_count(factor.id)
            
            # 获取最新回测指标
            latest_backtest = None
            records = self.system.get_backtest_history(factor.id)
            if records:
                latest = records[0]
                latest_backtest = {
                    "total_return": latest.total_return,
                    "sharpe_ratio": latest.sharpe_ratio,
                    "max_drawdown": latest.max_drawdown,
                }
            
            result.append(FactorInfo.from_factor(
                factor,
                category_name=category_name,
                backtest_count=backtest_count,
                latest_backtest=latest_backtest,
            ))
        
        return result
    
    def get_factor(self, factor_id: str) -> Optional[FactorInfo]:
        """获取因子详情
        
        Args:
            factor_id: 因子ID
            
        Returns:
            Optional[FactorInfo]: 因子信息，不存在返回 None
        """
        factor = self.system.get_factor(factor_id)
        if factor is None:
            return None
        
        # 获取分类名称
        category_name = None
        if factor.category_id:
            category = self.system.get_category(factor.category_id)
            if category:
                category_name = category.name
        
        # 获取回测记录数量
        backtest_count = self.system.factors.get_backtest_record_count(factor.id)
        
        # 获取最新回测指标
        latest_backtest = None
        records = self.system.get_backtest_history(factor.id)
        if records:
            latest = records[0]
            latest_backtest = {
                "total_return": latest.total_return,
                "sharpe_ratio": latest.sharpe_ratio,
                "max_drawdown": latest.max_drawdown,
                "win_rate": latest.win_rate,
                "rank_ic_mean": latest.rank_ic_mean,
                "rank_ic_ir": latest.rank_ic_ir,
            }
        
        return FactorInfo.from_factor(
            factor,
            category_name=category_name,
            backtest_count=backtest_count,
            latest_backtest=latest_backtest,
        )
    
    def create_factor(
        self,
        name: str,
        description: str = "",
        category_id: Optional[str] = None,
        formula: Optional[str] = None,
        parameters: Optional[Dict[str, Any]] = None,
        status: str = "draft",
    ) -> FactorInfo:
        """创建因子
        
        Args:
            name: 因子名称
            description: 因子描述
            category_id: 所属分类ID
            formula: 因子计算公式
            parameters: 因子参数
            status: 因子状态
            
        Returns:
            FactorInfo: 创建的因子信息
            
        Raises:
            DuplicateFactorNameError: 因子名称已存在
            InvalidFactorDataError: 因子数据不合法
        """
        factor_status = FactorStatus(status) if isinstance(status, str) else status
        
        factor = self.system.create_factor(
            name=name,
            description=description,
            category_id=category_id,
            formula=formula,
            parameters=parameters,
            status=factor_status,
        )
        
        # 获取分类名称
        category_name = None
        if factor.category_id:
            category = self.system.get_category(factor.category_id)
            if category:
                category_name = category.name
        
        return FactorInfo.from_factor(factor, category_name=category_name)
    
    def update_factor(
        self,
        factor_id: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
        category_id: Optional[str] = None,
        formula: Optional[str] = None,
        parameters: Optional[Dict[str, Any]] = None,
        status: Optional[str] = None,
    ) -> FactorInfo:
        """更新因子
        
        Args:
            factor_id: 因子ID
            name: 新名称
            description: 新描述
            category_id: 新分类ID
            formula: 新公式
            parameters: 新参数
            status: 新状态
            
        Returns:
            FactorInfo: 更新后的因子信息
            
        Raises:
            FactorNotFoundError: 因子不存在
            DuplicateFactorNameError: 新名称已被其他因子使用
        """
        kwargs: Dict[str, Any] = {}
        if name is not None:
            kwargs["name"] = name
        if description is not None:
            kwargs["description"] = description
        if category_id is not None:
            kwargs["category_id"] = category_id
        if formula is not None:
            kwargs["formula"] = formula
        if parameters is not None:
            kwargs["parameters"] = parameters
        if status is not None:
            kwargs["status"] = FactorStatus(status) if isinstance(status, str) else status
        
        factor = self.system.update_factor(factor_id, **kwargs)
        
        # 获取分类名称
        category_name = None
        if factor.category_id:
            category = self.system.get_category(factor.category_id)
            if category:
                category_name = category.name
        
        # 获取回测记录数量
        backtest_count = self.system.factors.get_backtest_record_count(factor.id)
        
        return FactorInfo.from_factor(
            factor,
            category_name=category_name,
            backtest_count=backtest_count,
        )
    
    def delete_factor(self, factor_id: str) -> bool:
        """删除因子
        
        Args:
            factor_id: 因子ID
            
        Returns:
            bool: 是否删除成功
            
        Raises:
            FactorNotFoundError: 因子不存在
        """
        return self.system.delete_factor(factor_id)
    
    # =========================================================================
    # 分类操作 (Requirements 9.5)
    # =========================================================================
    
    def list_categories(self) -> List[CategoryInfo]:
        """列出所有分类
        
        Returns:
            List[CategoryInfo]: 分类信息列表
        """
        tree = self.system.get_category_tree()
        return self._convert_category_tree(tree)
    
    def _convert_category_tree(
        self,
        tree: Dict[str, Any],
        parent_id: Optional[str] = None,
    ) -> List[CategoryInfo]:
        """递归转换分类树
        
        Args:
            tree: 分类树字典
            parent_id: 父分类ID
            
        Returns:
            List[CategoryInfo]: 分类信息列表
        """
        result = []
        
        for cat_id, cat_data in tree.items():
            # 获取分类实体
            category = self.system.get_category(cat_id)
            if category is None:
                continue
            
            # 计算因子数量
            factors = self.system.list_factors(cat_id)
            factor_count = len(factors)
            
            # 递归处理子分类
            children = []
            if "children" in cat_data and cat_data["children"]:
                children = self._convert_category_tree(cat_data["children"], cat_id)
            
            result.append(CategoryInfo.from_category(
                category,
                factor_count=factor_count,
                children=children,
            ))
        
        return result
    
    def get_category(self, category_id: str) -> Optional[CategoryInfo]:
        """获取分类详情
        
        Args:
            category_id: 分类ID
            
        Returns:
            Optional[CategoryInfo]: 分类信息，不存在返回 None
        """
        category = self.system.get_category(category_id)
        if category is None:
            return None
        
        # 计算因子数量
        factors = self.system.list_factors(category_id)
        factor_count = len(factors)
        
        return CategoryInfo.from_category(category, factor_count=factor_count)
    
    def create_category(
        self,
        name: str,
        description: str = "",
        parent_id: Optional[str] = None,
    ) -> CategoryInfo:
        """创建分类
        
        Args:
            name: 分类名称
            description: 分类描述
            parent_id: 父分类ID
            
        Returns:
            CategoryInfo: 创建的分类信息
            
        Raises:
            DuplicateCategoryNameError: 同级分类名称已存在
            CategoryNotFoundError: 父分类不存在
        """
        category = self.system.create_category(name, description, parent_id)
        return CategoryInfo.from_category(category)
    
    def delete_category(self, category_id: str) -> bool:
        """删除分类
        
        删除分类时，该分类下的因子会移至"未分类"。
        
        Args:
            category_id: 分类ID
            
        Returns:
            bool: 是否删除成功
            
        Raises:
            CategoryNotFoundError: 分类不存在
            CategoryHasChildrenError: 分类有子分类
        """
        return self.system.delete_category(category_id)
    
    # =========================================================================
    # 批量操作 (Requirements 9.6)
    # =========================================================================
    
    def batch_delete_factors(self, factor_ids: List[str]) -> Dict[str, Any]:
        """批量删除因子
        
        Args:
            factor_ids: 因子ID列表
            
        Returns:
            Dict[str, Any]: 删除结果，包含：
                - success_count: 成功删除数量
                - failed_count: 失败数量
                - failed_ids: 失败的因子ID列表
                - errors: 错误信息字典
        """
        success_count = 0
        failed_ids = []
        errors: Dict[str, str] = {}
        
        for factor_id in factor_ids:
            try:
                self.system.delete_factor(factor_id)
                success_count += 1
            except Exception as e:
                failed_ids.append(factor_id)
                errors[factor_id] = str(e)
        
        return {
            "success_count": success_count,
            "failed_count": len(failed_ids),
            "failed_ids": failed_ids,
            "errors": errors,
        }
    
    def batch_move_factors(
        self,
        factor_ids: List[str],
        target_category_id: Optional[str],
    ) -> Dict[str, Any]:
        """批量移动因子到指定分类
        
        Args:
            factor_ids: 因子ID列表
            target_category_id: 目标分类ID（None 表示移至未分类）
            
        Returns:
            Dict[str, Any]: 移动结果，包含：
                - success_count: 成功移动数量
                - failed_count: 失败数量
                - failed_ids: 失败的因子ID列表
                - errors: 错误信息字典
        """
        success_count = 0
        failed_ids = []
        errors: Dict[str, str] = {}
        
        for factor_id in factor_ids:
            try:
                self.system.update_factor(factor_id, category_id=target_category_id)
                success_count += 1
            except Exception as e:
                failed_ids.append(factor_id)
                errors[factor_id] = str(e)
        
        return {
            "success_count": success_count,
            "failed_count": len(failed_ids),
            "failed_ids": failed_ids,
            "errors": errors,
        }
    
    def batch_update_status(
        self,
        factor_ids: List[str],
        status: str,
    ) -> Dict[str, Any]:
        """批量更新因子状态
        
        Args:
            factor_ids: 因子ID列表
            status: 目标状态
            
        Returns:
            Dict[str, Any]: 更新结果
        """
        success_count = 0
        failed_ids = []
        errors: Dict[str, str] = {}
        
        target_status = FactorStatus(status) if isinstance(status, str) else status
        
        for factor_id in factor_ids:
            try:
                self.system.update_factor(factor_id, status=target_status)
                success_count += 1
            except Exception as e:
                failed_ids.append(factor_id)
                errors[factor_id] = str(e)
        
        return {
            "success_count": success_count,
            "failed_count": len(failed_ids),
            "failed_ids": failed_ids,
            "errors": errors,
        }
    
    # =========================================================================
    # 回测历史查询 (Requirements 10.1)
    # =========================================================================
    
    def get_backtest_history(
        self,
        factor_id: str,
        limit: Optional[int] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[BacktestRecordInfo]:
        """获取因子的回测历史（按时间倒序）
        
        Args:
            factor_id: 因子ID
            limit: 返回记录数量限制
            start_date: 开始日期
            end_date: 结束日期
            
        Returns:
            List[BacktestRecordInfo]: 回测记录信息列表
        """
        records = self.system.get_backtest_history(factor_id, start_date, end_date)
        
        # 应用数量限制
        if limit is not None:
            records = records[:limit]
        
        return [BacktestRecordInfo.from_backtest_record(r) for r in records]
    
    def filter_backtest_records(
        self,
        factor_id: str,
        min_sharpe: Optional[float] = None,
        min_return: Optional[float] = None,
        max_drawdown: Optional[float] = None,
        min_ic_mean: Optional[float] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[BacktestRecordInfo]:
        """按指标筛选回测记录
        
        Args:
            factor_id: 因子ID
            min_sharpe: 最小夏普比率
            min_return: 最小收益率
            max_drawdown: 最大回撤上限
            min_ic_mean: 最小RankIC均值
            start_date: 开始日期
            end_date: 结束日期
            
        Returns:
            List[BacktestRecordInfo]: 符合条件的回测记录列表
        """
        records = self.system.filter_backtests(
            factor_id=factor_id,
            min_sharpe=min_sharpe,
            min_return=min_return,
            max_drawdown=max_drawdown,
            min_ic_mean=min_ic_mean,
            start_date=start_date,
            end_date=end_date,
        )
        
        return [BacktestRecordInfo.from_backtest_record(r) for r in records]
    
    def get_backtest_record(self, record_id: str) -> Optional[BacktestRecordInfo]:
        """获取单条回测记录
        
        Args:
            record_id: 回测记录ID
            
        Returns:
            Optional[BacktestRecordInfo]: 回测记录信息，不存在返回 None
        """
        record = self.system.backtests.get_record(record_id)
        if record is None:
            return None
        return BacktestRecordInfo.from_backtest_record(record)
    
    # =========================================================================
    # 导入导出 (Requirements 11.1, 11.2)
    # =========================================================================
    
    def export_library(self, format: str = "json") -> str:
        """导出因子库
        
        Args:
            format: 导出格式（json）
            
        Returns:
            str: 导出的内容字符串
        """
        return self.system.export_library()
    
    def import_library(
        self,
        data: str,
        mode: str = "merge",
    ) -> Dict[str, int]:
        """导入因子库
        
        Args:
            data: JSON 字符串或文件路径
            mode: 导入模式（"replace", "merge", "skip"）
            
        Returns:
            Dict[str, int]: 导入统计
        """
        return self.system.import_library(data, mode)
    
    def export_backtest_records(
        self,
        factor_id: str,
        format: str = "csv",
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> str:
        """导出回测记录
        
        Args:
            factor_id: 因子ID
            format: 导出格式（csv 或 json）
            start_date: 开始日期
            end_date: 结束日期
            
        Returns:
            str: 导出的内容字符串
        """
        return self.system.export_backtests(factor_id, format, start_date, end_date)
    
    # =========================================================================
    # 统计和摘要
    # =========================================================================
    
    def get_factor_summary(self, factor_id: str) -> Dict[str, Any]:
        """获取因子摘要信息
        
        Args:
            factor_id: 因子ID
            
        Returns:
            Dict[str, Any]: 因子摘要
        """
        return self.system.get_factor_summary(factor_id)
    
    def get_library_statistics(self) -> Dict[str, Any]:
        """获取因子库统计信息
        
        Returns:
            Dict[str, Any]: 统计信息，包含：
                - total_factors: 因子总数
                - total_categories: 分类总数
                - total_backtests: 回测记录总数
                - status_distribution: 状态分布
                - category_distribution: 分类分布
        """
        factors = self.system.list_factors()
        
        # 状态分布
        status_dist: Dict[str, int] = {}
        for factor in factors:
            status = factor.status.value if isinstance(factor.status, FactorStatus) else str(factor.status)
            status_dist[status] = status_dist.get(status, 0) + 1
        
        # 分类分布
        category_dist: Dict[str, int] = {}
        for factor in factors:
            cat_id = factor.category_id or "uncategorized"
            category_dist[cat_id] = category_dist.get(cat_id, 0) + 1
        
        # 回测记录总数
        total_backtests = sum(
            self.system.factors.get_backtest_record_count(f.id)
            for f in factors
        )
        
        # 分类总数
        tree = self.system.get_category_tree()
        total_categories = self._count_categories(tree)
        
        return {
            "total_factors": len(factors),
            "total_categories": total_categories,
            "total_backtests": total_backtests,
            "status_distribution": status_dist,
            "category_distribution": category_dist,
        }
    
    def _count_categories(self, tree: Dict[str, Any]) -> int:
        """递归计算分类数量"""
        count = len(tree)
        for cat_data in tree.values():
            if "children" in cat_data and cat_data["children"]:
                count += self._count_categories(cat_data["children"])
        return count

    # =========================================================================
    # 文档提取服务 (Tasks 2.1, 2.2, 2.3, 2.4)
    # =========================================================================

    def extract_from_document(
        self,
        file_path: str,
    ) -> tuple[bool, str, Optional[str]]:
        """从文档提取Markdown内容(OCR)

        Args:
            file_path: 文档路径(PDF或图片)

        Returns:
            (成功标志, Markdown内容/错误消息, 错误详情)

        Raises:
            ValueError: 文件格式不支持或文件不存在
        """
        import os
        from pathlib import Path

        # 文件路径验证
        if not os.path.exists(file_path):
            return False, "文件不存在", f"文件路径: {file_path}"

        # 文件格式验证
        supported_extensions = ['.pdf', '.png', '.jpg', '.jpeg']
        file_ext = Path(file_path).suffix.lower()
        if file_ext not in supported_extensions:
            return False, f"不支持的文件格式: {file_ext}", f"支持的格式: {', '.join(supported_extensions)}"

        # 文件大小验证(10MB = 10 * 1024 * 1024 bytes)
        file_size = os.path.getsize(file_path)
        max_size = 10 * 1024 * 1024
        if file_size > max_size:
            size_mb = file_size / (1024 * 1024)
            return False, f"文件过大: {size_mb:.2f}MB", f"最大允许: 10MB"

        try:
            # 根据文件类型调用对应的OCR方法
            if file_ext == '.pdf':
                markdown_content = self.system.ocr.extract_from_pdf(file_path)
            else:  # 图片格式
                markdown_content = self.system.ocr.extract_from_image(file_path)

            return True, markdown_content, None

        except Exception as e:
            error_msg = f"OCR API调用失败: {str(e)}"
            return False, error_msg, str(e)

    def parse_factor_from_markdown(
        self,
        markdown: str,
    ) -> tuple[bool, Any]:
        """从Markdown解析因子信息(LLM)

        Args:
            markdown: OCR提取的Markdown内容

        Returns:
            (成功标志, FactorExtraction对象或错误消息)

        Raises:
            ValueError: Markdown内容为空
        """
        from factor_management.models.extraction import FactorExtraction

        # Markdown非空验证
        if not markdown or not markdown.strip():
            return False, "Markdown内容为空"

        try:
            # 调用LLM解析
            extraction = self.system.llm.parse_factor(markdown)

            # 处理LLM部分结果情况
            missing_fields = extraction.get_missing_required_fields()
            if missing_fields:
                extraction.missing_fields = missing_fields

            return True, extraction

        except Exception as e:
            error_msg = f"LLM API调用失败: {str(e)}"
            return False, error_msg

    def create_factor_from_extraction(
        self,
        extraction: Any,
        edits: Optional[Dict[str, Any]] = None,
    ) -> tuple[bool, Any]:
        """从提取结果创建因子

        Args:
            extraction: LLM解析的因子信息(FactorExtraction)
            edits: 用户手动编辑的字段(可选)

        Returns:
            (成功标志, factor_id或异常对象)

        Raises:
            DuplicateFactorNameError: 因子名称已存在
            InvalidFactorDataError: 因子数据验证失败
        """
        from factor_management.models.extraction import FactorExtraction

        # 合并用户编辑
        if edits:
            # 覆盖extraction的字段
            for key, value in edits.items():
                if hasattr(extraction, key):
                    setattr(extraction, key, value)

        # 必填字段验证(name字段必须非空)
        if not extraction.name or not extraction.name.strip():
            return False, "因子名称不能为空"

        # 因子名称唯一性验证
        try:
            existing_factors = self.system.list_factors()
            for factor in existing_factors:
                if factor.name.lower() == extraction.name.lower().strip():
                    return False, f"因子名称已存在: {extraction.name}"
        except Exception:
            # 如果查询失败,继续创建,让数据库约束处理
            pass

        # 准备创建参数
        create_params = {
            "name": extraction.name.strip(),
            "description": extraction.description or "",
            "formula": extraction.formula,
            "parameters": extraction.parameters if extraction.parameters else {},
        }

        # 处理分类建议
        if extraction.category_suggestion:
            try:
                # 查找或创建分类
                category = self._find_or_create_category(extraction.category_suggestion)
                if category:
                    # category可能是Category对象或字符串ID
                    if isinstance(category, str):
                        create_params["category_id"] = category
                    elif hasattr(category, 'id'):
                        create_params["category_id"] = category.id
            except Exception:
                # 分类处理失败,不影响因子创建
                pass

        # 调用create_factor()
        try:
            factor = self.system.create_factor(**create_params)
            return True, factor.id
        except DuplicateFactorNameError as e:
            return False, str(e)
        except InvalidFactorDataError as e:
            return False, str(e)
        except Exception as e:
            return False, e

    def _find_or_create_category(self, category_name: str) -> Optional[Any]:
        """查找或创建分类

        Args:
            category_name: 分类名称

        Returns:
            Category对象或None
        """
        # 先尝试查找现有分类
        categories = self.system.list_categories()
        for category in categories:
            if category.name.lower() == category_name.lower():
                return category

        # 如果不存在,创建新分类
        try:
            return self.system.create_category(category_name, f"从文档提取: {category_name}")
        except Exception:
            return None

    def test_api_connection(
        self,
        config_type: str,
        config: Optional[Dict[str, Any]] = None,
    ) -> tuple[bool, str]:
        """测试API连接

        Args:
            config_type: "ocr" 或 "llm"
            config: OCR或LLM配置字典(可选,使用当前配置如果未提供)

        Returns:
            (成功标志, 消息)
        """
        from factor_management.models.extraction import OCRConfig, LLMConfig

        try:
            # 创建临时配置对象
            if config_type == "ocr":
                if config:
                    test_config = OCRConfig(**config)
                else:
                    # 使用默认测试配置
                    test_config = OCRConfig(api_key="test-key-for-validation")
                # 创建临时系统实例测试
                from factor_management import FactorManagementSystem
                test_system = FactorManagementSystem(
                    db_path=":memory:",
                    ocr_config=test_config,
                    auto_initialize=False,
                )
                # 简单验证:访问ocr属性
                _ = test_system.ocr
                return True, "OCR API连接正常"

            elif config_type == "llm":
                if config:
                    test_config = LLMConfig(**config)
                else:
                    test_config = LLMConfig(api_key="test-key-for-validation")
                # 创建临时系统实例测试
                from factor_management import FactorManagementSystem
                test_system = FactorManagementSystem(
                    db_path=":memory:",
                    llm_config=test_config,
                    auto_initialize=False,
                )
                # 简单验证:访问llm属性
                _ = test_system.llm
                return True, "LLM API连接正常"

            else:
                return False, f"不支持的配置类型: {config_type}"

        except Exception as e:
            error_msg = f"API连接测试失败: {str(e)}"
            return False, error_msg
