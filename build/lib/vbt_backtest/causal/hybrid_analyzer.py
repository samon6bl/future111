"""
Hybrid Causal Analyzer

混合因果分析器，先使用格兰杰因果检验快速筛选候选因果对，
再使用PCMCI对筛选后的变量进行精确分析。

这种两阶段方法在保证精度的同时显著提升分析效率，
特别适合变量数量较多的场景。
"""

from __future__ import annotations

from typing import Optional, List, Dict, Set, Tuple
import time
import pandas as pd

from .models import (
    GrangerConfig,
    GrangerResult,
    PCMCIConfig,
    WindowResult,
    HybridStats,
)
from .granger_analyzer import GrangerAnalyzer
from .pcmci_analyzer import PCMCIAnalyzer


class HybridAnalyzer:
    """
    混合因果分析器
    
    先使用格兰杰因果检验快速筛选候选因果对，
    再使用PCMCI对筛选后的变量进行精确分析。
    
    两阶段分析流程：
    1. 格兰杰预筛选：对所有变量对执行格兰杰检验，识别显著因果关系
    2. PCMCI精化：仅对格兰杰显著的变量执行PCMCI分析
    
    Usage:
        analyzer = HybridAnalyzer()
        window_results, stats = analyzer.analyze(data, var_names, window_sizes)
        
    Attributes:
        granger_analyzer: 格兰杰分析器实例
        pcmci_config: PCMCI配置
    """
    
    def __init__(
        self,
        granger_config: Optional[GrangerConfig] = None,
        pcmci_config: Optional[PCMCIConfig] = None,
    ):
        """
        初始化混合分析器
        
        Args:
            granger_config: 格兰杰分析配置，如果为None则使用默认配置
            pcmci_config: PCMCI配置，如果为None则使用默认配置
        """
        self.granger_analyzer = GrangerAnalyzer(granger_config)
        self.pcmci_config = pcmci_config or PCMCIConfig()
    
    def analyze(
        self,
        data: pd.DataFrame,
        var_names: List[str],
        window_sizes: List[int],
    ) -> Tuple[Dict[int, List[WindowResult]], HybridStats]:
        """
        执行混合分析
        
        两阶段分析流程：
        1. 格兰杰预筛选：对所有变量对执行格兰杰检验
        2. PCMCI精化：仅对格兰杰显著的变量执行PCMCI分析
        
        Args:
            data: 输入数据DataFrame
            var_names: 变量名列表
            window_sizes: 窗口大小列表
            
        Returns:
            Tuple[Dict[int, List[WindowResult]], HybridStats]: 
                (窗口结果字典, 混合分析统计信息)
                
        Note:
            如果格兰杰预筛选未发现显著关系，将跳过PCMCI分析并返回空结果
        """
        start_time = time.time()
        
        # 过滤有效变量
        valid_vars = [v for v in var_names if v in data.columns]
        n_vars = len(valid_vars)
        total_pairs = n_vars * (n_vars - 1) if n_vars > 1 else 0
        
        # 处理边界情况
        if n_vars < 2:
            stats = HybridStats(
                total_var_pairs=total_pairs,
                granger_significant_pairs=0,
                pcmci_analyzed_pairs=0,
                granger_time=0.0,
                pcmci_time=0.0,
                total_time=time.time() - start_time,
                speedup_ratio=float('inf'),
            )
            return {ws: [] for ws in window_sizes}, stats
        
        # 阶段1: 格兰杰预筛选
        granger_start = time.time()
        granger_results = self.granger_analyzer.run_granger_test(data, valid_vars)
        granger_time = time.time() - granger_start
        
        # 提取显著变量对
        significant_pairs = self._extract_significant_pairs(granger_results)
        
        if not significant_pairs:
            # 无显著关系，跳过PCMCI
            stats = HybridStats(
                total_var_pairs=total_pairs,
                granger_significant_pairs=0,
                pcmci_analyzed_pairs=0,
                granger_time=granger_time,
                pcmci_time=0.0,
                total_time=time.time() - start_time,
                speedup_ratio=float('inf'),
            )
            return {ws: [] for ws in window_sizes}, stats
        
        # 构建筛选后的变量集
        filtered_vars = self._build_filtered_vars(significant_pairs, valid_vars)
        
        # 阶段2: PCMCI精化分析
        pcmci_start = time.time()
        pcmci_analyzer = PCMCIAnalyzer(self.pcmci_config)
        
        # 检查PCMCI是否可用
        if not pcmci_analyzer.is_available:
            # PCMCI不可用，回退到格兰杰结果
            pcmci_time = 0.0
            pcmci_results = self.granger_analyzer.run_rolling_granger(
                data, filtered_vars, window_sizes
            )
        else:
            pcmci_results = pcmci_analyzer.run_rolling_pcmci(
                data, filtered_vars, window_sizes
            )
            pcmci_time = time.time() - pcmci_start
        
        total_time = time.time() - start_time
        
        # 计算PCMCI分析的变量对数
        n_filtered = len(filtered_vars)
        pcmci_analyzed_pairs = n_filtered * (n_filtered - 1) if n_filtered > 1 else 0
        
        # 估算纯PCMCI耗时（基于变量数量的平方关系）
        if pcmci_time > 0 and n_filtered > 0:
            estimated_full_pcmci_time = pcmci_time * (n_vars / n_filtered) ** 2
            speedup = estimated_full_pcmci_time / total_time if total_time > 0 else 1.0
        else:
            speedup = 1.0
        
        stats = HybridStats(
            total_var_pairs=total_pairs,
            granger_significant_pairs=len(significant_pairs),
            pcmci_analyzed_pairs=pcmci_analyzed_pairs,
            granger_time=granger_time,
            pcmci_time=pcmci_time,
            total_time=total_time,
            speedup_ratio=speedup,
        )
        
        return pcmci_results, stats
    
    def _extract_significant_pairs(
        self,
        granger_results: List[GrangerResult],
    ) -> Set[Tuple[str, str]]:
        """
        从格兰杰结果中提取显著变量对
        
        Args:
            granger_results: 格兰杰检验结果列表
            
        Returns:
            Set[Tuple[str, str]]: 显著变量对集合，每个元素为(cause, effect)元组
        """
        return {
            (r.cause, r.effect)
            for r in granger_results
            if r.is_significant
        }
    
    def _build_filtered_vars(
        self,
        significant_pairs: Set[Tuple[str, str]],
        all_vars: List[str],
    ) -> List[str]:
        """
        从显著变量对构建筛选后的变量列表
        
        保持原始变量顺序，仅包含在显著变量对中出现的变量。
        
        Args:
            significant_pairs: 显著变量对集合
            all_vars: 原始变量名列表
            
        Returns:
            List[str]: 筛选后的变量列表，保持原始顺序
        """
        # 收集所有出现在显著对中的变量
        filtered = set()
        for cause, effect in significant_pairs:
            filtered.add(cause)
            filtered.add(effect)
        
        # 保持原始顺序
        return [v for v in all_vars if v in filtered]
