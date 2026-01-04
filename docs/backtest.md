# 回测框架文档 (vbt_backtest)

基于 VectorBT 的量化回测框架，支持并行参数网格搜索和 RankIC 因子评价。

## 安装

```bash
uv pip install -e ".[dev]"
```

## 核心组件

### VectorBTBacktester

主入口类，整合所有回测组件。

```python
from vbt_backtest import VectorBTBacktester, FrameworkConfig, BacktestConfig

config = FrameworkConfig(
    backtest_config=BacktestConfig(
        init_cash=100000.0,
        fees=0.001,
        direction='longonly',
    ),
)
backtester = VectorBTBacktester(config=config)
```

### TickAggregator

Tick 数据聚合器，将 Tick 数据聚合为 K 线后用于回测。

```python
from vbt_backtest import TickAggregator, TickAggregatorConfig

# 创建聚合器
aggregator = TickAggregator(
    config=TickAggregatorConfig(
        period='5min',
        fill_method='ffill',
    )
)

# 聚合 Tick 数据为 K 线
kline_data = aggregator.aggregate(tick_data, period='5min')

# 使用聚合后的 K 线进行回测
close = kline_data.close
results = backtester.run_grid_search(close, signal_func, param_grid)
```

支持的聚合周期：`1min`, `5min`, `15min`, `30min`, `1H`, `1D`

### ParameterGrid

参数网格定义和组合生成。

```python
from vbt_backtest import ParameterGrid

param_grid = ParameterGrid({
    'fast_period': [5, 10, 15, 20],
    'slow_period': [30, 40, 50, 60],
})
print(f"参数组合数: {param_grid.total_combinations}")
```


### SignalOutput

策略信号输出格式。

```python
from vbt_backtest import SignalOutput
import numpy as np

signal = SignalOutput(
    entries=np.array([False, True, False]),   # 入场信号
    exits=np.array([False, False, True]),     # 出场信号
    factor_values=np.array([0.1, 0.2, -0.1]), # 因子值（用于 RankIC）
)
```

### SignalFunction

策略信号函数协议。

```python
from vbt_backtest import SignalOutput
import pandas as pd

def my_strategy(close: pd.Series, period: int = 14) -> SignalOutput:
    """自定义策略信号函数"""
    indicator = close.rolling(period).mean() / close - 1
    entries = indicator < -0.02
    exits = indicator > 0.02
    
    return SignalOutput(
        entries=entries.fillna(False).values,
        exits=exits.fillna(False).values,
        factor_values=indicator.values,
    )
```

## 使用示例

### 参数网格搜索

```python
import pandas as pd
from vbt_backtest import (
    VectorBTBacktester,
    ParameterGrid,
    FrameworkConfig,
    BacktestConfig,
    ma_crossover_signal,
)

# 准备价格数据
close = pd.Series(...)

# 配置回测
config = FrameworkConfig(
    backtest_config=BacktestConfig(
        init_cash=100000.0,
        fees=0.001,
    ),
)
backtester = VectorBTBacktester(config=config)

# 执行网格搜索
results_df = backtester.run_grid_search(
    close=close,
    signal_func=ma_crossover_signal,
    param_grid=ParameterGrid({
        'fast_period': [5, 10, 15],
        'slow_period': [30, 40, 50],
    }),
    calculate_rank_ic=True,
)

# 获取最优参数
top_results = backtester.get_top_results(results_df, by='sharpe_ratio', n=5)
```

### 向量化回测

```python
from vbt_backtest import VectorizedConfig

config = FrameworkConfig(
    vectorized_config=VectorizedConfig(
        enabled=True,
        batch_size=1000,
    ),
)
backtester = VectorBTBacktester(config=config)
```

## 配置说明

### BacktestConfig

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `init_cash` | float | 100000.0 | 初始资金 |
| `fees` | float | 0.001 | 手续费率 |
| `slippage` | float | 0.0 | 滑点 |
| `direction` | str | 'longonly' | 交易方向 |

### VectorizedConfig

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `enabled` | bool | False | 启用向量化 |
| `batch_size` | int | 1000 | 批次大小 |
| `memory_limit_mb` | int | 2048 | 内存限制 |

## RankIC 指标

| 指标 | 说明 |
|------|------|
| `rank_ic_mean` | RankIC 均值 |
| `rank_ic_std` | RankIC 标准差 |
| `rank_ic_ir` | 信息比率 (mean/std) |
| `rank_ic_positive_ratio` | 正 RankIC 比例 |

## Tick 数据回测完整示例

```python
import pandas as pd
from vbt_backtest import (
    VectorBTBacktester,
    ParameterGrid,
    TickAggregator,
    ma_crossover_signal,
)

# 1. 加载 Tick 数据
tick_data = pd.read_csv('tick_data.csv')
# tick_data 需包含: datetime, price, volume 列

# 2. 聚合为 K 线
aggregator = TickAggregator()
kline_5min = aggregator.aggregate(tick_data, period='5min')

# 3. 执行回测
backtester = VectorBTBacktester()
results = backtester.run_grid_search(
    close=kline_5min.close,
    signal_func=ma_crossover_signal,
    param_grid=ParameterGrid({
        'fast_period': [5, 10, 15],
        'slow_period': [20, 30, 40],
    }),
)

# 4. 查看最优结果
print(backtester.get_top_results(results, by='sharpe_ratio', n=5))
```

## 多周期回测

```python
# 聚合为多个周期
periods = ['1min', '5min', '15min']
multi_klines = aggregator.aggregate_multi_period(tick_data, periods)

# 对每个周期执行回测
for period, kline in multi_klines.items():
    results = backtester.run_grid_search(
        close=kline.close,
        signal_func=ma_crossover_signal,
        param_grid=param_grid,
    )
    print(f"{period}: 最优夏普 {results['sharpe_ratio'].max():.2f}")
```
