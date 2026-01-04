# Design Document: Futures Causal Analysis System

## Overview

本设计文档描述了期货因果分析系统的架构设计，该系统用PCMCI因果分析替代原有的RankIC检测流程。系统通过以下核心流程实现因果因子发现：

1. **Tick数据聚合** - 将半秒Tick数据聚合为多周期K线
2. **协整检验** - 识别变量间的长期均衡关系
3. **PCMCI因果分析** - 识别短期动态因果关系
4. **稳定性检验** - 通过滚动窗口验证因果关系稳定性
5. **Alpha因子生成** - 将因果关系转化为可交易信号

### 核心优势

相比RankIC的相关性分析，PCMCI因果分析能够：
- 识别真正的因果驱动关系，避免伪相关
- 考虑时间滞后效应，捕捉领先-滞后关系
- 通过条件独立性检验排除混杂因素
- 提供因果强度和方向信息

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        FuturesCausalAnalyzer                                │
│  ┌───────────────────────────────────────────────────────────────────────┐ │
│  │                         Main Entry Point                               │ │
│  │  analyze() -> CausalAnalysisResult                                    │ │
│  └───────────────────────────────────────────────────────────────────────┘ │
│                                    │                                        │
│         ┌──────────────────────────┼──────────────────────────┐            │
│         ▼                          ▼                          ▼            │
│  ┌─────────────────┐    ┌─────────────────────┐    ┌─────────────────────┐│
│  │  TickAggregator │    │   Preprocessor      │    │   PCMCIAnalyzer     ││
│  │  aggregate()    │    │   preprocess()      │    │   run_pcmci()       ││
│  └─────────────────┘    └─────────────────────┘    └─────────────────────┘│
│         │                          │                          │            │
│         ▼                          ▼                          ▼            │
│  ┌─────────────────┐    ┌─────────────────────┐    ┌─────────────────────┐│
│  │  OHLCV K-lines  │    │  Stationarity Test  │    │  Rolling Windows    ││
│  │  Multi-period   │    │  Cointegration Test │    │  Causal Edges       ││
│  └─────────────────┘    │  Outlier Detection  │    └─────────────────────┘│
│                         └─────────────────────┘              │            │
│                                    │                          ▼            │
│                                    ▼              ┌─────────────────────┐ │
│                         ┌─────────────────────┐   │ StabilityAnalyzer   │ │
│                         │  Cointegrated Vars  │   │ identify_stable()   │ │
│                         │  Priority Pool      │   └─────────────────────┘ │
│                         └─────────────────────┘              │            │
│                                                               ▼            │
│  ┌─────────────────────────────────────────────────────────────────────┐  │
│  │                      Post-Processing                                 │  │
│  │  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────────┐  │  │
│  │  │ NetworkBuilder  │  │ AlphaGenerator  │  │ ReportGenerator     │  │  │
│  │  │ build_graph()   │  │ generate()      │  │ generate_report()   │  │  │
│  │  └─────────────────┘  └─────────────────┘  └─────────────────────┘  │  │
│  └─────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Components and Interfaces

### 1. TickAggregator

Tick数据聚合器，将半秒Tick数据聚合为不同周期的K线数据。

```python
from dataclasses import dataclass, field
from typing import Optional, List, Literal
from enum import Enum
import pandas as pd
import numpy as np


class AggregationPeriod(Enum):
    """聚合周期枚举"""
    TICK_500MS = "500ms"
    MIN_1 = "1min"
    MIN_5 = "5min"
    MIN_15 = "15min"
    MIN_30 = "30min"
    HOUR_1 = "1H"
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


class TickAggregator:
    """
    Tick数据聚合器
    
    将半秒Tick数据聚合为不同周期的K线数据，支持OHLCV、持仓量、成交额计算。
    """
    
    def __init__(self, config: Optional[TickAggregatorConfig] = None):
        self.config = config or TickAggregatorConfig()
    
    def aggregate(
        self,
        tick_data: pd.DataFrame,
        period: Optional[str] = None,
    ) -> AggregatedData:
        """
        聚合Tick数据为K线
        
        Args:
            tick_data: Tick数据，需包含datetime, price, volume列
            period: 聚合周期，覆盖配置中的周期
            
        Returns:
            AggregatedData: 聚合后的K线数据
        """
        period = period or self.config.period
        
        # 设置时间索引
        df = tick_data.copy()
        if 'datetime' in df.columns:
            df = df.set_index('datetime')
        
        # OHLCV聚合
        ohlcv = df['price'].resample(period).agg({
            'open': 'first',
            'high': 'max',
            'low': 'min',
            'close': 'last',
        })
        volume = df['volume'].resample(period).sum()
        
        # 持仓量（取周期末值）
        open_interest = None
        if self.config.include_open_interest and 'open_interest' in df.columns:
            open_interest = df['open_interest'].resample(period).last()
        
        # 成交额（周期累计）
        turnover = None
        if self.config.include_turnover and 'turnover' in df.columns:
            turnover = df['turnover'].resample(period).sum()
        
        # 缺失值处理
        if self.config.fill_method == "ffill":
            ohlcv = ohlcv.ffill()
            volume = volume.fillna(0)
            if open_interest is not None:
                open_interest = open_interest.ffill()
        
        return AggregatedData(
            datetime=ohlcv.index,
            open=ohlcv['open'],
            high=ohlcv['high'],
            low=ohlcv['low'],
            close=ohlcv['close'],
            volume=volume,
            open_interest=open_interest,
            turnover=turnover,
        )
    
    def aggregate_multi_period(
        self,
        tick_data: pd.DataFrame,
        periods: List[str],
    ) -> dict[str, AggregatedData]:
        """
        聚合为多个周期的K线
        
        Args:
            tick_data: Tick数据
            periods: 周期列表，如 ["1min", "5min", "15min"]
            
        Returns:
            dict: 周期 -> AggregatedData 的映射
        """
        return {period: self.aggregate(tick_data, period) for period in periods}
```

### 2. Preprocessor (数据预处理器)

负责平稳性检验、协整分析和异常值处理。

```python
from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Optional
import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import adfuller, coint


@dataclass
class StationarityResult:
    """平稳性检验结果"""
    variable: str
    adf_statistic: float
    p_value: float
    is_stationary: bool
    critical_values: Dict[str, float]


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


class Preprocessor:
    """
    数据预处理器
    
    执行平稳性检验、协整分析和异常值处理。
    """
    
    def __init__(self, config: Optional[PreprocessorConfig] = None):
        self.config = config or PreprocessorConfig()
    
    def preprocess(
        self,
        data: pd.DataFrame,
        target_col: str = "close_return",
    ) -> PreprocessResult:
        """
        执行完整预处理流程
        
        Args:
            data: 输入数据
            target_col: 目标变量列名
            
        Returns:
            PreprocessResult: 预处理结果
        """
        # 1. 异常值处理
        cleaned_data = self._handle_outliers(data)
        
        # 2. 平稳性检验
        stationarity_results = {}
        stationary_vars = []
        non_stationary_vars = []
        
        for col in cleaned_data.columns:
            if col == 'datetime':
                continue
            result = self._test_stationarity(cleaned_data[col], col)
            stationarity_results[col] = result
            if result.is_stationary:
                stationary_vars.append(col)
            else:
                non_stationary_vars.append(col)
        
        # 3. 协整检验（仅对非平稳变量）
        cointegration_results = []
        cointegrated_pairs = []
        
        if len(non_stationary_vars) >= 2:
            for i in range(len(non_stationary_vars)):
                for j in range(i + 1, len(non_stationary_vars)):
                    var1, var2 = non_stationary_vars[i], non_stationary_vars[j]
                    result = self._test_cointegration(
                        cleaned_data[var1], cleaned_data[var2], var1, var2
                    )
                    cointegration_results.append(result)
                    if result.is_cointegrated:
                        cointegrated_pairs.append((var1, var2))
        
        # 4. 构建优先变量池
        priority_vars = self._build_priority_pool(
            cointegrated_pairs, stationary_vars, target_col
        )
        
        return PreprocessResult(
            cleaned_data=cleaned_data,
            stationary_vars=stationary_vars,
            non_stationary_vars=non_stationary_vars,
            cointegrated_pairs=cointegrated_pairs,
            stationarity_results=stationarity_results,
            cointegration_results=cointegration_results,
            priority_vars=priority_vars,
        )
    
    def _test_stationarity(self, series: pd.Series, name: str) -> StationarityResult:
        """ADF平稳性检验"""
        clean_series = series.dropna()
        if len(clean_series) < 20:
            return StationarityResult(
                variable=name,
                adf_statistic=0.0,
                p_value=1.0,
                is_stationary=False,
                critical_values={},
            )
        
        result = adfuller(clean_series, autolag='AIC')
        return StationarityResult(
            variable=name,
            adf_statistic=result[0],
            p_value=result[1],
            is_stationary=result[1] < self.config.adf_significance,
            critical_values=result[4],
        )
    
    def _test_cointegration(
        self, series1: pd.Series, series2: pd.Series, name1: str, name2: str
    ) -> CointegrationResult:
        """EG协整检验"""
        # 对齐数据
        combined = pd.concat([series1, series2], axis=1).dropna()
        if len(combined) < 30:
            return CointegrationResult(
                var1=name1, var2=name2,
                coint_statistic=0.0, p_value=1.0,
                is_cointegrated=False,
            )
        
        coint_stat, p_value, crit_values = coint(combined.iloc[:, 0], combined.iloc[:, 1])
        return CointegrationResult(
            var1=name1,
            var2=name2,
            coint_statistic=coint_stat,
            p_value=p_value,
            is_cointegrated=p_value < self.config.coint_significance,
        )
    
    def _handle_outliers(self, data: pd.DataFrame) -> pd.DataFrame:
        """异常值处理"""
        if self.config.outlier_method == "none":
            return data.copy()
        
        cleaned = data.copy()
        for col in cleaned.columns:
            if col == 'datetime' or not np.issubdtype(cleaned[col].dtype, np.number):
                continue
            
            if self.config.outlier_method == "iqr":
                q1 = cleaned[col].quantile(0.25)
                q3 = cleaned[col].quantile(0.75)
                iqr = q3 - q1
                lower = q1 - self.config.iqr_multiplier * iqr
                upper = q3 + self.config.iqr_multiplier * iqr
                cleaned[col] = cleaned[col].clip(lower, upper)
        
        return cleaned
    
    def _build_priority_pool(
        self,
        cointegrated_pairs: List[Tuple[str, str]],
        stationary_vars: List[str],
        target_col: str,
    ) -> List[str]:
        """构建PCMCI优先变量池"""
        # 优先使用协整变量
        priority = set()
        for var1, var2 in cointegrated_pairs:
            priority.add(var1)
            priority.add(var2)
        
        # 确保目标变量在池中
        if target_col not in priority:
            priority.add(target_col)
        
        # 如果协整变量不足，补充平稳变量
        if len(priority) < 3:
            for var in stationary_vars:
                if var not in priority:
                    priority.add(var)
                if len(priority) >= 5:
                    break
        
        return list(priority)
```

### 3. PCMCIAnalyzer

PCMCI因果分析器，执行滚动窗口因果发现。

```python
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
import numpy as np
import pandas as pd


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


@dataclass
class PCMCIConfig:
    """PCMCI配置"""
    significance_level: float = 0.05  # 显著性水平
    min_lag: int = 1  # 最小滞后
    max_lag: int = 10  # 最大滞后
    verbosity: int = 0  # 日志级别
    
    # 周期适配参数
    PERIOD_PARAMS = {
        'tick_500ms': {'min_lag': 0, 'max_lag': 5},
        '1min': {'min_lag': 1, 'max_lag': 10},
        '5min': {'min_lag': 2, 'max_lag': 8},
        '15min': {'min_lag': 1, 'max_lag': 6},
        '30min': {'min_lag': 1, 'max_lag': 4},
        '1H': {'min_lag': 1, 'max_lag': 6},
        'daily': {'min_lag': 3, 'max_lag': 14},
    }
    
    @classmethod
    def from_period(cls, period: str) -> 'PCMCIConfig':
        """根据数据周期创建配置"""
        params = cls.PERIOD_PARAMS.get(period, {'min_lag': 1, 'max_lag': 10})
        return cls(**params)


class PCMCIAnalyzer:
    """
    PCMCI因果分析器
    
    使用tigramite库执行PCMCI因果发现算法。
    """
    
    def __init__(self, config: Optional[PCMCIConfig] = None):
        self.config = config or PCMCIConfig()
        self._check_tigramite()
    
    def _check_tigramite(self):
        """检查tigramite库是否可用"""
        try:
            from tigramite import data_processing as pp
            from tigramite.pcmci import PCMCI
            from tigramite.independence_tests import ParCorr
            self._tigramite_available = True
        except ImportError:
            self._tigramite_available = False
    
    def run_rolling_pcmci(
        self,
        data: pd.DataFrame,
        var_names: List[str],
        window_sizes: List[int],
    ) -> Dict[int, List[WindowResult]]:
        """
        滚动窗口PCMCI分析
        
        Args:
            data: 输入数据
            var_names: 变量名列表
            window_sizes: 窗口大小列表
            
        Returns:
            Dict[int, List[WindowResult]]: 窗口大小 -> 窗口结果列表
        """
        if not self._tigramite_available:
            raise ImportError("tigramite library is required for PCMCI analysis")
        
        results = {}
        for window_size in window_sizes:
            results[window_size] = self._run_single_window_size(
                data, var_names, window_size
            )
        return results
    
    def _run_single_window_size(
        self,
        data: pd.DataFrame,
        var_names: List[str],
        window_size: int,
    ) -> List[WindowResult]:
        """执行单个窗口大小的滚动分析"""
        from tigramite import data_processing as pp
        from tigramite.pcmci import PCMCI
        from tigramite.independence_tests import ParCorr
        
        # 提取分析变量
        analysis_data = data[var_names].dropna()
        if len(analysis_data) < window_size:
            return []
        
        n_windows = len(analysis_data) - window_size + 1
        window_results = []
        
        for window_id, start in enumerate(range(n_windows)):
            end = start + window_size
            window_data = analysis_data.iloc[start:end].values
            
            # 创建tigramite数据框
            dataframe = pp.DataFrame(window_data, var_names=var_names)
            
            # 初始化PCMCI
            pcmci = PCMCI(
                dataframe=dataframe,
                cond_ind_test=ParCorr(),
                verbosity=self.config.verbosity,
            )
            
            # 运行PCMCI
            results = pcmci.run_pcmci(
                tau_max=self.config.max_lag,
                pc_alpha=self.config.significance_level,
            )
            
            # 提取显著因果边
            edges = self._extract_significant_edges(
                results, var_names, window_id
            )
            
            window_results.append(WindowResult(
                window_id=window_id,
                start_idx=start,
                end_idx=end,
                edges=edges,
                val_matrix=results['val_matrix'],
                p_matrix=results['p_matrix'],
            ))
        
        return window_results
    
    def _extract_significant_edges(
        self,
        results: Dict[str, np.ndarray],
        var_names: List[str],
        window_id: int,
    ) -> List[CausalEdge]:
        """提取显著因果边"""
        edges = []
        p_matrix = results['p_matrix']
        val_matrix = results['val_matrix']
        
        n_vars = len(var_names)
        for lag in range(1, self.config.max_lag + 1):
            for i in range(n_vars):
                for j in range(n_vars):
                    if p_matrix[lag, i, j] < self.config.significance_level:
                        edges.append(CausalEdge(
                            cause=var_names[i],
                            effect=var_names[j],
                            lag=lag,
                            strength=val_matrix[lag, i, j],
                            p_value=p_matrix[lag, i, j],
                            window_id=window_id,
                        ))
        
        return edges
```

继续添加剩余组件...



### 4. StabilityAnalyzer

稳定性分析器，识别跨窗口稳定的因果关系。

```python
from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Optional
import numpy as np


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
    edge_frequency_map: Dict[Tuple[str, str, int], float]  # 边频率映射


@dataclass
class StabilityConfig:
    """稳定性配置"""
    frequency_threshold: float = 0.8  # 频率阈值
    min_window_count: int = 3  # 最小窗口数


class StabilityAnalyzer:
    """
    稳定性分析器
    
    从多窗口PCMCI结果中识别稳定的因果关系。
    """
    
    def __init__(self, config: Optional[StabilityConfig] = None):
        self.config = config or StabilityConfig()
    
    def identify_stable_causality(
        self,
        window_results: Dict[int, List[WindowResult]],
    ) -> StabilityResult:
        """
        识别稳定因果关系
        
        Args:
            window_results: 窗口大小 -> 窗口结果列表
            
        Returns:
            StabilityResult: 稳定性分析结果
        """
        # 收集所有因果边
        all_edges = []
        for window_size, results in window_results.items():
            for window_result in results:
                all_edges.extend(window_result.edges)
        
        if not all_edges:
            return StabilityResult(
                stable_edges=[],
                all_edges_count=0,
                stable_edges_count=0,
                stability_score=0.0,
                edge_frequency_map={},
            )
        
        # 统计边出现频率
        total_windows = sum(len(results) for results in window_results.values())
        edge_stats = self._aggregate_edge_stats(all_edges, total_windows)
        
        # 筛选稳定边
        stable_edges = []
        for edge_id, stats in edge_stats.items():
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
        
        # 计算稳定性得分
        unique_edges = len(edge_stats)
        stability_score = len(stable_edges) / unique_edges if unique_edges > 0 else 0.0
        
        return StabilityResult(
            stable_edges=stable_edges,
            all_edges_count=len(all_edges),
            stable_edges_count=len(stable_edges),
            stability_score=stability_score,
            edge_frequency_map={k: v['freq'] for k, v in edge_stats.items()},
        )
    
    def _aggregate_edge_stats(
        self,
        edges: List[CausalEdge],
        total_windows: int,
    ) -> Dict[Tuple[str, str, int], Dict]:
        """聚合边统计信息"""
        edge_data = {}
        
        for edge in edges:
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
                'freq': data['count'] / total_windows,
                'count': data['count'],
                'avg_strength': np.mean(strengths),
                'strength_std': np.std(strengths),
                'avg_p_value': np.mean(p_values),
                'p_value_std': np.std(p_values),
            }
        
        return stats
```

### 5. CausalNetworkBuilder

因果网络构建器，生成NetworkX有向图。

```python
from dataclasses import dataclass
from typing import List, Optional
import io
import base64


@dataclass
class CausalNetworkConfig:
    """因果网络配置"""
    node_size: int = 3000
    node_color: str = 'lightblue'
    edge_width_scale: float = 5.0
    font_size: int = 12
    figsize: tuple = (12, 8)


class CausalNetworkBuilder:
    """
    因果网络构建器
    
    将稳定因果边构建为NetworkX有向图并可视化。
    """
    
    def __init__(self, config: Optional[CausalNetworkConfig] = None):
        self.config = config or CausalNetworkConfig()
    
    def build_graph(self, stable_edges: List[StableCausalEdge]):
        """
        构建因果网络图
        
        Args:
            stable_edges: 稳定因果边列表
            
        Returns:
            nx.DiGraph: NetworkX有向图
        """
        import networkx as nx
        
        G = nx.DiGraph()
        
        for edge in stable_edges:
            G.add_edge(
                edge.cause,
                edge.effect,
                lag=edge.lag,
                strength=edge.avg_strength,
                freq=edge.occurrence_freq,
            )
        
        return G
    
    def visualize(
        self,
        graph,
        title: str = "期货因果网络",
        save_path: Optional[str] = None,
    ) -> Optional[str]:
        """
        可视化因果网络
        
        Args:
            graph: NetworkX图
            title: 图标题
            save_path: 保存路径
            
        Returns:
            Optional[str]: Base64编码的图片（如果不保存文件）
        """
        import matplotlib.pyplot as plt
        import matplotlib
        matplotlib.rcParams['font.sans-serif'] = ['SimHei', 'DejaVu Sans']
        matplotlib.rcParams['axes.unicode_minus'] = False
        
        if len(graph.nodes) == 0:
            return None
        
        import networkx as nx
        
        fig, ax = plt.subplots(figsize=self.config.figsize)
        pos = nx.spring_layout(graph, k=3, seed=42)
        
        # 绘制节点
        nx.draw_networkx_nodes(
            graph, pos,
            node_size=self.config.node_size,
            node_color=self.config.node_color,
            alpha=0.8,
            ax=ax,
        )
        
        # 绘制边（按强度设置宽度）
        edges = graph.edges(data=True)
        edge_widths = [abs(d['strength']) * self.config.edge_width_scale for (u, v, d) in edges]
        nx.draw_networkx_edges(
            graph, pos,
            width=edge_widths,
            alpha=0.6,
            arrowstyle='->',
            arrowsize=20,
            ax=ax,
        )
        
        # 绘制标签
        nx.draw_networkx_labels(
            graph, pos,
            font_size=self.config.font_size,
            font_weight='bold',
            ax=ax,
        )
        
        # 绘制边属性
        edge_labels = {
            (u, v): f"lag={d['lag']}\nstr={d['strength']:.2f}"
            for (u, v, d) in edges
        }
        nx.draw_networkx_edge_labels(graph, pos, edge_labels, font_size=10, ax=ax)
        
        ax.set_title(title, fontsize=16)
        ax.axis('off')
        
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            plt.close()
            return None
        else:
            # 返回Base64编码
            buf = io.BytesIO()
            plt.savefig(buf, format='png', dpi=150, bbox_inches='tight')
            plt.close()
            buf.seek(0)
            return base64.b64encode(buf.read()).decode('utf-8')
```

### 6. AlphaFactorGenerator

Alpha因子生成器，将因果关系转化为交易信号。

```python
from dataclasses import dataclass
from typing import List, Dict, Optional
import numpy as np
import pandas as pd


@dataclass
class AlphaFactorResult:
    """Alpha因子结果"""
    factor_values: np.ndarray  # 因子值序列
    weights: Dict[str, float]  # 因果权重
    contributing_edges: List[StableCausalEdge]  # 贡献的因果边
    correlation_with_target: Optional[float] = None  # 与目标变量的相关性


class AlphaFactorGenerator:
    """
    Alpha因子生成器
    
    基于因果关系生成可交易的Alpha因子。
    """
    
    def generate(
        self,
        data: pd.DataFrame,
        stable_edges: List[StableCausalEdge],
        target_col: str,
    ) -> Optional[AlphaFactorResult]:
        """
        生成Alpha因子
        
        Args:
            data: 原始数据
            stable_edges: 稳定因果边
            target_col: 目标变量
            
        Returns:
            Optional[AlphaFactorResult]: Alpha因子结果
        """
        # 筛选指向目标变量的因果边
        target_edges = [e for e in stable_edges if e.effect == target_col]
        
        if not target_edges:
            return None
        
        # 计算因果权重（按强度归一化）
        total_strength = sum(abs(e.avg_strength) for e in target_edges)
        weights = {
            e.cause: abs(e.avg_strength) / total_strength
            for e in target_edges
        }
        
        # 生成因子（滞后对齐 + 加权求和）
        alpha = np.zeros(len(data))
        
        for edge in target_edges:
            cause_col = edge.cause
            weight = weights[cause_col]
            lag = edge.lag
            
            # 标准化原因变量
            cause_series = data[cause_col]
            cause_std = (cause_series - cause_series.mean()) / cause_series.std()
            
            # 滞后对齐并加权
            alpha += weight * cause_std.shift(lag).fillna(0).values
        
        # 因子标准化
        alpha_mean = np.nanmean(alpha)
        alpha_std = np.nanstd(alpha)
        if alpha_std > 0:
            alpha = (alpha - alpha_mean) / alpha_std
        
        # 计算与目标的相关性
        correlation = None
        if target_col in data.columns:
            target_values = data[target_col].values
            valid_mask = ~(np.isnan(alpha) | np.isnan(target_values))
            if valid_mask.sum() > 10:
                correlation = np.corrcoef(alpha[valid_mask], target_values[valid_mask])[0, 1]
        
        return AlphaFactorResult(
            factor_values=alpha,
            weights=weights,
            contributing_edges=target_edges,
            correlation_with_target=correlation,
        )
```

### 7. CausalReportGenerator

因果分析报告生成器。

```python
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any
from datetime import datetime
import json


@dataclass
class TradingSuggestion:
    """交易建议"""
    signal_type: str  # "long", "short", "neutral"
    confidence: float  # 置信度 0-1
    reasoning: str  # 推理依据
    key_factors: List[str]  # 关键因子


@dataclass
class CausalReport:
    """因果分析报告"""
    # 基本信息
    created_at: datetime = field(default_factory=datetime.now)
    data_period: str = ""
    target_variable: str = ""
    
    # 因果结构
    causal_graph: Any = None  # NetworkX DiGraph
    stable_edges: List[StableCausalEdge] = field(default_factory=list)
    val_matrix: Optional[np.ndarray] = None
    lag_structure: Dict[str, int] = field(default_factory=dict)
    
    # 稳定性指标
    stability_score: float = 0.0
    edge_count: int = 0
    
    # 交易建议
    trading_suggestions: List[TradingSuggestion] = field(default_factory=list)
    
    # 可视化
    network_image_base64: Optional[str] = None
    
    def to_markdown(self) -> str:
        """导出为Markdown格式"""
        lines = [
            "# 期货因果分析报告",
            "",
            f"**生成时间**: {self.created_at.strftime('%Y-%m-%d %H:%M:%S')}",
            f"**数据周期**: {self.data_period}",
            f"**目标变量**: {self.target_variable}",
            "",
            "## 稳定性指标",
            "",
            f"- 稳定性得分: {self.stability_score:.2%}",
            f"- 稳定因果边数量: {self.edge_count}",
            "",
            "## 稳定因果关系",
            "",
        ]
        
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
        
        lines.extend([
            "",
            "## 滞后结构",
            "",
        ])
        
        if self.lag_structure:
            for var, lag in self.lag_structure.items():
                lines.append(f"- {var}: 滞后 {lag} 期")
        
        lines.extend([
            "",
            "## 交易建议",
            "",
        ])
        
        if self.trading_suggestions:
            for i, suggestion in enumerate(self.trading_suggestions, 1):
                lines.extend([
                    f"### 建议 {i}",
                    f"- **信号类型**: {suggestion.signal_type}",
                    f"- **置信度**: {suggestion.confidence:.2%}",
                    f"- **推理依据**: {suggestion.reasoning}",
                    f"- **关键因子**: {', '.join(suggestion.key_factors)}",
                    "",
                ])
        else:
            lines.append("*暂无交易建议*")
        
        # 嵌入因果网络图
        if self.network_image_base64:
            lines.extend([
                "",
                "## 因果网络图",
                "",
                f"![因果网络](data:image/png;base64,{self.network_image_base64})",
            ])
        
        return "\n".join(lines)
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            'created_at': self.created_at.isoformat(),
            'data_period': self.data_period,
            'target_variable': self.target_variable,
            'stability_score': self.stability_score,
            'edge_count': self.edge_count,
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
            'lag_structure': self.lag_structure,
            'trading_suggestions': [
                {
                    'signal_type': s.signal_type,
                    'confidence': s.confidence,
                    'reasoning': s.reasoning,
                    'key_factors': s.key_factors,
                }
                for s in self.trading_suggestions
            ],
        }


class CausalReportGenerator:
    """
    因果分析报告生成器
    
    整合分析结果生成完整报告，支持LLM辅助生成交易建议。
    """
    
    def __init__(self, llm_parser=None):
        """
        Args:
            llm_parser: LLMParser实例（可选，用于生成交易建议）
        """
        self.llm_parser = llm_parser
    
    def generate_report(
        self,
        stability_result: StabilityResult,
        causal_graph,
        network_image_base64: Optional[str],
        data_period: str,
        target_variable: str,
        alpha_result: Optional[AlphaFactorResult] = None,
    ) -> CausalReport:
        """
        生成因果分析报告
        
        Args:
            stability_result: 稳定性分析结果
            causal_graph: 因果网络图
            network_image_base64: 网络图Base64编码
            data_period: 数据周期
            target_variable: 目标变量
            alpha_result: Alpha因子结果
            
        Returns:
            CausalReport: 因果分析报告
        """
        # 构建滞后结构
        lag_structure = {}
        for edge in stability_result.stable_edges:
            if edge.effect == target_variable:
                lag_structure[edge.cause] = edge.lag
        
        # 生成交易建议
        trading_suggestions = self._generate_trading_suggestions(
            stability_result.stable_edges,
            target_variable,
            alpha_result,
        )
        
        return CausalReport(
            data_period=data_period,
            target_variable=target_variable,
            causal_graph=causal_graph,
            stable_edges=stability_result.stable_edges,
            lag_structure=lag_structure,
            stability_score=stability_result.stability_score,
            edge_count=stability_result.stable_edges_count,
            trading_suggestions=trading_suggestions,
            network_image_base64=network_image_base64,
        )
    
    def _generate_trading_suggestions(
        self,
        stable_edges: List[StableCausalEdge],
        target_variable: str,
        alpha_result: Optional[AlphaFactorResult],
    ) -> List[TradingSuggestion]:
        """生成交易建议"""
        suggestions = []
        
        # 基于因果强度生成基础建议
        target_edges = [e for e in stable_edges if e.effect == target_variable]
        
        if not target_edges:
            return suggestions
        
        # 计算综合信号
        positive_strength = sum(e.avg_strength for e in target_edges if e.avg_strength > 0)
        negative_strength = sum(abs(e.avg_strength) for e in target_edges if e.avg_strength < 0)
        
        if positive_strength > negative_strength * 1.5:
            signal_type = "long"
            confidence = min(0.9, positive_strength / (positive_strength + negative_strength + 0.1))
        elif negative_strength > positive_strength * 1.5:
            signal_type = "short"
            confidence = min(0.9, negative_strength / (positive_strength + negative_strength + 0.1))
        else:
            signal_type = "neutral"
            confidence = 0.5
        
        key_factors = [e.cause for e in sorted(target_edges, key=lambda x: abs(x.avg_strength), reverse=True)[:3]]
        
        suggestions.append(TradingSuggestion(
            signal_type=signal_type,
            confidence=confidence,
            reasoning=f"基于{len(target_edges)}个稳定因果关系的综合分析",
            key_factors=key_factors,
        ))
        
        return suggestions
```


### 8. FuturesCausalAnalyzer (主入口类)

整合所有组件的主入口类。

```python
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
import pandas as pd
import numpy as np


@dataclass
class CausalAnalysisResult:
    """因果分析结果（用于BacktestResult集成）"""
    stable_edges: List[StableCausalEdge]
    causal_graph: Any  # NetworkX DiGraph
    alpha_factor: Optional[np.ndarray]
    report: CausalReport
    stability_score: float
    edge_count: int
    alpha_correlation: Optional[float] = None


@dataclass
class FuturesCausalAnalyzerConfig:
    """因果分析器配置"""
    # 聚合配置
    aggregator_config: TickAggregatorConfig = field(default_factory=TickAggregatorConfig)
    # 预处理配置
    preprocessor_config: PreprocessorConfig = field(default_factory=PreprocessorConfig)
    # PCMCI配置
    pcmci_config: PCMCIConfig = field(default_factory=PCMCIConfig)
    # 稳定性配置
    stability_config: StabilityConfig = field(default_factory=StabilityConfig)
    # 网络配置
    network_config: CausalNetworkConfig = field(default_factory=CausalNetworkConfig)
    
    # 分析参数
    target_col: str = "close_return"
    window_sizes: List[int] = field(default_factory=lambda: [60, 120, 252])
    data_period: str = "5min"


class FuturesCausalAnalyzer:
    """
    期货因果分析器
    
    整合预处理、PCMCI分析、稳定因果识别和因子转化的主入口类。
    
    使用示例:
    ```python
    analyzer = FuturesCausalAnalyzer(config)
    result = analyzer.analyze(tick_data)
    
    # 获取Alpha因子
    alpha = result.alpha_factor
    
    # 获取报告
    report_md = result.report.to_markdown()
    ```
    """
    
    def __init__(self, config: Optional[FuturesCausalAnalyzerConfig] = None):
        self.config = config or FuturesCausalAnalyzerConfig()
        
        # 初始化组件
        self.aggregator = TickAggregator(self.config.aggregator_config)
        self.preprocessor = Preprocessor(self.config.preprocessor_config)
        self.pcmci_analyzer = PCMCIAnalyzer(self.config.pcmci_config)
        self.stability_analyzer = StabilityAnalyzer(self.config.stability_config)
        self.network_builder = CausalNetworkBuilder(self.config.network_config)
        self.alpha_generator = AlphaFactorGenerator()
        self.report_generator = CausalReportGenerator()
        
        # 中间结果存储
        self.preprocess_result: Optional[PreprocessResult] = None
        self.pcmci_results: Optional[Dict[int, List[WindowResult]]] = None
        self.stability_result: Optional[StabilityResult] = None
    
    def analyze(
        self,
        data: pd.DataFrame,
        aggregate_period: Optional[str] = None,
    ) -> CausalAnalysisResult:
        """
        执行完整因果分析流程
        
        Args:
            data: 输入数据（Tick数据或已聚合的K线数据）
            aggregate_period: 聚合周期（如果需要聚合）
            
        Returns:
            CausalAnalysisResult: 因果分析结果
        """
        # 1. 数据聚合（如果需要）
        if aggregate_period:
            aggregated = self.aggregator.aggregate(data, aggregate_period)
            analysis_data = aggregated.to_dataframe()
            # 计算收益率
            analysis_data['close_return'] = analysis_data['close'].pct_change()
        else:
            analysis_data = data.copy()
        
        # 2. 数据预处理
        self.preprocess_result = self.preprocessor.preprocess(
            analysis_data, self.config.target_col
        )
        
        # 3. PCMCI因果分析
        self.pcmci_results = self.pcmci_analyzer.run_rolling_pcmci(
            self.preprocess_result.cleaned_data,
            self.preprocess_result.priority_vars,
            self.config.window_sizes,
        )
        
        # 4. 稳定性分析
        self.stability_result = self.stability_analyzer.identify_stable_causality(
            self.pcmci_results
        )
        
        # 5. 构建因果网络
        causal_graph = self.network_builder.build_graph(
            self.stability_result.stable_edges
        )
        
        # 6. 可视化
        network_image = self.network_builder.visualize(
            causal_graph,
            title=f"期货因果网络（{self.config.data_period}周期）",
        )
        
        # 7. 生成Alpha因子
        alpha_result = self.alpha_generator.generate(
            self.preprocess_result.cleaned_data,
            self.stability_result.stable_edges,
            self.config.target_col,
        )
        
        # 8. 生成报告
        report = self.report_generator.generate_report(
            self.stability_result,
            causal_graph,
            network_image,
            self.config.data_period,
            self.config.target_col,
            alpha_result,
        )
        
        return CausalAnalysisResult(
            stable_edges=self.stability_result.stable_edges,
            causal_graph=causal_graph,
            alpha_factor=alpha_result.factor_values if alpha_result else None,
            report=report,
            stability_score=self.stability_result.stability_score,
            edge_count=self.stability_result.stable_edges_count,
            alpha_correlation=alpha_result.correlation_with_target if alpha_result else None,
        )
    
    def analyze_multi_period(
        self,
        tick_data: pd.DataFrame,
        periods: List[str],
    ) -> Dict[str, CausalAnalysisResult]:
        """
        多周期因果分析
        
        Args:
            tick_data: Tick数据
            periods: 周期列表
            
        Returns:
            Dict[str, CausalAnalysisResult]: 周期 -> 分析结果
        """
        results = {}
        for period in periods:
            self.config.data_period = period
            self.config.pcmci_config = PCMCIConfig.from_period(period)
            results[period] = self.analyze(tick_data, aggregate_period=period)
        return results
```

## Data Models

### 核心数据结构汇总

```python
# 因果边
@dataclass
class CausalEdge:
    cause: str
    effect: str
    lag: int
    strength: float
    p_value: float
    window_id: Optional[int] = None

# 稳定因果边
@dataclass
class StableCausalEdge:
    cause: str
    effect: str
    lag: int
    occurrence_freq: float
    avg_strength: float
    strength_std: float
    avg_p_value: float
    p_value_std: float
    window_count: int

# 因果分析结果（集成到BacktestResult）
@dataclass
class CausalAnalysisResult:
    stable_edges: List[StableCausalEdge]
    causal_graph: Any
    alpha_factor: Optional[np.ndarray]
    report: CausalReport
    stability_score: float
    edge_count: int
    alpha_correlation: Optional[float] = None
```

### CausalAnalysisResult（独立结果类型）

```python
@dataclass
class CausalAnalysisResult:
    """
    因果分析结果
    
    作为独立的分析结果类型，替代原有的RankIC检测流程。
    可直接用于因子评价和策略开发。
    """
    # 因果结构
    stable_edges: List[StableCausalEdge]  # 稳定因果边列表
    causal_graph: Any  # NetworkX DiGraph
    
    # Alpha因子
    alpha_factor: Optional[np.ndarray]  # 生成的Alpha因子
    alpha_correlation: Optional[float]  # Alpha与目标的相关性
    
    # 分析报告
    report: CausalReport
    
    # 稳定性指标
    stability_score: float  # 整体稳定性得分
    edge_count: int  # 稳定边数量
    
    # 预处理结果
    stationary_vars: List[str] = field(default_factory=list)
    cointegrated_pairs: List[Tuple[str, str]] = field(default_factory=list)
    
    # 回测参数（可选，用于记录分析配置）
    params: Dict[str, Any] = field(default_factory=dict)
    
    def get_target_edges(self, target_col: str) -> List[StableCausalEdge]:
        """获取指向目标变量的因果边"""
        return [e for e in self.stable_edges if e.effect == target_col]
    
    def get_lag_structure(self, target_col: str) -> Dict[str, int]:
        """获取滞后结构"""
        return {e.cause: e.lag for e in self.get_target_edges(target_col)}
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典（用于存储）"""
        return {
            'stability_score': self.stability_score,
            'edge_count': self.edge_count,
            'alpha_correlation': self.alpha_correlation,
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
        }
```

### BacktestRecord扩展

```python
@dataclass
class BacktestRecord:
    """回测记录（扩展版）"""
    # ... 现有字段 ...
    
    # 因果分析指标（新增）
    causal_stability_score: Optional[float] = None
    causal_edge_count: Optional[int] = None
    alpha_factor_correlation: Optional[float] = None
```


## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: OHLCV Aggregation Correctness

*For any* valid tick data within a time period, the aggregated OHLCV values SHALL satisfy:
- Open equals the first price in the period
- High equals the maximum price in the period
- Low equals the minimum price in the period
- Close equals the last price in the period
- Volume equals the sum of all volumes in the period
- Open_interest equals the last open_interest value in the period
- Turnover equals the sum of all turnover values in the period

**Validates: Requirements 1.2, 1.3, 1.4**

### Property 2: Aggregation Period Alignment

*For any* aggregation period P and tick data, all output timestamps SHALL be aligned to period boundaries (e.g., for 5min period, timestamps should be at 00:00, 00:05, 00:10, etc.).

**Validates: Requirements 1.1**

### Property 3: IQR Outlier Handling

*For any* numeric column after IQR outlier processing, all values SHALL be within the range [Q1 - 1.5*IQR, Q3 + 1.5*IQR] where Q1, Q3, and IQR are calculated from the original data.

**Validates: Requirements 2.4**

### Property 4: Cointegration Test Scope

*For any* dataset with non-stationary variables, the cointegration test SHALL only be performed on pairs of non-stationary variables (not on stationary variables or mixed pairs).

**Validates: Requirements 2.2**

### Property 5: Priority Pool Construction

*For any* dataset with cointegrated variable pairs, all variables in cointegrated pairs SHALL be included in the priority pool, and the target variable SHALL always be in the priority pool.

**Validates: Requirements 2.3**

### Property 6: Causal Edge Extraction Correctness

*For any* PCMCI result, all extracted causal edges SHALL have p_value < significance_level (default 0.05), and each edge SHALL contain all required fields: cause, effect, lag, strength, p_value.

**Validates: Requirements 3.4, 3.5**

### Property 7: Window Coverage

*For any* list of window sizes, the PCMCI analysis SHALL produce results for each specified window size, and the number of windows for size W on data of length N SHALL be (N - W + 1).

**Validates: Requirements 3.1**

### Property 8: Edge Aggregation Identity

*For any* set of causal edges, edges with the same (cause, effect, lag) tuple SHALL be aggregated together, and the aggregated frequency SHALL equal (occurrence_count / total_windows).

**Validates: Requirements 4.2, 4.3**

### Property 9: Stability Threshold Filtering

*For any* stability analysis with threshold T, all edges in the stable_edges list SHALL have occurrence_freq >= T, and no edge with occurrence_freq < T SHALL appear in stable_edges.

**Validates: Requirements 4.4**

### Property 10: Stability Score Calculation

*For any* stability analysis, the stability_score SHALL equal (number of stable edges / number of unique edges), where unique edges are identified by (cause, effect, lag) tuples.

**Validates: Requirements 4.7**

### Property 11: Causal Graph Consistency

*For any* set of stable causal edges, the constructed NetworkX graph SHALL contain exactly one directed edge for each stable edge, with correct attributes (lag, strength, freq).

**Validates: Requirements 5.1**

### Property 12: Alpha Factor Weight Normalization

*For any* alpha factor generation with N contributing edges, the sum of all weights SHALL equal 1.0 (within floating-point precision).

**Validates: Requirements 6.2**

### Property 13: Alpha Factor Standardization

*For any* generated alpha factor (excluding NaN values), the mean SHALL be approximately 0 and the standard deviation SHALL be approximately 1 (within tolerance of 0.01).

**Validates: Requirements 6.4, 6.5**

### Property 14: Lag Alignment Correctness

*For any* alpha factor generation, each contributing cause variable SHALL be shifted by exactly its corresponding lag value before weighting.

**Validates: Requirements 6.3**

### Property 15: Report Content Completeness

*For any* generated CausalReport, the report SHALL contain all required fields: causal_graph, stable_edges, stability_score, edge_count, lag_structure, and the Markdown export SHALL include all stable edges in tabular format.

**Validates: Requirements 7.1, 7.2, 7.3, 7.4, 7.5**

## Error Handling

### Data Validation Errors

- 输入数据缺少必需列时抛出 `ValueError`
- 数据长度不足以进行分析时返回空结果而非抛出异常
- 非数值列自动跳过，不影响分析

### PCMCI Analysis Errors

- tigramite库未安装时抛出 `ImportError` 并提供安装指引
- 单个窗口分析失败不影响其他窗口
- 变量数量不足时跳过PCMCI分析并记录警告

### Visualization Errors

- matplotlib字体问题自动回退到默认字体
- 无稳定因果边时跳过可视化，返回None
- 文件保存失败时抛出 `IOError`

### Integration Errors

- BacktestResult缺少必需字段时使用默认值
- 因子管理系统连接失败时记录警告但不中断分析

## Testing Strategy

### Unit Tests

1. **TickAggregator 测试**
   - 测试OHLCV计算正确性
   - 测试周期对齐
   - 测试缺失值处理
   - 测试自定义周期支持

2. **Preprocessor 测试**
   - 测试ADF平稳性检验
   - 测试EG协整检验
   - 测试IQR异常值处理
   - 测试优先变量池构建

3. **PCMCIAnalyzer 测试**
   - 测试滚动窗口划分
   - 测试因果边提取
   - 测试周期参数适配

4. **StabilityAnalyzer 测试**
   - 测试边聚合逻辑
   - 测试频率计算
   - 测试稳定性得分

5. **AlphaFactorGenerator 测试**
   - 测试权重归一化
   - 测试滞后对齐
   - 测试因子标准化

### Property-Based Tests

使用 Hypothesis 框架，最少 100 次迭代：

```python
from hypothesis import given, settings, strategies as st
import numpy as np
import pandas as pd

@settings(max_examples=100)
@given(
    n_ticks=st.integers(min_value=100, max_value=1000),
    period_minutes=st.sampled_from([1, 5, 15, 30, 60]),
)
def test_ohlcv_aggregation_correctness(n_ticks, period_minutes):
    """
    Property 1: OHLCV聚合正确性
    
    Feature: futures-causal-analysis, Property 1: OHLCV Aggregation Correctness
    Validates: Requirements 1.2, 1.3, 1.4
    """
    # 生成随机Tick数据
    tick_data = generate_random_tick_data(n_ticks)
    
    # 聚合
    aggregator = TickAggregator()
    result = aggregator.aggregate(tick_data, f"{period_minutes}min")
    
    # 验证每个周期的OHLCV
    for period_start in result.datetime:
        period_end = period_start + pd.Timedelta(minutes=period_minutes)
        period_ticks = tick_data[
            (tick_data.index >= period_start) & 
            (tick_data.index < period_end)
        ]
        
        if len(period_ticks) > 0:
            assert result.loc[period_start, 'open'] == period_ticks['price'].iloc[0]
            assert result.loc[period_start, 'high'] == period_ticks['price'].max()
            assert result.loc[period_start, 'low'] == period_ticks['price'].min()
            assert result.loc[period_start, 'close'] == period_ticks['price'].iloc[-1]
            assert result.loc[period_start, 'volume'] == period_ticks['volume'].sum()


@settings(max_examples=100)
@given(
    n_samples=st.integers(min_value=50, max_value=500),
    outlier_ratio=st.floats(min_value=0.01, max_value=0.1),
)
def test_iqr_outlier_handling(n_samples, outlier_ratio):
    """
    Property 3: IQR异常值处理
    
    Feature: futures-causal-analysis, Property 3: IQR Outlier Handling
    Validates: Requirements 2.4
    """
    # 生成带异常值的数据
    data = generate_data_with_outliers(n_samples, outlier_ratio)
    
    # 处理异常值
    preprocessor = Preprocessor()
    cleaned = preprocessor._handle_outliers(data)
    
    # 验证所有值在IQR范围内
    for col in cleaned.columns:
        if np.issubdtype(cleaned[col].dtype, np.number):
            q1 = data[col].quantile(0.25)
            q3 = data[col].quantile(0.75)
            iqr = q3 - q1
            lower = q1 - 1.5 * iqr
            upper = q3 + 1.5 * iqr
            
            assert cleaned[col].min() >= lower
            assert cleaned[col].max() <= upper


@settings(max_examples=100)
@given(
    n_edges=st.integers(min_value=5, max_value=50),
    n_windows=st.integers(min_value=10, max_value=100),
    threshold=st.floats(min_value=0.5, max_value=0.95),
)
def test_stability_threshold_filtering(n_edges, n_windows, threshold):
    """
    Property 9: 稳定性阈值筛选
    
    Feature: futures-causal-analysis, Property 9: Stability Threshold Filtering
    Validates: Requirements 4.4
    """
    # 生成随机因果边
    edges = generate_random_causal_edges(n_edges, n_windows)
    
    # 稳定性分析
    analyzer = StabilityAnalyzer(StabilityConfig(frequency_threshold=threshold))
    result = analyzer.identify_stable_causality({'test': edges})
    
    # 验证所有稳定边频率 >= 阈值
    for edge in result.stable_edges:
        assert edge.occurrence_freq >= threshold
    
    # 验证没有低频边被误判为稳定
    for edge_id, freq in result.edge_frequency_map.items():
        if freq < threshold:
            assert edge_id not in [(e.cause, e.effect, e.lag) for e in result.stable_edges]


@settings(max_examples=100)
@given(
    n_edges=st.integers(min_value=1, max_value=10),
)
def test_alpha_factor_weight_normalization(n_edges):
    """
    Property 12: Alpha因子权重归一化
    
    Feature: futures-causal-analysis, Property 12: Alpha Factor Weight Normalization
    Validates: Requirements 6.2
    """
    # 生成随机稳定边
    stable_edges = generate_random_stable_edges(n_edges, target_col='close_return')
    
    # 生成Alpha因子
    generator = AlphaFactorGenerator()
    data = generate_random_price_data(100)
    result = generator.generate(data, stable_edges, 'close_return')
    
    if result is not None:
        # 验证权重和为1
        assert abs(sum(result.weights.values()) - 1.0) < 1e-6


@settings(max_examples=100)
@given(
    n_samples=st.integers(min_value=100, max_value=500),
)
def test_alpha_factor_standardization(n_samples):
    """
    Property 13: Alpha因子标准化
    
    Feature: futures-causal-analysis, Property 13: Alpha Factor Standardization
    Validates: Requirements 6.4, 6.5
    """
    # 生成数据和稳定边
    data = generate_random_price_data(n_samples)
    stable_edges = generate_random_stable_edges(3, target_col='close_return')
    
    # 生成Alpha因子
    generator = AlphaFactorGenerator()
    result = generator.generate(data, stable_edges, 'close_return')
    
    if result is not None:
        alpha = result.factor_values
        valid_alpha = alpha[~np.isnan(alpha)]
        
        if len(valid_alpha) > 10:
            # 验证均值接近0
            assert abs(np.mean(valid_alpha)) < 0.01
            # 验证标准差接近1
            assert abs(np.std(valid_alpha) - 1.0) < 0.01
```

### Integration Tests

1. **端到端分析流程测试**
   - 从Tick数据到CausalAnalysisResult的完整流程
   - 多周期分析一致性

2. **BacktestResult集成测试**
   - 验证causal_analysis_result字段正确填充
   - 验证与现有rank_ic_result的兼容性

3. **Factor Management集成测试**
   - 验证BacktestRecord扩展字段存储
   - 验证DocumentManager存储Markdown报告

### Test Configuration

```python
# pytest配置
[tool.pytest.ini_options]
testpaths = ["tests"]
python_files = ["test_*.py"]
python_functions = ["test_*"]
addopts = "-v --tb=short"

# hypothesis配置
[tool.hypothesis]
max_examples = 100
deadline = 10000  # 10秒超时（PCMCI计算较慢）
```
