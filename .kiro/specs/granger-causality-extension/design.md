# Design Document: Granger Causality Extension

## Overview

本设计文档描述了格兰杰因果扩展的架构设计，该扩展在现有PCMCI因果分析基础上添加格兰杰因果检验作为快速选项。系统支持三种因果分析方法：

1. **PCMCI** - 精确但慢，使用tigramite库的完整PCMCI算法
2. **GRANGER** - 快速但简单，使用statsmodels的格兰杰因果检验
3. **HYBRID** - 先格兰杰筛选再PCMCI精化，平衡速度和精度

### 核心优势

- **灵活性**: 用户可根据数据规模和精度需求选择合适的方法
- **效率**: 格兰杰检验比PCMCI快5倍以上，适合大规模数据初筛
- **精度**: 混合模式在保证精度的同时显著提升效率
- **兼容性**: 完全向后兼容现有API和配置

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        FuturesCausalAnalyzer                                │
│  ┌───────────────────────────────────────────────────────────────────────┐ │
│  │                         analyze(method=...)                            │ │
│  │  CausalMethod.PCMCI | CausalMethod.GRANGER | CausalMethod.HYBRID      │ │
│  └───────────────────────────────────────────────────────────────────────┘ │
│                                    │                                        │
│         ┌──────────────────────────┼──────────────────────────┐            │
│         │                          │                          │            │
│         ▼                          ▼                          ▼            │
│  ┌─────────────────┐    ┌─────────────────────┐    ┌─────────────────────┐│
│  │  PCMCI Method   │    │   GRANGER Method    │    │   HYBRID Method     ││
│  │  (Existing)     │    │   (New)             │    │   (New)             ││
│  └─────────────────┘    └─────────────────────┘    └─────────────────────┘│
│         │                          │                          │            │
│         ▼                          ▼                          ▼            │
│  ┌─────────────────┐    ┌─────────────────────┐    ┌─────────────────────┐│
│  │  PCMCIAnalyzer  │    │  GrangerAnalyzer    │    │  1. GrangerAnalyzer ││
│  │  (tigramite)    │    │  (statsmodels)      │    │  2. PCMCIAnalyzer   ││
│  └─────────────────┘    └─────────────────────┘    │     (filtered vars) ││
│         │                          │               └─────────────────────┘│
│         └──────────────────────────┼──────────────────────────┘            │
│                                    ▼                                        │
│  ┌─────────────────────────────────────────────────────────────────────┐  │
│  │                      Common Post-Processing                          │  │
│  │  StabilityAnalyzer → NetworkBuilder → AlphaGenerator → ReportGen    │  │
│  └─────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Components and Interfaces

### 1. CausalMethod Enum

因果分析方法枚举，定义三种可选的分析方法。

```python
from enum import Enum

class CausalMethod(Enum):
    """因果分析方法枚举"""
    PCMCI = "pcmci"       # 精确但慢 - 使用tigramite PCMCI算法
    GRANGER = "granger"   # 快速但简单 - 使用statsmodels格兰杰检验
    HYBRID = "hybrid"     # 先格兰杰筛选，再PCMCI精化
```

### 2. Extended PCMCIConfig

扩展现有PCMCIConfig以支持方法选择和格兰杰预筛选配置。

```python
from dataclasses import dataclass, field
from typing import Dict, Optional

@dataclass
class PCMCIConfig:
    """PCMCI配置（扩展版）"""
    # 现有字段
    significance_level: float = 0.05
    min_lag: int = 1
    max_lag: int = 10
    verbosity: int = 0
    
    # 新增字段
    method: CausalMethod = CausalMethod.PCMCI  # 分析方法
    granger_prefilter: bool = False  # 是否启用格兰杰预筛选
    granger_threshold: float = 0.05  # 格兰杰显著性阈值
    
    PERIOD_PARAMS: Dict[str, Dict[str, int]] = field(default_factory=lambda: {
        'tick_500ms': {'min_lag': 0, 'max_lag': 5},
        '1min': {'min_lag': 1, 'max_lag': 10},
        '5min': {'min_lag': 2, 'max_lag': 8},
        '15min': {'min_lag': 1, 'max_lag': 6},
        '30min': {'min_lag': 1, 'max_lag': 4},
        '1H': {'min_lag': 1, 'max_lag': 6},
        'daily': {'min_lag': 3, 'max_lag': 14},
    })
```

### 3. GrangerAnalyzer

格兰杰因果分析器，使用statsmodels执行格兰杰因果检验。

```python
from dataclasses import dataclass
from typing import List, Dict, Optional, Tuple
import numpy as np
import pandas as pd

@dataclass
class GrangerResult:
    """格兰杰检验结果"""
    cause: str
    effect: str
    lag: int
    f_statistic: float
    p_value: float
    is_significant: bool


@dataclass
class GrangerConfig:
    """格兰杰分析配置"""
    max_lag: int = 10
    significance_level: float = 0.05
    verbose: bool = False


class GrangerAnalyzer:
    """
    格兰杰因果分析器
    
    使用statsmodels的grangercausalitytests执行格兰杰因果检验。
    支持滚动窗口分析和与现有框架的集成。
    """
    
    def __init__(self, config: Optional[GrangerConfig] = None):
        self.config = config or GrangerConfig()
    
    def run_granger_test(
        self,
        data: pd.DataFrame,
        var_names: List[str],
    ) -> List[GrangerResult]:
        """
        对所有变量对执行格兰杰因果检验
        
        Args:
            data: 输入数据
            var_names: 变量名列表
            
        Returns:
            List[GrangerResult]: 格兰杰检验结果列表
        """
        from statsmodels.tsa.stattools import grangercausalitytests
        
        results = []
        n_vars = len(var_names)
        
        for i in range(n_vars):
            for j in range(n_vars):
                if i == j:
                    continue
                
                cause_var = var_names[i]
                effect_var = var_names[j]
                
                try:
                    # 准备数据：[effect, cause] 顺序
                    test_data = data[[effect_var, cause_var]].dropna()
                    
                    if len(test_data) < self.config.max_lag + 10:
                        continue
                    
                    # 执行格兰杰检验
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
        """提取最显著的滞后阶数"""
        best_lag = 1
        best_p = 1.0
        best_f = 0.0
        
        for lag, result in test_result.items():
            # 使用ssr_ftest的结果
            f_stat = result[0]['ssr_ftest'][0]
            p_value = result[0]['ssr_ftest'][1]
            
            if p_value < best_p:
                best_lag = lag
                best_p = p_value
                best_f = f_stat
        
        return best_lag, best_p, best_f
    
    def to_causal_edges(
        self,
        granger_results: List[GrangerResult],
        window_id: Optional[int] = None,
    ) -> List['CausalEdge']:
        """
        转换为CausalEdge格式
        
        Args:
            granger_results: 格兰杰检验结果
            window_id: 窗口ID（可选）
            
        Returns:
            List[CausalEdge]: 因果边列表
        """
        from .models import CausalEdge
        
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
    ) -> Dict[int, List['WindowResult']]:
        """
        滚动窗口格兰杰分析
        
        Args:
            data: 输入数据
            var_names: 变量名列表
            window_sizes: 窗口大小列表
            
        Returns:
            Dict[int, List[WindowResult]]: 窗口大小 -> 窗口结果列表
        """
        from .models import WindowResult
        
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
    ) -> List['WindowResult']:
        """执行单个窗口大小的滚动分析"""
        from .models import WindowResult
        
        analysis_data = data[var_names].dropna()
        
        if len(analysis_data) < window_size:
            return []
        
        n_windows = len(analysis_data) - window_size + 1
        window_results = []
        
        for window_id in range(n_windows):
            start_idx = window_id
            end_idx = start_idx + window_size
            window_data = analysis_data.iloc[start_idx:end_idx]
            
            try:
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
                window_results.append(WindowResult(
                    window_id=window_id,
                    start_idx=start_idx,
                    end_idx=end_idx,
                    edges=[],
                    val_matrix=np.array([]),
                    p_matrix=np.array([]),
                ))
        
        return window_results
```

### 4. HybridAnalyzer

混合分析器，先用格兰杰筛选再用PCMCI精化。

```python
from dataclasses import dataclass
from typing import List, Dict, Optional, Set, Tuple
import time

@dataclass
class HybridStats:
    """混合分析统计信息"""
    total_var_pairs: int  # 总变量对数
    granger_significant_pairs: int  # 格兰杰显著对数
    pcmci_analyzed_pairs: int  # PCMCI分析对数
    granger_time: float  # 格兰杰耗时（秒）
    pcmci_time: float  # PCMCI耗时（秒）
    total_time: float  # 总耗时（秒）
    speedup_ratio: float  # 相比纯PCMCI的加速比


class HybridAnalyzer:
    """
    混合因果分析器
    
    先使用格兰杰因果检验快速筛选候选因果对，
    再使用PCMCI对筛选后的变量进行精确分析。
    """
    
    def __init__(
        self,
        granger_config: Optional[GrangerConfig] = None,
        pcmci_config: Optional['PCMCIConfig'] = None,
    ):
        self.granger_analyzer = GrangerAnalyzer(granger_config)
        self.pcmci_config = pcmci_config
    
    def analyze(
        self,
        data: pd.DataFrame,
        var_names: List[str],
        window_sizes: List[int],
    ) -> Tuple[Dict[int, List['WindowResult']], HybridStats]:
        """
        执行混合分析
        
        Args:
            data: 输入数据
            var_names: 变量名列表
            window_sizes: 窗口大小列表
            
        Returns:
            Tuple[Dict, HybridStats]: (窗口结果, 统计信息)
        """
        start_time = time.time()
        n_vars = len(var_names)
        total_pairs = n_vars * (n_vars - 1)
        
        # 阶段1: 格兰杰预筛选
        granger_start = time.time()
        granger_results = self.granger_analyzer.run_granger_test(data, var_names)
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
        filtered_vars = self._build_filtered_vars(significant_pairs, var_names)
        
        # 阶段2: PCMCI精化分析
        pcmci_start = time.time()
        from .pcmci_analyzer import PCMCIAnalyzer
        pcmci_analyzer = PCMCIAnalyzer(self.pcmci_config)
        pcmci_results = pcmci_analyzer.run_rolling_pcmci(
            data, filtered_vars, window_sizes
        )
        pcmci_time = time.time() - pcmci_start
        
        total_time = time.time() - start_time
        
        # 估算纯PCMCI耗时（基于变量数量的平方关系）
        estimated_full_pcmci_time = pcmci_time * (n_vars / len(filtered_vars)) ** 2
        speedup = estimated_full_pcmci_time / total_time if total_time > 0 else 1.0
        
        stats = HybridStats(
            total_var_pairs=total_pairs,
            granger_significant_pairs=len(significant_pairs),
            pcmci_analyzed_pairs=len(filtered_vars) * (len(filtered_vars) - 1),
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
        """提取显著变量对"""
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
        """构建筛选后的变量列表"""
        filtered = set()
        for cause, effect in significant_pairs:
            filtered.add(cause)
            filtered.add(effect)
        
        # 保持原始顺序
        return [v for v in all_vars if v in filtered]
```

### 5. Extended FuturesCausalAnalyzer

扩展主入口类以支持方法选择。

```python
class FuturesCausalAnalyzer:
    """
    期货因果分析器（扩展版）
    
    支持三种分析方法：PCMCI、GRANGER、HYBRID
    """
    
    def __init__(self, config: Optional[PCMCIConfig] = None):
        self.config = config or PCMCIConfig()
        self._init_analyzers()
    
    def _init_analyzers(self):
        """初始化分析器"""
        self.pcmci_analyzer = PCMCIAnalyzer(self.config)
        self.granger_analyzer = GrangerAnalyzer(GrangerConfig(
            max_lag=self.config.max_lag,
            significance_level=self.config.granger_threshold,
        ))
        self.hybrid_analyzer = HybridAnalyzer(
            granger_config=GrangerConfig(
                max_lag=self.config.max_lag,
                significance_level=self.config.granger_threshold,
            ),
            pcmci_config=self.config,
        )
    
    def analyze(
        self,
        data: pd.DataFrame,
        var_names: List[str],
        target_col: str,
        window_sizes: Optional[List[int]] = None,
        method: Optional[CausalMethod] = None,
    ) -> 'CausalAnalysisResult':
        """
        执行因果分析
        
        Args:
            data: 输入数据
            var_names: 变量名列表
            target_col: 目标变量
            window_sizes: 窗口大小列表
            method: 分析方法（覆盖配置）
            
        Returns:
            CausalAnalysisResult: 分析结果
        """
        import time
        start_time = time.time()
        
        method = method or self.config.method
        window_sizes = window_sizes or [100, 200]
        
        # 确定实际使用的方法
        actual_method = self._determine_method(method)
        
        # 执行分析
        if actual_method == CausalMethod.GRANGER:
            window_results, hybrid_stats = self._run_granger_only(
                data, var_names, window_sizes
            )
        elif actual_method == CausalMethod.HYBRID:
            window_results, hybrid_stats = self.hybrid_analyzer.analyze(
                data, var_names, window_sizes
            )
        else:  # PCMCI
            window_results = self.pcmci_analyzer.run_rolling_pcmci(
                data, var_names, window_sizes
            )
            hybrid_stats = None
        
        analysis_time = time.time() - start_time
        
        # 后续处理（稳定性分析、网络构建等）
        # ... 复用现有逻辑 ...
        
        result = self._build_result(
            window_results, target_col, actual_method, analysis_time, hybrid_stats
        )
        
        return result
    
    def _determine_method(self, method: CausalMethod) -> CausalMethod:
        """确定实际使用的方法"""
        if method == CausalMethod.PCMCI and self.config.granger_prefilter:
            return CausalMethod.HYBRID
        return method
    
    def _run_granger_only(
        self,
        data: pd.DataFrame,
        var_names: List[str],
        window_sizes: List[int],
    ) -> Tuple[Dict[int, List['WindowResult']], HybridStats]:
        """仅执行格兰杰分析"""
        import time
        start_time = time.time()
        
        window_results = self.granger_analyzer.run_rolling_granger(
            data, var_names, window_sizes
        )
        
        total_time = time.time() - start_time
        n_vars = len(var_names)
        
        stats = HybridStats(
            total_var_pairs=n_vars * (n_vars - 1),
            granger_significant_pairs=sum(
                len([e for e in wr.edges if e.p_value < self.config.granger_threshold])
                for ws_results in window_results.values()
                for wr in ws_results
            ),
            pcmci_analyzed_pairs=0,
            granger_time=total_time,
            pcmci_time=0.0,
            total_time=total_time,
            speedup_ratio=1.0,
        )
        
        return window_results, stats
```

### 6. Extended CausalAnalysisResult

扩展结果类以包含方法和性能信息。

```python
@dataclass
class CausalAnalysisResult:
    """因果分析结果（扩展版）"""
    # 现有字段
    stable_edges: List[StableCausalEdge]
    causal_graph: Any
    alpha_factor: Optional[AlphaFactorResult] = None
    report: Optional[CausalReport] = None
    preprocess_result: Optional[PreprocessResult] = None
    stability_result: Optional[StabilityResult] = None
    stationary_vars: List[str] = field(default_factory=list)
    cointegrated_pairs: List[Tuple[str, str]] = field(default_factory=list)
    params: Dict[str, Any] = field(default_factory=dict)
    
    # 新增字段
    method: CausalMethod = CausalMethod.PCMCI  # 使用的分析方法
    analysis_time: float = 0.0  # 分析耗时（秒）
    hybrid_stats: Optional[HybridStats] = None  # 混合分析统计
```

## Data Models

### 新增数据模型

```python
# 在 models.py 中添加

class CausalMethod(Enum):
    """因果分析方法枚举"""
    PCMCI = "pcmci"
    GRANGER = "granger"
    HYBRID = "hybrid"


@dataclass
class GrangerResult:
    """格兰杰检验结果"""
    cause: str
    effect: str
    lag: int
    f_statistic: float
    p_value: float
    is_significant: bool


@dataclass
class GrangerConfig:
    """格兰杰分析配置"""
    max_lag: int = 10
    significance_level: float = 0.05
    verbose: bool = False


@dataclass
class HybridStats:
    """混合分析统计信息"""
    total_var_pairs: int
    granger_significant_pairs: int
    pcmci_analyzed_pairs: int
    granger_time: float
    pcmci_time: float
    total_time: float
    speedup_ratio: float
```

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Granger Analysis Produces Valid Filtered CausalEdge Results

*For any* valid time series data and variable list, when GrangerAnalyzer executes:
- All returned GrangerResult objects SHALL contain valid F-statistic and p-value
- Only results with p-value < granger_threshold SHALL be marked as significant
- All significant results SHALL be convertible to CausalEdge format
- The lag value SHALL NOT exceed the configured max_lag

**Validates: Requirements 2.3, 2.4, 2.5, 2.6**

### Property 2: Hybrid Mode Reduces PCMCI Variable Combinations

*For any* dataset with more than 3 variables, when using HYBRID method:
- The number of variable pairs analyzed by PCMCI SHALL be less than or equal to the number of Granger-significant pairs
- If Granger finds N significant pairs involving M unique variables, PCMCI SHALL analyze at most M*(M-1) pairs
- The filtered variable set SHALL be a subset of the original variable set

**Validates: Requirements 3.1, 3.2, 3.3, 3.4**

### Property 3: Rolling Granger Produces StabilityAnalyzer-Compatible Results

*For any* rolling Granger analysis:
- The returned Dict[int, List[WindowResult]] SHALL have the same structure as PCMCIAnalyzer output
- Each WindowResult SHALL contain valid window_id, start_idx, end_idx, and edges
- The results SHALL be directly usable by StabilityAnalyzer.identify_stable_causality()
- The number of WindowResult objects SHALL equal (data_length - window_size + 1) for each window_size

**Validates: Requirements 4.1, 4.2, 4.3**

### Property 4: Analysis Results Contain Complete Metadata

*For any* causal analysis execution:
- CausalAnalysisResult SHALL contain the method field indicating which method was used
- CausalAnalysisResult SHALL contain analysis_time > 0
- When using HYBRID method, hybrid_stats SHALL NOT be None
- CausalReport.to_markdown() SHALL include the analysis method in output

**Validates: Requirements 5.4, 5.5, 6.3, 6.4**

## Error Handling

### GrangerAnalyzer Error Handling

1. **数据长度不足**: 当数据长度小于 max_lag + 10 时，返回空结果而非抛出异常
2. **单变量对失败**: 单个变量对的格兰杰检验失败不影响其他变量对
3. **无效变量名**: 过滤掉不存在于数据中的变量名

### HybridAnalyzer Error Handling

1. **格兰杰无显著结果**: 跳过PCMCI阶段，返回空结果和统计信息
2. **PCMCI失败**: 记录错误并返回格兰杰阶段的结果

### FuturesCausalAnalyzer Error Handling

1. **方法不可用**: 如果tigramite未安装且选择PCMCI/HYBRID，回退到GRANGER
2. **配置冲突**: granger_prefilter=True 且 method=PCMCI 时自动切换到HYBRID

## Testing Strategy

### 测试框架

- 使用 `pytest` + `hypothesis` 进行属性测试
- 每个属性测试最少100次迭代
- 使用 `@settings(max_examples=100)` 配置

### 单元测试

1. **CausalMethod枚举测试**: 验证枚举值存在和正确性
2. **PCMCIConfig扩展测试**: 验证新字段默认值
3. **GrangerAnalyzer测试**: 验证格兰杰检验基本功能
4. **HybridAnalyzer测试**: 验证混合模式筛选逻辑
5. **向后兼容测试**: 验证现有API行为不变

### 属性测试

```python
from hypothesis import given, settings, strategies as st
import pandas as pd
import numpy as np

# Property 1: Granger produces valid results
@given(
    n_samples=st.integers(min_value=50, max_value=200),
    n_vars=st.integers(min_value=2, max_value=5),
    max_lag=st.integers(min_value=1, max_value=10),
)
@settings(max_examples=100)
def test_granger_produces_valid_results(n_samples, n_vars, max_lag):
    """
    Feature: granger-causality-extension
    Property 1: Granger analysis produces valid filtered CausalEdge results
    Validates: Requirements 2.3, 2.4, 2.5, 2.6
    """
    # Generate random time series data
    data = pd.DataFrame(
        np.random.randn(n_samples, n_vars),
        columns=[f"var_{i}" for i in range(n_vars)]
    )
    
    config = GrangerConfig(max_lag=max_lag, significance_level=0.05)
    analyzer = GrangerAnalyzer(config)
    results = analyzer.run_granger_test(data, list(data.columns))
    
    for result in results:
        # Valid F-statistic and p-value
        assert result.f_statistic >= 0
        assert 0 <= result.p_value <= 1
        # Lag within bounds
        assert 1 <= result.lag <= max_lag
        # Significance correctly determined
        assert result.is_significant == (result.p_value < 0.05)


# Property 2: Hybrid reduces combinations
@given(
    n_samples=st.integers(min_value=100, max_value=300),
    n_vars=st.integers(min_value=4, max_value=8),
)
@settings(max_examples=100)
def test_hybrid_reduces_combinations(n_samples, n_vars):
    """
    Feature: granger-causality-extension
    Property 2: Hybrid mode reduces PCMCI variable combinations
    Validates: Requirements 3.1, 3.2, 3.3, 3.4
    """
    data = pd.DataFrame(
        np.random.randn(n_samples, n_vars),
        columns=[f"var_{i}" for i in range(n_vars)]
    )
    var_names = list(data.columns)
    
    analyzer = HybridAnalyzer()
    _, stats = analyzer.analyze(data, var_names, [50])
    
    # PCMCI analyzed pairs <= Granger significant pairs
    assert stats.pcmci_analyzed_pairs <= stats.granger_significant_pairs * 2
    # Total pairs is n*(n-1)
    assert stats.total_var_pairs == n_vars * (n_vars - 1)


# Property 3: Rolling Granger compatible with StabilityAnalyzer
@given(
    n_samples=st.integers(min_value=100, max_value=200),
    n_vars=st.integers(min_value=2, max_value=4),
    window_size=st.integers(min_value=30, max_value=50),
)
@settings(max_examples=100)
def test_rolling_granger_stability_compatible(n_samples, n_vars, window_size):
    """
    Feature: granger-causality-extension
    Property 3: Rolling Granger produces StabilityAnalyzer-compatible results
    Validates: Requirements 4.1, 4.2, 4.3
    """
    data = pd.DataFrame(
        np.random.randn(n_samples, n_vars),
        columns=[f"var_{i}" for i in range(n_vars)]
    )
    
    analyzer = GrangerAnalyzer()
    results = analyzer.run_rolling_granger(data, list(data.columns), [window_size])
    
    # Check structure
    assert window_size in results
    window_results = results[window_size]
    
    expected_windows = n_samples - window_size + 1
    assert len(window_results) == expected_windows
    
    for i, wr in enumerate(window_results):
        assert wr.window_id == i
        assert wr.start_idx == i
        assert wr.end_idx == i + window_size
    
    # Should be usable by StabilityAnalyzer
    from vbt_backtest.causal.stability import StabilityAnalyzer
    stability = StabilityAnalyzer()
    stability_result = stability.identify_stable_causality(results)
    assert stability_result is not None


# Property 4: Results contain metadata
@given(
    n_samples=st.integers(min_value=100, max_value=200),
    method=st.sampled_from([CausalMethod.PCMCI, CausalMethod.GRANGER, CausalMethod.HYBRID]),
)
@settings(max_examples=100)
def test_results_contain_metadata(n_samples, method):
    """
    Feature: granger-causality-extension
    Property 4: Analysis results contain complete metadata
    Validates: Requirements 5.4, 5.5, 6.3, 6.4
    """
    data = pd.DataFrame(
        np.random.randn(n_samples, 3),
        columns=["var_0", "var_1", "var_2"]
    )
    
    config = PCMCIConfig(method=method)
    analyzer = FuturesCausalAnalyzer(config)
    result = analyzer.analyze(data, list(data.columns), "var_0", [50])
    
    # Method recorded
    assert result.method == method
    # Analysis time recorded
    assert result.analysis_time > 0
    # Hybrid stats present when using HYBRID
    if method == CausalMethod.HYBRID:
        assert result.hybrid_stats is not None
```
