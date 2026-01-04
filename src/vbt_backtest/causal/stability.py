"""
Stability Analyzer

稳定性分析器，从多窗口PCMCI结果中识别稳定的因果关系。

Requirements:
- 4.1: 聚合所有窗口的因果边进行稳定性检验
- 4.2: 使用(原因变量, 结果变量, 滞后阶数)作为唯一标识
- 4.3: 统计每条边在所有窗口中的出现比例
- 4.4: 按频率阈值（默认0.8）筛选稳定边
- 4.5: 计算平均因果强度和平均p值
- 4.7: 计算整体因果图稳定性得分（稳定边数/总边数）
"""

from __future__ import annotations

from typing import Optional, List, Dict, Tuple
import numpy as np

from .models import (
    StabilityConfig,
    StabilityResult,
    StableCausalEdge,
    WindowResult,
    CausalEdge,
)


class StabilityAnalyzer:
    """
    稳定性分析器
    
    从多窗口PCMCI结果中识别稳定的因果关系。
    
    通过以下步骤识别稳定因果关系：
    1. 收集所有窗口的因果边
    2. 使用(cause, effect, lag)作为唯一标识聚合边
    3. 统计每条边的出现频率
    4. 按频率阈值筛选稳定边
    5. 计算整体稳定性得分
    
    Usage:
        analyzer = StabilityAnalyzer()
        result = analyzer.identify_stable_causality(window_results)
        
        # 使用自定义配置
        config = StabilityConfig(frequency_threshold=0.7, min_window_count=5)
        analyzer = StabilityAnalyzer(config)
    
    Attributes:
        config: 稳定性分析配置
    """
    
    def __init__(self, config: Optional[StabilityConfig] = None):
        """
        初始化稳定性分析器
        
        Args:
            config: 稳定性配置，包含频率阈值和最小窗口数
        """
        self.config = config or StabilityConfig()
    
    def identify_stable_causality(
        self,
        window_results: Dict[int, List[WindowResult]],
    ) -> StabilityResult:
        """
        识别稳定因果关系
        
        从多窗口PCMCI结果中识别跨窗口稳定的因果关系。
        
        Args:
            window_results: 窗口大小 -> 窗口结果列表的映射
            
        Returns:
            StabilityResult: 稳定性分析结果，包含稳定边列表、
                           边总数、稳定边数量、稳定性得分和边频率映射
        """
        # 收集所有因果边
        all_edges = self._collect_all_edges(window_results)
        
        if not all_edges:
            return StabilityResult(
                stable_edges=[],
                all_edges_count=0,
                stable_edges_count=0,
                stability_score=0.0,
                edge_frequency_map={},
            )
        
        # 计算总窗口数
        total_windows = self._count_total_windows(window_results)
        
        # 聚合边统计信息
        edge_stats = self._aggregate_edge_stats(all_edges, total_windows)
        
        # 筛选稳定边
        stable_edges = self._filter_stable_edges(edge_stats)
        
        # 计算稳定性得分
        unique_edges = len(edge_stats)
        stability_score = len(stable_edges) / unique_edges if unique_edges > 0 else 0.0
        
        # 构建边频率映射
        edge_frequency_map = {k: v['freq'] for k, v in edge_stats.items()}
        
        return StabilityResult(
            stable_edges=stable_edges,
            all_edges_count=len(all_edges),
            stable_edges_count=len(stable_edges),
            stability_score=stability_score,
            edge_frequency_map=edge_frequency_map,
        )
    
    def _collect_all_edges(
        self,
        window_results: Dict[int, List[WindowResult]],
    ) -> List[CausalEdge]:
        """
        收集所有窗口的因果边
        
        Args:
            window_results: 窗口大小 -> 窗口结果列表
            
        Returns:
            List[CausalEdge]: 所有因果边列表
        """
        all_edges = []
        for window_size, results in window_results.items():
            for window_result in results:
                all_edges.extend(window_result.edges)
        return all_edges
    
    def _count_total_windows(
        self,
        window_results: Dict[int, List[WindowResult]],
    ) -> int:
        """
        计算总窗口数
        
        Args:
            window_results: 窗口大小 -> 窗口结果列表
            
        Returns:
            int: 总窗口数
        """
        return sum(len(results) for results in window_results.values())
    
    def _aggregate_edge_stats(
        self,
        edges: List[CausalEdge],
        total_windows: int,
    ) -> Dict[Tuple[str, str, int], Dict]:
        """
        聚合边统计信息
        
        使用(cause, effect, lag)作为唯一标识，统计每条边的：
        - 出现次数和频率
        - 强度列表（用于计算平均值和标准差）
        - p值列表（用于计算平均值和标准差）
        
        Args:
            edges: 因果边列表
            total_windows: 总窗口数
            
        Returns:
            Dict: 边ID -> 统计信息的映射
        """
        edge_data: Dict[Tuple[str, str, int], Dict] = {}
        
        for edge in edges:
            # 使用(cause, effect, lag)作为唯一标识
            edge_id = (edge.cause, edge.effect, edge.lag)
            
            if edge_id not in edge_data:
                edge_data[edge_id] = {
                    'strengths': [],
                    'p_values': [],
                    'count': 0,
                }
            
            edge_data[edge_id]['strengths'].append(edge.strength)
            edge_data[edge_id]['p_values'].append(edge.p_value)
            edge_data[edge_id]['count'] += 1
        
        # 计算统计量
        stats = {}
        for edge_id, data in edge_data.items():
            strengths = np.array(data['strengths'])
            p_values = np.array(data['p_values'])
            
            stats[edge_id] = {
                'freq': data['count'] / total_windows if total_windows > 0 else 0.0,
                'count': data['count'],
                'avg_strength': float(np.mean(strengths)),
                'strength_std': float(np.std(strengths)) if len(strengths) > 1 else 0.0,
                'avg_p_value': float(np.mean(p_values)),
                'p_value_std': float(np.std(p_values)) if len(p_values) > 1 else 0.0,
            }
        
        return stats
    
    def _filter_stable_edges(
        self,
        edge_stats: Dict[Tuple[str, str, int], Dict],
    ) -> List[StableCausalEdge]:
        """
        筛选稳定因果边
        
        按频率阈值和最小窗口数筛选稳定边。
        
        Args:
            edge_stats: 边统计信息
            
        Returns:
            List[StableCausalEdge]: 稳定因果边列表
        """
        stable_edges = []
        
        for edge_id, stats in edge_stats.items():
            # 检查是否满足稳定性条件
            if (stats['freq'] >= self.config.frequency_threshold and
                stats['count'] >= self.config.min_window_count):
                
                stable_edges.append(StableCausalEdge(
                    cause=edge_id[0],
                    effect=edge_id[1],
                    lag=edge_id[2],
                    occurrence_freq=stats['freq'],
                    avg_strength=stats['avg_strength'],
                    strength_std=stats['strength_std'],
                    avg_p_value=stats['avg_p_value'],
                    p_value_std=stats['p_value_std'],
                    window_count=stats['count'],
                ))
        
        return stable_edges
    
    def get_edge_frequency(
        self,
        result: StabilityResult,
        cause: str,
        effect: str,
        lag: int,
    ) -> float:
        """
        获取特定边的出现频率
        
        Args:
            result: 稳定性分析结果
            cause: 原因变量
            effect: 结果变量
            lag: 滞后阶数
            
        Returns:
            float: 边的出现频率，如果边不存在则返回0.0
        """
        edge_id = (cause, effect, lag)
        return result.edge_frequency_map.get(edge_id, 0.0)
    
    def filter_edges_by_target(
        self,
        stable_edges: List[StableCausalEdge],
        target_col: str,
    ) -> List[StableCausalEdge]:
        """
        筛选指向目标变量的稳定边
        
        Args:
            stable_edges: 稳定因果边列表
            target_col: 目标变量名
            
        Returns:
            List[StableCausalEdge]: 指向目标变量的稳定边列表
        """
        return [e for e in stable_edges if e.effect == target_col]
