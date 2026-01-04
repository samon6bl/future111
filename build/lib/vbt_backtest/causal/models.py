"""
Causal Analysis Data Models

因果分析数据模型定义，包含所有核心数据类。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Optional, Any, Literal
from enum import Enum
import numpy as np
import pandas as pd


# =============================================================================
# Aggregation Models
# =============================================================================

class CausalMethod(Enum):
    """
    因果分析方法枚举
    
    定义四种可选的因果分析方法：
    - PCMCI: 精确但慢 - 使用tigramite PCMCI算法
    - GRANGER: 快速但简单 - 使用statsmodels格兰杰检验
    - HYBRID: 先格兰杰筛选，再PCMCI精化
    - DYNOTEARS: 动态因果发现算法，支持GPU加速
    """
    PCMCI = "pcmci"       # 精确但慢 - 使用tigramite PCMCI算法
    GRANGER = "granger"   # 快速但简单 - 使用statsmodels格兰杰检验
    HYBRID = "hybrid"     # 先格兰杰筛选，再PCMCI精化
    DYNOTEARS = "dynotears"  # 动态因果发现算法，支持GPU加速


class IndependenceTestType(Enum):
    """
    条件独立性检验类型枚举
    
    定义三种可选的条件独立性检验方法：
    - LINEAR: ParCorr - 线性偏相关检验（默认）
    - GPDC: 高斯过程距离相关检验，用于非线性因果关系检测
    - CMIKNN: 基于k近邻的条件互信息检验，用于非线性因果关系检测
    """
    LINEAR = "linear"    # ParCorr - 线性偏相关
    GPDC = "gpdc"        # 高斯过程距离相关
    CMIKNN = "cmiknn"    # k近邻条件互信息


@dataclass
class NonlinearConfig:
    """
    非线性检验配置
    
    配置非线性条件独立性检验的参数，支持GPDC和CMIknn两种非线性检验方法，
    以及两阶段分析策略（先线性筛选再非线性验证）。
    
    Attributes:
        test_type: 条件独立性检验类型（LINEAR/GPDC/CMIKNN）
        gpdc_significance: GPDC显著性检验方法（默认"analytic"）
        gpdc_gp_params: GPDC高斯过程参数配置
        cmiknn_significance: CMIknn显著性检验方法（默认"shuffle_test"）
        cmiknn_knn: CMIknn的k近邻参数（默认0.1）
        cmiknn_shuffle_neighbors: CMIknn的shuffle邻居数（默认5）
        two_stage_analysis: 是否启用两阶段分析（默认False）
        linear_threshold: 线性筛选阈值（默认0.1）
    """
    test_type: IndependenceTestType = IndependenceTestType.LINEAR
    
    # GPDC 参数
    gpdc_significance: str = "analytic"
    gpdc_gp_params: Optional[Dict[str, Any]] = None
    
    # CMIknn 参数
    cmiknn_significance: str = "shuffle_test"
    cmiknn_knn: float = 0.1
    cmiknn_shuffle_neighbors: int = 5
    
    # 两阶段分析
    two_stage_analysis: bool = False
    linear_threshold: float = 0.1  # 线性筛选阈值


@dataclass
class DYNOTEARSConfig:
    """
    DYNOTEARS 算法配置
    
    配置DYNOTEARS动态因果发现算法的参数，支持GPU加速。
    
    Attributes:
        lambda_w: W矩阵正则化参数（默认0.05）
        lambda_a: A矩阵正则化参数（默认0.05）
        max_iter: 最大迭代次数（默认100）
        h_tol: DAG约束容差（默认1e-8）
        rho_max: 最大惩罚参数（默认1e16）
        w_threshold: 边权重阈值（默认0.3）
        use_gpu: 是否使用GPU加速（默认False）
        gpu_device: GPU设备ID（默认0）
    """
    lambda_w: float = 0.05      # W矩阵正则化
    lambda_a: float = 0.05      # A矩阵正则化
    max_iter: int = 100         # 最大迭代次数
    h_tol: float = 1e-8         # DAG约束容差
    rho_max: float = 1e16       # 最大惩罚参数
    w_threshold: float = 0.3    # 边权重阈值
    
    # GPU 配置
    use_gpu: bool = False
    gpu_device: int = 0         # GPU设备ID


@dataclass
class NonlinearStats:
    """
    非线性分析统计
    
    记录非线性分析的性能统计信息，包括计算时间、内存使用等。
    
    Attributes:
        test_type: 使用的检验类型
        computation_time: 计算时间（秒）
        memory_usage_mb: 内存使用量（MB）
        gpu_memory_mb: GPU内存使用量（MB），仅GPU模式下有值
        device_used: 使用的设备（"cpu"或"cuda"）
        linear_pairs_found: 线性阶段发现的变量对数（两阶段分析）
        nonlinear_pairs_verified: 非线性阶段验证的变量对数（两阶段分析）
        speedup_ratio: 相比全量非线性分析的加速比（两阶段分析）
    """
    test_type: str
    computation_time: float     # 秒
    memory_usage_mb: float      # MB
    gpu_memory_mb: Optional[float] = None
    device_used: str = "cpu"
    
    # 两阶段统计
    linear_pairs_found: Optional[int] = None
    nonlinear_pairs_verified: Optional[int] = None
    speedup_ratio: Optional[float] = None


@dataclass
class TwoStageResult:
    """
    两阶段分析结果
    
    存储两阶段分析（先线性筛选再非线性验证）的完整结果。
    
    Attributes:
        linear_edges: 线性阶段发现的因果边
        nonlinear_edges: 非线性阶段发现的因果边
        confirmed_edges: 两阶段都显著的因果边
        linear_only_edges: 仅线性阶段显著的因果边
        nonlinear_only_edges: 仅非线性阶段显著的因果边
        stats: 非线性分析统计信息
    """
    linear_edges: List['CausalEdge']
    nonlinear_edges: List['CausalEdge']
    confirmed_edges: List['CausalEdge']  # 两阶段都显著的边
    linear_only_edges: List['CausalEdge'] = field(default_factory=list)  # 仅线性显著
    nonlinear_only_edges: List['CausalEdge'] = field(default_factory=list)  # 仅非线性显著
    stats: Optional['NonlinearStats'] = None


class AggregationPeriod(Enum):
    """聚合周期枚举"""
    TICK_500MS = "500ms"
    MIN_1 = "1min"
    MIN_5 = "5min"
    MIN_15 = "15min"
    MIN_30 = "30min"
    HOUR_1 = "1h"  # Use lowercase 'h' for pandas compatibility
    DAILY = "1D"


@dataclass
class TickAggregatorConfig:
    """Tick聚合配置"""
    period: str = "5min"  # 聚合周期
    fill_method: Literal["ffill", "nan"] = "ffill"  # 缺失值填充方法
    include_open_interest: bool = True  # 是否包含持仓量
    include_turnover: bool = True  # 是否包含成交额


@dataclass
class AggregatedData:
    """聚合后的K线数据"""
    datetime: pd.DatetimeIndex
    open: pd.Series
    high: pd.Series
    low: pd.Series
    close: pd.Series
    volume: pd.Series
    open_interest: Optional[pd.Series] = None
    turnover: Optional[pd.Series] = None
    
    def to_dataframe(self) -> pd.DataFrame:
        """转换为DataFrame"""
        data = {
            'open': self.open,
            'high': self.high,
            'low': self.low,
            'close': self.close,
            'volume': self.volume,
        }
        if self.open_interest is not None:
            data['open_interest'] = self.open_interest
        if self.turnover is not None:
            data['turnover'] = self.turnover
        return pd.DataFrame(data, index=self.datetime)
    
    def to_price_data(self) -> 'PriceData':
        """转换为PriceData格式"""
        from vbt_backtest.data import PriceData
        return PriceData(
            close=self.close,
            open=self.open,
            high=self.high,
            low=self.low,
            volume=self.volume,
        )


# =============================================================================
# Preprocessing Models
# =============================================================================

@dataclass
class StationarityResult:
    """平稳性检验结果"""
    variable: str
    adf_statistic: float
    p_value: float
    is_stationary: bool
    critical_values: Dict[str, float] = field(default_factory=dict)


@dataclass
class CointegrationResult:
    """协整检验结果"""
    var1: str
    var2: str
    coint_statistic: float
    p_value: float
    is_cointegrated: bool
    coint_vector: Optional[np.ndarray] = None


@dataclass
class PreprocessResult:
    """预处理结果"""
    cleaned_data: pd.DataFrame
    stationary_vars: List[str]
    non_stationary_vars: List[str]
    cointegrated_pairs: List[Tuple[str, str]]
    stationarity_results: Dict[str, StationarityResult]
    cointegration_results: List[CointegrationResult]
    priority_vars: List[str]  # PCMCI优先变量池


@dataclass
class PreprocessorConfig:
    """预处理配置"""
    adf_significance: float = 0.05  # ADF检验显著性水平
    coint_significance: float = 0.05  # 协整检验显著性水平
    outlier_method: Literal["iqr", "zscore", "none"] = "iqr"
    iqr_multiplier: float = 1.5  # IQR异常值倍数


# =============================================================================
# PCMCI Models
# =============================================================================

@dataclass
class CausalEdge:
    """因果边"""
    cause: str  # 原因变量
    effect: str  # 结果变量
    lag: int  # 滞后阶数
    strength: float  # 因果强度
    p_value: float  # p值
    window_id: Optional[int] = None  # 窗口ID


@dataclass
class WindowResult:
    """单窗口PCMCI结果"""
    window_id: int
    start_idx: int
    end_idx: int
    edges: List[CausalEdge]
    val_matrix: np.ndarray  # 因果强度矩阵
    p_matrix: np.ndarray  # p值矩阵


# =============================================================================
# Granger Causality Models
# =============================================================================

@dataclass
class GrangerResult:
    """
    格兰杰检验结果
    
    存储单个变量对的格兰杰因果检验结果。
    
    Attributes:
        cause: 原因变量名
        effect: 结果变量名
        lag: 最显著的滞后阶数
        f_statistic: F统计量
        p_value: p值
        is_significant: 是否显著（p_value < significance_level）
    """
    cause: str
    effect: str
    lag: int
    f_statistic: float
    p_value: float
    is_significant: bool


@dataclass
class GrangerConfig:
    """
    格兰杰分析配置
    
    Attributes:
        max_lag: 最大滞后阶数
        significance_level: 显著性水平
        verbose: 是否输出详细日志
    """
    max_lag: int = 10
    significance_level: float = 0.05
    verbose: bool = False


@dataclass
class HybridStats:
    """
    混合分析统计信息
    
    记录混合模式（先格兰杰筛选再PCMCI精化）的执行统计。
    
    Attributes:
        total_var_pairs: 总变量对数
        granger_significant_pairs: 格兰杰显著对数
        pcmci_analyzed_pairs: PCMCI分析对数
        granger_time: 格兰杰耗时（秒）
        pcmci_time: PCMCI耗时（秒）
        total_time: 总耗时（秒）
        speedup_ratio: 相比纯PCMCI的加速比
    """
    total_var_pairs: int
    granger_significant_pairs: int
    pcmci_analyzed_pairs: int
    granger_time: float
    pcmci_time: float
    total_time: float
    speedup_ratio: float


@dataclass
class PCMCIConfig:
    """
    PCMCI配置（扩展版）
    
    支持方法选择和格兰杰预筛选配置。
    
    Attributes:
        significance_level: 显著性水平
        min_lag: 最小滞后
        max_lag: 最大滞后
        verbosity: 日志级别
        method: 分析方法（PCMCI/GRANGER/HYBRID）
        granger_prefilter: 是否启用格兰杰预筛选
        granger_threshold: 格兰杰显著性阈值
    """
    significance_level: float = 0.05  # 显著性水平
    min_lag: int = 1  # 最小滞后
    max_lag: int = 10  # 最大滞后
    verbosity: int = 0  # 日志级别
    
    # 新增字段 - 方法选择和格兰杰预筛选
    method: CausalMethod = CausalMethod.PCMCI  # 分析方法
    granger_prefilter: bool = False  # 是否启用格兰杰预筛选
    granger_threshold: float = 0.05  # 格兰杰显著性阈值
    
    # 周期适配参数
    PERIOD_PARAMS: Dict[str, Dict[str, int]] = field(default_factory=lambda: {
        'tick_500ms': {'min_lag': 0, 'max_lag': 5},
        '1min': {'min_lag': 1, 'max_lag': 10},
        '5min': {'min_lag': 2, 'max_lag': 8},
        '15min': {'min_lag': 1, 'max_lag': 6},
        '30min': {'min_lag': 1, 'max_lag': 4},
        '1H': {'min_lag': 1, 'max_lag': 6},
        'daily': {'min_lag': 3, 'max_lag': 14},
    })
    
    @classmethod
    def from_period(cls, period: str) -> 'PCMCIConfig':
        """根据数据周期创建配置"""
        default_params = {
            'tick_500ms': {'min_lag': 0, 'max_lag': 5},
            '1min': {'min_lag': 1, 'max_lag': 10},
            '5min': {'min_lag': 2, 'max_lag': 8},
            '15min': {'min_lag': 1, 'max_lag': 6},
            '30min': {'min_lag': 1, 'max_lag': 4},
            '1H': {'min_lag': 1, 'max_lag': 6},
            'daily': {'min_lag': 3, 'max_lag': 14},
        }
        params = default_params.get(period, {'min_lag': 1, 'max_lag': 10})
        return cls(**params)


# =============================================================================
# Stability Models
# =============================================================================

@dataclass
class StableCausalEdge:
    """稳定因果边"""
    cause: str
    effect: str
    lag: int
    occurrence_freq: float  # 出现频率
    avg_strength: float  # 平均因果强度
    strength_std: float  # 强度标准差
    avg_p_value: float  # 平均p值
    p_value_std: float  # p值标准差
    window_count: int  # 出现窗口数


@dataclass
class StabilityResult:
    """稳定性分析结果"""
    stable_edges: List[StableCausalEdge]
    all_edges_count: int  # 所有边总数
    stable_edges_count: int  # 稳定边数量
    stability_score: float  # 整体稳定性得分
    edge_frequency_map: Dict[Tuple[str, str, int], float] = field(default_factory=dict)


@dataclass
class StabilityConfig:
    """稳定性配置"""
    frequency_threshold: float = 0.8  # 频率阈值
    min_window_count: int = 3  # 最小窗口数


# =============================================================================
# Network Models
# =============================================================================

@dataclass
class CausalNetworkConfig:
    """因果网络配置"""
    node_size: int = 3000
    node_color: str = 'lightblue'
    edge_width_scale: float = 5.0
    font_size: int = 12
    figsize: Tuple[int, int] = (12, 8)


# =============================================================================
# Alpha Factor Models
# =============================================================================

@dataclass
class AlphaFactorResult:
    """Alpha因子结果"""
    factor_values: np.ndarray  # 因子值序列
    weights: Dict[str, float]  # 因果权重
    contributing_edges: List[StableCausalEdge]  # 贡献的因果边
    correlation_with_target: Optional[float] = None  # 与目标变量的相关性


# =============================================================================
# Report Models
# =============================================================================

@dataclass
class TradingSuggestion:
    """
    交易建议
    
    基于因果分析结果生成的交易信号建议。
    
    Attributes:
        signal_type: 信号类型 ("long", "short", "neutral")
        confidence: 置信度 (0-1)
        reasoning: 推理依据
        key_factors: 关键因子列表
    """
    signal_type: str  # "long", "short", "neutral"
    confidence: float  # 置信度 0-1
    reasoning: str  # 推理依据
    key_factors: List[str]  # 关键因子


@dataclass
class CausalReport:
    """
    因果分析报告
    
    包含因果图、强度矩阵、滞后结构、稳定性得分和交易建议。
    支持导出为Markdown格式，兼容DocumentManager存储。
    
    Attributes:
        causal_graph: NetworkX DiGraph因果网络图
        stable_edges: 稳定因果边列表
        val_matrix: 因果强度矩阵
        lag_structure: 滞后结构信息 (变量 -> 滞后阶数列表)
        stability_score: 稳定性得分 (0-1)
        edge_count: 稳定因果边数量
        trading_suggestions: 交易建议列表
        graph_base64: 因果网络图的Base64编码
        created_at: 报告创建时间
        data_period: 数据周期
        target_variable: 目标变量名
        method: 使用的分析方法（PCMCI/GRANGER/HYBRID/DYNOTEARS）
        analysis_time: 分析耗时（秒）
        var_count: 分析变量数量
        window_count: 分析窗口数量
        hybrid_stats: 混合分析统计信息
        nonlinear_stats: 非线性分析统计信息
    """
    causal_graph: Any  # NetworkX DiGraph对象
    stable_edges: List[StableCausalEdge] = field(default_factory=list)
    val_matrix: Optional[np.ndarray] = None  # 因果强度矩阵
    lag_structure: Dict[str, List[int]] = field(default_factory=dict)  # 滞后结构
    stability_score: float = 0.0  # 稳定性得分
    edge_count: int = 0  # 稳定因果边数量
    trading_suggestions: List[TradingSuggestion] = field(default_factory=list)  # 交易建议
    graph_base64: Optional[str] = None  # 图片Base64编码
    created_at: Optional[str] = None  # 创建时间 (ISO格式字符串)
    data_period: str = ""  # 数据周期
    target_variable: str = ""  # 目标变量
    
    # 新增字段 - 分析方法和性能信息
    method: Optional['CausalMethod'] = None  # 使用的分析方法
    analysis_time: float = 0.0  # 分析耗时（秒）
    var_count: int = 0  # 分析变量数量
    window_count: int = 0  # 分析窗口数量
    hybrid_stats: Optional['HybridStats'] = None  # 混合分析统计信息
    nonlinear_stats: Optional['NonlinearStats'] = None  # 非线性分析统计信息
    
    def __post_init__(self):
        """初始化后处理"""
        if self.created_at is None:
            from datetime import datetime
            self.created_at = datetime.now().isoformat()
        if self.edge_count == 0 and self.stable_edges:
            self.edge_count = len(self.stable_edges)
    
    def to_markdown(self) -> str:
        """
        导出为Markdown格式
        
        生成包含表格和Base64图片的Markdown报告，
        兼容DocumentManager存储。
        
        Returns:
            str: Markdown格式的报告内容
        """
        lines = [
            "# 期货因果分析报告",
            "",
        ]
        
        # 基本信息
        lines.append("## 基本信息")
        lines.append("")
        if self.created_at:
            lines.append(f"- **生成时间**: {self.created_at}")
        if self.data_period:
            lines.append(f"- **数据周期**: {self.data_period}")
        if self.target_variable:
            lines.append(f"- **目标变量**: {self.target_variable}")
        
        # 分析方法信息
        if self.method is not None:
            method_names = {
                CausalMethod.PCMCI: "PCMCI（精确模式）",
                CausalMethod.GRANGER: "Granger（快速模式）",
                CausalMethod.HYBRID: "Hybrid（混合模式）",
                CausalMethod.DYNOTEARS: "DYNOTEARS（动态因果发现）",
            }
            method_name = method_names.get(self.method, self.method.value)
            lines.append(f"- **分析方法**: {method_name}")
        lines.append("")
        
        # 性能统计信息
        lines.append("## 性能统计")
        lines.append("")
        if self.analysis_time > 0:
            lines.append(f"- **分析耗时**: {self.analysis_time:.2f} 秒")
        if self.var_count > 0:
            lines.append(f"- **分析变量数**: {self.var_count}")
        if self.window_count > 0:
            lines.append(f"- **分析窗口数**: {self.window_count}")
        
        # 混合模式详细统计
        if self.hybrid_stats is not None:
            lines.append(f"- **总变量对数**: {self.hybrid_stats.total_var_pairs}")
            lines.append(f"- **Granger显著对数**: {self.hybrid_stats.granger_significant_pairs}")
            lines.append(f"- **PCMCI分析对数**: {self.hybrid_stats.pcmci_analyzed_pairs}")
            lines.append(f"- **Granger耗时**: {self.hybrid_stats.granger_time:.2f} 秒")
            if self.hybrid_stats.pcmci_time > 0:
                lines.append(f"- **PCMCI耗时**: {self.hybrid_stats.pcmci_time:.2f} 秒")
            if self.hybrid_stats.speedup_ratio > 1.0:
                lines.append(f"- **加速比**: {self.hybrid_stats.speedup_ratio:.1f}x")
        
        # 非线性分析统计
        if self.nonlinear_stats is not None:
            lines.append("")
            lines.append("### 非线性分析统计")
            lines.append("")
            lines.append(f"- **检验类型**: {self.nonlinear_stats.test_type}")
            lines.append(f"- **计算时间**: {self.nonlinear_stats.computation_time:.2f} 秒")
            lines.append(f"- **内存使用**: {self.nonlinear_stats.memory_usage_mb:.2f} MB")
            lines.append(f"- **计算设备**: {self.nonlinear_stats.device_used}")
            if self.nonlinear_stats.gpu_memory_mb is not None:
                lines.append(f"- **GPU内存使用**: {self.nonlinear_stats.gpu_memory_mb:.2f} MB")
            if self.nonlinear_stats.linear_pairs_found is not None:
                lines.append(f"- **线性阶段发现对数**: {self.nonlinear_stats.linear_pairs_found}")
            if self.nonlinear_stats.nonlinear_pairs_verified is not None:
                lines.append(f"- **非线性验证对数**: {self.nonlinear_stats.nonlinear_pairs_verified}")
            if self.nonlinear_stats.speedup_ratio is not None and self.nonlinear_stats.speedup_ratio > 1.0:
                lines.append(f"- **两阶段加速比**: {self.nonlinear_stats.speedup_ratio:.1f}x")
        lines.append("")
        
        # 稳定性指标
        lines.append("## 稳定性指标")
        lines.append("")
        lines.append(f"- **稳定性得分**: {self.stability_score:.2%}")
        lines.append(f"- **稳定因果边数量**: {self.edge_count}")
        lines.append("")
        
        # 稳定因果关系表格
        lines.append("## 稳定因果关系")
        lines.append("")
        if self.stable_edges:
            lines.append("| 原因变量 | 结果变量 | 滞后阶数 | 因果强度 | 出现频率 |")
            lines.append("|----------|----------|----------|----------|----------|")
            for edge in self.stable_edges:
                lines.append(
                    f"| {edge.cause} | {edge.effect} | {edge.lag} | "
                    f"{edge.avg_strength:.4f} | {edge.occurrence_freq:.2%} |"
                )
        else:
            lines.append("*未发现稳定因果关系*")
        lines.append("")
        
        # 滞后结构
        if self.lag_structure:
            lines.append("## 滞后结构")
            lines.append("")
            lines.append("| 变量 | 滞后阶数 |")
            lines.append("|------|----------|")
            for var, lags in self.lag_structure.items():
                if isinstance(lags, list):
                    lags_str = ', '.join(map(str, lags))
                else:
                    lags_str = str(lags)
                lines.append(f"| {var} | {lags_str} |")
            lines.append("")
        
        # 交易建议
        lines.append("## 交易建议")
        lines.append("")
        if self.trading_suggestions:
            for i, suggestion in enumerate(self.trading_suggestions, 1):
                lines.append(f"### 建议 {i}")
                lines.append(f"- **信号类型**: {suggestion.signal_type}")
                lines.append(f"- **置信度**: {suggestion.confidence:.2%}")
                lines.append(f"- **推理依据**: {suggestion.reasoning}")
                lines.append(f"- **关键因子**: {', '.join(suggestion.key_factors)}")
                lines.append("")
        else:
            lines.append("*暂无交易建议*")
            lines.append("")
        
        # 因果网络图
        if self.graph_base64:
            lines.append("## 因果网络图")
            lines.append("")
            lines.append(f"![因果网络](data:image/png;base64,{self.graph_base64})")
            lines.append("")
        
        return "\n".join(lines)
    
    def to_dict(self) -> Dict[str, Any]:
        """
        转换为字典（用于存储和序列化）
        
        Returns:
            Dict[str, Any]: 包含所有关键信息的字典
        """
        result = {
            'created_at': self.created_at,
            'data_period': self.data_period,
            'target_variable': self.target_variable,
            'stability_score': self.stability_score,
            'edge_count': self.edge_count,
            'has_graph': self.causal_graph is not None,
            'lag_structure': self.lag_structure,
            'stable_edges': [
                {
                    'cause': e.cause,
                    'effect': e.effect,
                    'lag': e.lag,
                    'avg_strength': e.avg_strength,
                    'occurrence_freq': e.occurrence_freq,
                }
                for e in self.stable_edges
            ],
            'trading_suggestions': [
                {
                    'signal_type': s.signal_type,
                    'confidence': s.confidence,
                    'reasoning': s.reasoning,
                    'key_factors': s.key_factors,
                }
                for s in self.trading_suggestions
            ],
            # 新增字段
            'method': self.method.value if self.method else None,
            'analysis_time': self.analysis_time,
            'var_count': self.var_count,
            'window_count': self.window_count,
        }
        
        # 添加混合分析统计（如果存在）
        if self.hybrid_stats:
            result['hybrid_stats'] = {
                'total_var_pairs': self.hybrid_stats.total_var_pairs,
                'granger_significant_pairs': self.hybrid_stats.granger_significant_pairs,
                'pcmci_analyzed_pairs': self.hybrid_stats.pcmci_analyzed_pairs,
                'granger_time': self.hybrid_stats.granger_time,
                'pcmci_time': self.hybrid_stats.pcmci_time,
                'total_time': self.hybrid_stats.total_time,
                'speedup_ratio': self.hybrid_stats.speedup_ratio,
            }
        
        # 添加非线性分析统计（如果存在）
        if self.nonlinear_stats:
            result['nonlinear_stats'] = {
                'test_type': self.nonlinear_stats.test_type,
                'computation_time': self.nonlinear_stats.computation_time,
                'memory_usage_mb': self.nonlinear_stats.memory_usage_mb,
                'gpu_memory_mb': self.nonlinear_stats.gpu_memory_mb,
                'device_used': self.nonlinear_stats.device_used,
                'linear_pairs_found': self.nonlinear_stats.linear_pairs_found,
                'nonlinear_pairs_verified': self.nonlinear_stats.nonlinear_pairs_verified,
                'speedup_ratio': self.nonlinear_stats.speedup_ratio,
            }
        
        return result


# =============================================================================
# Main Result Model
# =============================================================================

@dataclass
class CausalAnalysisResult:
    """
    因果分析结果（扩展版）
    
    作为独立的分析结果类型，替代原有的RankIC检测流程。
    可直接用于因子评价和策略开发。
    
    Attributes:
        stable_edges: 稳定因果边列表
        causal_graph: NetworkX DiGraph因果网络图
        alpha_factor: Alpha因子结果
        report: 因果分析报告
        preprocess_result: 预处理结果
        stability_result: 稳定性分析结果
        stationary_vars: 平稳变量列表
        cointegrated_pairs: 协整变量对列表
        params: 分析参数配置
        method: 使用的分析方法（PCMCI/GRANGER/HYBRID/DYNOTEARS）
        analysis_time: 分析耗时（秒）
        hybrid_stats: 混合分析统计信息
        nonlinear_stats: 非线性分析统计信息
    """
    stable_edges: List[StableCausalEdge]
    causal_graph: Any  # NetworkX DiGraph对象
    alpha_factor: Optional[AlphaFactorResult] = None
    report: Optional[CausalReport] = None
    preprocess_result: Optional[PreprocessResult] = None
    stability_result: Optional[StabilityResult] = None
    stationary_vars: List[str] = field(default_factory=list)
    cointegrated_pairs: List[Tuple[str, str]] = field(default_factory=list)
    params: Dict[str, Any] = field(default_factory=dict)
    
    # 新增字段 - 方法和性能信息
    method: CausalMethod = CausalMethod.PCMCI  # 使用的分析方法
    analysis_time: float = 0.0  # 分析耗时（秒）
    hybrid_stats: Optional[HybridStats] = None  # 混合分析统计
    nonlinear_stats: Optional[NonlinearStats] = None  # 非线性分析统计
    
    def to_dict(self) -> Dict[str, Any]:
        """
        转换为字典（用于存储和序列化）
        
        Returns:
            Dict[str, Any]: 包含所有关键信息的字典
        """
        result = {
            'stable_edges_count': len(self.stable_edges),
            'has_alpha_factor': self.alpha_factor is not None,
            'stability_score': self.stability_result.stability_score if self.stability_result else 0.0,
            'edge_count': len(self.stable_edges),
            'alpha_correlation': (
                self.alpha_factor.correlation_with_target 
                if self.alpha_factor else None
            ),
            'stable_edges': [
                {
                    'cause': e.cause,
                    'effect': e.effect,
                    'lag': e.lag,
                    'avg_strength': e.avg_strength,
                    'occurrence_freq': e.occurrence_freq,
                }
                for e in self.stable_edges
            ],
            'stationary_vars': self.stationary_vars,
            'cointegrated_pairs': self.cointegrated_pairs,
            'params': self.params,
            # 新增字段
            'method': self.method.value,
            'analysis_time': self.analysis_time,
        }
        
        # 添加混合分析统计（如果存在）
        if self.hybrid_stats:
            result['hybrid_stats'] = {
                'total_var_pairs': self.hybrid_stats.total_var_pairs,
                'granger_significant_pairs': self.hybrid_stats.granger_significant_pairs,
                'pcmci_analyzed_pairs': self.hybrid_stats.pcmci_analyzed_pairs,
                'granger_time': self.hybrid_stats.granger_time,
                'pcmci_time': self.hybrid_stats.pcmci_time,
                'total_time': self.hybrid_stats.total_time,
                'speedup_ratio': self.hybrid_stats.speedup_ratio,
            }
        
        # 添加非线性分析统计（如果存在）
        if self.nonlinear_stats:
            result['nonlinear_stats'] = {
                'test_type': self.nonlinear_stats.test_type,
                'computation_time': self.nonlinear_stats.computation_time,
                'memory_usage_mb': self.nonlinear_stats.memory_usage_mb,
                'gpu_memory_mb': self.nonlinear_stats.gpu_memory_mb,
                'device_used': self.nonlinear_stats.device_used,
                'linear_pairs_found': self.nonlinear_stats.linear_pairs_found,
                'nonlinear_pairs_verified': self.nonlinear_stats.nonlinear_pairs_verified,
                'speedup_ratio': self.nonlinear_stats.speedup_ratio,
            }
        
        return result
    
    def get_target_edges(self, target_col: str) -> List[StableCausalEdge]:
        """
        获取指向目标变量的因果边
        
        Args:
            target_col: 目标变量名
            
        Returns:
            List[StableCausalEdge]: 指向目标变量的稳定因果边列表
        """
        return [e for e in self.stable_edges if e.effect == target_col]
    
    def get_lag_structure(self, target_col: str) -> Dict[str, int]:
        """
        获取滞后结构
        
        Args:
            target_col: 目标变量名
            
        Returns:
            Dict[str, int]: 原因变量 -> 滞后阶数的映射
        """
        return {e.cause: e.lag for e in self.get_target_edges(target_col)}
