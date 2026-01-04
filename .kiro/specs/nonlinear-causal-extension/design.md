# Design Document: Nonlinear Causal Extension

## Overview

本设计扩展现有的 PCMCI 因果分析模块，增加非线性条件独立性检验支持（GPDC、CMIknn）和 DYNOTEARS 算法的 GPU 加速能力。设计遵循现有架构模式，通过配置类和策略模式实现灵活的检验方法切换。

### 设计目标

1. **最小侵入性** - 扩展现有类而非重写，保持向后兼容
2. **策略模式** - 通过配置选择不同的检验方法
3. **两阶段优化** - 支持先线性筛选再非线性验证的高效策略
4. **GPU 加速** - 使用 PyTorch 实现 DYNOTEARS 的 GPU 加速
5. **性能监控** - 提供详细的性能统计信息

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    FuturesCausalAnalyzer                        │
│                    (Main Entry Point)                           │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                      Method Selection                            │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────────────┐ │
│  │  PCMCI   │  │ GRANGER  │  │  HYBRID  │  │    DYNOTEARS     │ │
│  │(Extended)│  │          │  │          │  │   (NEW + GPU)    │ │
│  └──────────┘  └──────────┘  └──────────┘  └──────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│              Independence Test Selection (PCMCI)                 │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐                       │
│  │  ParCorr │  │   GPDC   │  │  CMIknn  │                       │
│  │ (Linear) │  │(Nonlinear│  │(Nonlinear│                       │
│  │          │  │    GP)   │  │   MI)    │                       │
│  └──────────┘  └──────────┘  └──────────┘                       │
└─────────────────────────────────────────────────────────────────┘
```

## Components and Interfaces

### 1. IndependenceTestType 枚举

```python
class IndependenceTestType(Enum):
    """条件独立性检验类型"""
    LINEAR = "linear"      # ParCorr - 线性偏相关
    GPDC = "gpdc"          # 高斯过程距离相关
    CMIKNN = "cmiknn"      # k近邻条件互信息
```

### 2. NonlinearConfig 配置类

```python
@dataclass
class NonlinearConfig:
    """非线性检验配置"""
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
```

### 3. DYNOTEARSConfig 配置类

```python
@dataclass
class DYNOTEARSConfig:
    """DYNOTEARS 算法配置"""
    lambda_w: float = 0.05      # W矩阵正则化
    lambda_a: float = 0.05      # A矩阵正则化
    max_iter: int = 100         # 最大迭代次数
    h_tol: float = 1e-8         # DAG约束容差
    rho_max: float = 1e16       # 最大惩罚参数
    w_threshold: float = 0.3    # 边权重阈值
    
    # GPU 配置
    use_gpu: bool = False
    gpu_device: int = 0         # GPU设备ID
```

### 4. NonlinearStats 统计类

```python
@dataclass
class NonlinearStats:
    """非线性分析统计"""
    test_type: str
    computation_time: float     # 秒
    memory_usage_mb: float      # MB
    gpu_memory_mb: Optional[float] = None
    device_used: str = "cpu"
    
    # 两阶段统计
    linear_pairs_found: Optional[int] = None
    nonlinear_pairs_verified: Optional[int] = None
    speedup_ratio: Optional[float] = None
```

### 5. TwoStageResult 结果类

```python
@dataclass
class TwoStageResult:
    """两阶段分析结果"""
    linear_edges: List[CausalEdge]
    nonlinear_edges: List[CausalEdge]
    confirmed_edges: List[CausalEdge]  # 两阶段都显著的边
    linear_only_edges: List[CausalEdge]  # 仅线性显著
    nonlinear_only_edges: List[CausalEdge]  # 仅非线性显著
    stats: NonlinearStats
```

### 6. DYNOTEARSAnalyzer 分析器

```python
class DYNOTEARSAnalyzer:
    """DYNOTEARS 因果分析器（支持GPU）"""
    
    def __init__(self, config: Optional[DYNOTEARSConfig] = None):
        self.config = config or DYNOTEARSConfig()
        self._check_gpu_availability()
    
    @property
    def gpu_available(self) -> bool:
        """检查GPU是否可用"""
        ...
    
    def analyze(
        self,
        data: pd.DataFrame,
        var_names: List[str],
    ) -> Tuple[List[CausalEdge], NonlinearStats]:
        """执行DYNOTEARS分析"""
        ...
    
    def _run_cpu(self, X: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """CPU实现"""
        ...
    
    def _run_gpu(self, X: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """GPU实现（PyTorch CUDA）"""
        ...
```

### 7. 扩展 PCMCIAnalyzer

```python
class PCMCIAnalyzer:
    """PCMCI因果分析器（扩展版）"""
    
    def __init__(
        self,
        config: Optional[PCMCIConfig] = None,
        nonlinear_config: Optional[NonlinearConfig] = None,
    ):
        self.config = config or PCMCIConfig()
        self.nonlinear_config = nonlinear_config or NonlinearConfig()
    
    def _create_independence_test(self) -> Any:
        """根据配置创建条件独立性检验"""
        test_type = self.nonlinear_config.test_type
        
        if test_type == IndependenceTestType.LINEAR:
            from tigramite.independence_tests.parcorr import ParCorr
            return ParCorr(significance='analytic')
        
        elif test_type == IndependenceTestType.GPDC:
            from tigramite.independence_tests.gpdc import GPDC
            return GPDC(
                significance=self.nonlinear_config.gpdc_significance,
                gp_params=self.nonlinear_config.gpdc_gp_params,
            )
        
        elif test_type == IndependenceTestType.CMIKNN:
            from tigramite.independence_tests.cmiknn import CMIknn
            return CMIknn(
                significance=self.nonlinear_config.cmiknn_significance,
                knn=self.nonlinear_config.cmiknn_knn,
                shuffle_neighbors=self.nonlinear_config.cmiknn_shuffle_neighbors,
            )
    
    def run_two_stage_analysis(
        self,
        data: pd.DataFrame,
        var_names: List[str],
    ) -> TwoStageResult:
        """两阶段分析：先线性筛选再非线性验证"""
        ...
```

### 8. 扩展 CausalMethod 枚举

```python
class CausalMethod(Enum):
    """因果分析方法枚举（扩展版）"""
    PCMCI = "pcmci"
    GRANGER = "granger"
    HYBRID = "hybrid"
    DYNOTEARS = "dynotears"  # 新增
```

## Data Models

### 新增数据模型

| Model | Purpose |
|-------|---------|
| `IndependenceTestType` | 条件独立性检验类型枚举 |
| `NonlinearConfig` | 非线性检验配置 |
| `DYNOTEARSConfig` | DYNOTEARS算法配置 |
| `NonlinearStats` | 非线性分析统计 |
| `TwoStageResult` | 两阶段分析结果 |

### 扩展现有模型

| Model | Changes |
|-------|---------|
| `CausalMethod` | 新增 DYNOTEARS 值 |
| `PCMCIConfig` | 新增 nonlinear_config 字段 |
| `CausalReport` | 新增 nonlinear_stats 字段 |
| `CausalAnalysisResult` | 新增 nonlinear_stats 字段 |

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Independence Test Type Selection

*For any* NonlinearConfig with a specified test_type (LINEAR, GPDC, or CMIKNN), the PCMCI_Analyzer SHALL create the corresponding independence test instance (ParCorr, GPDC, or CMIknn respectively).

**Validates: Requirements 1.2, 1.3, 1.4**

### Property 2: Nonlinear Config Parameter Passthrough

*For any* NonlinearConfig with custom GPDC or CMIknn parameters, the created independence test SHALL be initialized with those exact parameter values.

**Validates: Requirements 2.3, 3.4**

### Property 3: Two-Stage Analysis Linear-First Execution

*For any* two-stage analysis execution, the number of variable pairs analyzed by the nonlinear test SHALL be less than or equal to the number of pairs found significant by the linear test.

**Validates: Requirements 4.2, 4.3**

### Property 4: Two-Stage Result Structure Completeness

*For any* two-stage analysis, the TwoStageResult SHALL contain non-empty linear_edges list, and the speedup_ratio SHALL be a positive number greater than or equal to 1.0.

**Validates: Requirements 4.4, 4.5**

### Property 5: DYNOTEARS Output Format Compatibility

*For any* DYNOTEARS analysis on valid input data, all returned edges SHALL be valid CausalEdge instances with non-null cause, effect, lag, strength, and p_value fields.

**Validates: Requirements 5.2, 5.6**

### Property 6: GPU/CPU Device Selection and Reporting

*For any* DYNOTEARS analysis with use_gpu=True, the NonlinearStats.device_used SHALL be "cuda" if GPU is available, or "cpu" with a logged warning if GPU is unavailable.

**Validates: Requirements 6.2, 6.3, 6.5**

### Property 7: NonlinearStats Completeness

*For any* nonlinear analysis execution, the NonlinearStats SHALL contain test_type as a non-empty string, computation_time as a non-negative float, and memory_usage_mb as a non-negative float. When GPU is used, gpu_memory_mb SHALL also be a non-negative float.

**Validates: Requirements 7.1, 7.2, 7.3, 7.4, 7.5**

### Property 8: Backward Compatibility

*For any* PCMCIConfig instantiated without nonlinear_config, the analyzer SHALL use ParCorr (linear) independence test, and all existing PCMCIConfig parameters SHALL retain their original default values.

**Validates: Requirements 8.1, 8.4**



## Error Handling

### Independence Test Errors

| Error Condition | Handling Strategy |
|-----------------|-------------------|
| tigramite not installed | Raise ImportError with installation instructions |
| GPDC/CMIknn not available | Fallback to ParCorr with warning |
| Invalid test_type | Raise ValueError with valid options |
| Insufficient data for nonlinear test | Return empty edges with warning |

### DYNOTEARS Errors

| Error Condition | Handling Strategy |
|-----------------|-------------------|
| PyTorch not installed | Raise ImportError when use_gpu=True |
| CUDA not available | Fallback to CPU with warning |
| GPU out of memory | Fallback to CPU with warning |
| Non-convergence | Return partial results with warning |
| Invalid input shape | Raise ValueError with expected shape |

### Two-Stage Analysis Errors

| Error Condition | Handling Strategy |
|-----------------|-------------------|
| No linear pairs found | Return empty TwoStageResult |
| Nonlinear test fails | Return linear results only with warning |
| Memory limit exceeded | Reduce batch size or fallback to linear |

## Testing Strategy

### Unit Tests

Unit tests focus on specific examples and edge cases:

1. **Config Default Values** - Verify all config classes have correct defaults
2. **Enum Members** - Verify IndependenceTestType and CausalMethod have expected values
3. **Empty Input Handling** - Verify graceful handling of empty DataFrames
4. **GPU Availability Check** - Verify gpu_available property works correctly

### Property-Based Tests

Property tests use Hypothesis to verify universal properties:

1. **Property 1 Test**: Generate random test_type values, verify correct test class is created
2. **Property 2 Test**: Generate random config parameters, verify passthrough
3. **Property 3 Test**: Generate random data, verify two-stage filtering reduces pairs
4. **Property 4 Test**: Generate random two-stage results, verify structure
5. **Property 5 Test**: Generate random data, verify DYNOTEARS output format
6. **Property 6 Test**: Mock GPU availability, verify device selection
7. **Property 7 Test**: Generate random analyses, verify stats completeness
8. **Property 8 Test**: Verify default config matches original behavior

### Testing Configuration

- Framework: pytest + hypothesis
- Minimum iterations: 100 per property test
- Tag format: **Feature: nonlinear-causal-extension, Property N: description**
- Mock external dependencies: tigramite, torch.cuda

### Test File Structure

```
tests/test_causal/
├── test_nonlinear_properties.py    # Property-based tests
├── test_dynotears_properties.py    # DYNOTEARS specific tests
└── conftest.py                     # Updated fixtures
```

## Implementation Notes

### Performance Considerations

1. **GPDC** - 约比 ParCorr 慢 5-10 倍，适合验证重要因子对
2. **CMIknn** - 约比 ParCorr 慢 20 倍，适合小规模数据
3. **两阶段策略** - 可将非线性分析时间减少 50-90%
4. **GPU 加速** - DYNOTEARS 在 GPU 上可获得 10-50 倍加速

### Dependencies

```toml
# pyproject.toml additions
[project.optional-dependencies]
nonlinear = [
    "tigramite>=5.2.0",
    "torch>=2.0.0",
]
```

### Recommended Usage

```python
# 快速线性分析（默认）
result = analyzer.analyze(data, target_col='close_return')

# 非线性分析（GPDC）
nonlinear_config = NonlinearConfig(test_type=IndependenceTestType.GPDC)
result = analyzer.analyze(data, target_col='close_return', nonlinear_config=nonlinear_config)

# 两阶段分析（推荐）
nonlinear_config = NonlinearConfig(
    test_type=IndependenceTestType.GPDC,
    two_stage_analysis=True,
)
result = analyzer.analyze(data, target_col='close_return', nonlinear_config=nonlinear_config)

# DYNOTEARS with GPU
config = PCMCIConfig(method=CausalMethod.DYNOTEARS)
dynotears_config = DYNOTEARSConfig(use_gpu=True)
result = analyzer.analyze(data, target_col='close_return', dynotears_config=dynotears_config)
```
