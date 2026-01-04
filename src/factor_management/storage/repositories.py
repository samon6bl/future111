"""
Repository classes for the Factor Management System.

提供因子、分类、回测记录、文档的CRUD操作。
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from factor_management.models.entities import (
    BacktestRecord,
    Category,
    Document,
    Factor,
    FactorStatus,
)
from factor_management.storage.database import DatabaseManager


class FactorRepository:
    """
    因子仓库
    
    提供因子的CRUD操作，处理JSON序列化。
    """
    
    def __init__(self, db_manager: DatabaseManager):
        """
        初始化因子仓库
        
        Args:
            db_manager: 数据库管理器
        """
        self.db = db_manager
    
    def create(self, factor: Factor) -> Factor:
        """
        创建因子
        
        Args:
            factor: 因子对象
            
        Returns:
            Factor: 创建的因子（带ID）
        """
        sql = """
            INSERT INTO factors (
                id, name, description, category_id, formula,
                parameters, data_requirements, status,
                created_at, updated_at, metadata
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (
                factor.id,
                factor.name,
                factor.description,
                factor.category_id,
                factor.formula,
                json.dumps(factor.parameters),
                json.dumps(factor.data_requirements),
                factor.status.value,
                factor.created_at.isoformat(),
                factor.updated_at.isoformat(),
                json.dumps(factor.metadata),
            ))
        return factor
    
    def get(self, factor_id: str) -> Optional[Factor]:
        """
        获取因子
        
        Args:
            factor_id: 因子ID
            
        Returns:
            Optional[Factor]: 因子对象，不存在返回None
        """
        sql = "SELECT * FROM factors WHERE id = ?"
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (factor_id,))
            row = cursor.fetchone()
            if row is None:
                return None
            return self._row_to_factor(row)
    
    def get_by_name(self, name: str) -> Optional[Factor]:
        """
        按名称获取因子
        
        Args:
            name: 因子名称
            
        Returns:
            Optional[Factor]: 因子对象，不存在返回None
        """
        sql = "SELECT * FROM factors WHERE name = ?"
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (name,))
            row = cursor.fetchone()
            if row is None:
                return None
            return self._row_to_factor(row)
    
    def update(self, factor: Factor) -> Factor:
        """
        更新因子
        
        Args:
            factor: 因子对象
            
        Returns:
            Factor: 更新后的因子
        """
        factor.updated_at = datetime.now()
        sql = """
            UPDATE factors SET
                name = ?, description = ?, category_id = ?, formula = ?,
                parameters = ?, data_requirements = ?, status = ?,
                updated_at = ?, metadata = ?
            WHERE id = ?
        """
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (
                factor.name,
                factor.description,
                factor.category_id,
                factor.formula,
                json.dumps(factor.parameters),
                json.dumps(factor.data_requirements),
                factor.status.value,
                factor.updated_at.isoformat(),
                json.dumps(factor.metadata),
                factor.id,
            ))
        return factor
    
    def delete(self, factor_id: str) -> bool:
        """
        删除因子
        
        Args:
            factor_id: 因子ID
            
        Returns:
            bool: 是否删除成功
        """
        sql = "DELETE FROM factors WHERE id = ?"
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (factor_id,))
            return cursor.rowcount > 0
    
    def list(self, category_id: Optional[str] = None) -> List[Factor]:
        """
        列出因子
        
        Args:
            category_id: 分类ID（可选，用于过滤）
            
        Returns:
            List[Factor]: 因子列表
        """
        if category_id is not None:
            sql = "SELECT * FROM factors WHERE category_id = ? ORDER BY created_at DESC"
            params = (category_id,)
        else:
            sql = "SELECT * FROM factors ORDER BY created_at DESC"
            params = ()
        
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, params)
            rows = cursor.fetchall()
            return [self._row_to_factor(row) for row in rows]
    
    def search(self, query: str) -> List[Factor]:
        """
        搜索因子
        
        按名称和描述进行模糊搜索。
        
        Args:
            query: 搜索关键词
            
        Returns:
            List[Factor]: 匹配的因子列表
        """
        sql = """
            SELECT * FROM factors 
            WHERE name LIKE ? OR description LIKE ?
            ORDER BY created_at DESC
        """
        pattern = f"%{query}%"
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (pattern, pattern))
            rows = cursor.fetchall()
            return [self._row_to_factor(row) for row in rows]
    
    def exists(self, factor_id: str) -> bool:
        """
        检查因子是否存在
        
        Args:
            factor_id: 因子ID
            
        Returns:
            bool: 是否存在
        """
        sql = "SELECT 1 FROM factors WHERE id = ?"
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (factor_id,))
            return cursor.fetchone() is not None
    
    def name_exists(self, name: str, exclude_id: Optional[str] = None) -> bool:
        """
        检查因子名称是否已存在
        
        Args:
            name: 因子名称
            exclude_id: 排除的因子ID（用于更新时检查）
            
        Returns:
            bool: 名称是否已存在
        """
        if exclude_id:
            sql = "SELECT 1 FROM factors WHERE name = ? AND id != ?"
            params = (name, exclude_id)
        else:
            sql = "SELECT 1 FROM factors WHERE name = ?"
            params = (name,)
        
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, params)
            return cursor.fetchone() is not None
    
    def update_category(self, old_category_id: str, new_category_id: str) -> int:
        """
        批量更新因子分类
        
        Args:
            old_category_id: 原分类ID
            new_category_id: 新分类ID
            
        Returns:
            int: 更新的因子数量
        """
        sql = "UPDATE factors SET category_id = ? WHERE category_id = ?"
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (new_category_id, old_category_id))
            return cursor.rowcount
    
    def _row_to_factor(self, row) -> Factor:
        """
        将数据库行转换为Factor对象
        
        Args:
            row: 数据库行
            
        Returns:
            Factor: 因子对象
        """
        return Factor(
            id=row["id"],
            name=row["name"],
            description=row["description"] or "",
            category_id=row["category_id"],
            formula=row["formula"],
            parameters=json.loads(row["parameters"]) if row["parameters"] else {},
            data_requirements=json.loads(row["data_requirements"]) if row["data_requirements"] else [],
            status=FactorStatus(row["status"]),
            created_at=datetime.fromisoformat(row["created_at"]) if isinstance(row["created_at"], str) else row["created_at"],
            updated_at=datetime.fromisoformat(row["updated_at"]) if isinstance(row["updated_at"], str) else row["updated_at"],
            metadata=json.loads(row["metadata"]) if row["metadata"] else {},
        )




class CategoryRepository:
    """
    分类仓库
    
    提供分类的CRUD操作，支持层级查询。
    """
    
    def __init__(self, db_manager: DatabaseManager):
        """
        初始化分类仓库
        
        Args:
            db_manager: 数据库管理器
        """
        self.db = db_manager
    
    def create(self, category: Category) -> Category:
        """
        创建分类
        
        Args:
            category: 分类对象
            
        Returns:
            Category: 创建的分类（带ID）
        """
        sql = """
            INSERT INTO categories (id, name, description, parent_id, created_at)
            VALUES (?, ?, ?, ?, ?)
        """
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (
                category.id,
                category.name,
                category.description,
                category.parent_id,
                category.created_at.isoformat(),
            ))
        return category
    
    def get(self, category_id: str) -> Optional[Category]:
        """
        获取分类
        
        Args:
            category_id: 分类ID
            
        Returns:
            Optional[Category]: 分类对象，不存在返回None
        """
        sql = "SELECT * FROM categories WHERE id = ?"
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (category_id,))
            row = cursor.fetchone()
            if row is None:
                return None
            return self._row_to_category(row)
    
    def get_by_name(self, name: str, parent_id: Optional[str] = None) -> Optional[Category]:
        """
        按名称获取分类（在同一父级下）
        
        Args:
            name: 分类名称
            parent_id: 父分类ID
            
        Returns:
            Optional[Category]: 分类对象，不存在返回None
        """
        if parent_id is None:
            sql = "SELECT * FROM categories WHERE name = ? AND parent_id IS NULL"
            params = (name,)
        else:
            sql = "SELECT * FROM categories WHERE name = ? AND parent_id = ?"
            params = (name, parent_id)
        
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, params)
            row = cursor.fetchone()
            if row is None:
                return None
            return self._row_to_category(row)
    
    def update(self, category: Category) -> Category:
        """
        更新分类
        
        Args:
            category: 分类对象
            
        Returns:
            Category: 更新后的分类
        """
        sql = """
            UPDATE categories SET
                name = ?, description = ?, parent_id = ?
            WHERE id = ?
        """
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (
                category.name,
                category.description,
                category.parent_id,
                category.id,
            ))
        return category
    
    def delete(self, category_id: str) -> bool:
        """
        删除分类
        
        Args:
            category_id: 分类ID
            
        Returns:
            bool: 是否删除成功
        """
        # Don't allow deleting the uncategorized category
        if category_id == Category.UNCATEGORIZED_ID:
            return False
        
        sql = "DELETE FROM categories WHERE id = ?"
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (category_id,))
            return cursor.rowcount > 0
    
    def list(self) -> List[Category]:
        """
        列出所有分类
        
        Returns:
            List[Category]: 分类列表
        """
        sql = "SELECT * FROM categories ORDER BY created_at"
        with self.db.get_cursor() as cursor:
            cursor.execute(sql)
            rows = cursor.fetchall()
            return [self._row_to_category(row) for row in rows]
    
    def get_subcategories(self, parent_id: Optional[str] = None) -> List[Category]:
        """
        获取子分类
        
        Args:
            parent_id: 父分类ID（None表示获取顶级分类）
            
        Returns:
            List[Category]: 子分类列表
        """
        if parent_id is None:
            sql = "SELECT * FROM categories WHERE parent_id IS NULL ORDER BY name"
            params = ()
        else:
            sql = "SELECT * FROM categories WHERE parent_id = ? ORDER BY name"
            params = (parent_id,)
        
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, params)
            rows = cursor.fetchall()
            return [self._row_to_category(row) for row in rows]
    
    def get_all_descendant_ids(self, category_id: str) -> List[str]:
        """
        获取所有后代分类ID（递归）
        
        Args:
            category_id: 分类ID
            
        Returns:
            List[str]: 所有后代分类ID列表
        """
        descendants = []
        children = self.get_subcategories(category_id)
        for child in children:
            descendants.append(child.id)
            descendants.extend(self.get_all_descendant_ids(child.id))
        return descendants
    
    def get_category_tree(self) -> Dict[str, Any]:
        """
        获取分类树
        
        Returns:
            Dict[str, Any]: 分类树结构
        """
        def build_tree(parent_id: Optional[str]) -> List[Dict[str, Any]]:
            children = self.get_subcategories(parent_id)
            return [
                {
                    "id": cat.id,
                    "name": cat.name,
                    "description": cat.description,
                    "children": build_tree(cat.id),
                }
                for cat in children
            ]
        
        return {"categories": build_tree(None)}
    
    def exists(self, category_id: str) -> bool:
        """
        检查分类是否存在
        
        Args:
            category_id: 分类ID
            
        Returns:
            bool: 是否存在
        """
        sql = "SELECT 1 FROM categories WHERE id = ?"
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (category_id,))
            return cursor.fetchone() is not None
    
    def name_exists(
        self, 
        name: str, 
        parent_id: Optional[str] = None, 
        exclude_id: Optional[str] = None
    ) -> bool:
        """
        检查分类名称是否已存在（在同一父级下）
        
        Args:
            name: 分类名称
            parent_id: 父分类ID
            exclude_id: 排除的分类ID（用于更新时检查）
            
        Returns:
            bool: 名称是否已存在
        """
        if parent_id is None:
            if exclude_id:
                sql = "SELECT 1 FROM categories WHERE name = ? AND parent_id IS NULL AND id != ?"
                params = (name, exclude_id)
            else:
                sql = "SELECT 1 FROM categories WHERE name = ? AND parent_id IS NULL"
                params = (name,)
        else:
            if exclude_id:
                sql = "SELECT 1 FROM categories WHERE name = ? AND parent_id = ? AND id != ?"
                params = (name, parent_id, exclude_id)
            else:
                sql = "SELECT 1 FROM categories WHERE name = ? AND parent_id = ?"
                params = (name, parent_id)
        
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, params)
            return cursor.fetchone() is not None
    
    def _row_to_category(self, row) -> Category:
        """
        将数据库行转换为Category对象
        
        Args:
            row: 数据库行
            
        Returns:
            Category: 分类对象
        """
        return Category(
            id=row["id"],
            name=row["name"],
            description=row["description"] or "",
            parent_id=row["parent_id"],
            created_at=datetime.fromisoformat(row["created_at"]) if isinstance(row["created_at"], str) else row["created_at"],
        )



class BacktestRecordRepository:
    """
    回测记录仓库
    
    提供回测记录的CRUD操作，支持按日期和指标过滤。
    """
    
    def __init__(self, db_manager: DatabaseManager):
        """
        初始化回测记录仓库
        
        Args:
            db_manager: 数据库管理器
        """
        self.db = db_manager
    
    def create(self, record: BacktestRecord) -> BacktestRecord:
        """
        创建回测记录
        
        Args:
            record: 回测记录对象
            
        Returns:
            BacktestRecord: 创建的回测记录（带ID）
        """
        sql = """
            INSERT INTO backtest_records (
                id, factor_id, params, total_return, sharpe_ratio,
                max_drawdown, win_rate, trade_count, rank_ic_mean,
                rank_ic_std, rank_ic_ir, positive_ratio,
                causal_stability_score, causal_edge_count, alpha_factor_correlation,
                created_at, notes, tags
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (
                record.id,
                record.factor_id,
                json.dumps(record.params),
                record.total_return,
                record.sharpe_ratio,
                record.max_drawdown,
                record.win_rate,
                record.trade_count,
                record.rank_ic_mean,
                record.rank_ic_std,
                record.rank_ic_ir,
                record.positive_ratio,
                record.causal_stability_score,
                record.causal_edge_count,
                record.alpha_factor_correlation,
                record.created_at.isoformat(),
                record.notes,
                json.dumps(record.tags),
            ))
        return record
    
    def get(self, record_id: str) -> Optional[BacktestRecord]:
        """
        获取回测记录
        
        Args:
            record_id: 回测记录ID
            
        Returns:
            Optional[BacktestRecord]: 回测记录对象，不存在返回None
        """
        sql = "SELECT * FROM backtest_records WHERE id = ?"
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (record_id,))
            row = cursor.fetchone()
            if row is None:
                return None
            return self._row_to_record(row)
    
    def update(self, record: BacktestRecord) -> BacktestRecord:
        """
        更新回测记录
        
        Args:
            record: 回测记录对象
            
        Returns:
            BacktestRecord: 更新后的回测记录
        """
        sql = """
            UPDATE backtest_records SET
                params = ?, total_return = ?, sharpe_ratio = ?,
                max_drawdown = ?, win_rate = ?, trade_count = ?,
                rank_ic_mean = ?, rank_ic_std = ?, rank_ic_ir = ?,
                positive_ratio = ?, causal_stability_score = ?,
                causal_edge_count = ?, alpha_factor_correlation = ?,
                notes = ?, tags = ?
            WHERE id = ?
        """
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (
                json.dumps(record.params),
                record.total_return,
                record.sharpe_ratio,
                record.max_drawdown,
                record.win_rate,
                record.trade_count,
                record.rank_ic_mean,
                record.rank_ic_std,
                record.rank_ic_ir,
                record.positive_ratio,
                record.causal_stability_score,
                record.causal_edge_count,
                record.alpha_factor_correlation,
                record.notes,
                json.dumps(record.tags),
                record.id,
            ))
        return record
    
    def delete(self, record_id: str) -> bool:
        """
        删除回测记录
        
        Args:
            record_id: 回测记录ID
            
        Returns:
            bool: 是否删除成功
        """
        sql = "DELETE FROM backtest_records WHERE id = ?"
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (record_id,))
            return cursor.rowcount > 0
    
    def get_by_factor(
        self,
        factor_id: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[BacktestRecord]:
        """
        获取因子的回测记录（按时间戳降序排序）
        
        Args:
            factor_id: 因子ID
            start_date: 开始日期（可选）
            end_date: 结束日期（可选）
            
        Returns:
            List[BacktestRecord]: 回测记录列表（按created_at降序）
        """
        conditions = ["factor_id = ?"]
        params: List[Any] = [factor_id]
        
        if start_date is not None:
            conditions.append("created_at >= ?")
            params.append(start_date.isoformat())
        
        if end_date is not None:
            conditions.append("created_at <= ?")
            params.append(end_date.isoformat())
        
        sql = f"""
            SELECT * FROM backtest_records
            WHERE {' AND '.join(conditions)}
            ORDER BY created_at DESC
        """
        
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, params)
            rows = cursor.fetchall()
            return [self._row_to_record(row) for row in rows]
    
    def filter_by_metrics(
        self,
        factor_id: str,
        min_sharpe: Optional[float] = None,
        max_sharpe: Optional[float] = None,
        min_ic_mean: Optional[float] = None,
        max_ic_mean: Optional[float] = None,
        min_return: Optional[float] = None,
        max_drawdown: Optional[float] = None,
    ) -> List[BacktestRecord]:
        """
        按指标筛选回测记录
        
        Args:
            factor_id: 因子ID
            min_sharpe: 最小夏普比率
            max_sharpe: 最大夏普比率
            min_ic_mean: 最小RankIC均值
            max_ic_mean: 最大RankIC均值
            min_return: 最小收益率
            max_drawdown: 最大回撤上限
            
        Returns:
            List[BacktestRecord]: 符合条件的回测记录列表
        """
        conditions = ["factor_id = ?"]
        params: List[Any] = [factor_id]
        
        if min_sharpe is not None:
            conditions.append("sharpe_ratio >= ?")
            params.append(min_sharpe)
        
        if max_sharpe is not None:
            conditions.append("sharpe_ratio <= ?")
            params.append(max_sharpe)
        
        if min_ic_mean is not None:
            conditions.append("rank_ic_mean >= ?")
            params.append(min_ic_mean)
        
        if max_ic_mean is not None:
            conditions.append("rank_ic_mean <= ?")
            params.append(max_ic_mean)
        
        if min_return is not None:
            conditions.append("total_return >= ?")
            params.append(min_return)
        
        if max_drawdown is not None:
            conditions.append("max_drawdown <= ?")
            params.append(max_drawdown)
        
        sql = f"""
            SELECT * FROM backtest_records
            WHERE {' AND '.join(conditions)}
            ORDER BY created_at DESC
        """
        
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, params)
            rows = cursor.fetchall()
            return [self._row_to_record(row) for row in rows]
    
    def filter_by_causal_metrics(
        self,
        factor_id: str,
        min_stability_score: Optional[float] = None,
        max_stability_score: Optional[float] = None,
        min_edge_count: Optional[int] = None,
        max_edge_count: Optional[int] = None,
        min_alpha_correlation: Optional[float] = None,
        max_alpha_correlation: Optional[float] = None,
    ) -> List[BacktestRecord]:
        """
        按因果分析指标筛选回测记录
        
        Args:
            factor_id: 因子ID
            min_stability_score: 最小因果稳定性得分
            max_stability_score: 最大因果稳定性得分
            min_edge_count: 最小稳定因果边数量
            max_edge_count: 最大稳定因果边数量
            min_alpha_correlation: 最小Alpha因子相关性
            max_alpha_correlation: 最大Alpha因子相关性
            
        Returns:
            List[BacktestRecord]: 符合条件的回测记录列表
        """
        conditions = ["factor_id = ?"]
        params: List[Any] = [factor_id]
        
        if min_stability_score is not None:
            conditions.append("causal_stability_score >= ?")
            params.append(min_stability_score)
        
        if max_stability_score is not None:
            conditions.append("causal_stability_score <= ?")
            params.append(max_stability_score)
        
        if min_edge_count is not None:
            conditions.append("causal_edge_count >= ?")
            params.append(min_edge_count)
        
        if max_edge_count is not None:
            conditions.append("causal_edge_count <= ?")
            params.append(max_edge_count)
        
        if min_alpha_correlation is not None:
            conditions.append("alpha_factor_correlation >= ?")
            params.append(min_alpha_correlation)
        
        if max_alpha_correlation is not None:
            conditions.append("alpha_factor_correlation <= ?")
            params.append(max_alpha_correlation)
        
        sql = f"""
            SELECT * FROM backtest_records
            WHERE {' AND '.join(conditions)}
            ORDER BY created_at DESC
        """
        
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, params)
            rows = cursor.fetchall()
            return [self._row_to_record(row) for row in rows]
    
    def delete_by_factor(self, factor_id: str) -> int:
        """
        删除因子的所有回测记录
        
        Args:
            factor_id: 因子ID
            
        Returns:
            int: 删除的记录数量
        """
        sql = "DELETE FROM backtest_records WHERE factor_id = ?"
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (factor_id,))
            return cursor.rowcount
    
    def count_by_factor(self, factor_id: str) -> int:
        """
        统计因子的回测记录数量
        
        Args:
            factor_id: 因子ID
            
        Returns:
            int: 记录数量
        """
        sql = "SELECT COUNT(*) FROM backtest_records WHERE factor_id = ?"
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (factor_id,))
            return cursor.fetchone()[0]
    
    def _row_to_record(self, row) -> BacktestRecord:
        """
        将数据库行转换为BacktestRecord对象
        
        Args:
            row: 数据库行
            
        Returns:
            BacktestRecord: 回测记录对象
        """
        return BacktestRecord(
            id=row["id"],
            factor_id=row["factor_id"],
            params=json.loads(row["params"]) if row["params"] else {},
            total_return=row["total_return"] or 0.0,
            sharpe_ratio=row["sharpe_ratio"] or 0.0,
            max_drawdown=row["max_drawdown"] or 0.0,
            win_rate=row["win_rate"] or 0.0,
            trade_count=row["trade_count"] or 0,
            rank_ic_mean=row["rank_ic_mean"],
            rank_ic_std=row["rank_ic_std"],
            rank_ic_ir=row["rank_ic_ir"],
            positive_ratio=row["positive_ratio"],
            causal_stability_score=row["causal_stability_score"] if "causal_stability_score" in row.keys() else None,
            causal_edge_count=row["causal_edge_count"] if "causal_edge_count" in row.keys() else None,
            alpha_factor_correlation=row["alpha_factor_correlation"] if "alpha_factor_correlation" in row.keys() else None,
            created_at=datetime.fromisoformat(row["created_at"]) if isinstance(row["created_at"], str) else row["created_at"],
            notes=row["notes"] or "",
            tags=json.loads(row["tags"]) if row["tags"] else [],
        )



class DocumentRepository:
    """
    文档仓库
    
    提供文档的CRUD操作，支持全文搜索。
    """
    
    def __init__(self, db_manager: DatabaseManager):
        """
        初始化文档仓库
        
        Args:
            db_manager: 数据库管理器
        """
        self.db = db_manager
    
    def create(self, document: Document) -> Document:
        """
        创建文档
        
        Args:
            document: 文档对象
            
        Returns:
            Document: 创建的文档（带ID）
        """
        sql = """
            INSERT INTO documents (
                id, backtest_record_id, filename, file_type,
                content, file_path, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (
                document.id,
                document.backtest_record_id,
                document.filename,
                document.file_type,
                document.content,
                document.file_path,
                document.created_at.isoformat(),
            ))
        return document
    
    def get(self, document_id: str) -> Optional[Document]:
        """
        获取文档
        
        Args:
            document_id: 文档ID
            
        Returns:
            Optional[Document]: 文档对象，不存在返回None
        """
        sql = "SELECT * FROM documents WHERE id = ?"
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (document_id,))
            row = cursor.fetchone()
            if row is None:
                return None
            return self._row_to_document(row)
    
    def update(self, document: Document) -> Document:
        """
        更新文档
        
        Args:
            document: 文档对象
            
        Returns:
            Document: 更新后的文档
        """
        sql = """
            UPDATE documents SET
                filename = ?, file_type = ?, content = ?, file_path = ?
            WHERE id = ?
        """
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (
                document.filename,
                document.file_type,
                document.content,
                document.file_path,
                document.id,
            ))
        return document
    
    def delete(self, document_id: str) -> bool:
        """
        删除文档
        
        Args:
            document_id: 文档ID
            
        Returns:
            bool: 是否删除成功
        """
        sql = "DELETE FROM documents WHERE id = ?"
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (document_id,))
            return cursor.rowcount > 0
    
    def get_by_backtest_record(self, backtest_record_id: str) -> List[Document]:
        """
        获取回测记录的所有文档
        
        Args:
            backtest_record_id: 回测记录ID
            
        Returns:
            List[Document]: 文档列表
        """
        sql = """
            SELECT * FROM documents 
            WHERE backtest_record_id = ?
            ORDER BY created_at DESC
        """
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (backtest_record_id,))
            rows = cursor.fetchall()
            return [self._row_to_document(row) for row in rows]
    
    def search_fulltext(self, query: str) -> List[Document]:
        """
        全文搜索文档
        
        使用FTS5进行全文搜索。
        
        Args:
            query: 搜索关键词
            
        Returns:
            List[Document]: 匹配的文档列表
        """
        # Use FTS5 MATCH syntax for full-text search
        sql = """
            SELECT d.* FROM documents d
            INNER JOIN documents_fts fts ON d.rowid = fts.rowid
            WHERE documents_fts MATCH ?
            ORDER BY rank
        """
        with self.db.get_cursor() as cursor:
            try:
                cursor.execute(sql, (query,))
                rows = cursor.fetchall()
                return [self._row_to_document(row) for row in rows]
            except Exception:
                # Fallback to LIKE search if FTS fails
                return self._search_like(query)
    
    def _search_like(self, query: str) -> List[Document]:
        """
        使用LIKE进行模糊搜索（FTS失败时的备选方案）
        
        Args:
            query: 搜索关键词
            
        Returns:
            List[Document]: 匹配的文档列表
        """
        sql = """
            SELECT * FROM documents 
            WHERE content LIKE ?
            ORDER BY created_at DESC
        """
        pattern = f"%{query}%"
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (pattern,))
            rows = cursor.fetchall()
            return [self._row_to_document(row) for row in rows]
    
    def delete_by_backtest_record(self, backtest_record_id: str) -> int:
        """
        删除回测记录的所有文档
        
        Args:
            backtest_record_id: 回测记录ID
            
        Returns:
            int: 删除的文档数量
        """
        sql = "DELETE FROM documents WHERE backtest_record_id = ?"
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (backtest_record_id,))
            return cursor.rowcount
    
    def count_by_backtest_record(self, backtest_record_id: str) -> int:
        """
        统计回测记录的文档数量
        
        Args:
            backtest_record_id: 回测记录ID
            
        Returns:
            int: 文档数量
        """
        sql = "SELECT COUNT(*) FROM documents WHERE backtest_record_id = ?"
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (backtest_record_id,))
            return cursor.fetchone()[0]
    
    def _row_to_document(self, row) -> Document:
        """
        将数据库行转换为Document对象
        
        Args:
            row: 数据库行
            
        Returns:
            Document: 文档对象
        """
        return Document(
            id=row["id"],
            backtest_record_id=row["backtest_record_id"],
            filename=row["filename"],
            file_type=row["file_type"],
            content=row["content"],
            file_path=row["file_path"],
            created_at=datetime.fromisoformat(row["created_at"]) if isinstance(row["created_at"], str) else row["created_at"],
        )
