"""
Causal Analysis Service Module

因果分析服务模块，封装 vbt_backtest.causal 模块调用，提供：
- CausalEdgeInfo: 因果边信息数据类
- CausalAnalysisSummary: 因果分析摘要数据类
- CausalAnalysisServiceResult: 因果分析服务结果数据类
- CausalService: 因果分析服务类
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy import stats

from vbt_backtest.causal import (
    FuturesCausalAnalyzer,
    CausalAnalysisResult,
    StableCausalEdge,
    PCMCIConfig,
    PreprocessorConfig,
    StabilityConfig,
    CausalNetworkConfig,
    AlphaFactorResult,
)


# ============================================================================
# 数据类定义
# ============================================================================

@dataclass
class CausalEdgeInfo:
    """因果边信息
    
    Attributes:
        cause: 原因变量名
        effect: 结果变量名
        lag: 滞后阶数
        strength: 因果强度（平均值）
        p_value: p值（平均值）
        is_stable: 是否为稳定因果边
        occurrence_freq: 出现频率（仅稳定边有效）
        strength_std: 强度标准差（仅稳定边有效）
    """
    cause: str
    effect: str
    lag: int
    strength: float
    p_value: float
    is_stable: bool = True
    occurrence_freq: float = 1.0
    strength_std: float = 0.0
    
    @classmethod
    def from_stable_edge(cls, edge: StableCausalEdge) -> "CausalEdgeInfo":
        """从 StableCausalEdge 创建"""
        return cls(
            cause=edge.cause,
            effect=edge.effect,
            lag=edge.lag,
            strength=edge.avg_strength,
            p_value=edge.avg_p_value,
            is_stable=True,
            occurrence_freq=edge.occurrence_freq,
            strength_std=edge.strength_std,
        )


@dataclass
class CausalAnalysisSummary:
    """因果分析摘要
    
    Attributes:
        total_edges: 总因果边数量
        stable_edges_count: 稳定因果边数量
        stability_score: 整体稳定性得分 (0-1)
        target_edges_count: 指向目标变量的因果边数量
        key_causes: 关键原因变量列表（按强度排序）
        avg_strength: 平均因果强度
        avg_lag: 平均滞后阶数
        has_alpha_factor: 是否生成了 Alpha 因子
        alpha_correlation: Alpha 因子与目标的相关性
    """
    total_edges: int = 0
    stable_edges_count: int = 0
    stability_score: float = 0.0
    target_edges_count: int = 0
    key_causes: List[str] = field(default_factory=list)
    avg_strength: float = 0.0
    avg_lag: float = 0.0
    has_alpha_factor: bool = False
    alpha_correlation: Optional[float] = None


@dataclass
class CausalAnalysisServiceResult:
    """因果分析服务结果
    
    Attributes:
        edges: 因果边信息列表
        stable_edges: 稳定因果边信息列表
        alpha_factor: Alpha 因子序列（如果生成）
        alpha_correlation: Alpha 因子与目标的相关性
        summary: 因果分析摘要
        report_markdown: Markdown 格式的分析报告
        network_data: 网络图数据（用于可视化）
        success: 是否成功
        error_message: 错误信息（如果有）
    """
    edges: List[CausalEdgeInfo] = field(default_factory=list)
    stable_edges: List[CausalEdgeInfo] = field(default_factory=list)
    alpha_factor: Optional[pd.Series] = None
    alpha_correlation: Optional[float] = None
    summary: CausalAnalysisSummary = field(default_factory=CausalAnalysisSummary)
    report_markdown: str = ""
    network_data: Dict[str, Any] = field(default_factory=dict)
    success: bool = True
    error_message: Optional[str] = None


# ============================================================================
# 因果分析服务类
# ============================================================================

class CausalService:
    """因果分析服务
    
    封装 vbt_backtest.causal 模块调用，提供进度回调功能。
    
    Attributes:
        pcmci_config: PCMCI 分析配置
        preprocess_config: 预处理配置
        stability_config: 稳定性分析配置
        network_config: 因果网络配置
    """
    
    def __init__(
        self,
        pcmci_config: Optional[PCMCIConfig] = None,
        preprocess_config: Optional[PreprocessorConfig] = None,
        stability_config: Optional[StabilityConfig] = None,
        network_config: Optional[CausalNetworkConfig] = None,
    ):
        """初始化因果分析服务
        
        Args:
            pcmci_config: PCMCI 分析配置
            preprocess_config: 预处理配置
            stability_config: 稳定性分析配置
            network_config: 因果网络配置
        """
        self.pcmci_config = pcmci_config or PCMCIConfig()
        self.preprocess_config = preprocess_config or PreprocessorConfig()
        self.stability_config = stability_config or StabilityConfig()
        self.network_config = network_config or CausalNetworkConfig()
        
        self._cancel_flag = False
        self._lock = threading.Lock()
    
    def cancel(self) -> None:
        """取消当前分析"""
        with self._lock:
            self._cancel_flag = True
    
    def _is_cancelled(self) -> bool:
        """检查是否已取消"""
        with self._lock:
            return self._cancel_flag
    
    def _reset_cancel_flag(self) -> None:
        """重置取消标志"""
        with self._lock:
            self._cancel_flag = False
    
    def analyze(
        self,
        data: pd.DataFrame,
        target_col: str,
        var_names: Optional[List[str]] = None,
        max_lag: int = 10,
        significance_level: float = 0.05,
        data_period: str = "5min",
        generate_report: bool = True,
        progress_callback: Optional[Callable[[float], None]] = None,
    ) -> CausalAnalysisServiceResult:
        """执行因果分析
        
        Args:
            data: 多变量时序数据 DataFrame
            target_col: 目标变量列名
            var_names: 分析变量列表（默认使用所有数值列）
            max_lag: 最大滞后阶数
            significance_level: 显著性水平
            data_period: 数据周期（如 "5min", "daily"）
            generate_report: 是否生成报告
            progress_callback: 进度回调函数 (0.0 - 1.0)
            
        Returns:
            CausalAnalysisServiceResult: 因果分析结果
        """
        # 重置取消标志
        self._reset_cancel_flag()
        
        # 验证输入
        if data is None or data.empty:
            return CausalAnalysisServiceResult(
                success=False,
                error_message="输入数据不能为空",
            )
        
        if target_col not in data.columns:
            return CausalAnalysisServiceResult(
                success=False,
                error_message=f"目标变量 '{target_col}' 不在数据列中",
            )
        
        # 报告初始进度
        if progress_callback:
            progress_callback(0.0)
        
        try:
            # 更新配置
            self.pcmci_config.max_lag = max_lag
            self.pcmci_config.significance_level = significance_level
            
            # 创建分析器
            analyzer = FuturesCausalAnalyzer(
                pcmci_config=self.pcmci_config,
                preprocess_config=self.preprocess_config,
                stability_config=self.stability_config,
                network_config=self.network_config,
            )
            
            # 报告预处理进度
            if progress_callback:
                progress_callback(0.1)
            
            # 检查取消
            if self._is_cancelled():
                return CausalAnalysisServiceResult(
                    success=False,
                    error_message="分析已取消",
                )
            
            # 执行因果分析
            result = analyzer.analyze(
                data=data,
                target_col=target_col,
                var_names=var_names,
                generate_report=generate_report,
                data_period=data_period,
            )
            
            # 报告分析完成进度
            if progress_callback:
                progress_callback(0.8)
            
            # 检查取消
            if self._is_cancelled():
                return CausalAnalysisServiceResult(
                    success=False,
                    error_message="分析已取消",
                )
            
            # 转换结果
            service_result = self._convert_result(result, target_col)
            
            # 报告完成
            if progress_callback:
                progress_callback(1.0)
            
            return service_result
            
        except Exception as e:
            return CausalAnalysisServiceResult(
                success=False,
                error_message=str(e),
            )
    
    def _convert_result(
        self,
        result: CausalAnalysisResult,
        target_col: str,
    ) -> CausalAnalysisServiceResult:
        """转换因果分析结果为服务结果
        
        Args:
            result: 原始因果分析结果
            target_col: 目标变量名
            
        Returns:
            CausalAnalysisServiceResult: 服务结果
        """
        # 转换稳定因果边
        stable_edges = [
            CausalEdgeInfo.from_stable_edge(e)
            for e in result.stable_edges
        ]
        
        # 生成摘要
        summary = self.generate_summary(result, target_col)
        
        # 获取 Alpha 因子
        alpha_factor = None
        alpha_correlation = None
        if result.alpha_factor is not None:
            alpha_factor = pd.Series(
                result.alpha_factor.factor_values,
                name="alpha_factor",
            )
            alpha_correlation = result.alpha_factor.correlation_with_target
        
        # 获取报告
        report_markdown = ""
        if result.report is not None:
            report_markdown = result.report.to_markdown()
        
        # 获取网络数据
        network_data = self.get_network_data(stable_edges)
        
        return CausalAnalysisServiceResult(
            edges=stable_edges,
            stable_edges=stable_edges,
            alpha_factor=alpha_factor,
            alpha_correlation=alpha_correlation,
            summary=summary,
            report_markdown=report_markdown,
            network_data=network_data,
            success=True,
        )
    
    def generate_summary(
        self,
        result: CausalAnalysisResult,
        target_col: str,
    ) -> CausalAnalysisSummary:
        """生成因果分析摘要
        
        Args:
            result: 因果分析结果
            target_col: 目标变量名
            
        Returns:
            CausalAnalysisSummary: 因果分析摘要
        """
        stable_edges = result.stable_edges
        
        # 计算基本统计
        total_edges = len(stable_edges)
        
        # 筛选指向目标变量的边
        target_edges = [e for e in stable_edges if e.effect == target_col]
        target_edges_count = len(target_edges)
        
        # 计算关键原因变量（按强度排序）
        key_causes = []
        if target_edges:
            sorted_edges = sorted(
                target_edges,
                key=lambda e: abs(e.avg_strength),
                reverse=True,
            )
            key_causes = [e.cause for e in sorted_edges[:5]]
        
        # 计算平均强度和滞后
        avg_strength = 0.0
        avg_lag = 0.0
        if stable_edges:
            avg_strength = np.mean([abs(e.avg_strength) for e in stable_edges])
            avg_lag = np.mean([e.lag for e in stable_edges])
        
        # 获取稳定性得分
        stability_score = 0.0
        if result.stability_result is not None:
            stability_score = result.stability_result.stability_score
        
        # Alpha 因子信息
        has_alpha_factor = result.alpha_factor is not None
        alpha_correlation = None
        if result.alpha_factor is not None:
            alpha_correlation = result.alpha_factor.correlation_with_target
        
        return CausalAnalysisSummary(
            total_edges=total_edges,
            stable_edges_count=total_edges,
            stability_score=stability_score,
            target_edges_count=target_edges_count,
            key_causes=key_causes,
            avg_strength=avg_strength,
            avg_lag=avg_lag,
            has_alpha_factor=has_alpha_factor,
            alpha_correlation=alpha_correlation,
        )
    
    def get_network_data(
        self,
        edges: List[CausalEdgeInfo],
    ) -> Dict[str, Any]:
        """获取网络图数据（用于可视化）
        
        Args:
            edges: 因果边信息列表
            
        Returns:
            Dict[str, Any]: 网络图数据，包含 nodes 和 edges
        """
        if not edges:
            return {"nodes": [], "edges": []}
        
        # 收集所有节点
        nodes_set = set()
        for edge in edges:
            nodes_set.add(edge.cause)
            nodes_set.add(edge.effect)
        
        # 计算节点重要性（出度 + 入度）
        node_importance: Dict[str, int] = {n: 0 for n in nodes_set}
        for edge in edges:
            node_importance[edge.cause] += 1
            node_importance[edge.effect] += 1
        
        # 构建节点列表
        max_importance = max(node_importance.values()) if node_importance else 1
        nodes = [
            {
                "id": node,
                "label": node,
                "importance": node_importance[node],
                "size": 20 + 30 * (node_importance[node] / max_importance),
            }
            for node in nodes_set
        ]
        
        # 构建边列表
        max_strength = max(abs(e.strength) for e in edges) if edges else 1.0
        edge_list = [
            {
                "source": edge.cause,
                "target": edge.effect,
                "lag": edge.lag,
                "strength": edge.strength,
                "p_value": edge.p_value,
                "width": 1 + 4 * (abs(edge.strength) / max_strength),
                "label": f"lag={edge.lag}",
            }
            for edge in edges
        ]
        
        return {
            "nodes": nodes,
            "edges": edge_list,
        }
    
    def filter_stable_edges(
        self,
        edges: List[CausalEdgeInfo],
        min_frequency: float = 0.8,
        min_strength: Optional[float] = None,
        max_p_value: Optional[float] = None,
        target_col: Optional[str] = None,
    ) -> List[CausalEdgeInfo]:
        """筛选稳定的因果边
        
        Args:
            edges: 因果边信息列表
            min_frequency: 最小出现频率阈值
            min_strength: 最小因果强度阈值（绝对值）
            max_p_value: 最大 p 值阈值
            target_col: 只筛选指向该目标变量的边
            
        Returns:
            List[CausalEdgeInfo]: 筛选后的因果边列表
        """
        filtered = edges
        
        # 按频率筛选
        filtered = [e for e in filtered if e.occurrence_freq >= min_frequency]
        
        # 按强度筛选
        if min_strength is not None:
            filtered = [e for e in filtered if abs(e.strength) >= min_strength]
        
        # 按 p 值筛选
        if max_p_value is not None:
            filtered = [e for e in filtered if e.p_value <= max_p_value]
        
        # 按目标变量筛选
        if target_col is not None:
            filtered = [e for e in filtered if e.effect == target_col]
        
        return filtered
    
    @property
    def is_pcmci_available(self) -> bool:
        """检查 PCMCI 分析是否可用
        
        Returns:
            bool: tigramite 库是否已安装
        """
        try:
            import tigramite
            return True
        except ImportError:
            return False



# ============================================================================
# 相关性计算函数
# ============================================================================

def compute_correlation(
    series1: pd.Series,
    series2: pd.Series,
    method: str = "pearson",
) -> Tuple[float, float]:
    """计算两个序列的相关性
    
    Args:
        series1: 第一个序列（如 Alpha 因子）
        series2: 第二个序列（如目标变量）
        method: 相关性计算方法 ("pearson" 或 "spearman")
        
    Returns:
        Tuple[float, float]: (相关系数, p值)
        
    Raises:
        ValueError: 如果序列长度不一致或数据不足
    """
    # 对齐索引
    aligned = pd.concat([series1, series2], axis=1).dropna()
    
    if len(aligned) < 3:
        raise ValueError("有效数据点不足，至少需要 3 个数据点")
    
    s1 = aligned.iloc[:, 0].values
    s2 = aligned.iloc[:, 1].values
    
    if method == "spearman":
        corr, p_value = stats.spearmanr(s1, s2)
    else:
        corr, p_value = stats.pearsonr(s1, s2)
    
    return float(corr), float(p_value)


def compute_alpha_target_correlation(
    alpha_factor: pd.Series,
    target: pd.Series,
    method: str = "pearson",
) -> Dict[str, Any]:
    """计算 Alpha 因子与目标变量的相关性
    
    Args:
        alpha_factor: Alpha 因子序列
        target: 目标变量序列
        method: 相关性计算方法 ("pearson" 或 "spearman")
        
    Returns:
        Dict[str, Any]: 相关性结果，包含：
            - correlation: 相关系数
            - p_value: p 值
            - is_significant: 是否显著 (p < 0.05)
            - method: 使用的方法
            - n_samples: 有效样本数
    """
    try:
        corr, p_value = compute_correlation(alpha_factor, target, method)
        
        # 计算有效样本数
        aligned = pd.concat([alpha_factor, target], axis=1).dropna()
        n_samples = len(aligned)
        
        return {
            "correlation": corr,
            "p_value": p_value,
            "is_significant": p_value < 0.05,
            "method": method,
            "n_samples": n_samples,
        }
    except Exception as e:
        return {
            "correlation": None,
            "p_value": None,
            "is_significant": False,
            "method": method,
            "n_samples": 0,
            "error": str(e),
        }


def compute_lagged_correlation(
    series1: pd.Series,
    series2: pd.Series,
    max_lag: int = 10,
    method: str = "pearson",
) -> pd.DataFrame:
    """计算滞后相关性
    
    计算 series1 在不同滞后阶数下与 series2 的相关性。
    
    Args:
        series1: 第一个序列（将被滞后）
        series2: 第二个序列（目标）
        max_lag: 最大滞后阶数
        method: 相关性计算方法
        
    Returns:
        pd.DataFrame: 滞后相关性结果，包含 lag, correlation, p_value 列
    """
    results = []
    
    for lag in range(0, max_lag + 1):
        # 滞后 series1
        lagged = series1.shift(lag)
        
        try:
            corr, p_value = compute_correlation(lagged, series2, method)
            results.append({
                "lag": lag,
                "correlation": corr,
                "p_value": p_value,
            })
        except ValueError:
            # 数据不足，跳过
            results.append({
                "lag": lag,
                "correlation": np.nan,
                "p_value": np.nan,
            })
    
    return pd.DataFrame(results)


def find_optimal_lag(
    series1: pd.Series,
    series2: pd.Series,
    max_lag: int = 10,
    method: str = "pearson",
) -> Dict[str, Any]:
    """找到最优滞后阶数
    
    找到使相关性绝对值最大的滞后阶数。
    
    Args:
        series1: 第一个序列
        series2: 第二个序列
        max_lag: 最大滞后阶数
        method: 相关性计算方法
        
    Returns:
        Dict[str, Any]: 最优滞后结果，包含：
            - optimal_lag: 最优滞后阶数
            - correlation: 最优相关系数
            - p_value: 对应的 p 值
            - all_lags: 所有滞后的相关性 DataFrame
    """
    lagged_corr = compute_lagged_correlation(series1, series2, max_lag, method)
    
    # 找到相关性绝对值最大的滞后
    valid_rows = lagged_corr.dropna()
    
    if valid_rows.empty:
        return {
            "optimal_lag": 0,
            "correlation": None,
            "p_value": None,
            "all_lags": lagged_corr,
        }
    
    abs_corr = valid_rows["correlation"].abs()
    optimal_idx = abs_corr.idxmax()
    optimal_row = valid_rows.loc[optimal_idx]
    
    return {
        "optimal_lag": int(optimal_row["lag"]),
        "correlation": float(optimal_row["correlation"]),
        "p_value": float(optimal_row["p_value"]),
        "all_lags": lagged_corr,
    }



# ============================================================================
# 摘要生成辅助函数
# ============================================================================

def generate_edge_statistics(
    edges: List[CausalEdgeInfo],
) -> Dict[str, Any]:
    """生成因果边统计信息
    
    Args:
        edges: 因果边信息列表
        
    Returns:
        Dict[str, Any]: 统计信息，包含：
            - total_count: 总边数
            - avg_strength: 平均强度
            - max_strength: 最大强度
            - min_strength: 最小强度
            - avg_lag: 平均滞后
            - lag_distribution: 滞后分布
            - strength_distribution: 强度分布统计
    """
    if not edges:
        return {
            "total_count": 0,
            "avg_strength": 0.0,
            "max_strength": 0.0,
            "min_strength": 0.0,
            "avg_lag": 0.0,
            "lag_distribution": {},
            "strength_distribution": {},
        }
    
    strengths = [abs(e.strength) for e in edges]
    lags = [e.lag for e in edges]
    
    # 计算滞后分布
    lag_distribution: Dict[int, int] = {}
    for lag in lags:
        lag_distribution[lag] = lag_distribution.get(lag, 0) + 1
    
    return {
        "total_count": len(edges),
        "avg_strength": float(np.mean(strengths)),
        "max_strength": float(np.max(strengths)),
        "min_strength": float(np.min(strengths)),
        "avg_lag": float(np.mean(lags)),
        "lag_distribution": lag_distribution,
        "strength_distribution": {
            "mean": float(np.mean(strengths)),
            "std": float(np.std(strengths)),
            "median": float(np.median(strengths)),
            "q25": float(np.percentile(strengths, 25)),
            "q75": float(np.percentile(strengths, 75)),
        },
    }


def generate_variable_importance(
    edges: List[CausalEdgeInfo],
) -> Dict[str, Dict[str, Any]]:
    """生成变量重要性分析
    
    Args:
        edges: 因果边信息列表
        
    Returns:
        Dict[str, Dict[str, Any]]: 变量 -> 重要性信息的映射
    """
    if not edges:
        return {}
    
    # 统计每个变量的出度和入度
    out_degree: Dict[str, int] = {}
    in_degree: Dict[str, int] = {}
    out_strength: Dict[str, float] = {}
    in_strength: Dict[str, float] = {}
    
    for edge in edges:
        cause = edge.cause
        effect = edge.effect
        strength = abs(edge.strength)
        
        out_degree[cause] = out_degree.get(cause, 0) + 1
        in_degree[effect] = in_degree.get(effect, 0) + 1
        out_strength[cause] = out_strength.get(cause, 0.0) + strength
        in_strength[effect] = in_strength.get(effect, 0.0) + strength
    
    # 合并所有变量
    all_vars = set(out_degree.keys()) | set(in_degree.keys())
    
    result = {}
    for var in all_vars:
        result[var] = {
            "out_degree": out_degree.get(var, 0),
            "in_degree": in_degree.get(var, 0),
            "total_degree": out_degree.get(var, 0) + in_degree.get(var, 0),
            "out_strength": out_strength.get(var, 0.0),
            "in_strength": in_strength.get(var, 0.0),
            "total_strength": out_strength.get(var, 0.0) + in_strength.get(var, 0.0),
            "is_cause_only": in_degree.get(var, 0) == 0 and out_degree.get(var, 0) > 0,
            "is_effect_only": out_degree.get(var, 0) == 0 and in_degree.get(var, 0) > 0,
        }
    
    return result


def format_summary_text(
    summary: CausalAnalysisSummary,
    target_col: str,
) -> str:
    """格式化摘要为文本
    
    Args:
        summary: 因果分析摘要
        target_col: 目标变量名
        
    Returns:
        str: 格式化的摘要文本
    """
    lines = [
        f"## 因果分析摘要",
        f"",
        f"### 基本统计",
        f"- 稳定因果边数量: {summary.stable_edges_count}",
        f"- 稳定性得分: {summary.stability_score:.2%}",
        f"- 指向目标变量 ({target_col}) 的边数: {summary.target_edges_count}",
        f"- 平均因果强度: {summary.avg_strength:.4f}",
        f"- 平均滞后阶数: {summary.avg_lag:.1f}",
        f"",
    ]
    
    if summary.key_causes:
        lines.append(f"### 关键原因变量")
        for i, cause in enumerate(summary.key_causes, 1):
            lines.append(f"{i}. {cause}")
        lines.append("")
    
    if summary.has_alpha_factor:
        lines.append(f"### Alpha 因子")
        lines.append(f"- 已生成 Alpha 因子")
        if summary.alpha_correlation is not None:
            lines.append(f"- 与目标变量相关性: {summary.alpha_correlation:.4f}")
        lines.append("")
    
    return "\n".join(lines)
