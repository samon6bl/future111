# VectorBT Backtest Framework

基于 VectorBT 的量化回测框架，支持并行参数网格搜索、RankIC 因子评价、多方法因果分析、因子全生命周期管理。

## 功能特性

- **回测框架** - 并行多进程回测、向量化回测、参数网格搜索
- **因子评价** - RankIC 系列指标计算（均值、标准差、IR、正比例）
- **因果分析** - PCMCI/Granger/Hybrid/DYNOTEARS 多方法因果发现
- **因子管理** - 因子 CRUD、回测记录、文档管理、AI 提取
- **可视化 GUI** - 基于 Marimo 的交互式 Web 界面

## 架构概览

```
┌─────────────────────────────────────────────────────────────────┐
│                         GUI (Marimo)                            │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────────┐  │
│  │ 因子管理页面 │  │  回测页面   │  │     因果分析页面        │  │
│  └─────────────┘  └─────────────┘  └─────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        ▼                     ▼                     ▼
┌───────────────┐    ┌───────────────┐    ┌───────────────────────┐
│factor_management│   │  vbt_backtest │    │  vbt_backtest.causal  │
├───────────────┤    ├───────────────┤    ├───────────────────────┤
│FactorManager  │    │VectorBTBacktester│ │FuturesCausalAnalyzer  │
│CategoryManager│    │BacktestEngine │    │PCMCIAnalyzer          │
│BacktestManager│    │RankICCalculator│   │GrangerAnalyzer        │
│DocumentManager│    │ParallelExecutor│   │HybridAnalyzer         │
│OCRExtractor   │    │ResultAggregator│   │DYNOTEARSAnalyzer      │
│LLMParser      │    └───────────────┘    │StabilityAnalyzer      │
└───────────────┘                         │AlphaFactorGenerator   │
        │                                 └───────────────────────┘
        ▼
┌───────────────┐
│    SQLite     │
│  (FTS5 全文)  │
└───────────────┘
```

## 安装

```bash
# 创建虚拟环境
uv venv

# 基础安装
uv pip install -e ".[dev]"

# 安装因果分析支持
uv pip install -e ".[dev,causal]"

# 安装 GUI 支持
uv pip install -e ".[dev,gui]"

# 安装全部依赖
uv pip install -e ".[dev,causal,gui]"
```


## 快速开始

### 1. 参数网格搜索回测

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
close = pd.Series(...)  # 收盘价序列，带日期索引

# 配置回测
config = FrameworkConfig(
    backtest_config=BacktestConfig(
        init_cash=100000.0,
        fees=0.001,
        direction='longonly',
    ),
)
backtester = VectorBTBacktester(config=config)

# 定义参数网格
param_grid = ParameterGrid({
    'fast_period': [5, 10, 15, 20],
    'slow_period': [30, 40, 50, 60],
})

# 执行网格搜索
results_df = backtester.run_grid_search(
    close=close,
    signal_func=ma_crossover_signal,
    param_grid=param_grid,
    calculate_rank_ic=True,
)

# 获取最优参数
top_results = backtester.get_top_results(results_df, by='sharpe_ratio', n=5)
print(top_results)
```

### 2. 自定义策略信号

```python
from vbt_backtest import SignalOutput

def my_strategy(close: pd.Series, period: int = 14, threshold: float = 0.5) -> SignalOutput:
    """自定义策略信号函数"""
    indicator = close.rolling(period).mean() / close - 1
    entries = indicator < -threshold
    exits = indicator > threshold
    
    return SignalOutput(
        entries=entries.fillna(False).values,
        exits=exits.fillna(False).values,
        factor_values=indicator.values,
    )
```

### 3. Tick 数据回测

```python
from vbt_backtest import TickAggregator, VectorBTBacktester, ParameterGrid, ma_crossover_signal

# 加载 Tick 数据 (需包含 datetime, price, volume 列)
tick_data = pd.read_csv('tick_data.csv')

# 聚合为 K 线
aggregator = TickAggregator()
kline_5min = aggregator.aggregate(tick_data, period='5min')

# 使用聚合后的 K 线进行回测
backtester = VectorBTBacktester()
results = backtester.run_grid_search(
    close=kline_5min.close,
    signal_func=ma_crossover_signal,
    param_grid=ParameterGrid({'fast_period': [5, 10], 'slow_period': [20, 30]}),
)

# 多周期回测
for period, kline in aggregator.aggregate_multi_period(tick_data, ['1min', '5min', '15min']).items():
    results = backtester.run_grid_search(close=kline.close, signal_func=ma_crossover_signal, param_grid=param_grid)
    print(f"{period}: 最优夏普 {results['sharpe_ratio'].max():.2f}")
```

### 3. 因果分析

```python
from vbt_backtest.causal import FuturesCausalAnalyzer, PCMCIConfig, CausalMethod

# 准备多变量数据
data = pd.DataFrame({
    'close_return': [...],
    'volume': [...],
    'spread': [...],
})

# 创建分析器（支持 PCMCI/GRANGER/HYBRID/DYNOTEARS）
analyzer = FuturesCausalAnalyzer(
    pcmci_config=PCMCIConfig(
        max_lag=10,
        method=CausalMethod.HYBRID,  # 混合方法
    ),
)

# 执行因果分析
result = analyzer.analyze(data, target_col='close_return', generate_report=True)

# 查看稳定因果关系
for edge in result.stable_edges:
    print(f"{edge.cause} -> {edge.effect} (lag={edge.lag}, strength={edge.strength:.3f})")

# 获取 Alpha 因子
if result.alpha_factor:
    print(f"Alpha 与目标相关性: {result.alpha_factor.correlation_with_target:.3f}")
```

### 4. Tick 数据因果分析 + 回测

```python
from vbt_backtest import TickAggregator, VectorBTBacktester
from vbt_backtest.causal import FuturesCausalAnalyzer

# 1. 聚合 Tick 数据
aggregator = TickAggregator()
kline = aggregator.aggregate(tick_data, period='5min')
df = kline.to_dataframe()
df['close_return'] = df['close'].pct_change()

# 2. 因果分析发现 Alpha 因子
analyzer = FuturesCausalAnalyzer()
result = analyzer.analyze(df.dropna(), target_col='close_return')

# 3. 使用发现的因果关系构建策略并回测
if result.alpha_factor:
    # 基于 Alpha 因子生成信号
    alpha = result.alpha_factor.factor_values
    # ... 构建策略信号并回测
```

### 4. 因子管理系统

```python
from factor_management import FactorManagementSystem
from factor_management.integration import record_backtest

# 创建因子管理系统
system = FactorManagementSystem(db_path="factors.db")

# 创建分类和因子
category = system.create_category("动量因子")
factor = system.create_factor(
    name="MA_Cross_5_20",
    description="5日与20日均线交叉策略",
    category_id=category.id,
)

# 记录回测结果
record = system.record_backtest_direct(
    factor_id=factor.id,
    total_return=0.15,
    sharpe_ratio=1.5,
    max_drawdown=-0.08,
)

# 使用装饰器自动记录
@record_backtest(system=system, factor_id=factor.id)
def run_backtest(close, params):
    return backtester.run_single(close=close, signal_func=ma_crossover_signal, params=params)
```

### 5. 启动 GUI

```bash
# 开发模式
uv run marimo edit src/gui/app.py

# 生产模式
uv run marimo run src/gui/app.py
```


## 项目结构

```
src/
├── vbt_backtest/              # 回测框架
│   ├── backtester.py          # 主入口类
│   ├── engine.py              # 回测引擎
│   ├── rank_ic.py             # RankIC 计算
│   ├── executor.py            # 并行执行器
│   └── causal/                # 因果分析模块
│       ├── analyzer.py        # 主入口 facade
│       ├── pcmci_analyzer.py  # PCMCI 分析
│       ├── granger_analyzer.py # Granger 分析
│       ├── hybrid_analyzer.py # 混合分析
│       ├── dynotears_analyzer.py # 非线性分析
│       ├── stability.py       # 稳定性检验
│       └── alpha.py           # Alpha 因子生成
│
├── factor_management/         # 因子管理系统
│   ├── system.py              # 主入口 facade
│   ├── managers/              # 各类管理器
│   ├── ai/                    # OCR/LLM 组件
│   └── integration/           # 回测集成
│
├── gui/                       # 可视化 GUI
│   ├── app.py                 # Marimo 应用
│   ├── pages/                 # 页面组件
│   ├── services/              # 业务服务
│   └── components/            # UI 组件
│
docs/                          # 详细文档
├── backtest.md                # 回测框架文档
├── causal.md                  # 因果分析文档
├── factor_management.md       # 因子管理文档
└── gui.md                     # GUI 使用文档
```

## 核心概念

### SignalOutput

策略信号输出格式：

| 字段 | 类型 | 说明 |
|------|------|------|
| `entries` | `np.ndarray[bool]` | 入场信号 |
| `exits` | `np.ndarray[bool]` | 出场信号 |
| `factor_values` | `np.ndarray[float]` | 因子值（用于 RankIC） |

### CausalMethod

因果分析方法：

| 方法 | 说明 | 适用场景 |
|------|------|----------|
| `PCMCI` | tigramite PCMCI 算法 | 精确分析，数据量小 |
| `GRANGER` | 格兰杰因果检验 | 快速筛选，初步分析 |
| `HYBRID` | Granger + PCMCI | 平衡速度和精度 |
| `DYNOTEARS` | 非线性因果发现 | 非线性关系 |

### RankIC 指标

| 指标 | 说明 |
|------|------|
| `rank_ic_mean` | RankIC 均值 |
| `rank_ic_std` | RankIC 标准差 |
| `rank_ic_ir` | 信息比率 (mean/std) |
| `rank_ic_positive_ratio` | 正 RankIC 比例 |

## 运行测试

```bash
# 运行所有测试
uv run pytest tests/

# 运行带覆盖率的测试
uv run pytest tests/ --cov=src/vbt_backtest --cov=src/factor_management

# 运行因果分析测试
uv run pytest tests/test_causal/ -v

# 运行因子管理测试
uv run pytest tests/test_factor_management/ -v
```

## 依赖

### 核心依赖
- `vectorbt>=0.26.0` - 回测引擎
- `pandas>=1.5.0` - 数据处理
- `numpy>=1.23.0` - 数值计算
- `scipy>=1.9.0` - RankIC 计算

### 因果分析依赖（可选）
- `tigramite>=5.2.0` - PCMCI 算法
- `statsmodels>=0.14.0` - Granger/ADF/Johansen 检验
- `networkx>=3.0` - 因果网络

### GUI 依赖（可选）
- `marimo>=0.1.0` - Web 界面框架
- `plotly>=5.0.0` - 交互式图表

## 文档

详细文档请参阅 [docs/](docs/) 目录。

## License

MIT
