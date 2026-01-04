"""
Alpha Factor Generator

Alpha因子生成器，基于因果关系生成可交易的Alpha因子。

Requirements:
- 6.1: 筛选指向目标变量的因果边
- 6.2: 按因果强度归一化权重（sum=1）
- 6.3: 对原因变量进行滞后对齐
- 6.4: 对原因变量进行标准化（零均值、单位方差）
- 6.5: Alpha因子为零均值、单位方差的标准化序列
- 6.6: 无指向目标变量的因果边时返回None
"""

from __future__ import annotations

from typing import Optional, List, Dict
import numpy as np
import pandas as pd

from .models import (
    AlphaFactorResult,
    StableCausalEdge,
)


class AlphaFactorGenerator:
    """
    Alpha因子生成器
    
    基于因果关系生成可交易的Alpha因子。
    
    核心流程：
    1. 筛选指向目标变量的因果边
    2. 按因果强度归一化权重（sum=1）
    3. 对每个原因变量按lag进行shift（滞后对齐）
    4. 标准化原因变量为零均值、单位方差
    5. 加权求和生成Alpha因子
    6. 最终因子标准化为零均值、单位方差
    
    Usage:
        generator = AlphaFactorGenerator()
        result = generator.generate(data, stable_edges, target_col='close_return')
        
        if result:
            alpha_values = result.factor_values
            weights = result.weights
    
    Attributes:
        None (stateless generator)
    """
    
    def generate(
        self,
        data: pd.DataFrame,
        stable_edges: List[StableCausalEdge],
        target_col: str,
    ) -> Optional[AlphaFactorResult]:
        """
        生成Alpha因子
        
        基于稳定因果边生成可交易的Alpha因子。
        
        Args:
            data: 原始数据DataFrame，需包含所有原因变量列
            stable_edges: 稳定因果边列表
            target_col: 目标变量名
            
        Returns:
            Optional[AlphaFactorResult]: Alpha因子结果，包含：
                - factor_values: 标准化后的因子值序列
                - weights: 因果权重字典 (cause -> weight)
                - contributing_edges: 贡献的因果边列表
                - correlation_with_target: 与目标变量的相关性
            如果无指向目标变量的因果边，返回None
        """
        # 1. 筛选指向目标变量的因果边
        target_edges = self._filter_target_edges(stable_edges, target_col)
        
        if not target_edges:
            return None
        
        # 2. 计算因果权重（按强度归一化）
        weights = self._compute_weights(target_edges)
        
        # 3. 生成Alpha因子（滞后对齐 + 标准化 + 加权求和）
        alpha = self._generate_alpha_values(data, target_edges, weights)
        
        # 4. 最终因子标准化
        alpha = self._standardize_factor(alpha)
        
        # 5. 计算与目标变量的相关性
        correlation = self._compute_correlation(alpha, data, target_col)
        
        return AlphaFactorResult(
            factor_values=alpha,
            weights=weights,
            contributing_edges=target_edges,
            correlation_with_target=correlation,
        )
    
    def _filter_target_edges(
        self,
        stable_edges: List[StableCausalEdge],
        target_col: str,
    ) -> List[StableCausalEdge]:
        """
        筛选指向目标变量的因果边
        
        Args:
            stable_edges: 稳定因果边列表
            target_col: 目标变量名
            
        Returns:
            List[StableCausalEdge]: 指向目标变量的因果边列表
        """
        return [e for e in stable_edges if e.effect == target_col]
    
    def _compute_weights(
        self,
        target_edges: List[StableCausalEdge],
    ) -> Dict[str, float]:
        """
        计算因果权重（按强度归一化）
        
        权重计算公式：
        weight_i = |strength_i| / sum(|strength_j| for all j)
        
        确保所有权重之和为1。
        
        Args:
            target_edges: 指向目标变量的因果边列表
            
        Returns:
            Dict[str, float]: 原因变量 -> 权重的映射
        """
        # 计算总强度（使用绝对值）
        total_strength = sum(abs(e.avg_strength) for e in target_edges)
        
        # 避免除零
        if total_strength == 0:
            # 如果所有强度都为0，使用均匀权重
            n_edges = len(target_edges)
            return {e.cause: 1.0 / n_edges for e in target_edges}
        
        # 归一化权重
        weights = {}
        for edge in target_edges:
            cause = edge.cause
            weight = abs(edge.avg_strength) / total_strength
            # 如果同一原因变量有多条边，累加权重
            if cause in weights:
                weights[cause] += weight
            else:
                weights[cause] = weight
        
        return weights
    
    def _generate_alpha_values(
        self,
        data: pd.DataFrame,
        target_edges: List[StableCausalEdge],
        weights: Dict[str, float],
    ) -> np.ndarray:
        """
        生成Alpha因子值
        
        对每个原因变量：
        1. 按lag进行shift（滞后对齐）
        2. 标准化为零均值、单位方差
        3. 乘以权重
        
        最后加权求和得到Alpha因子。
        
        Args:
            data: 原始数据
            target_edges: 指向目标变量的因果边
            weights: 因果权重
            
        Returns:
            np.ndarray: Alpha因子值序列
        """
        n = len(data)
        alpha = np.zeros(n)
        
        # 按原因变量分组处理（同一原因可能有多条边，取最大lag）
        cause_lag_map: Dict[str, int] = {}
        for edge in target_edges:
            cause = edge.cause
            lag = edge.lag
            # 如果同一原因有多条边，使用最大lag
            if cause not in cause_lag_map or lag > cause_lag_map[cause]:
                cause_lag_map[cause] = lag
        
        for cause, lag in cause_lag_map.items():
            if cause not in data.columns:
                continue
            
            weight = weights.get(cause, 0.0)
            if weight == 0:
                continue
            
            # 获取原因变量序列
            cause_series = data[cause].copy()
            
            # 标准化原因变量（零均值、单位方差）
            cause_std = self._standardize_series(cause_series)
            
            # 滞后对齐（shift）
            cause_shifted = cause_std.shift(lag).fillna(0).values
            
            # 加权累加
            alpha += weight * cause_shifted
        
        return alpha
    
    def _standardize_series(self, series: pd.Series) -> pd.Series:
        """
        标准化序列为零均值、单位方差
        
        Args:
            series: 输入序列
            
        Returns:
            pd.Series: 标准化后的序列
        """
        mean = series.mean()
        std = series.std()
        
        if std == 0 or np.isnan(std):
            # 如果标准差为0或NaN，返回零序列
            return pd.Series(np.zeros(len(series)), index=series.index)
        
        return (series - mean) / std
    
    def _standardize_factor(self, alpha: np.ndarray) -> np.ndarray:
        """
        标准化最终因子为零均值、单位方差
        
        Args:
            alpha: 原始因子值
            
        Returns:
            np.ndarray: 标准化后的因子值
        """
        # 忽略NaN计算均值和标准差
        alpha_mean = np.nanmean(alpha)
        alpha_std = np.nanstd(alpha)
        
        if alpha_std == 0 or np.isnan(alpha_std):
            # 如果标准差为0或NaN，返回零数组
            return np.zeros_like(alpha)
        
        return (alpha - alpha_mean) / alpha_std
    
    def _compute_correlation(
        self,
        alpha: np.ndarray,
        data: pd.DataFrame,
        target_col: str,
    ) -> Optional[float]:
        """
        计算Alpha因子与目标变量的相关性
        
        Args:
            alpha: Alpha因子值
            data: 原始数据
            target_col: 目标变量名
            
        Returns:
            Optional[float]: Pearson相关系数，如果无法计算则返回None
        """
        if target_col not in data.columns:
            return None
        
        target_values = data[target_col].values
        
        # 创建有效数据掩码（排除NaN和Inf）
        valid_mask = (
            ~np.isnan(alpha) & 
            ~np.isnan(target_values) &
            ~np.isinf(alpha) &
            ~np.isinf(target_values)
        )
        
        # 需要足够的有效数据点
        if valid_mask.sum() < 10:
            return None
        
        # 计算相关系数
        try:
            correlation = np.corrcoef(
                alpha[valid_mask], 
                target_values[valid_mask]
            )[0, 1]
            
            if np.isnan(correlation):
                return None
            
            return float(correlation)
        except Exception:
            return None
    
    def get_contributing_causes(
        self,
        result: AlphaFactorResult,
    ) -> List[str]:
        """
        获取贡献因子的原因变量列表
        
        Args:
            result: Alpha因子结果
            
        Returns:
            List[str]: 原因变量名列表，按权重降序排列
        """
        sorted_causes = sorted(
            result.weights.items(),
            key=lambda x: x[1],
            reverse=True
        )
        return [cause for cause, _ in sorted_causes]
    
    def get_lag_structure(
        self,
        result: AlphaFactorResult,
    ) -> Dict[str, int]:
        """
        获取滞后结构
        
        Args:
            result: Alpha因子结果
            
        Returns:
            Dict[str, int]: 原因变量 -> 滞后阶数的映射
        """
        return {e.cause: e.lag for e in result.contributing_edges}
