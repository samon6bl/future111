# 因果分析模块文档 (vbt_backtest.causal)

期货因果分析模块，支持多种因果发现算法，识别变量间的因果关系并生成 Alpha 因子。

> **注意**：因果分析模块与回测框架是独立的功能。因果分析用于发现数据中的因果关系，生成的 Alpha 因子可以作为回测策略的信号源。

## 与回测框架的关系

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│   Tick 数据     │────▶│   因果分析      │────▶│   Alpha 因子    │
│  (原始行情)     │     │  (发现因果)     │     │  (交易信号)     │
└─────────────────┘     └─────────────────┘     └────────┬────────┘
                                                         │
                                                         ▼
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│   回测结果      │◀────│   回测框架      │◀────│   策略信号      │
│  (绩效指标)     │     │  (VectorBT)     │     │  (买卖点)       │
└─────────────────┘     └─────────────────┘     └─────────────────┘
```

- **因果分析**：分析 K 线数据中变量间的因果关系（如成交量→收益率）
- **Alpha 因子**：将因果关系转化为可交易的信号
- **回测框架**：使用 Alpha 因子作为策略信号进行回测

## 安装

```bash
uv pip install -e ".[dev,causal]"
```

## 核心组件

### FuturesCausalAnalyzer

主入口 facade 类，整合所有因果分析组件。

```python
from vbt_backtest.causal import FuturesCausalAnalyzer, PCMCIConfig

analyzer = FuturesCausalAnalyzer(
    pcmci_config=PCMCIConfig(
        max_lag=10,
        significance_level=0.05,
    ),
)
```

### CausalMethod

因果分析方法枚举。

```python
from vbt_backtest.causal import CausalMethod

# 可用方法
CausalMethod.PCMCI      # 精确但慢
CausalMethod.GRANGER    # 快速但简单
CausalMethod.HYBRID     # 平衡速度和精度
CausalMethod.DYNOTEARS  # 非线性因果发现
```

## 分析方法

### PCMCI 分析

使用 tigramite 库的 PCMCI 算法，精确识别因果关系。

```python
from vbt_backtest.causal import FuturesCausalAnalyzer, PCMCIConfig, CausalMethod

analyzer = FuturesCausalAnalyzer(
    pcmci_config=PCMCIConfig(
        max_lag=10,
        method=CausalMethod.PCMCI,
    ),
)
result = analyzer.analyze(data, target_col='close_return')
```


### Granger 因果检验

使用 statsmodels 的格兰杰因果检验，快速筛选因果关系。

```python
from vbt_backtest.causal import GrangerAnalyzer, GrangerConfig

granger = GrangerAnalyzer(
    config=GrangerConfig(
        max_lag=10,
        significance_level=0.05,
    ),
)
results = granger.run_granger_test(data, var_names=['x', 'y', 'z'])
```

### Hybrid 混合分析

先用 Granger 快速筛选，再用 PCMCI 精化。

```python
from vbt_backtest.causal import FuturesCausalAnalyzer, PCMCIConfig, CausalMethod

analyzer = FuturesCausalAnalyzer(
    pcmci_config=PCMCIConfig(
        method=CausalMethod.HYBRID,
        granger_prefilter=True,
    ),
)
result = analyzer.analyze(data, target_col='close_return')
```

### DYNOTEARS 非线性因果

支持非线性因果关系发现。

```python
from vbt_backtest.causal import DYNOTEARSAnalyzer, DYNOTEARSConfig

dynotears = DYNOTEARSAnalyzer(
    config=DYNOTEARSConfig(
        max_lag=5,
        lambda_w=0.05,
    ),
)
result = dynotears.analyze(data)
```

## 数据模型

### CausalEdge

因果边，表示一个因果关系。

```python
from vbt_backtest.causal import CausalEdge

edge = CausalEdge(
    cause='volume',
    effect='close_return',
    lag=3,
    strength=0.25,
    p_value=0.01,
)
```

### StableCausalEdge

稳定因果边，经过滚动窗口验证。

```python
from vbt_backtest.causal import StableCausalEdge

stable_edge = StableCausalEdge(
    cause='volume',
    effect='close_return',
    lag=3,
    strength=0.25,
    stability_score=0.85,
    occurrence_ratio=0.9,
)
```

## 配置说明

### PCMCIConfig

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `max_lag` | int | 10 | 最大滞后阶数 |
| `min_lag` | int | 1 | 最小滞后阶数 |
| `significance_level` | float | 0.05 | 显著性水平 |
| `method` | CausalMethod | PCMCI | 分析方法 |

### GrangerConfig

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `max_lag` | int | 10 | 最大滞后阶数 |
| `significance_level` | float | 0.05 | 显著性水平 |

### StabilityConfig

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `window_size` | int | 500 | 滚动窗口大小 |
| `step_size` | int | 100 | 步长 |
| `min_occurrence_ratio` | float | 0.5 | 最小出现比例 |

## 完整示例

```python
import pandas as pd
from vbt_backtest.causal import (
    FuturesCausalAnalyzer,
    PCMCIConfig,
    StabilityConfig,
    CausalMethod,
)

# 准备数据
data = pd.DataFrame({
    'close_return': [...],
    'volume': [...],
    'spread': [...],
})

# 创建分析器
analyzer = FuturesCausalAnalyzer(
    pcmci_config=PCMCIConfig(
        max_lag=10,
        method=CausalMethod.HYBRID,
    ),
    stability_config=StabilityConfig(
        window_size=500,
        min_occurrence_ratio=0.6,
    ),
)

# 执行分析
result = analyzer.analyze(
    data=data,
    target_col='close_return',
    generate_report=True,
)

# 查看结果
for edge in result.stable_edges:
    print(f"{edge.cause} -> {edge.effect} (lag={edge.lag})")

# 获取 Alpha 因子
if result.alpha_factor:
    print(f"Alpha 相关性: {result.alpha_factor.correlation_with_target:.3f}")
```
