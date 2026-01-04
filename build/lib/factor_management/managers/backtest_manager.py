"""
Backtest Record Manager for the Factor Management System.

提供回测记录的业务逻辑操作，包括创建、查询、过滤、导出等。
"""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime
from typing import Any, Dict, List, Optional, TYPE_CHECKING

from factor_management.models.entities import BacktestRecord
from factor_management.storage.database import DatabaseManager
from factor_management.storage.repositories import (
    BacktestRecordRepository,
    FactorRepository,
)

if TYPE_CHECKING:
    from vbt_backtest.data import BacktestResult
    from vbt_backtest.causal.models import CausalAnalysisResult


class BacktestRecordNotFoundError(Exception):
    """回测记录不存在错误"""
    pass


class FactorNotFoundError(Exception):
    """因子不存在错误"""
    pass


class InvalidBacktestResultError(Exception):
    """BacktestResult数据不合法错误"""
    pass


class BacktestRecordManager:
    """
    回测记录管理器
    
    实现IBacktestRecordManager接口，提供回测记录的业务逻辑操作。
    
    Attributes:
        db: 数据库管理器
        record_repo: 回测记录仓库
        factor_repo: 因子仓库
    """
    
    def __init__(self, db_manager: DatabaseManager):
        """
        初始化回测记录管理器
        
        Args:
            db_manager: 数据库管理器
        """
        self.db = db_manager
        self.record_repo = BacktestRecordRepository(db_manager)
        self.factor_repo = FactorRepository(db_manager)
    
    def create_record(
        self,
        factor_id: str,
        result: BacktestResult,
        notes: str = "",
        tags: Optional[List[str]] = None,
    ) -> BacktestRecord:
        """
        从BacktestResult创建回测记录
        
        Args:
            factor_id: 因子ID
            result: BacktestResult对象
            notes: 备注
            tags: 标签列表
            
        Returns:
            BacktestRecord: 创建的回测记录
            
        Raises:
            FactorNotFoundError: 因子不存在
            InvalidBacktestResultError: BacktestResult数据不合法
        """
        # Validate factor exists
        if not self.factor_repo.exists(factor_id):
            raise FactorNotFoundError(f"Factor with ID '{factor_id}' not found")
        
        # Create record from BacktestResult
        record = BacktestRecord.from_backtest_result(factor_id, result)
        record.notes = notes
        record.tags = tags or []
        
        # Persist and return
        return self.record_repo.create(record)
    
    def create_record_direct(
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
            
        Raises:
            FactorNotFoundError: 因子不存在
        """
        # Validate factor exists
        if not self.factor_repo.exists(factor_id):
            raise FactorNotFoundError(f"Factor with ID '{factor_id}' not found")
        
        # Create record
        record = BacktestRecord(
            factor_id=factor_id,
            params=params or {},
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
            tags=tags or [],
        )
        
        # Persist and return
        return self.record_repo.create(record)
    
    def get_record(self, record_id: str) -> Optional[BacktestRecord]:
        """
        获取回测记录
        
        Args:
            record_id: 回测记录ID
            
        Returns:
            Optional[BacktestRecord]: 回测记录对象，不存在返回None
        """
        return self.record_repo.get(record_id)
    
    def update_record(
        self,
        record_id: str,
        notes: Optional[str] = None,
        tags: Optional[List[str]] = None,
    ) -> BacktestRecord:
        """
        更新回测记录（仅允许更新备注和标签）
        
        Args:
            record_id: 回测记录ID
            notes: 新备注（可选）
            tags: 新标签列表（可选）
            
        Returns:
            BacktestRecord: 更新后的回测记录
            
        Raises:
            BacktestRecordNotFoundError: 回测记录不存在
        """
        # Get existing record
        record = self.record_repo.get(record_id)
        if record is None:
            raise BacktestRecordNotFoundError(f"Backtest record with ID '{record_id}' not found")
        
        # Update fields if provided
        if notes is not None:
            record.notes = notes
        if tags is not None:
            record.tags = tags
        
        # Persist and return
        return self.record_repo.update(record)
    
    def delete_record(self, record_id: str) -> bool:
        """
        删除回测记录
        
        Args:
            record_id: 回测记录ID
            
        Returns:
            bool: 是否删除成功
            
        Raises:
            BacktestRecordNotFoundError: 回测记录不存在
        """
        # Check if record exists
        if self.record_repo.get(record_id) is None:
            raise BacktestRecordNotFoundError(f"Backtest record with ID '{record_id}' not found")
        
        return self.record_repo.delete(record_id)
    
    def get_records(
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
            List[BacktestRecord]: 回测记录列表
        """
        return self.record_repo.get_by_factor(factor_id, start_date, end_date)
    
    def filter_records(
        self,
        factor_id: str,
        min_sharpe: Optional[float] = None,
        max_sharpe: Optional[float] = None,
        min_ic_mean: Optional[float] = None,
        max_ic_mean: Optional[float] = None,
        min_return: Optional[float] = None,
        max_drawdown: Optional[float] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[BacktestRecord]:
        """
        按指标和日期筛选回测记录
        
        Args:
            factor_id: 因子ID
            min_sharpe: 最小夏普比率
            max_sharpe: 最大夏普比率
            min_ic_mean: 最小RankIC均值
            max_ic_mean: 最大RankIC均值
            min_return: 最小收益率
            max_drawdown: 最大回撤上限
            start_date: 开始日期
            end_date: 结束日期
            
        Returns:
            List[BacktestRecord]: 符合条件的回测记录列表
        """
        # First filter by metrics
        records = self.record_repo.filter_by_metrics(
            factor_id=factor_id,
            min_sharpe=min_sharpe,
            max_sharpe=max_sharpe,
            min_ic_mean=min_ic_mean,
            max_ic_mean=max_ic_mean,
            min_return=min_return,
            max_drawdown=max_drawdown,
        )
        
        # Then filter by date if specified
        if start_date is not None or end_date is not None:
            filtered = []
            for record in records:
                if start_date is not None and record.created_at < start_date:
                    continue
                if end_date is not None and record.created_at > end_date:
                    continue
                filtered.append(record)
            records = filtered
        
        return records
    
    def export_records(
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
            start_date: 开始日期（可选）
            end_date: 结束日期（可选）
            
        Returns:
            str: 导出的内容字符串
            
        Raises:
            ValueError: 不支持的导出格式
        """
        # Get records
        records = self.get_records(factor_id, start_date, end_date)
        
        if format.lower() == "csv":
            return self._export_csv(records)
        elif format.lower() == "json":
            return self._export_json(records)
        else:
            raise ValueError(f"Unsupported export format: {format}")
    
    def _export_csv(self, records: List[BacktestRecord]) -> str:
        """
        导出为CSV格式
        
        Args:
            records: 回测记录列表
            
        Returns:
            str: CSV内容
        """
        output = io.StringIO()
        
        fieldnames = [
            "id", "factor_id", "params", "total_return", "sharpe_ratio",
            "max_drawdown", "win_rate", "trade_count", "rank_ic_mean",
            "rank_ic_std", "rank_ic_ir", "positive_ratio",
            "causal_stability_score", "causal_edge_count", "alpha_factor_correlation",
            "created_at", "notes", "tags",
        ]
        
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        
        for record in records:
            writer.writerow({
                "id": record.id,
                "factor_id": record.factor_id,
                "params": json.dumps(record.params),
                "total_return": record.total_return,
                "sharpe_ratio": record.sharpe_ratio,
                "max_drawdown": record.max_drawdown,
                "win_rate": record.win_rate,
                "trade_count": record.trade_count,
                "rank_ic_mean": record.rank_ic_mean,
                "rank_ic_std": record.rank_ic_std,
                "rank_ic_ir": record.rank_ic_ir,
                "positive_ratio": record.positive_ratio,
                "causal_stability_score": record.causal_stability_score,
                "causal_edge_count": record.causal_edge_count,
                "alpha_factor_correlation": record.alpha_factor_correlation,
                "created_at": record.created_at.isoformat(),
                "notes": record.notes,
                "tags": json.dumps(record.tags),
            })
        
        return output.getvalue()
    
    def _export_json(self, records: List[BacktestRecord]) -> str:
        """
        导出为JSON格式
        
        Args:
            records: 回测记录列表
            
        Returns:
            str: JSON内容
        """
        data = []
        for record in records:
            data.append({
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
                "causal_stability_score": record.causal_stability_score,
                "causal_edge_count": record.causal_edge_count,
                "alpha_factor_correlation": record.alpha_factor_correlation,
                "created_at": record.created_at.isoformat(),
                "notes": record.notes,
                "tags": record.tags,
            })
        
        return json.dumps(data, indent=2)
    
    def count_records(self, factor_id: str) -> int:
        """
        统计因子的回测记录数量
        
        Args:
            factor_id: 因子ID
            
        Returns:
            int: 记录数量
        """
        return self.record_repo.count_by_factor(factor_id)
    
    def create_record_from_causal_result(
        self,
        factor_id: str,
        causal_result: 'CausalAnalysisResult',
        params: Optional[Dict[str, Any]] = None,
        notes: str = "",
        tags: Optional[List[str]] = None,
    ) -> BacktestRecord:
        """
        从CausalAnalysisResult创建回测记录
        
        Args:
            factor_id: 因子ID
            causal_result: CausalAnalysisResult对象
            params: 分析参数（可选）
            notes: 备注
            tags: 标签列表
            
        Returns:
            BacktestRecord: 创建的回测记录
            
        Raises:
            FactorNotFoundError: 因子不存在
        """
        # Validate factor exists
        if not self.factor_repo.exists(factor_id):
            raise FactorNotFoundError(f"Factor with ID '{factor_id}' not found")
        
        # Create record from CausalAnalysisResult
        record = BacktestRecord.from_causal_result(
            factor_id=factor_id,
            causal_result=causal_result,
            params=params,
            notes=notes,
            tags=tags,
        )
        
        # Persist and return
        return self.record_repo.create(record)
    
    def filter_records_by_causal_metrics(
        self,
        factor_id: str,
        min_stability_score: Optional[float] = None,
        max_stability_score: Optional[float] = None,
        min_edge_count: Optional[int] = None,
        max_edge_count: Optional[int] = None,
        min_alpha_correlation: Optional[float] = None,
        max_alpha_correlation: Optional[float] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[BacktestRecord]:
        """
        按因果分析指标和日期筛选回测记录
        
        Args:
            factor_id: 因子ID
            min_stability_score: 最小因果稳定性得分
            max_stability_score: 最大因果稳定性得分
            min_edge_count: 最小稳定因果边数量
            max_edge_count: 最大稳定因果边数量
            min_alpha_correlation: 最小Alpha因子相关性
            max_alpha_correlation: 最大Alpha因子相关性
            start_date: 开始日期
            end_date: 结束日期
            
        Returns:
            List[BacktestRecord]: 符合条件的回测记录列表
        """
        # First filter by causal metrics
        records = self.record_repo.filter_by_causal_metrics(
            factor_id=factor_id,
            min_stability_score=min_stability_score,
            max_stability_score=max_stability_score,
            min_edge_count=min_edge_count,
            max_edge_count=max_edge_count,
            min_alpha_correlation=min_alpha_correlation,
            max_alpha_correlation=max_alpha_correlation,
        )
        
        # Then filter by date if specified
        if start_date is not None or end_date is not None:
            filtered = []
            for record in records:
                if start_date is not None and record.created_at < start_date:
                    continue
                if end_date is not None and record.created_at > end_date:
                    continue
                filtered.append(record)
            records = filtered
        
        return records
    
    def get_causal_analysis_history(
        self,
        factor_id: str,
        limit: Optional[int] = None,
    ) -> List[BacktestRecord]:
        """
        获取因子的因果分析历史记录
        
        仅返回包含因果分析指标的回测记录。
        
        Args:
            factor_id: 因子ID
            limit: 返回记录数量限制（可选）
            
        Returns:
            List[BacktestRecord]: 因果分析历史记录列表（按时间降序）
        """
        # Get all records with causal metrics
        records = self.record_repo.filter_by_causal_metrics(
            factor_id=factor_id,
            min_stability_score=0.0,  # Any non-null stability score
        )
        
        # Also include records with edge count
        records_with_edges = self.record_repo.filter_by_causal_metrics(
            factor_id=factor_id,
            min_edge_count=0,  # Any non-null edge count
        )
        
        # Merge and deduplicate
        seen_ids = set()
        merged = []
        for record in records + records_with_edges:
            if record.id not in seen_ids:
                seen_ids.add(record.id)
                merged.append(record)
        
        # Sort by created_at descending
        merged.sort(key=lambda r: r.created_at, reverse=True)
        
        # Apply limit
        if limit is not None:
            merged = merged[:limit]
        
        return merged

