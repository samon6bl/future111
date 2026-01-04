"""
RankIC Calculator for factor evaluation.

计算因子值与未来收益的Spearman秩相关系数，用于评估因子预测能力。
"""

from dataclasses import dataclass
from typing import Optional
import numpy as np
import pandas as pd
from scipy import stats


@dataclass
class RankICResult:
    """RankIC计算结果"""
    rank_ic_mean: float  # RankIC均值
    rank_ic_std: float   # RankIC标准差
    rank_ic_ir: float    # 信息比率 = mean / std
    rank_ic_series: pd.Series  # RankIC时间序列
    positive_ratio: float  # RankIC为正的比例


@dataclass
class RankICCalculator:
    """
    RankIC计算器
    
    计算因子值与未来收益的Spearman秩相关系数，支持滚动计算。
    
    Attributes:
        forward_periods: 未来收益计算周期，默认为1
        rolling_window: 滚动计算窗口大小，默认为20
    """
    forward_periods: int = 1
    rolling_window: int = 20
    
    def calculate(
        self,
        factor_values: np.ndarray,
        returns: pd.Series,
        timestamps: Optional[pd.DatetimeIndex] = None
    ) -> RankICResult:
        """
        计算RankIC指标
        
        Args:
            factor_values: 因子值序列
            returns: 收益率序列
            timestamps: 时间戳索引（可选，默认使用returns的索引）
            
        Returns:
            RankICResult: 包含RankIC均值、标准差、IR、序列和正比例
        """
        # 确保factor_values是numpy数组
        factor_values = np.asarray(factor_values)
        
        # 计算未来收益
        forward_returns = returns.shift(-self.forward_periods)
        
        # 对齐数据并去除缺失值
        valid_mask = ~(np.isnan(factor_values) | forward_returns.isna())
        factor_clean = factor_values[valid_mask]
        returns_clean = forward_returns[valid_mask].values
        
        # 数据点不足时返回零值结果
        if len(factor_clean) < 2:
            return RankICResult(
                rank_ic_mean=0.0,
                rank_ic_std=0.0,
                rank_ic_ir=0.0,
                rank_ic_series=pd.Series(dtype=float),
                positive_ratio=0.0
            )
        
        # 滚动计算RankIC序列
        rank_ic_series = self._rolling_rank_ic(
            factor_values, forward_returns, timestamps
        )
        
        # 计算统计指标
        if len(rank_ic_series) > 0:
            ic_mean = rank_ic_series.mean()
            ic_std = rank_ic_series.std()
            positive_ratio = (rank_ic_series > 0).mean()
        else:
            # 如果滚动序列为空，计算整体RankIC
            rank_ic, _ = stats.spearmanr(factor_clean, returns_clean)
            ic_mean = rank_ic if not np.isnan(rank_ic) else 0.0
            ic_std = 0.0
            positive_ratio = 1.0 if ic_mean > 0 else 0.0
        
        # 计算信息比率 IR = mean / std
        ic_ir = ic_mean / ic_std if ic_std > 0 else 0.0
        
        return RankICResult(
            rank_ic_mean=ic_mean,
            rank_ic_std=ic_std,
            rank_ic_ir=ic_ir,
            rank_ic_series=rank_ic_series,
            positive_ratio=positive_ratio
        )
    
    def _rolling_rank_ic(
        self,
        factor_values: np.ndarray,
        forward_returns: pd.Series,
        timestamps: Optional[pd.DatetimeIndex] = None,
    ) -> pd.Series:
        """
        滚动计算RankIC序列
        
        Args:
            factor_values: 因子值序列
            forward_returns: 未来收益序列
            timestamps: 时间戳索引
            
        Returns:
            pd.Series: RankIC时间序列
        """
        if timestamps is None:
            timestamps = forward_returns.index
            
        window = self.rolling_window
        ic_values = []
        ic_dates = []
        
        for i in range(window, len(factor_values)):
            start_idx = i - window
            f_slice = factor_values[start_idx:i]
            r_slice = forward_returns.iloc[start_idx:i].values
            
            # 检查有效数据点
            valid = ~(np.isnan(f_slice) | np.isnan(r_slice))
            if valid.sum() >= 2:
                ic, _ = stats.spearmanr(f_slice[valid], r_slice[valid])
                if not np.isnan(ic):
                    ic_values.append(ic)
                    ic_dates.append(timestamps[i])
        
        return pd.Series(ic_values, index=ic_dates)
    
    def calculate_single_ic(
        self,
        factor_values: np.ndarray,
        returns: np.ndarray
    ) -> float:
        """
        计算单个RankIC值（不考虑未来收益偏移）
        
        Args:
            factor_values: 因子值序列
            returns: 收益率序列
            
        Returns:
            float: Spearman秩相关系数
        """
        # 去除缺失值
        valid_mask = ~(np.isnan(factor_values) | np.isnan(returns))
        factor_clean = factor_values[valid_mask]
        returns_clean = returns[valid_mask]
        
        if len(factor_clean) < 2:
            return 0.0
        
        ic, _ = stats.spearmanr(factor_clean, returns_clean)
        return ic if not np.isnan(ic) else 0.0
