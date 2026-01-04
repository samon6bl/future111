"""
Core data structures for the VectorBT Backtest Framework.
"""

from dataclasses import dataclass, field
from typing import Dict, Any, Optional, NamedTuple, List, Tuple
import pandas as pd
import numpy as np


class SignalOutput(NamedTuple):
    """信号输出结构，适配vectorbt"""
    entries: np.ndarray  # bool数组，入场信号
    exits: np.ndarray    # bool数组，出场信号
    factor_values: Optional[np.ndarray] = None  # 因子值（用于RankIC）
    short_entries: Optional[np.ndarray] = None  # 做空入场（可选）
    short_exits: Optional[np.ndarray] = None    # 做空出场（可选）


@dataclass
class SignalMatrixOutput:
    """向量化信号输出结构
    
    存储所有参数组合的信号矩阵，用于向量化回测。
    每列对应一组参数组合的信号序列。
    """
    entries: np.ndarray      # 入场信号矩阵 (n_timestamps, n_params)
    exits: np.ndarray        # 出场信号矩阵 (n_timestamps, n_params)
    factor_values: Optional[np.ndarray] = None  # 因子值矩阵 (n_timestamps, n_params)
    short_entries: Optional[np.ndarray] = None  # 做空入场矩阵
    short_exits: Optional[np.ndarray] = None    # 做空出场矩阵
    param_list: List[Dict[str, Any]] = field(default_factory=list)
    errors: List[Tuple[int, Dict[str, Any], str]] = field(default_factory=list)
    
    @property
    def n_timestamps(self) -> int:
        """时间戳数量"""
        return self.entries.shape[0]
    
    @property
    def n_params(self) -> int:
        """参数组合数量"""
        return self.entries.shape[1]
    
    @property
    def has_errors(self) -> bool:
        """是否有错误"""
        return len(self.errors) > 0


@dataclass
class BacktestResult:
    """单次回测结果"""
    params: Dict[str, Any]
    total_return: float
    sharpe_ratio: float
    max_drawdown: float
    win_rate: float
    trade_count: int
    factor_values: Optional[np.ndarray] = None
    returns: Optional[pd.Series] = None
    portfolio: Optional[Any] = None  # 保留原始Portfolio对象
    rank_ic_result: Optional[Any] = None  # RankIC计算结果


@dataclass
class PriceData:
    """价格数据 - 适配vectorbt"""
    close: pd.Series  # 收盘价（必需）
    open: Optional[pd.Series] = None   # 开盘价（用于止损）
    high: Optional[pd.Series] = None   # 最高价（用于止损）
    low: Optional[pd.Series] = None    # 最低价（用于止损）
    volume: Optional[pd.Series] = None # 成交量
    
    @classmethod
    def from_dataframe(cls, df: pd.DataFrame) -> 'PriceData':
        """从DataFrame创建，自动识别列名"""
        col_map = {c.lower(): c for c in df.columns}
        
        # close是必需的
        close_col = col_map.get('close')
        if close_col is None:
            # 如果没有close列，使用第一列
            close_col = df.columns[0]
        
        return cls(
            close=df[close_col],
            open=df[col_map['open']] if 'open' in col_map else None,
            high=df[col_map['high']] if 'high' in col_map else None,
            low=df[col_map['low']] if 'low' in col_map else None,
            volume=df[col_map['volume']] if 'volume' in col_map else None,
        )
    
    @property
    def timestamps(self) -> pd.DatetimeIndex:
        """返回时间戳索引"""
        return self.close.index


@dataclass 
class BacktestTask:
    """回测任务"""
    task_id: int
    params: Dict[str, Any]
    status: str = "pending"  # pending, running, completed, failed
    error: Optional[str] = None
