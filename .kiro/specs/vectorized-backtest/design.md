# Design Document: Vectorized Backtest

## Overview

本设计文档描述了如何利用 vectorbt 的向量化广播（broadcasting）特性优化回测框架，将当前基于循环的并行回测方式改为单次调用完成所有参数组合的回测。

### 核心思想

vectorbt 的 `Portfolio.from_signals()` 支持 2D 数组输入：
- 当 `entries` 和 `exits` 是形状为 `(n_timestamps, n_params)` 的 2D 数组时
- vectorbt 会自动广播价格数据，同时回测所有参数组合
- 返回的 Portfolio 对象包含所有参数组合的结果

这种方式比循环+多进程快 10-100 倍，因为：
1. 避免了进程创建和数据序列化开销
2. 利用了 NumPy 的向量化运算
3. vectorbt 内部使用 Numba JIT 编译优化

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                     VectorBTBacktester                          │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │                  run_grid_search()                       │   │
│  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────────┐  │   │
│  │  │ use_vectorized │  │ batch_size  │  │ calculate_rank_ic │  │   │
│  │  └─────────────┘  └─────────────┘  └─────────────────┘  │   │
│  └─────────────────────────────────────────────────────────┘   │
│                              │                                  │
│              ┌───────────────┴───────────────┐                 │
│              ▼                               ▼                 │
│  ┌─────────────────────┐       ┌─────────────────────────┐    │
│  │  Vectorized Mode    │       │  Sequential/Parallel    │    │
│  │  (default)          │       │  Mode (fallback)        │    │
│  └─────────────────────┘       └─────────────────────────┘    │
│              │                               │                 │
│              ▼                               ▼                 │
│  ┌─────────────────────┐       ┌─────────────────────────┐    │
│  │ VectorizedSignalGen │       │ SignalGenerator         │    │
│  │ generate_matrix()   │       │ generate() (per param)  │    │
│  └─────────────────────┘       └─────────────────────────┘    │
│              │                               │                 │
│              ▼                               ▼                 │
│  ┌─────────────────────┐       ┌─────────────────────────┐    │
│  │ BacktestEngine      │       │ ParallelExecutor        │    │
│  │ run_vectorized()    │       │ execute()               │    │
│  └─────────────────────┘       └─────────────────────────┘    │
│              │                               │                 │
│              └───────────────┬───────────────┘                 │
│                              ▼                                 │
│                  ┌─────────────────────┐                       │
│                  │  ResultAggregator   │                       │
│                  │  aggregate()        │                       │
│                  └─────────────────────┘                       │
└─────────────────────────────────────────────────────────────────┘
```

## Components and Interfaces

### 1. VectorizedSignalGenerator

新增的向量化信号生成器，负责一次性生成所有参数组合的信号矩阵。

```python
@dataclass
class SignalMatrixOutput:
    """向量化信号输出"""
    entries: np.ndarray      # shape: (n_timestamps, n_params)
    exits: np.ndarray        # shape: (n_timestamps, n_params)
    factor_values: Optional[np.ndarray] = None  # shape: (n_timestamps, n_params)
    short_entries: Optional[np.ndarray] = None
    short_exits: Optional[np.ndarray] = None
    param_list: List[Dict[str, Any]] = field(default_factory=list)
    errors: List[Tuple[int, Dict[str, Any], str]] = field(default_factory=list)


@dataclass
class VectorizedSignalGenerator:
    """向量化信号生成器"""
    signal_func: SignalFunction
    
    def generate_matrix(
        self,
        close: pd.Series,
        param_list: List[Dict[str, Any]]
    ) -> SignalMatrixOutput:
        """
        生成所有参数组合的信号矩阵
        
        Args:
            close: 收盘价序列
            param_list: 参数组合列表
            
        Returns:
            SignalMatrixOutput: 包含信号矩阵和错误记录
        """
        n_timestamps = len(close)
        n_params = len(param_list)
        
        # 初始化矩阵
        entries_matrix = np.zeros((n_timestamps, n_params), dtype=bool)
        exits_matrix = np.zeros((n_timestamps, n_params), dtype=bool)
        factor_matrix = np.full((n_timestamps, n_params), np.nan)
        
        errors = []
        
        for i, params in enumerate(param_list):
            try:
                output = self.signal_func(close, **params)
                entries_matrix[:, i] = np.asarray(output.entries, dtype=bool)
                exits_matrix[:, i] = np.asarray(output.exits, dtype=bool)
                if output.factor_values is not None:
                    factor_matrix[:, i] = output.factor_values
            except Exception as e:
                errors.append((i, params, str(e)))
                # 保持该列为空信号
        
        return SignalMatrixOutput(
            entries=entries_matrix,
            exits=exits_matrix,
            factor_values=factor_matrix if not np.all(np.isnan(factor_matrix)) else None,
            param_list=param_list,
            errors=errors
        )
```

### 2. BacktestEngine 扩展

在现有 BacktestEngine 中添加 `run_vectorized` 方法。

```python
def run_vectorized(
    self,
    close: pd.Series,
    entries_matrix: np.ndarray,
    exits_matrix: np.ndarray,
    param_list: List[Dict[str, Any]],
    factor_matrix: Optional[np.ndarray] = None,
) -> List[BacktestResult]:
    """
    向量化批量回测
    
    利用 vectorbt 的广播特性，一次性回测所有参数组合。
    
    Args:
        close: 收盘价序列
        entries_matrix: 入场信号矩阵 (n_timestamps, n_params)
        exits_matrix: 出场信号矩阵 (n_timestamps, n_params)
        param_list: 参数列表
        factor_matrix: 因子值矩阵（可选）
        
    Returns:
        List[BacktestResult]: 回测结果列表
    """
    # 使用 vectorbt 执行向量化回测
    portfolio = vbt.Portfolio.from_signals(
        close=close,
        entries=entries_matrix,
        exits=exits_matrix,
        init_cash=self.config.init_cash,
        fees=self.config.fees,
        slippage=self.config.slippage,
        freq=self.config.freq,
        direction=self.config.direction,
    )
    
    # 提取每列的统计指标
    results = []
    for i, params in enumerate(param_list):
        # 获取第 i 列的统计
        stats = portfolio.stats(column=i)
        
        # 提取指标
        total_return = self._get_stat(stats, 'Total Return [%]', 0) / 100
        sharpe_ratio = self._get_stat(stats, 'Sharpe Ratio', 0)
        max_drawdown = self._get_stat(stats, 'Max Drawdown [%]', 0) / 100
        win_rate = self._get_stat(stats, 'Win Rate [%]', 0) / 100
        trade_count = int(self._get_stat(stats, 'Total Trades', 0))
        
        # 获取收益率序列
        returns = portfolio.returns().iloc[:, i] if portfolio.returns().ndim > 1 else portfolio.returns()
        
        # 获取因子值
        factor_values = factor_matrix[:, i] if factor_matrix is not None else None
        
        results.append(BacktestResult(
            params=params,
            total_return=total_return,
            sharpe_ratio=sharpe_ratio,
            max_drawdown=max_drawdown,
            win_rate=win_rate,
            trade_count=trade_count,
            factor_values=factor_values,
            returns=returns,
        ))
    
    return results
```

### 3. FrameworkConfig 扩展

添加向量化回测相关配置。

```python
@dataclass
class VectorizedConfig:
    """向量化回测配置"""
    enabled: bool = True  # 是否启用向量化模式
    batch_size: int = 1000  # 每批次最大参数组合数
    memory_limit_mb: int = 4096  # 内存限制（MB）


@dataclass
class FrameworkConfig:
    """框架总配置"""
    backtest_config: BacktestConfig = field(default_factory=BacktestConfig)
    parallel_config: ParallelConfig = field(default_factory=ParallelConfig)
    vectorized_config: VectorizedConfig = field(default_factory=VectorizedConfig)
    rank_ic_forward_periods: int = 1
```

### 4. VectorBTBacktester 改造

修改主入口类以支持向量化回测。

```python
def run_grid_search(
    self,
    close: pd.Series,
    signal_func: SignalFunction,
    param_grid: ParameterGrid,
    calculate_rank_ic: bool = True,
    use_vectorized: Optional[bool] = None,  # None 表示使用配置默认值
) -> pd.DataFrame:
    """
    执行参数网格搜索回测
    
    Args:
        close: 收盘价序列
        signal_func: 信号生成函数
        param_grid: 参数网格
        calculate_rank_ic: 是否计算 RankIC
        use_vectorized: 是否使用向量化模式，None 使用配置默认值
        
    Returns:
        pd.DataFrame: 回测结果
    """
    # 确定是否使用向量化模式
    vectorized = use_vectorized if use_vectorized is not None else self.config.vectorized_config.enabled
    
    if vectorized:
        return self._run_vectorized_grid_search(
            close, signal_func, param_grid, calculate_rank_ic
        )
    else:
        return self._run_sequential_grid_search(
            close, signal_func, param_grid, calculate_rank_ic
        )


def _run_vectorized_grid_search(
    self,
    close: pd.Series,
    signal_func: SignalFunction,
    param_grid: ParameterGrid,
    calculate_rank_ic: bool,
) -> pd.DataFrame:
    """向量化网格搜索实现"""
    param_list = list(param_grid)
    batch_size = self.config.vectorized_config.batch_size
    
    # 分批处理
    all_results = []
    for batch_start in range(0, len(param_list), batch_size):
        batch_params = param_list[batch_start:batch_start + batch_size]
        batch_results = self._run_vectorized_batch(
            close, signal_func, batch_params, calculate_rank_ic
        )
        all_results.extend(batch_results)
    
    # 聚合结果
    aggregator = ResultAggregator()
    return aggregator.aggregate(all_results)


def _run_vectorized_batch(
    self,
    close: pd.Series,
    signal_func: SignalFunction,
    param_list: List[Dict[str, Any]],
    calculate_rank_ic: bool,
) -> List[BacktestResult]:
    """执行单批次向量化回测"""
    # 生成信号矩阵
    vec_signal_gen = VectorizedSignalGenerator(signal_func)
    signal_output = vec_signal_gen.generate_matrix(close, param_list)
    
    # 执行向量化回测
    engine = BacktestEngine(self.config.backtest_config)
    results = engine.run_vectorized(
        close=close,
        entries_matrix=signal_output.entries,
        exits_matrix=signal_output.exits,
        param_list=param_list,
        factor_matrix=signal_output.factor_values,
    )
    
    # 计算 RankIC
    if calculate_rank_ic and signal_output.factor_values is not None:
        ic_calc = RankICCalculator(forward_periods=self.config.rank_ic_forward_periods)
        for i, result in enumerate(results):
            if result.returns is not None and result.factor_values is not None:
                ic_result = ic_calc.calculate(
                    result.factor_values,
                    result.returns,
                    close.index
                )
                result.rank_ic_result = ic_result
    
    return results
```

## Data Models

### SignalMatrixOutput

```python
@dataclass
class SignalMatrixOutput:
    """向量化信号输出结构"""
    entries: np.ndarray      # 入场信号矩阵 (n_timestamps, n_params)
    exits: np.ndarray        # 出场信号矩阵 (n_timestamps, n_params)
    factor_values: Optional[np.ndarray] = None  # 因子值矩阵
    short_entries: Optional[np.ndarray] = None  # 做空入场矩阵
    short_exits: Optional[np.ndarray] = None    # 做空出场矩阵
    param_list: List[Dict[str, Any]] = field(default_factory=list)
    errors: List[Tuple[int, Dict[str, Any], str]] = field(default_factory=list)
    
    @property
    def n_timestamps(self) -> int:
        """时间戳数量"""
        return self.entries.shape[0]
    
    @property
    def n_params(self) -> int:
        """参数组合数量"""
        return self.entries.shape[1]
    
    @property
    def has_errors(self) -> bool:
        """是否有错误"""
        return len(self.errors) > 0
```

### VectorizedConfig

```python
@dataclass
class VectorizedConfig:
    """向量化回测配置"""
    enabled: bool = True
    batch_size: int = 1000
    memory_limit_mb: int = 4096
    
    def estimate_batch_size(self, n_timestamps: int, n_params: int) -> int:
        """
        根据内存限制估算合适的批次大小
        
        每个信号矩阵占用: n_timestamps * n_params * 1 byte (bool)
        因子矩阵占用: n_timestamps * n_params * 8 bytes (float64)
        """
        bytes_per_param = n_timestamps * (1 + 1 + 8)  # entries + exits + factor
        max_params = (self.memory_limit_mb * 1024 * 1024) // bytes_per_param
        return min(self.batch_size, max(1, max_params))
```

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Signal Matrix Shape Correctness

*For any* valid price series of length N and parameter list of length M, the generated signal matrix SHALL have shape (N, M), and if factor values are returned, the factor matrix SHALL also have shape (N, M).

**Validates: Requirements 1.1, 1.3**

### Property 2: Vectorized vs Sequential Consistency

*For any* valid price series and parameter combinations, the vectorized backtest results SHALL be numerically equivalent (within floating-point precision) to running individual backtests for each parameter combination sequentially.

**Validates: Requirements 1.2, 2.2, 2.3, 2.4, 6.4**

### Property 3: Batch Merge Correctness

*For any* parameter grid that requires batching, the merged results from batched execution SHALL be identical to results from single-batch execution (if memory allowed).

**Validates: Requirements 3.3, 4.1, 4.2**

### Property 4: RankIC Vectorized Calculation Correctness

*For any* backtest with factor values, the RankIC calculated in vectorized mode SHALL equal the RankIC calculated using the same factor values and returns in sequential mode.

**Validates: Requirements 5.1, 5.2**

## Error Handling

### Signal Generation Errors

- 单个参数组合的信号生成失败不应影响其他参数
- 失败的参数组合用空信号（全 False）填充
- 错误信息记录在 `SignalMatrixOutput.errors` 中
- 回测完成后输出警告信息

### Memory Management

- 自动根据内存限制计算批次大小
- 超大参数网格自动分批处理
- 每批次处理完成后释放中间结果

### Vectorbt Compatibility

- 检测 vectorbt 版本，确保支持向量化特性
- 如果 vectorbt 版本不支持，自动回退到循环模式

## Testing Strategy

### Unit Tests

1. **VectorizedSignalGenerator 测试**
   - 测试信号矩阵形状正确性
   - 测试错误处理（单个参数失败不影响整体）
   - 测试因子值矩阵生成

2. **BacktestEngine.run_vectorized 测试**
   - 测试向量化回测执行
   - 测试统计指标提取
   - 测试收益率序列提取

3. **VectorBTBacktester 测试**
   - 测试 use_vectorized 参数控制
   - 测试分批处理逻辑
   - 测试 API 向后兼容性

### Property-Based Tests

使用 Hypothesis 框架，最少 100 次迭代：

1. **Property 1 测试**: 生成随机价格和参数，验证矩阵形状
2. **Property 2 测试**: 比较向量化与顺序执行结果
3. **Property 3 测试**: 比较分批与不分批结果
4. **Property 4 测试**: 比较 RankIC 计算结果

```python
from hypothesis import given, settings, strategies as st

@settings(max_examples=100)
@given(
    n_timestamps=st.integers(min_value=50, max_value=500),
    n_params=st.integers(min_value=2, max_value=20),
)
def test_vectorized_vs_sequential_consistency(n_timestamps, n_params):
    """
    Property 2: 向量化回测与顺序回测结果一致性
    
    Feature: vectorized-backtest, Property 2: Vectorized vs Sequential Consistency
    Validates: Requirements 1.2, 2.2, 2.3, 2.4, 6.4
    """
    # 生成测试数据
    close = generate_random_prices(n_timestamps)
    param_list = generate_random_params(n_params)
    
    # 向量化回测
    vec_results = run_vectorized_backtest(close, param_list)
    
    # 顺序回测
    seq_results = [run_single_backtest(close, p) for p in param_list]
    
    # 验证结果一致性
    for vec_r, seq_r in zip(vec_results, seq_results):
        assert_almost_equal(vec_r.total_return, seq_r.total_return, decimal=6)
        assert_almost_equal(vec_r.sharpe_ratio, seq_r.sharpe_ratio, decimal=6)
        assert_almost_equal(vec_r.max_drawdown, seq_r.max_drawdown, decimal=6)
```
