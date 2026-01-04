# Design Document

## Overview

本设计文档描述基于 Marimo 框架的量化回测可视化 GUI 系统架构。系统采用模块化设计，将 GUI 分为多个独立的 Marimo 应用文件，通过共享的服务层与现有的 vbt_backtest 和 factor_management 模块集成。

### 技术选型

- **GUI 框架**: Marimo - Python reactive notebook 框架
- **图表库**: Plotly（交互式图表）、Altair（声明式图表）
- **数据处理**: Pandas、NumPy
- **后端集成**: 直接调用现有的 vbt_backtest 和 factor_management 模块

### 设计原则

1. **响应式更新**: 利用 Marimo 的 reactive cell 机制，自动追踪依赖并更新
2. **模块化**: 将功能拆分为独立的 Marimo 应用文件，便于维护
3. **松耦合**: GUI 层通过服务层与业务逻辑交互，不直接依赖具体实现
4. **渐进式加载**: 按需加载数据和组件，优化性能

## Architecture

```
src/gui/
├── app.py                    # 主入口应用
├── components/               # 可复用 UI 组件
│   ├── __init__.py
│   ├── data_loader.py        # 数据加载组件
│   ├── parameter_form.py     # 参数表单组件
│   ├── result_table.py       # 结果表格组件
│   └── charts.py             # 图表组件
├── pages/                    # 页面模块
│   ├── __init__.py
│   ├── backtest.py           # 回测页面
│   ├── causal.py             # 因果分析页面
│   └── factors.py            # 因子管理页面
├── services/                 # 服务层
│   ├── __init__.py
│   ├── backtest_service.py   # 回测服务
│   ├── causal_service.py     # 因果分析服务
│   └── factor_service.py     # 因子管理服务
└── utils/                    # 工具函数
    ├── __init__.py
    ├── data_utils.py         # 数据处理工具
    └── chart_utils.py        # 图表工具
```

### 架构图

```mermaid
graph TB
    subgraph "Marimo GUI Layer"
        APP[app.py<br/>主入口]
        BP[backtest.py<br/>回测页面]
        CP[causal.py<br/>因果分析页面]
        FP[factors.py<br/>因子管理页面]
        
        subgraph "Components"
            DL[data_loader.py]
            PF[parameter_form.py]
            RT[result_table.py]
            CH[charts.py]
        end
    end
    
    subgraph "Service Layer"
        BS[backtest_service.py]
        CS[causal_service.py]
        FS[factor_service.py]
    end
    
    subgraph "Existing Modules"
        VBT[vbt_backtest]
        FM[factor_management]
        CA[vbt_backtest.causal]
    end
    
    APP --> BP
    APP --> CP
    APP --> FP
    
    BP --> DL
    BP --> PF
    BP --> RT
    BP --> CH
    
    CP --> DL
    CP --> CH
    
    FP --> RT
    
    BP --> BS
    CP --> CS
    FP --> FS
    
    BS --> VBT
    CS --> CA
    FS --> FM
```

## Components and Interfaces

### 1. 数据加载组件 (data_loader.py)

```python
from dataclasses import dataclass
from typing import Optional, Dict, List, Callable
import pandas as pd
import marimo as mo

@dataclass
class DataLoadResult:
    """数据加载结果"""
    data: Optional[pd.DataFrame]
    success: bool
    message: str
    stats: Optional[Dict[str, any]] = None

@dataclass
class ColumnMapping:
    """列映射配置"""
    date_column: str
    close_column: str
    open_column: Optional[str] = None
    high_column: Optional[str] = None
    low_column: Optional[str] = None
    volume_column: Optional[str] = None

def create_data_loader(
    on_load: Callable[[DataLoadResult], None],
    accepted_formats: List[str] = [".csv", ".parquet"],
) -> mo.Html:
    """
    创建数据加载组件
    
    Args:
        on_load: 数据加载完成回调
        accepted_formats: 支持的文件格式
    
    Returns:
        Marimo HTML 组件
    """
    pass

def create_column_mapper(
    columns: List[str],
    on_mapping_change: Callable[[ColumnMapping], None],
) -> mo.Html:
    """
    创建列映射配置组件
    
    Args:
        columns: 可用列名列表
        on_mapping_change: 映射变更回调
    
    Returns:
        Marimo HTML 组件
    """
    pass
```

### 2. 参数表单组件 (parameter_form.py)

```python
from dataclasses import dataclass, field
from typing import Dict, Any, List, Union, Callable
from enum import Enum
import marimo as mo

class ParamMode(Enum):
    """参数模式"""
    SINGLE = "single"      # 单值
    LIST = "list"          # 列表
    RANGE = "range"        # 范围

@dataclass
class ParamConfig:
    """参数配置"""
    name: str
    label: str
    param_type: str  # "int", "float", "str", "bool"
    default: Any
    mode: ParamMode = ParamMode.SINGLE
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    step: Optional[float] = None
    options: Optional[List[Any]] = None  # 用于下拉选择

@dataclass
class StrategyConfig:
    """策略配置"""
    name: str
    label: str
    params: List[ParamConfig]
    signal_func: Callable  # 信号生成函数

@dataclass
class BacktestFormData:
    """回测表单数据"""
    init_cash: float = 100000.0
    fees: float = 0.001
    slippage: float = 0.001
    direction: str = "longonly"
    strategy: str = ""
    strategy_params: Dict[str, Any] = field(default_factory=dict)
    param_grid: Dict[str, List[Any]] = field(default_factory=dict)

def create_backtest_form(
    strategies: List[StrategyConfig],
    on_change: Callable[[BacktestFormData], None],
) -> mo.Html:
    """
    创建回测参数表单
    
    Args:
        strategies: 可用策略列表
        on_change: 表单数据变更回调
    
    Returns:
        Marimo HTML 组件
    """
    pass

def calculate_param_combinations(param_grid: Dict[str, List[Any]]) -> int:
    """计算参数组合总数"""
    pass
```

### 3. 结果表格组件 (result_table.py)

```python
from dataclasses import dataclass
from typing import List, Dict, Any, Callable, Optional
import pandas as pd
import marimo as mo

@dataclass
class TableConfig:
    """表格配置"""
    columns: List[str]
    sortable: bool = True
    filterable: bool = True
    selectable: bool = True
    page_size: int = 20

def create_result_table(
    data: pd.DataFrame,
    config: TableConfig,
    on_select: Optional[Callable[[List[int]], None]] = None,
    on_sort: Optional[Callable[[str, bool], None]] = None,
) -> mo.Html:
    """
    创建结果表格组件
    
    Args:
        data: 表格数据
        config: 表格配置
        on_select: 行选择回调
        on_sort: 排序回调
    
    Returns:
        Marimo HTML 组件
    """
    pass

def create_comparison_table(
    records: List[Dict[str, Any]],
    metrics: List[str],
) -> mo.Html:
    """
    创建对比表格
    
    Args:
        records: 要对比的记录列表
        metrics: 要对比的指标列表
    
    Returns:
        Marimo HTML 组件
    """
    pass
```

### 4. 图表组件 (charts.py)

```python
from typing import List, Dict, Any, Optional
import pandas as pd
import plotly.graph_objects as go
import marimo as mo

def create_equity_curve(
    equity: pd.Series,
    benchmark: Optional[pd.Series] = None,
    title: str = "净值曲线",
) -> go.Figure:
    """
    创建净值曲线图
    
    Args:
        equity: 净值序列
        benchmark: 基准净值序列
        title: 图表标题
    
    Returns:
        Plotly Figure 对象
    """
    pass

def create_heatmap(
    data: pd.DataFrame,
    x_col: str,
    y_col: str,
    value_col: str,
    title: str = "参数热力图",
) -> go.Figure:
    """
    创建参数热力图
    
    Args:
        data: 数据 DataFrame
        x_col: X 轴列名
        y_col: Y 轴列名
        value_col: 值列名
        title: 图表标题
    
    Returns:
        Plotly Figure 对象
    """
    pass

def create_rank_ic_chart(
    rank_ic_series: pd.Series,
    title: str = "RankIC 时间序列",
) -> go.Figure:
    """
    创建 RankIC 时间序列图
    
    Args:
        rank_ic_series: RankIC 序列
        title: 图表标题
    
    Returns:
        Plotly Figure 对象
    """
    pass

def create_causal_network(
    edges: List[Dict[str, Any]],
    nodes: List[str],
    title: str = "因果网络图",
) -> go.Figure:
    """
    创建因果网络图
    
    Args:
        edges: 边列表，每个边包含 source, target, weight, lag
        nodes: 节点列表
        title: 图表标题
    
    Returns:
        Plotly Figure 对象
    """
    pass

def create_distribution_chart(
    values: pd.Series,
    title: str = "分布图",
    bins: int = 50,
) -> go.Figure:
    """
    创建分布直方图
    
    Args:
        values: 数值序列
        title: 图表标题
        bins: 分箱数量
    
    Returns:
        Plotly Figure 对象
    """
    pass
```

### 5. 服务层接口

#### 5.1 回测服务 (backtest_service.py)

```python
from dataclasses import dataclass
from typing import Dict, Any, List, Optional, Callable
import pandas as pd

@dataclass
class BacktestProgress:
    """回测进度"""
    total: int
    completed: int
    current_params: Dict[str, Any]
    elapsed_seconds: float
    estimated_remaining_seconds: float

@dataclass
class BacktestServiceResult:
    """回测服务结果"""
    results_df: pd.DataFrame
    best_params: Dict[str, Any]
    best_metrics: Dict[str, float]
    equity_curves: Dict[str, pd.Series]  # params_key -> equity

class BacktestService:
    """回测服务"""
    
    def __init__(self):
        pass
    
    def run_grid_search(
        self,
        close: pd.Series,
        signal_func: Callable,
        param_grid: Dict[str, List[Any]],
        backtest_config: Dict[str, Any],
        progress_callback: Optional[Callable[[BacktestProgress], None]] = None,
    ) -> BacktestServiceResult:
        """
        执行参数网格搜索回测
        
        Args:
            close: 收盘价序列
            signal_func: 信号生成函数
            param_grid: 参数网格
            backtest_config: 回测配置
            progress_callback: 进度回调
        
        Returns:
            回测结果
        """
        pass
    
    def get_available_strategies(self) -> List[Dict[str, Any]]:
        """获取可用策略列表"""
        pass
    
    def cancel(self) -> None:
        """取消当前回测"""
        pass
```

#### 5.2 因果分析服务 (causal_service.py)

```python
from dataclasses import dataclass
from typing import Dict, Any, List, Optional
import pandas as pd

@dataclass
class CausalEdgeInfo:
    """因果边信息"""
    cause: str
    effect: str
    lag: int
    strength: float
    p_value: float
    is_stable: bool

@dataclass
class CausalAnalysisServiceResult:
    """因果分析服务结果"""
    edges: List[CausalEdgeInfo]
    stable_edges: List[CausalEdgeInfo]
    alpha_factor: Optional[pd.Series]
    alpha_correlation: Optional[float]
    report_markdown: str

class CausalService:
    """因果分析服务"""
    
    def __init__(self):
        pass
    
    def analyze(
        self,
        data: pd.DataFrame,
        target_col: str,
        max_lag: int = 10,
        significance_level: float = 0.05,
        progress_callback: Optional[Callable[[float], None]] = None,
    ) -> CausalAnalysisServiceResult:
        """
        执行因果分析
        
        Args:
            data: 多变量时序数据
            target_col: 目标变量列名
            max_lag: 最大滞后阶数
            significance_level: 显著性水平
            progress_callback: 进度回调
        
        Returns:
            因果分析结果
        """
        pass
    
    def get_network_data(
        self,
        edges: List[CausalEdgeInfo],
    ) -> Dict[str, Any]:
        """获取网络图数据"""
        pass
```

#### 5.3 因子管理服务 (factor_service.py)

```python
from dataclasses import dataclass
from typing import Dict, Any, List, Optional
from datetime import datetime

@dataclass
class FactorInfo:
    """因子信息"""
    id: str
    name: str
    description: str
    category_id: Optional[str]
    category_name: Optional[str]
    parameters: Dict[str, Any]
    status: str
    created_at: datetime
    updated_at: datetime
    latest_backtest: Optional[Dict[str, float]]

@dataclass
class CategoryInfo:
    """分类信息"""
    id: str
    name: str
    description: str
    parent_id: Optional[str]
    factor_count: int

@dataclass
class BacktestRecordInfo:
    """回测记录信息"""
    id: str
    factor_id: str
    timestamp: datetime
    total_return: float
    sharpe_ratio: float
    max_drawdown: float
    win_rate: float
    trade_count: int
    rank_ic_mean: Optional[float]
    rank_ic_ir: Optional[float]

class FactorService:
    """因子管理服务"""
    
    def __init__(self, db_path: str = "factors.db"):
        pass
    
    # 因子操作
    def list_factors(
        self,
        category_id: Optional[str] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[FactorInfo]:
        """列出因子"""
        pass
    
    def get_factor(self, factor_id: str) -> Optional[FactorInfo]:
        """获取因子详情"""
        pass
    
    def create_factor(
        self,
        name: str,
        description: str,
        category_id: Optional[str] = None,
        parameters: Optional[Dict[str, Any]] = None,
    ) -> FactorInfo:
        """创建因子"""
        pass
    
    def update_factor(
        self,
        factor_id: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
        category_id: Optional[str] = None,
        parameters: Optional[Dict[str, Any]] = None,
        status: Optional[str] = None,
    ) -> FactorInfo:
        """更新因子"""
        pass
    
    def delete_factor(self, factor_id: str) -> bool:
        """删除因子"""
        pass
    
    # 分类操作
    def list_categories(self) -> List[CategoryInfo]:
        """列出分类"""
        pass
    
    def create_category(
        self,
        name: str,
        description: str = "",
        parent_id: Optional[str] = None,
    ) -> CategoryInfo:
        """创建分类"""
        pass
    
    def delete_category(
        self,
        category_id: str,
        move_factors_to: Optional[str] = None,
    ) -> bool:
        """删除分类"""
        pass
    
    # 回测记录操作
    def get_backtest_history(
        self,
        factor_id: str,
        limit: int = 100,
    ) -> List[BacktestRecordInfo]:
        """获取回测历史"""
        pass
    
    def add_backtest_record(
        self,
        factor_id: str,
        metrics: Dict[str, float],
    ) -> BacktestRecordInfo:
        """添加回测记录"""
        pass
    
    # 导入导出
    def export_library(self, format: str = "json") -> bytes:
        """导出因子库"""
        pass
    
    def import_library(
        self,
        data: bytes,
        mode: str = "merge",  # "replace", "merge", "skip"
    ) -> Dict[str, int]:
        """导入因子库"""
        pass
```

## Data Models

### 应用状态模型

```python
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional
import pandas as pd

@dataclass
class AppState:
    """应用全局状态"""
    # 数据状态
    price_data: Optional[pd.DataFrame] = None
    column_mapping: Optional[ColumnMapping] = None
    
    # 回测状态
    backtest_running: bool = False
    backtest_results: Optional[pd.DataFrame] = None
    selected_result_indices: List[int] = field(default_factory=list)
    
    # 因果分析状态
    causal_data: Optional[pd.DataFrame] = None
    causal_result: Optional[CausalAnalysisServiceResult] = None
    
    # 因子管理状态
    current_factor_id: Optional[str] = None
    factor_filter: Dict[str, Any] = field(default_factory=dict)
    
    # UI 状态
    current_tab: str = "backtest"
    sidebar_collapsed: bool = False
```

### 配置模型

```python
@dataclass
class AppConfig:
    """应用配置"""
    # 数据库路径
    factor_db_path: str = "factors.db"
    
    # 默认回测配置
    default_init_cash: float = 100000.0
    default_fees: float = 0.001
    default_slippage: float = 0.001
    
    # 默认因果分析配置
    default_max_lag: int = 10
    default_significance_level: float = 0.05
    
    # 导出配置
    default_export_path: str = "./exports"
    default_export_format: str = "csv"
    
    # UI 配置
    table_page_size: int = 20
    chart_height: int = 400
```


## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system—essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: 数据预览正确性

*For any* 有效的 CSV 数据文件，加载后显示的预览数据应该与原始文件的前 N 行完全一致（N 为配置的预览行数）。

**Validates: Requirements 1.2**

### Property 2: 数据统计计算正确性

*For any* 成功加载的时序数据，计算的统计信息（行数、时间范围、数据频率）应该与数据的实际属性一致。

**Validates: Requirements 1.4**

### Property 3: 数据预处理正确性

*For any* 包含缺失值的数据，应用缺失值处理后，结果数据中不应包含 NaN 值（对于填充模式）或行数应减少（对于删除模式）。

**Validates: Requirements 1.5**

### Property 4: 数据验证错误检测

*For any* 格式错误的数据（缺少必需列、日期格式错误等），验证函数应该返回具体的错误信息，且错误信息应准确描述问题所在。

**Validates: Requirements 1.6**

### Property 5: 策略参数控件生成正确性

*For any* 策略配置，生成的参数控件列表应该与策略定义的参数列表一一对应，且每个控件的类型应与参数类型匹配。

**Validates: Requirements 2.3**

### Property 6: 参数网格生成正确性

*For any* 参数配置（单值、列表或范围模式），生成的参数网格应该包含所有预期的参数组合，且不包含重复项。

**Validates: Requirements 2.4**

### Property 7: 参数组合计数正确性

*For any* 参数网格配置，计算的参数组合总数应该等于各参数取值数量的乘积。

**Validates: Requirements 2.5**

### Property 8: 配置持久化一致性（Round-trip）

*For any* 有效的配置对象（参数模板、分析结果、应用配置），保存后再加载应该得到与原始配置等价的对象。

**Validates: Requirements 2.6, 6.6, 11.6**

### Property 9: 结果表格数据转换正确性

*For any* 回测结果 DataFrame，转换后的表格数据应该保留所有原始列和行，且数值精度在可接受范围内。

**Validates: Requirements 4.1**

### Property 10: 数据筛选排序正确性

*For any* 数据列表和筛选/排序条件，筛选后的结果应该只包含满足条件的项，排序后的结果应该按指定列和方向正确排列。

**Validates: Requirements 4.2, 7.5, 9.2, 10.2**

### Property 11: 图表生成有效性

*For any* 有效的图表输入数据（净值序列、参数-指标矩阵、时间序列、分布数据、网络边列表），生成的 Plotly Figure 对象应该是有效的且包含正确的数据轨迹。

**Validates: Requirements 4.3, 4.4, 5.2, 5.3, 7.1, 8.2, 8.3, 10.3**

### Property 12: 数据导出一致性（Round-trip）

*For any* 可导出的数据（回测结果、因子库、Alpha 因子），导出为 CSV/JSON 后再导入应该得到与原始数据等价的结果。

**Validates: Requirements 4.5, 8.4, 11.1, 11.3, 11.4**

### Property 13: RankIC 指标提取正确性

*For any* 包含 RankIC 结果的回测数据，提取的 RankIC 均值、标准差、IR、正比例指标应该与原始计算结果一致。

**Validates: Requirements 5.1**

### Property 14: 多曲线对比图表正确性

*For any* 多组时间序列数据，生成的对比图表应该包含与输入组数相同数量的数据轨迹，且每条轨迹的数据点与输入一致。

**Validates: Requirements 5.4**

### Property 15: 因果分析摘要生成正确性

*For any* 因果分析结果，生成的摘要应该包含正确的因果边数量、稳定边数量和关键统计信息。

**Validates: Requirements 6.5**

### Property 16: 因果网络视觉属性映射正确性

*For any* 因果网络数据，节点大小应该与变量重要性成正比，边粗细应该与因果强度成正比。

**Validates: Requirements 7.2**

### Property 17: 相关性计算正确性

*For any* Alpha 因子序列和目标变量序列，计算的相关性应该与 scipy.stats.pearsonr 或 spearmanr 的结果一致。

**Validates: Requirements 8.1**

### Property 18: 因子列表渲染正确性

*For any* 因子列表和列配置，渲染的表格应该只包含配置中指定的列，且每行数据与对应因子的属性一致。

**Validates: Requirements 9.1**

### Property 19: 因子详情获取正确性

*For any* 有效的因子 ID，获取的详情应该包含该因子的所有属性和关联的回测记录。

**Validates: Requirements 9.3**

### Property 20: 实体 CRUD 一致性

*For any* 因子或分类实体，创建后应该能通过 ID 查询到，更新后查询应该返回更新后的值，删除后查询应该返回空。

**Validates: Requirements 9.4, 9.5**

### Property 21: 批量操作正确性

*For any* 选中的因子 ID 列表和批量操作（删除、移动分类），操作后所有选中项都应该被正确处理。

**Validates: Requirements 9.6**

### Property 22: 回测历史查询正确性

*For any* 因子 ID，查询的回测历史应该只包含该因子的记录，且按时间倒序排列。

**Validates: Requirements 10.1**

### Property 23: 记录对比表格生成正确性

*For any* 两条回测记录，生成的对比表格应该包含所有指标列，且每个指标的两个值分别来自两条记录。

**Validates: Requirements 10.4**

### Property 24: 导入模式处理正确性

*For any* 导入数据和导入模式（替换、合并、跳过重复），导入后的数据库状态应该符合该模式的预期行为。

**Validates: Requirements 11.2**

## Error Handling

### 数据加载错误

| 错误类型 | 处理方式 |
|---------|---------|
| 文件不存在 | 显示错误提示，建议检查文件路径 |
| 文件格式不支持 | 显示支持的格式列表 |
| 文件解析失败 | 显示具体解析错误和行号 |
| 缺少必需列 | 列出缺失的列名，提供列映射选项 |
| 日期解析失败 | 显示日期格式示例，提供格式选择 |

### 回测执行错误

| 错误类型 | 处理方式 |
|---------|---------|
| 参数无效 | 高亮无效参数，显示有效范围 |
| 内存不足 | 建议减少参数组合数量或使用批处理 |
| 策略执行异常 | 显示异常信息，跳过该参数组合继续执行 |
| 用户取消 | 保留已完成结果，显示完成比例 |

### 因果分析错误

| 错误类型 | 处理方式 |
|---------|---------|
| 数据不平稳 | 显示警告，建议差分处理 |
| 样本量不足 | 显示最小样本量要求 |
| 分析超时 | 提供简化参数建议 |

### 因子管理错误

| 错误类型 | 处理方式 |
|---------|---------|
| 因子名重复 | 显示已存在的因子，建议修改名称 |
| 分类不存在 | 显示可用分类列表 |
| 导入格式错误 | 显示具体格式问题和修复建议 |
| 数据库连接失败 | 显示数据库路径，建议检查权限 |

## Testing Strategy

### 测试框架

- **单元测试**: pytest
- **属性测试**: hypothesis（最少 100 次迭代）
- **UI 测试**: 手动测试 + Marimo 内置测试工具

### 测试分层

```
tests/test_gui/
├── __init__.py
├── conftest.py                    # 测试 fixtures
├── test_data_utils.py             # 数据处理工具测试
├── test_chart_utils.py            # 图表工具测试
├── test_backtest_service.py       # 回测服务测试
├── test_causal_service.py         # 因果分析服务测试
├── test_factor_service.py         # 因子管理服务测试
└── test_properties.py             # 属性测试
```

### 属性测试配置

```python
from hypothesis import settings, given, strategies as st

# 全局配置：最少 100 次迭代
settings.register_profile("default", max_examples=100)
settings.load_profile("default")
```

### 测试覆盖要求

| 模块 | 单元测试 | 属性测试 |
|------|---------|---------|
| data_utils | ✓ | Property 1-4 |
| parameter_form | ✓ | Property 5-7 |
| config persistence | ✓ | Property 8 |
| result_table | ✓ | Property 9-10 |
| charts | ✓ | Property 11, 14, 16 |
| export/import | ✓ | Property 12, 24 |
| backtest_service | ✓ | Property 13 |
| causal_service | ✓ | Property 15, 17 |
| factor_service | ✓ | Property 18-23 |

### Mock 策略

- 回测引擎调用：使用预生成的回测结果数据
- 因果分析调用：使用预生成的因果分析结果
- 数据库操作：使用内存 SQLite 数据库
- 文件 I/O：使用 pytest 的 tmp_path fixture
