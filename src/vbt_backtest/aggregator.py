"""
Result Aggregator for the VectorBT Backtest Framework.

汇总回测结果，支持排序筛选和导出功能。
"""

from dataclasses import dataclass
from typing import List, Union
from pathlib import Path
import pandas as pd

from .data import BacktestResult


@dataclass
class ResultAggregator:
    """
    结果聚合器
    
    将回测结果列表转换为DataFrame，支持排序筛选和导出。
    """
    
    def aggregate(self, results: List[BacktestResult]) -> pd.DataFrame:
        """
        将回测结果聚合为DataFrame
        
        Args:
            results: BacktestResult对象列表
            
        Returns:
            pd.DataFrame: 包含所有参数和指标的DataFrame
        """
        if not results:
            return pd.DataFrame()
        
        records = []
        for r in results:
            # 基础指标
            record = {
                **r.params,
                'total_return': r.total_return,
                'sharpe_ratio': r.sharpe_ratio,
                'max_drawdown': r.max_drawdown,
                'win_rate': r.win_rate,
                'trade_count': r.trade_count,
            }
            
            # 添加RankIC指标（如果有）
            if r.rank_ic_result is not None:
                record.update({
                    'rank_ic_mean': r.rank_ic_result.rank_ic_mean,
                    'rank_ic_std': r.rank_ic_result.rank_ic_std,
                    'rank_ic_ir': r.rank_ic_result.rank_ic_ir,
                    'rank_ic_positive_ratio': r.rank_ic_result.positive_ratio,
                })
            
            records.append(record)
        
        return pd.DataFrame(records)
    
    def filter_top(
        self, 
        df: pd.DataFrame, 
        by: str = 'sharpe_ratio', 
        n: int = 10,
        ascending: bool = False
    ) -> pd.DataFrame:
        """
        按指标筛选Top N结果
        
        Args:
            df: 结果DataFrame
            by: 排序依据的列名
            n: 返回的结果数量
            ascending: 是否升序排列（默认降序，取最大值）
            
        Returns:
            pd.DataFrame: 筛选后的DataFrame
        """
        if df.empty:
            return df
        
        if by not in df.columns:
            raise ValueError(f"Column '{by}' not found in DataFrame")
        
        if ascending:
            return df.nsmallest(n, by)
        else:
            return df.nlargest(n, by)
    
    def export(
        self, 
        df: pd.DataFrame, 
        path: Union[str, Path], 
        format: str = 'csv'
    ) -> None:
        """
        导出结果到文件
        
        Args:
            df: 结果DataFrame
            path: 导出文件路径
            format: 文件格式，支持 'csv' 或 'parquet'
            
        Raises:
            ValueError: 不支持的文件格式
        """
        path = Path(path)
        
        # 确保父目录存在
        path.parent.mkdir(parents=True, exist_ok=True)
        
        if format == 'csv':
            df.to_csv(path, index=False)
        elif format == 'parquet':
            df.to_parquet(path, index=False)
        else:
            raise ValueError(f"Unsupported format: {format}. Use 'csv' or 'parquet'.")
