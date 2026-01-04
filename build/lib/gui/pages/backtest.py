"""
Backtest Page Module

Marimo 回测页面，提供：
- 数据加载
- 回测参数表单 UI
- 回测执行和进度显示
- 回测结果展示
- RankIC 展示
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

import pandas as pd

try:
    import marimo as mo
    HAS_MARIMO = True
except ImportError:
    HAS_MARIMO = False
    mo = None

from gui.components.parameter_form import (
    BacktestFormData,
    ParamConfig,
    ParamMode,
    ParamType,
    StrategyConfig,
    UIControlConfig,
    count_param_combinations,
    generate_control_config,
    generate_param_grid,
    generate_param_values,
    generate_strategy_controls,
    get_builtin_strategies,
)
from gui.components.data_loader import (
    ColumnMapping,
    ColumnMappingComponents,
    DataLoaderComponents,
    DataLoaderState,
    create_column_mapping_components,
    create_data_loader_components,
    get_mapping_from_components,
    process_data_load,
    render_column_mapping_ui,
    render_data_loader_ui,
    render_load_result,
    render_mapping_validation,
)
from gui.components.charts import (
    ChartConfig,
    create_distribution_chart,
    create_empty_chart,
    create_equity_curve,
    create_heatmap,
    create_multi_curve_chart,
    create_rank_ic_chart,
    create_rank_ic_comparison_chart,
)
from gui.components.result_table import (
    ColumnFormat,
    TableConfig,
    dataframe_to_display_df,
    filter_by_range,
    sort_by_column,
)
from gui.services.backtest_service import (
    BacktestProgress,
    BacktestService,
    BacktestServiceResult,
    RankICMetrics,
    create_backtest_service_with_builtin_strategies,
    extract_rank_ic_from_dataframe,
    get_rank_ic_summary,
)
from gui.utils.data_utils import (
    DataLoadResult,
    apply_column_mapping,
    compute_data_stats,
)


# ============================================================================
# 回测页面状态
# ============================================================================

@dataclass
class BacktestPageState:
    """回测页面状态
    
    Attributes:
        data_loaded: 数据是否已加载
        price_data: 价格数据 DataFrame
        close_series: 收盘价序列
        column_mapping: 列映射配置
        selected_strategy: 选中的策略名称
        strategy_params: 策略参数配置列表
        form_data: 回测表单数据
        is_running: 是否正在运行回测
        progress: 回测进度
        result: 回测结果
        selected_result_indices: 选中的结果行索引
        error_message: 错误消息
    """
    data_loaded: bool = False
    price_data: Optional[pd.DataFrame] = None
    close_series: Optional[pd.Series] = None
    column_mapping: Optional[ColumnMapping] = None
    selected_strategy: str = ""
    strategy_params: List[ParamConfig] = field(default_factory=list)
    form_data: BacktestFormData = field(default_factory=BacktestFormData)
    is_running: bool = False
    progress: Optional[BacktestProgress] = None
    result: Optional[BacktestServiceResult] = None
    selected_result_indices: List[int] = field(default_factory=list)
    error_message: str = ""


# ============================================================================
# 参数表单 UI 组件
# ============================================================================

@dataclass
class BacktestFormComponents:
    """回测表单组件集合
    
    Attributes:
        init_cash: 初始资金输入
        fees: 手续费率输入
        slippage: 滑点输入
        direction: 交易方向选择
        strategy_dropdown: 策略选择下拉框
        param_controls: 策略参数控件字典
        param_mode_controls: 参数模式控件字典
        run_button: 运行按钮
        cancel_button: 取消按钮
    """
    init_cash: Any = None
    fees: Any = None
    slippage: Any = None
    direction: Any = None
    strategy_dropdown: Any = None
    param_controls: Dict[str, Any] = field(default_factory=dict)
    param_mode_controls: Dict[str, Any] = field(default_factory=dict)
    run_button: Any = None
    cancel_button: Any = None


def create_basic_config_controls() -> Dict[str, Any]:
    """创建基础回测配置控件
    
    Returns:
        控件字典
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return {
        "init_cash": mo.ui.number(
            value=100000.0,
            start=1000.0,
            stop=100000000.0,
            step=10000.0,
            label="初始资金",
        ),
        "fees": mo.ui.number(
            value=0.001,
            start=0.0,
            stop=0.1,
            step=0.0001,
            label="手续费率",
        ),
        "slippage": mo.ui.number(
            value=0.001,
            start=0.0,
            stop=0.1,
            step=0.0001,
            label="滑点",
        ),
        "direction": mo.ui.dropdown(
            options={
                "longonly": "仅做多",
                "shortonly": "仅做空",
                "both": "多空双向",
            },
            value="longonly",
            label="交易方向",
        ),
    }


def create_strategy_dropdown(strategies: List[StrategyConfig]) -> Any:
    """创建策略选择下拉框
    
    Args:
        strategies: 策略配置列表
        
    Returns:
        mo.ui.dropdown 组件
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    options = {"": "-- 请选择策略 --"}
    for strategy in strategies:
        options[strategy.name] = f"{strategy.label}"
        if strategy.description:
            options[strategy.name] += f" - {strategy.description[:30]}..."
    
    return mo.ui.dropdown(
        options=options,
        value="",
        label="选择策略",
    )


def create_param_control(param: ParamConfig) -> Any:
    """根据参数配置创建 UI 控件
    
    Args:
        param: 参数配置
        
    Returns:
        Marimo UI 控件
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    control_config = generate_control_config(param)
    
    if control_config.control_type == "number":
        return mo.ui.number(
            value=param.default,
            start=param.min_value,
            stop=param.max_value,
            step=param.step or 1,
            label=param.label,
        )
    elif control_config.control_type == "slider":
        return mo.ui.slider(
            value=param.default,
            start=param.min_value or 0,
            stop=param.max_value or 100,
            step=param.step or 1,
            label=param.label,
            show_value=True,
        )
    elif control_config.control_type == "dropdown":
        options = {str(opt): str(opt) for opt in (param.options or [])}
        return mo.ui.dropdown(
            options=options,
            value=str(param.default),
            label=param.label,
        )
    elif control_config.control_type == "checkbox":
        return mo.ui.checkbox(
            value=bool(param.default),
            label=param.label,
        )
    else:  # text
        return mo.ui.text(
            value=str(param.default),
            label=param.label,
        )


def create_param_mode_control(param: ParamConfig) -> Any:
    """创建参数模式选择控件
    
    Args:
        param: 参数配置
        
    Returns:
        mo.ui.dropdown 组件
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    # 根据参数类型决定可用模式
    if param.param_type in ("int", "float"):
        options = {
            "single": "单值",
            "list": "列表",
            "range": "范围",
        }
    else:
        options = {
            "single": "单值",
            "list": "列表",
        }
    
    return mo.ui.dropdown(
        options=options,
        value="single",
        label=f"{param.label} 模式",
    )


def create_param_range_controls(param: ParamConfig) -> Dict[str, Any]:
    """创建参数范围输入控件
    
    Args:
        param: 参数配置
        
    Returns:
        控件字典 {start, end, step}
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    step_val = param.step or (1 if param.param_type == "int" else 0.1)
    
    return {
        "start": mo.ui.number(
            value=param.min_value or param.default,
            start=param.min_value,
            stop=param.max_value,
            step=step_val,
            label="起始值",
        ),
        "end": mo.ui.number(
            value=param.max_value or param.default * 2,
            start=param.min_value,
            stop=param.max_value,
            step=step_val,
            label="结束值",
        ),
        "step": mo.ui.number(
            value=step_val,
            start=0.001 if param.param_type == "float" else 1,
            stop=param.max_value or 100,
            step=0.001 if param.param_type == "float" else 1,
            label="步长",
        ),
    }


def create_param_list_control(param: ParamConfig) -> Any:
    """创建参数列表输入控件
    
    Args:
        param: 参数配置
        
    Returns:
        mo.ui.text 组件
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    default_list = f"{param.default}"
    
    return mo.ui.text(
        value=default_list,
        placeholder="输入逗号分隔的值，如: 5, 10, 15, 20",
        label=f"{param.label} 列表",
        full_width=True,
    )




@dataclass
class StrategyParamComponents:
    """策略参数组件集合
    
    Attributes:
        param_name: 参数名称
        value_control: 值输入控件（单值模式）
        mode_control: 模式选择控件
        list_control: 列表输入控件（列表模式）
        range_controls: 范围输入控件（范围模式）
    """
    param_name: str
    value_control: Any = None
    mode_control: Any = None
    list_control: Any = None
    range_controls: Dict[str, Any] = field(default_factory=dict)


def create_strategy_param_components(
    params: List[ParamConfig],
) -> Dict[str, StrategyParamComponents]:
    """为策略参数创建完整的组件集合
    
    Args:
        params: 参数配置列表
        
    Returns:
        参数组件字典 {param_name: StrategyParamComponents}
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    components = {}
    
    for param in params:
        comp = StrategyParamComponents(
            param_name=param.name,
            value_control=create_param_control(param),
            mode_control=create_param_mode_control(param),
            list_control=create_param_list_control(param),
            range_controls=create_param_range_controls(param) if param.param_type in ("int", "float") else {},
        )
        components[param.name] = comp
    
    return components


def render_strategy_param_ui(
    param: ParamConfig,
    components: StrategyParamComponents,
) -> Any:
    """渲染单个策略参数的 UI
    
    Args:
        param: 参数配置
        components: 参数组件
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    mode = components.mode_control.value
    
    # 根据模式显示不同的输入控件
    if mode == "single":
        input_ui = components.value_control
    elif mode == "list":
        input_ui = components.list_control
    elif mode == "range" and components.range_controls:
        input_ui = mo.hstack([
            components.range_controls["start"],
            components.range_controls["end"],
            components.range_controls["step"],
        ], gap=1)
    else:
        input_ui = components.value_control
    
    return mo.vstack([
        mo.hstack([
            mo.md(f"**{param.label}**"),
            components.mode_control,
        ], justify="space-between"),
        input_ui,
        mo.md(f"_{param.description}_") if param.description else None,
    ], gap=0.5)


def render_all_strategy_params_ui(
    params: List[ParamConfig],
    param_components: Dict[str, StrategyParamComponents],
) -> Any:
    """渲染所有策略参数的 UI
    
    Args:
        params: 参数配置列表
        param_components: 参数组件字典
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if not params:
        return mo.md("*请先选择策略*")
    
    param_uis = []
    for param in params:
        if param.name in param_components:
            param_ui = render_strategy_param_ui(param, param_components[param.name])
            param_uis.append(param_ui)
    
    return mo.vstack(param_uis, gap=1)


def get_param_values_from_components(
    params: List[ParamConfig],
    param_components: Dict[str, StrategyParamComponents],
) -> Tuple[Dict[str, Any], Dict[str, List[Any]]]:
    """从组件获取参数值
    
    Args:
        params: 参数配置列表
        param_components: 参数组件字典
        
    Returns:
        (单值参数字典, 参数网格字典)
    """
    single_params = {}
    param_grid = {}
    
    for param in params:
        if param.name not in param_components:
            continue
        
        comp = param_components[param.name]
        mode = comp.mode_control.value
        
        if mode == "single":
            # 单值模式
            value = comp.value_control.value
            single_params[param.name] = value
            param_grid[param.name] = [value]
        
        elif mode == "list":
            # 列表模式
            list_str = comp.list_control.value
            try:
                values = parse_param_list(list_str, param.param_type)
                if values:
                    param_grid[param.name] = values
                    single_params[param.name] = values[0]
                else:
                    single_params[param.name] = param.default
                    param_grid[param.name] = [param.default]
            except Exception:
                single_params[param.name] = param.default
                param_grid[param.name] = [param.default]
        
        elif mode == "range" and comp.range_controls:
            # 范围模式
            start = comp.range_controls["start"].value
            end = comp.range_controls["end"].value
            step = comp.range_controls["step"].value
            
            try:
                values = generate_range_values(start, end, step, param.param_type)
                if values:
                    param_grid[param.name] = values
                    single_params[param.name] = values[0]
                else:
                    single_params[param.name] = param.default
                    param_grid[param.name] = [param.default]
            except Exception:
                single_params[param.name] = param.default
                param_grid[param.name] = [param.default]
        
        else:
            single_params[param.name] = param.default
            param_grid[param.name] = [param.default]
    
    return single_params, param_grid


def parse_param_list(list_str: str, param_type: str) -> List[Any]:
    """解析参数列表字符串
    
    Args:
        list_str: 逗号分隔的值字符串
        param_type: 参数类型
        
    Returns:
        值列表
    """
    if not list_str or not list_str.strip():
        return []
    
    parts = [p.strip() for p in list_str.split(",")]
    values = []
    
    for part in parts:
        if not part:
            continue
        try:
            if param_type == "int":
                values.append(int(float(part)))
            elif param_type == "float":
                values.append(float(part))
            elif param_type == "bool":
                values.append(part.lower() in ("true", "1", "yes"))
            else:
                values.append(part)
        except ValueError:
            continue
    
    return values


def generate_range_values(
    start: float,
    end: float,
    step: float,
    param_type: str,
) -> List[Any]:
    """生成范围值列表
    
    Args:
        start: 起始值
        end: 结束值
        step: 步长
        param_type: 参数类型
        
    Returns:
        值列表
    """
    if step <= 0 or start > end:
        return []
    
    values = []
    current = start
    
    while current <= end + step * 0.001:  # 允许微小误差
        if current <= end:
            if param_type == "int":
                values.append(int(round(current)))
            else:
                values.append(round(current, 6))
        current += step
    
    return values


def calculate_total_combinations(param_grid: Dict[str, List[Any]]) -> int:
    """计算参数组合总数
    
    Args:
        param_grid: 参数网格
        
    Returns:
        组合总数
    """
    return count_param_combinations(param_grid)



# ============================================================================
# 完整回测表单组件
# ============================================================================

@dataclass
class BacktestFormUI:
    """回测表单 UI 完整组件
    
    Attributes:
        basic_controls: 基础配置控件
        strategy_dropdown: 策略选择下拉框
        param_components: 策略参数组件
        run_button: 运行按钮
        cancel_button: 取消按钮
        strategies: 可用策略列表
        current_strategy: 当前选中的策略
    """
    basic_controls: Dict[str, Any] = field(default_factory=dict)
    strategy_dropdown: Any = None
    param_components: Dict[str, StrategyParamComponents] = field(default_factory=dict)
    run_button: Any = None
    cancel_button: Any = None
    strategies: List[StrategyConfig] = field(default_factory=list)
    current_strategy: Optional[StrategyConfig] = None


def create_backtest_form_ui(
    strategies: Optional[List[StrategyConfig]] = None,
) -> BacktestFormUI:
    """创建完整的回测表单 UI
    
    Args:
        strategies: 策略配置列表（None 使用内置策略）
        
    Returns:
        BacktestFormUI 对象
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if strategies is None:
        strategies = get_builtin_strategies()
    
    return BacktestFormUI(
        basic_controls=create_basic_config_controls(),
        strategy_dropdown=create_strategy_dropdown(strategies),
        param_components={},
        run_button=mo.ui.button(
            label="🚀 运行回测",
            kind="success",
        ),
        cancel_button=mo.ui.button(
            label="⏹️ 取消",
            kind="danger",
        ),
        strategies=strategies,
        current_strategy=None,
    )


def update_strategy_params(
    form_ui: BacktestFormUI,
    strategy_name: str,
) -> BacktestFormUI:
    """更新策略参数组件
    
    Args:
        form_ui: 表单 UI 对象
        strategy_name: 策略名称
        
    Returns:
        更新后的 BacktestFormUI
    """
    if not strategy_name:
        form_ui.current_strategy = None
        form_ui.param_components = {}
        return form_ui
    
    # 查找策略
    strategy = None
    for s in form_ui.strategies:
        if s.name == strategy_name:
            strategy = s
            break
    
    if strategy is None:
        form_ui.current_strategy = None
        form_ui.param_components = {}
        return form_ui
    
    form_ui.current_strategy = strategy
    form_ui.param_components = create_strategy_param_components(strategy.params)
    
    return form_ui


def render_backtest_form_ui(form_ui: BacktestFormUI) -> Any:
    """渲染回测表单 UI
    
    Args:
        form_ui: 表单 UI 对象
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    # 基础配置区域
    basic_config_ui = mo.vstack([
        mo.md("### ⚙️ 基础配置"),
        mo.hstack([
            form_ui.basic_controls["init_cash"],
            form_ui.basic_controls["fees"],
            form_ui.basic_controls["slippage"],
            form_ui.basic_controls["direction"],
        ], gap=1),
    ])
    
    # 策略选择区域
    strategy_ui = mo.vstack([
        mo.md("### 📊 策略选择"),
        form_ui.strategy_dropdown,
    ])
    
    # 策略参数区域
    if form_ui.current_strategy and form_ui.param_components:
        params_ui = mo.vstack([
            mo.md(f"### 🔧 {form_ui.current_strategy.label} 参数"),
            render_all_strategy_params_ui(
                form_ui.current_strategy.params,
                form_ui.param_components,
            ),
        ])
        
        # 计算参数组合数
        _, param_grid = get_param_values_from_components(
            form_ui.current_strategy.params,
            form_ui.param_components,
        )
        total_combinations = calculate_total_combinations(param_grid)
        
        combo_info = mo.callout(
            f"📈 参数组合总数: **{total_combinations:,}**",
            kind="info" if total_combinations <= 1000 else "warn",
        )
    else:
        params_ui = mo.callout("请先选择策略", kind="neutral")
        combo_info = None
    
    # 运行按钮区域
    buttons_ui = mo.hstack([
        form_ui.run_button,
        form_ui.cancel_button,
    ], gap=1)
    
    return mo.vstack([
        basic_config_ui,
        mo.md("---"),
        strategy_ui,
        mo.md("---"),
        params_ui,
        combo_info,
        mo.md("---"),
        buttons_ui,
    ], gap=1)


def get_form_data(form_ui: BacktestFormUI) -> BacktestFormData:
    """从表单 UI 获取回测配置数据
    
    Args:
        form_ui: 表单 UI 对象
        
    Returns:
        BacktestFormData 对象
    """
    basic = form_ui.basic_controls
    
    strategy_params = {}
    param_grid = {}
    
    if form_ui.current_strategy and form_ui.param_components:
        strategy_params, param_grid = get_param_values_from_components(
            form_ui.current_strategy.params,
            form_ui.param_components,
        )
    
    return BacktestFormData(
        init_cash=basic["init_cash"].value,
        fees=basic["fees"].value,
        slippage=basic["slippage"].value,
        direction=basic["direction"].value,
        strategy=form_ui.strategy_dropdown.value,
        strategy_params=strategy_params,
        param_grid=param_grid,
    )



# ============================================================================
# 回测执行和进度显示 (Task 16.2)
# ============================================================================

@dataclass
class BacktestExecutionState:
    """回测执行状态
    
    Attributes:
        is_running: 是否正在运行
        progress: 当前进度
        result: 回测结果
        error: 错误信息
        start_time: 开始时间
    """
    is_running: bool = False
    progress: Optional[BacktestProgress] = None
    result: Optional[BacktestServiceResult] = None
    error: Optional[str] = None
    start_time: Optional[float] = None


def render_progress_ui(progress: Optional[BacktestProgress]) -> Any:
    """渲染回测进度 UI
    
    Args:
        progress: 回测进度对象
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if progress is None:
        return mo.md("*等待开始...*")
    
    # 进度条
    progress_bar = mo.status.progress_bar(
        value=progress.progress_ratio,
        title="回测进度",
        subtitle=f"{progress.completed}/{progress.total} 组合",
    )
    
    # 进度详情
    elapsed_str = format_time(progress.elapsed_seconds)
    remaining_str = format_time(progress.estimated_remaining_seconds)
    
    details = mo.hstack([
        mo.stat(
            value=f"{progress.completed}",
            label="已完成",
        ),
        mo.stat(
            value=f"{progress.total}",
            label="总数",
        ),
        mo.stat(
            value=elapsed_str,
            label="已用时间",
        ),
        mo.stat(
            value=remaining_str,
            label="预计剩余",
        ),
    ], justify="start", gap=2)
    
    # 当前参数
    if progress.current_params:
        params_str = ", ".join(f"{k}={v}" for k, v in progress.current_params.items())
        current_params_ui = mo.callout(
            f"当前参数: {params_str}",
            kind="neutral",
        )
    else:
        current_params_ui = None
    
    # 状态信息
    if progress.is_cancelled:
        status_ui = mo.callout("⏹️ 回测已取消", kind="warn")
    elif progress.error_message:
        status_ui = mo.callout(f"❌ 错误: {progress.error_message}", kind="danger")
    elif progress.completed == progress.total:
        status_ui = mo.callout("✅ 回测完成", kind="success")
    else:
        status_ui = None
    
    return mo.vstack([
        progress_bar,
        details,
        current_params_ui,
        status_ui,
    ], gap=1)


def format_time(seconds: float) -> str:
    """格式化时间
    
    Args:
        seconds: 秒数
        
    Returns:
        格式化的时间字符串
    """
    if seconds < 60:
        return f"{seconds:.1f}s"
    elif seconds < 3600:
        minutes = int(seconds // 60)
        secs = int(seconds % 60)
        return f"{minutes}m {secs}s"
    else:
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        return f"{hours}h {minutes}m"


def render_execution_status(
    state: BacktestExecutionState,
) -> Any:
    """渲染执行状态 UI
    
    Args:
        state: 执行状态
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if not state.is_running and state.result is None and state.error is None:
        return mo.callout(
            "点击「运行回测」按钮开始",
            kind="neutral",
        )
    
    if state.is_running:
        return mo.vstack([
            mo.md("### ⏳ 回测执行中..."),
            render_progress_ui(state.progress),
        ])
    
    if state.error:
        return mo.callout(
            f"❌ 回测失败: {state.error}",
            kind="danger",
        )
    
    if state.result and state.result.success:
        return mo.callout(
            f"✅ 回测完成，共 {len(state.result.results_df)} 个参数组合",
            kind="success",
        )
    
    if state.result and not state.result.success:
        return mo.callout(
            f"❌ 回测失败: {state.result.error_message}",
            kind="danger",
        )
    
    return mo.md("*未知状态*")


def run_backtest(
    service: BacktestService,
    close: pd.Series,
    form_data: BacktestFormData,
    strategy: StrategyConfig,
    progress_callback: Optional[Callable[[BacktestProgress], None]] = None,
) -> BacktestServiceResult:
    """执行回测
    
    Args:
        service: 回测服务
        close: 收盘价序列
        form_data: 表单数据
        strategy: 策略配置
        progress_callback: 进度回调
        
    Returns:
        回测结果
    """
    if strategy.signal_func is None:
        return BacktestServiceResult(
            results_df=pd.DataFrame(),
            success=False,
            error_message=f"策略 {strategy.name} 没有信号函数",
        )
    
    backtest_config = {
        "init_cash": form_data.init_cash,
        "fees": form_data.fees,
        "slippage": form_data.slippage,
        "direction": form_data.direction,
    }
    
    return service.run_grid_search(
        close=close,
        signal_func=strategy.signal_func,
        param_grid=form_data.param_grid,
        backtest_config=backtest_config,
        progress_callback=progress_callback,
        calculate_rank_ic=True,
    )



# ============================================================================
# 回测结果展示 (Task 16.3)
# ============================================================================

@dataclass
class ResultDisplayConfig:
    """结果展示配置
    
    Attributes:
        sort_by: 排序列
        sort_ascending: 是否升序
        page_size: 每页行数
        show_equity_curve: 是否显示净值曲线
        show_heatmap: 是否显示热力图
        heatmap_x: 热力图 X 轴参数
        heatmap_y: 热力图 Y 轴参数
        heatmap_value: 热力图值列
    """
    sort_by: str = "sharpe_ratio"
    sort_ascending: bool = False
    page_size: int = 20
    show_equity_curve: bool = True
    show_heatmap: bool = True
    heatmap_x: str = ""
    heatmap_y: str = ""
    heatmap_value: str = "sharpe_ratio"


def create_result_display_controls(
    results_df: pd.DataFrame,
    param_columns: List[str],
) -> Dict[str, Any]:
    """创建结果展示控件
    
    Args:
        results_df: 回测结果 DataFrame
        param_columns: 参数列名列表
        
    Returns:
        控件字典
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    # 指标列
    metric_columns = [
        "total_return", "sharpe_ratio", "max_drawdown",
        "win_rate", "trade_count",
        "rank_ic_mean", "rank_ic_ir",
    ]
    available_metrics = [c for c in metric_columns if c in results_df.columns]
    
    # 排序选项
    sort_options = {c: c for c in available_metrics}
    
    # 热力图参数选项
    param_options = {"": "-- 选择参数 --"}
    param_options.update({p: p for p in param_columns})
    
    return {
        "sort_by": mo.ui.dropdown(
            options=sort_options,
            value="sharpe_ratio" if "sharpe_ratio" in available_metrics else available_metrics[0] if available_metrics else "",
            label="排序指标",
        ),
        "sort_order": mo.ui.dropdown(
            options={"desc": "降序", "asc": "升序"},
            value="desc",
            label="排序方向",
        ),
        "heatmap_x": mo.ui.dropdown(
            options=param_options,
            value=param_columns[0] if param_columns else "",
            label="热力图 X 轴",
        ),
        "heatmap_y": mo.ui.dropdown(
            options=param_options,
            value=param_columns[1] if len(param_columns) > 1 else "",
            label="热力图 Y 轴",
        ),
        "heatmap_value": mo.ui.dropdown(
            options=sort_options,
            value="sharpe_ratio" if "sharpe_ratio" in available_metrics else available_metrics[0] if available_metrics else "",
            label="热力图值",
        ),
        "export_button": mo.ui.button(
            label="📥 导出结果",
            kind="neutral",
        ),
    }


def render_results_table(
    results_df: pd.DataFrame,
    sort_by: str = "sharpe_ratio",
    ascending: bool = False,
    page_size: int = 20,
) -> Any:
    """渲染结果表格
    
    Args:
        results_df: 回测结果 DataFrame
        sort_by: 排序列
        ascending: 是否升序
        page_size: 每页行数
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if results_df.empty:
        return mo.callout("无回测结果", kind="neutral")
    
    # 排序
    if sort_by and sort_by in results_df.columns:
        sorted_df = results_df.sort_values(sort_by, ascending=ascending).reset_index(drop=True)
    else:
        sorted_df = results_df.copy()
    
    # 格式化显示
    display_df = format_results_for_display(sorted_df)
    
    return mo.ui.table(
        display_df,
        selection="multi",
        pagination=True,
        page_size=page_size,
        label="回测结果",
    )


def format_results_for_display(df: pd.DataFrame) -> pd.DataFrame:
    """格式化结果用于显示
    
    Args:
        df: 原始结果 DataFrame
        
    Returns:
        格式化后的 DataFrame
    """
    display_df = df.copy()
    
    # 格式化百分比列
    pct_columns = ["total_return", "max_drawdown", "win_rate", "rank_ic_positive_ratio"]
    for col in pct_columns:
        if col in display_df.columns:
            display_df[col] = display_df[col].apply(
                lambda x: f"{x*100:.2f}%" if pd.notna(x) else "-"
            )
    
    # 格式化数值列
    num_columns = ["sharpe_ratio", "rank_ic_mean", "rank_ic_std", "rank_ic_ir"]
    for col in num_columns:
        if col in display_df.columns:
            display_df[col] = display_df[col].apply(
                lambda x: f"{x:.4f}" if pd.notna(x) else "-"
            )
    
    # 格式化整数列
    int_columns = ["trade_count"]
    for col in int_columns:
        if col in display_df.columns:
            display_df[col] = display_df[col].apply(
                lambda x: f"{int(x):,}" if pd.notna(x) else "-"
            )
    
    return display_df


def render_best_result_summary(result: BacktestServiceResult) -> Any:
    """渲染最佳结果摘要
    
    Args:
        result: 回测结果
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if not result.best_params:
        return mo.callout("无最佳结果", kind="neutral")
    
    # 最佳参数
    params_str = ", ".join(f"{k}={v}" for k, v in result.best_params.items())
    
    # 最佳指标
    metrics = result.best_metrics
    
    stats = [
        mo.stat(
            value=f"{metrics.get('total_return', 0)*100:.2f}%",
            label="总收益率",
        ),
        mo.stat(
            value=f"{metrics.get('sharpe_ratio', 0):.3f}",
            label="夏普比率",
        ),
        mo.stat(
            value=f"{metrics.get('max_drawdown', 0)*100:.2f}%",
            label="最大回撤",
        ),
        mo.stat(
            value=f"{metrics.get('win_rate', 0)*100:.2f}%",
            label="胜率",
        ),
        mo.stat(
            value=f"{int(metrics.get('trade_count', 0)):,}",
            label="交易次数",
        ),
    ]
    
    # RankIC 指标
    if "rank_ic_mean" in metrics:
        stats.extend([
            mo.stat(
                value=f"{metrics.get('rank_ic_mean', 0):.4f}",
                label="RankIC均值",
            ),
            mo.stat(
                value=f"{metrics.get('rank_ic_ir', 0):.4f}",
                label="RankIC IR",
            ),
        ])
    
    return mo.vstack([
        mo.callout(f"🏆 最佳参数: {params_str}", kind="success"),
        mo.hstack(stats, justify="start", gap=2),
    ])


def render_equity_curve_chart(
    result: BacktestServiceResult,
    selected_params_key: Optional[str] = None,
) -> Any:
    """渲染净值曲线图
    
    Args:
        result: 回测结果
        selected_params_key: 选中的参数键
        
    Returns:
        Plotly Figure 或 Marimo 组件
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if not result.equity_curves:
        return create_empty_chart("无净值曲线数据")
    
    # 获取要显示的净值曲线
    if selected_params_key and selected_params_key in result.equity_curves:
        equity = result.equity_curves[selected_params_key]
        title = f"净值曲线 ({selected_params_key})"
    else:
        # 使用第一条曲线
        key = list(result.equity_curves.keys())[0]
        equity = result.equity_curves[key]
        title = f"净值曲线 ({key})"
    
    return create_equity_curve(equity, title=title)


def render_heatmap_chart(
    results_df: pd.DataFrame,
    x_col: str,
    y_col: str,
    value_col: str = "sharpe_ratio",
) -> Any:
    """渲染参数热力图
    
    Args:
        results_df: 回测结果 DataFrame
        x_col: X 轴列名
        y_col: Y 轴列名
        value_col: 值列名
        
    Returns:
        Plotly Figure 或 Marimo 组件
    """
    if not x_col or not y_col:
        return create_empty_chart("请选择热力图参数")
    
    if x_col not in results_df.columns or y_col not in results_df.columns:
        return create_empty_chart("参数列不存在")
    
    if value_col not in results_df.columns:
        return create_empty_chart("值列不存在")
    
    return create_heatmap(
        data=results_df,
        x_col=x_col,
        y_col=y_col,
        value_col=value_col,
        title=f"{value_col} 热力图",
    )


def render_results_section(
    result: BacktestServiceResult,
    display_controls: Dict[str, Any],
    param_columns: List[str],
) -> Any:
    """渲染完整的结果展示区域
    
    Args:
        result: 回测结果
        display_controls: 显示控件
        param_columns: 参数列名列表
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if not result.success:
        return mo.callout(
            f"❌ 回测失败: {result.error_message}",
            kind="danger",
        )
    
    if result.results_df.empty:
        return mo.callout("无回测结果", kind="neutral")
    
    # 获取控件值
    sort_by = display_controls["sort_by"].value
    sort_order = display_controls["sort_order"].value
    ascending = sort_order == "asc"
    
    heatmap_x = display_controls["heatmap_x"].value
    heatmap_y = display_controls["heatmap_y"].value
    heatmap_value = display_controls["heatmap_value"].value
    
    # 最佳结果摘要
    summary_ui = render_best_result_summary(result)
    
    # 控件区域
    controls_ui = mo.hstack([
        display_controls["sort_by"],
        display_controls["sort_order"],
        display_controls["heatmap_x"],
        display_controls["heatmap_y"],
        display_controls["heatmap_value"],
        display_controls["export_button"],
    ], gap=1)
    
    # 结果表格
    table_ui = render_results_table(
        result.results_df,
        sort_by=sort_by,
        ascending=ascending,
    )
    
    # 图表区域
    charts_ui = mo.hstack([
        render_equity_curve_chart(result),
        render_heatmap_chart(result.results_df, heatmap_x, heatmap_y, heatmap_value),
    ], gap=1)
    
    return mo.vstack([
        mo.md("### 📊 回测结果"),
        summary_ui,
        mo.md("---"),
        controls_ui,
        mo.md("---"),
        mo.md("#### 📋 结果表格"),
        table_ui,
        mo.md("---"),
        mo.md("#### 📈 图表"),
        charts_ui,
    ], gap=1)



# ============================================================================
# RankIC 展示 (Task 16.4)
# ============================================================================

def render_rank_ic_summary(result: BacktestServiceResult) -> Any:
    """渲染 RankIC 摘要统计
    
    Args:
        result: 回测结果
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if result.results_df.empty:
        return mo.callout("无 RankIC 数据", kind="neutral")
    
    # 检查是否有 RankIC 列
    if "rank_ic_mean" not in result.results_df.columns:
        return mo.callout("回测结果中无 RankIC 指标", kind="neutral")
    
    # 获取 RankIC 汇总
    summary = get_rank_ic_summary(result.results_df)
    
    if not summary:
        return mo.callout("无法计算 RankIC 汇总", kind="neutral")
    
    # 统计卡片
    stats = [
        mo.stat(
            value=f"{summary.get('ic_mean_avg', 0):.4f}",
            label="IC均值(平均)",
        ),
        mo.stat(
            value=f"{summary.get('ic_mean_max', 0):.4f}",
            label="IC均值(最大)",
        ),
        mo.stat(
            value=f"{summary.get('ic_ir_avg', 0):.4f}",
            label="IR(平均)",
        ),
        mo.stat(
            value=f"{summary.get('ic_ir_max', 0):.4f}",
            label="IR(最大)",
        ),
        mo.stat(
            value=f"{summary.get('positive_ratio_avg', 0)*100:.2f}%",
            label="正比例(平均)",
        ),
    ]
    
    # 最佳参数信息
    best_ic_params = summary.get("best_ic_mean_params", {})
    best_ir_params = summary.get("best_ic_ir_params", {})
    
    best_info = []
    if best_ic_params:
        params_str = ", ".join(f"{k}={v}" for k, v in best_ic_params.items())
        best_info.append(mo.md(f"**最佳IC均值参数**: {params_str}"))
    if best_ir_params:
        params_str = ", ".join(f"{k}={v}" for k, v in best_ir_params.items())
        best_info.append(mo.md(f"**最佳IR参数**: {params_str}"))
    
    return mo.vstack([
        mo.md("### 📊 RankIC 汇总"),
        mo.hstack(stats, justify="start", gap=2),
        mo.vstack(best_info) if best_info else None,
    ], gap=1)


def render_rank_ic_time_series(
    result: BacktestServiceResult,
    params_key: Optional[str] = None,
) -> Any:
    """渲染 RankIC 时间序列图
    
    Args:
        result: 回测结果
        params_key: 参数键（用于获取特定参数组合的 RankIC 序列）
        
    Returns:
        Plotly Figure 或 Marimo 组件
    """
    if not result.rank_ic_results:
        return create_empty_chart("无 RankIC 时间序列数据")
    
    # 获取要显示的 RankIC 序列
    if params_key and params_key in result.rank_ic_results:
        ic_result = result.rank_ic_results[params_key]
        title = f"RankIC 时间序列 ({params_key})"
    else:
        # 使用第一个
        key = list(result.rank_ic_results.keys())[0]
        ic_result = result.rank_ic_results[key]
        title = f"RankIC 时间序列 ({key})"
    
    if ic_result.rank_ic_series is None:
        return create_empty_chart("无 RankIC 时间序列数据")
    
    return create_rank_ic_chart(
        ic_result.rank_ic_series,
        title=title,
    )


def render_rank_ic_distribution(
    result: BacktestServiceResult,
    params_key: Optional[str] = None,
) -> Any:
    """渲染 RankIC 分布直方图
    
    Args:
        result: 回测结果
        params_key: 参数键
        
    Returns:
        Plotly Figure 或 Marimo 组件
    """
    if not result.rank_ic_results:
        return create_empty_chart("无 RankIC 分布数据")
    
    # 获取要显示的 RankIC 序列
    if params_key and params_key in result.rank_ic_results:
        ic_result = result.rank_ic_results[params_key]
        title = f"RankIC 分布 ({params_key})"
    else:
        key = list(result.rank_ic_results.keys())[0]
        ic_result = result.rank_ic_results[key]
        title = f"RankIC 分布 ({key})"
    
    if ic_result.rank_ic_series is None:
        return create_empty_chart("无 RankIC 分布数据")
    
    return create_distribution_chart(
        ic_result.rank_ic_series,
        title=title,
        bins=30,
    )


def render_rank_ic_comparison(
    result: BacktestServiceResult,
    selected_indices: List[int],
) -> Any:
    """渲染多参数组合 RankIC 对比图
    
    Args:
        result: 回测结果
        selected_indices: 选中的结果行索引
        
    Returns:
        Plotly Figure 或 Marimo 组件
    """
    if not result.rank_ic_results:
        return create_empty_chart("无 RankIC 数据可对比")
    
    if not selected_indices or len(selected_indices) < 2:
        return create_empty_chart("请选择至少 2 个参数组合进行对比")
    
    # 获取选中行的参数
    curves = {}
    for idx in selected_indices[:5]:  # 最多对比 5 个
        if idx >= len(result.results_df):
            continue
        
        row = result.results_df.iloc[idx]
        
        # 构建参数键
        metric_cols = {
            "total_return", "sharpe_ratio", "max_drawdown",
            "win_rate", "trade_count",
            "rank_ic_mean", "rank_ic_std", "rank_ic_ir", "rank_ic_positive_ratio",
        }
        param_cols = [c for c in result.results_df.columns if c not in metric_cols]
        params = {col: row[col] for col in param_cols}
        params_key = "_".join(f"{k}={v}" for k, v in sorted(params.items()))
        
        # 查找对应的 RankIC 序列
        if params_key in result.rank_ic_results:
            ic_result = result.rank_ic_results[params_key]
            if ic_result.rank_ic_series is not None:
                label = ", ".join(f"{k}={v}" for k, v in params.items())
                curves[label] = ic_result.rank_ic_series
    
    if not curves:
        return create_empty_chart("选中的参数组合无 RankIC 时间序列数据")
    
    return create_rank_ic_comparison_chart(
        curves,
        title="RankIC 对比",
    )


def render_rank_ic_section(
    result: BacktestServiceResult,
    selected_indices: Optional[List[int]] = None,
) -> Any:
    """渲染完整的 RankIC 展示区域
    
    Args:
        result: 回测结果
        selected_indices: 选中的结果行索引
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if not result.success or result.results_df.empty:
        return mo.callout("无回测结果", kind="neutral")
    
    # 检查是否有 RankIC 数据
    if "rank_ic_mean" not in result.results_df.columns:
        return mo.callout(
            "回测结果中无 RankIC 指标。请确保策略信号函数返回了 factor_values。",
            kind="warn",
        )
    
    # RankIC 汇总
    summary_ui = render_rank_ic_summary(result)
    
    # RankIC 图表
    time_series_chart = render_rank_ic_time_series(result)
    distribution_chart = render_rank_ic_distribution(result)
    
    charts_row1 = mo.hstack([
        time_series_chart,
        distribution_chart,
    ], gap=1)
    
    # 对比图（如果有选中的行）
    if selected_indices and len(selected_indices) >= 2:
        comparison_chart = render_rank_ic_comparison(result, selected_indices)
        charts_row2 = mo.vstack([
            mo.md("#### 📊 RankIC 对比"),
            comparison_chart,
        ])
    else:
        charts_row2 = mo.callout(
            "💡 在结果表格中选择多个参数组合可查看 RankIC 对比图",
            kind="info",
        )
    
    return mo.vstack([
        summary_ui,
        mo.md("---"),
        mo.md("#### 📈 RankIC 图表"),
        charts_row1,
        mo.md("---"),
        charts_row2,
    ], gap=1)



# ============================================================================
# 完整回测页面组装
# ============================================================================

@dataclass
class BacktestPageComponents:
    """回测页面完整组件集合
    
    Attributes:
        data_loader: 数据加载组件
        column_mapping: 列映射组件
        form_ui: 回测表单 UI
        result_controls: 结果展示控件
        service: 回测服务
        state: 页面状态
    """
    data_loader: Optional[DataLoaderComponents] = None
    column_mapping: Optional[ColumnMappingComponents] = None
    form_ui: Optional[BacktestFormUI] = None
    result_controls: Dict[str, Any] = field(default_factory=dict)
    service: Optional[BacktestService] = None
    state: BacktestPageState = field(default_factory=BacktestPageState)


def create_backtest_page_components() -> BacktestPageComponents:
    """创建回测页面所有组件
    
    Returns:
        BacktestPageComponents 对象
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    # 创建回测服务（带内置策略）
    service = create_backtest_service_with_builtin_strategies()
    
    # 获取策略列表
    strategies = service.get_registered_strategies()
    
    return BacktestPageComponents(
        data_loader=create_data_loader_components(),
        column_mapping=None,  # 数据加载后创建
        form_ui=create_backtest_form_ui(strategies),
        result_controls={},  # 回测完成后创建
        service=service,
        state=BacktestPageState(),
    )


def render_backtest_page(
    components: BacktestPageComponents,
) -> Any:
    """渲染完整的回测页面
    
    Args:
        components: 页面组件
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    state = components.state
    
    # 数据加载区域
    data_section = mo.vstack([
        mo.md("## 📁 数据加载"),
        render_data_loader_ui(components.data_loader),
    ])
    
    # 列映射区域（数据加载后显示）
    if state.data_loaded and components.column_mapping:
        mapping_section = mo.vstack([
            mo.md("## 📋 列映射"),
            render_column_mapping_ui(components.column_mapping),
        ])
    else:
        mapping_section = None
    
    # 回测配置区域（数据准备好后显示）
    if state.close_series is not None:
        form_section = mo.vstack([
            mo.md("## ⚙️ 回测配置"),
            render_backtest_form_ui(components.form_ui),
        ])
    else:
        form_section = mo.callout(
            "请先加载数据并配置列映射",
            kind="neutral",
        )
    
    # 执行状态区域
    if state.is_running or state.result:
        execution_state = BacktestExecutionState(
            is_running=state.is_running,
            progress=state.progress,
            result=state.result,
            error=state.error_message,
        )
        status_section = mo.vstack([
            mo.md("## ⏳ 执行状态"),
            render_execution_status(execution_state),
        ])
    else:
        status_section = None
    
    # 结果展示区域
    if state.result and state.result.success:
        # 获取参数列
        metric_cols = {
            "total_return", "sharpe_ratio", "max_drawdown",
            "win_rate", "trade_count",
            "rank_ic_mean", "rank_ic_std", "rank_ic_ir", "rank_ic_positive_ratio",
        }
        param_cols = [c for c in state.result.results_df.columns if c not in metric_cols]
        
        # 创建结果控件（如果还没有）
        if not components.result_controls:
            components.result_controls = create_result_display_controls(
                state.result.results_df,
                param_cols,
            )
        
        results_section = render_results_section(
            state.result,
            components.result_controls,
            param_cols,
        )
        
        # RankIC 区域
        rank_ic_section = mo.vstack([
            mo.md("## 📊 RankIC 分析"),
            render_rank_ic_section(
                state.result,
                state.selected_result_indices,
            ),
        ])
    else:
        results_section = None
        rank_ic_section = None
    
    # 组装页面
    sections = [
        data_section,
        mapping_section,
        form_section,
        status_section,
        results_section,
        rank_ic_section,
    ]
    
    # 过滤 None
    sections = [s for s in sections if s is not None]
    
    return mo.vstack(sections, gap=2)


# ============================================================================
# 导出
# ============================================================================

__all__ = [
    # 状态类
    "BacktestPageState",
    "BacktestExecutionState",
    "ResultDisplayConfig",
    # 表单组件
    "BacktestFormComponents",
    "BacktestFormUI",
    "StrategyParamComponents",
    # 创建函数
    "create_basic_config_controls",
    "create_strategy_dropdown",
    "create_param_control",
    "create_param_mode_control",
    "create_param_range_controls",
    "create_param_list_control",
    "create_strategy_param_components",
    "create_backtest_form_ui",
    "create_result_display_controls",
    "create_backtest_page_components",
    # 渲染函数
    "render_strategy_param_ui",
    "render_all_strategy_params_ui",
    "render_backtest_form_ui",
    "render_progress_ui",
    "render_execution_status",
    "render_results_table",
    "render_best_result_summary",
    "render_equity_curve_chart",
    "render_heatmap_chart",
    "render_results_section",
    "render_rank_ic_summary",
    "render_rank_ic_time_series",
    "render_rank_ic_distribution",
    "render_rank_ic_comparison",
    "render_rank_ic_section",
    "render_backtest_page",
    # 工具函数
    "update_strategy_params",
    "get_form_data",
    "get_param_values_from_components",
    "parse_param_list",
    "generate_range_values",
    "calculate_total_combinations",
    "format_time",
    "format_results_for_display",
    "run_backtest",
    # 页面组件
    "BacktestPageComponents",
]
