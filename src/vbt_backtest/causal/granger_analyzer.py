"""
Granger Causality Analyzer

格兰杰因果分析器，使用statsmodels库执行格兰杰因果检验。
支持滚动窗口分析和与现有框架的集成。
"""

from __future__ import annotations

from typing import Optional, List, Dict, Tuple
import numpy as np
import pandas as pd

from .models import (
    GrangerConfig,
    GrangerResult,
    CausalEdge,
    WindowResult,
)


class GrangerAnalyzer:
    """
    格兰杰因果分析器
    
    使用statsmodels的grangercausalitytests执行格兰杰因果检验。
    支持滚动窗口分析和与现有框架的集成。
    
    Usage:
        analyzer = GrangerAnalyzer()
        results = analyzer.run_granger_test(data, var_names)
        edges = analyzer.to_causal_edges(results)
        
    Attributes:
        config: 格兰杰分析配置，包含最大滞后阶数、显著性水平等
    """
    
    def __init__(self, config: Optional[GrangerConfig] = None):
        """
        初始化格兰杰分析器
        
        Args:
            config: 格兰杰分析配置，如果为None则使用默认配置
        """
        self.config = config or GrangerConfig()
    
    def run_granger_test(
        self,
        data: pd.DataFrame,
        var_names: List[str],
    ) -> List[GrangerResult]:
        """
        对所有变量对执行格兰杰因果检验
        
        Args:
            data: 输入数据DataFrame
            var_names: 变量名列表
            
        Returns:
            List[GrangerResult]: 格兰杰检验结果列表
        """
        from statsmodels.tsa.stattools import grangercausalitytests
        
        results = []
        n_vars = len(var_names)
        
        # 过滤有效变量
        valid_vars = [v for v in var_names if v in data.columns]
        if len(valid_vars) < 2:
            return results
        
        for i in range(len(valid_vars)):
            for j in range(len(valid_vars)):
                if i == j:
                    continue
                
                cause_var = valid_vars[i]
                effect_var = valid_vars[j]
                
                try:
                    # 准备数据：[effect, cause] 顺序（statsmodels要求）
                    test_data = data[[effect_var, cause_var]].dropna()
                    
                    # 检查数据长度是否足够
                    if len(test_data) < self.config.max_lag + 10:
                        continue
                    
                    # 执行格兰杰检验
                    # verbose=False 避免输出到控制台
                    test_result = grangercausalitytests(
                        test_data.values,
                        maxlag=self.config.max_lag,
                        verbose=self.config.verbose,
                    )
                    
                    # 提取最显著的滞后阶数
                    best_lag, best_p, best_f = self._extract_best_lag(test_result)
                    
                    results.append(GrangerResult(
                        cause=cause_var,
                        effect=effect_var,
                        lag=best_lag,
                        f_statistic=best_f,
                        p_value=best_p,
                        is_significant=best_p < self.config.significance_level,
                    ))
                    
                except Exception:
                    # 单个变量对失败不影响其他
                    continue
        
        return results
    
    def _extract_best_lag(
        self,
        test_result: Dict,
    ) -> Tuple[int, float, float]:
        """
        从格兰杰检验结果中提取最显著的滞后阶数
        
        Args:
            test_result: grangercausalitytests返回的结果字典
                        格式: {lag: (test_stats_dict, ols_results)}
            
        Returns:
            Tuple[int, float, float]: (最佳滞后阶数, p值, F统计量)
        """
        best_lag = 1
        best_p = 1.0
        best_f = 0.0
        
        for lag, result in test_result.items():
            # result[0] 是测试统计量字典
            # 使用ssr_ftest的结果（F检验）
            try:
                f_stat = result[0]['ssr_ftest'][0]
                p_value = result[0]['ssr_ftest'][1]
                
                if p_value < best_p:
                    best_lag = lag
                    best_p = p_value
                    best_f = f_stat
            except (KeyError, IndexError, TypeError):
                continue
        
        return best_lag, best_p, best_f
    
    def to_causal_edges(
        self,
        granger_results: List[GrangerResult],
        window_id: Optional[int] = None,
    ) -> List[CausalEdge]:
        """
        将GrangerResult列表转换为CausalEdge列表
        
        仅转换is_significant=True的结果。
        
        Args:
            granger_results: 格兰杰检验结果列表
            window_id: 窗口ID（可选）
            
        Returns:
            List[CausalEdge]: 因果边列表
        """
        edges = []
        for result in granger_results:
            if result.is_significant:
                edges.append(CausalEdge(
                    cause=result.cause,
                    effect=result.effect,
                    lag=result.lag,
                    strength=result.f_statistic,  # 使用F统计量作为强度
                    p_value=result.p_value,
                    window_id=window_id,
                ))
        return edges
    
    def run_rolling_granger(
        self,
        data: pd.DataFrame,
        var_names: List[str],
        window_sizes: List[int],
    ) -> Dict[int, List[WindowResult]]:
        """
        滚动窗口格兰杰分析
        
        对每个窗口大小执行滚动格兰杰分析，返回与PCMCIAnalyzer兼容的格式。
        
        Args:
            data: 输入数据DataFrame
            var_names: 变量名列表
            window_sizes: 窗口大小列表
            
        Returns:
            Dict[int, List[WindowResult]]: 窗口大小 -> 窗口结果列表的映射
        """
        # 验证输入
        if data.empty:
            return {ws: [] for ws in window_sizes}
        
        # 过滤有效变量
        valid_vars = [v for v in var_names if v in data.columns]
        if len(valid_vars) < 2:
            return {ws: [] for ws in window_sizes}
        
        results = {}
        for window_size in window_sizes:
            results[window_size] = self._run_single_window_size(
                data, valid_vars, window_size
            )
        return results
    
    def _run_single_window_size(
        self,
        data: pd.DataFrame,
        var_names: List[str],
        window_size: int,
    ) -> List[WindowResult]:
        """
        执行单个窗口大小的滚动分析
        
        Args:
            data: 输入数据
            var_names: 变量名列表
            window_size: 窗口大小
            
        Returns:
            List[WindowResult]: 窗口结果列表
        """
        # 提取分析变量并清理数据
        analysis_data = data[var_names].dropna()
        
        if len(analysis_data) < window_size:
            return []
        
        # 计算窗口数量
        n_windows = len(analysis_data) - window_size + 1
        window_results = []
        
        for window_id in range(n_windows):
            start_idx = window_id
            end_idx = start_idx + window_size
            window_data = analysis_data.iloc[start_idx:end_idx]
            
            try:
                # 执行格兰杰检验
                granger_results = self.run_granger_test(window_data, var_names)
                edges = self.to_causal_edges(granger_results, window_id)
                
                window_results.append(WindowResult(
                    window_id=window_id,
                    start_idx=start_idx,
                    end_idx=end_idx,
                    edges=edges,
                    val_matrix=np.array([]),  # 格兰杰不产生矩阵
                    p_matrix=np.array([]),
                ))
            except Exception:
                # 单个窗口失败不影响其他窗口
                window_results.append(WindowResult(
                    window_id=window_id,
                    start_idx=start_idx,
                    end_idx=end_idx,
                    edges=[],
                    val_matrix=np.array([]),
                    p_matrix=np.array([]),
                ))
        
        return window_results
